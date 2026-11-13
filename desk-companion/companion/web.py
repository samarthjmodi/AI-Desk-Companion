from __future__ import annotations

import logging
import threading
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from companion.config import ROOT, Settings, load_settings
from companion.llm import Brain
from companion.memory import Memory
from companion.presence import FacePresence, MAX_FRAME_BYTES
from companion.stt import SpeechToText
from companion.tts import TextToSpeech
from companion.wake import MAX_WAKE_BYTES, wake_match

MAX_AUDIO_BYTES = 10 * 1024 * 1024
logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    app = FastAPI(title="Shiro")
    app.mount("/app", StaticFiles(directory=ROOT / "web" / "app"), name="app-assets")
    app.state.brain = Brain(settings, Memory(max_turns=settings.memory.get("max_turns", 12)))
    app.state.stt = SpeechToText(settings)
    app.state.tts = TextToSpeech(settings)
    app.state.reply_audio = b""
    conversation_lock = threading.Lock()
    app.state.presence = FacePresence()
    greeting_lock = threading.Lock()
    greeting_audio = b""
    wake_lock = threading.Lock()

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(ROOT / "web" / "index.html", headers={"Cache-Control": "no-store"})

    @app.get("/static/reply.mp3", include_in_schema=False)
    def reply_audio() -> Response:
        audio_bytes = app.state.reply_audio
        if not audio_bytes:
            raise HTTPException(404, "No reply has been spoken yet.")
        return Response(audio_bytes, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})

    @app.post("/api/presence")
    async def presence(request: Request) -> dict[str, Any]:
        # Stream directly into bounded memory; multipart upload spooling is avoided.
        if request.headers.get("content-type", "").split(";")[0] != "image/jpeg":
            raise HTTPException(415, "Send a JPEG camera frame.")
        image = bytearray()
        async for chunk in request.stream():
            if len(image) + len(chunk) > MAX_FRAME_BYTES:
                raise HTTPException(413, "Camera frame is too large.")
            image.extend(chunk)
        try:
            result = await run_in_threadpool(app.state.presence.analyze, bytes(image))
            return result
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        except Exception:
            raise HTTPException(503, "Local face detector is unavailable.") from None

    @app.get("/api/presence/greeting", include_in_schema=False)
    def presence_greeting() -> Response:
        nonlocal greeting_audio
        with greeting_lock:
            if not greeting_audio:
                try:
                    greeting_audio = app.state.tts.synthesize_for_browser("Hi there! Good to see you.")
                    if not greeting_audio:
                        raise RuntimeError("Empty greeting")
                except Exception:
                    raise HTTPException(502, "Greeting audio is unavailable.") from None
        return Response(greeting_audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})

    @app.post("/api/wake")
    async def wake(request: Request) -> dict[str, bool]:
        if request.headers.get("content-type", "").split(";")[0] != "application/octet-stream":
            raise HTTPException(415, "Send 16 kHz mono PCM16 audio.")
        audio = bytearray()
        async for chunk in request.stream():
            if len(audio) + len(chunk) > MAX_WAKE_BYTES:
                raise HTTPException(413, "Wake audio is too large.")
            audio.extend(chunk)
        if len(audio) < 1600 or len(audio) % 2:
            raise HTTPException(422, "Invalid wake audio.")
        if not wake_lock.acquire(blocking=False):
            raise HTTPException(429, "Wake detector is busy.")
        try:
            transcript = await run_in_threadpool(app.state.stt.transcribe_wake, bytes(audio))
            detected, command = wake_match(transcript)
            return {"detected": detected, "has_command": bool(command)}
        except Exception:
            raise HTTPException(503, "Local wake detection is unavailable.") from None
        finally:
            wake_lock.release()

    @app.post("/api/talk")
    def talk(audio: UploadFile = File(...), wake_triggered: bool = Form(False)) -> dict[str, Any]:
        try:
            audio_bytes = audio.file.read(MAX_AUDIO_BYTES + 1)
        finally:
            audio.file.close()
        if not audio_bytes:
            raise HTTPException(422, "The recording was empty. Hold the button while you speak.")
        if len(audio_bytes) > MAX_AUDIO_BYTES:
            raise HTTPException(413, "That recording is too large. Try a shorter message.")
        if not conversation_lock.acquire(blocking=False):
            raise HTTPException(409, "Shiro is still answering. Please try again in a moment.")
        try:
            transcript = app.state.stt.transcribe(audio_bytes, audio.content_type)
            if wake_triggered:
                detected, command = wake_match(transcript)
                if not detected:
                    raise HTTPException(422, "Please say Hey Shiro again, followed by your instruction.")
                transcript = command
            if not transcript:
                raise HTTPException(422, "I couldn't hear any words. Please try again.")
            reply = app.state.brain.reply(transcript)
            mp3 = app.state.tts.synthesize_for_browser(reply.text)
            if not mp3:
                raise RuntimeError("Voice synthesis returned no audio")
            app.state.reply_audio = mp3
            return {
                "reply": reply.text,
                "mood": reply.mood or "idle",
                "provider": reply.provider,
                "audio_url": f"/static/reply.mp3?v={uuid4().hex}",
                "sources": [{"title": source.title, "url": source.url} for source in reply.sources],
                "searched": reply.searched,
            }
        except HTTPException:
            raise
        except Exception as exc:
            # Provider exceptions can include request details: log the type only.
            logger.warning("Talk failed (%s)", type(exc).__name__)
            raise HTTPException(502, "I couldn't finish that reply. Please try again.") from None
        finally:
            conversation_lock.release()

    return app


app = create_app()
