from __future__ import annotations

import queue
import sys
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

import pygame

from companion.audio_io import AudioIO
from companion.config import load_settings
from companion.face import Face, Mood
from companion.llm import Brain
from companion.memory import Memory
from companion.ptt import PushToTalk
from companion.stt import SpeechToText
from companion.tts import TextToSpeech


@dataclass
class Result:
    ok: bool
    status: str
    mp3_path: Path | None = None
    done: bool = False


def _write_temp(data: bytes, suffix: str) -> Path:
    tmp = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    tmp.write(data)
    tmp.flush()
    tmp.close()
    return Path(tmp.name)


def main() -> None:
    settings = load_settings()
    face = Face(
        width=settings.window["width"],
        height=settings.window["height"],
        fps=settings.window["fps"],
        colors=settings.face,
    )
    audio = AudioIO(
        sample_rate=settings.audio["sample_rate"],
        channels=settings.audio["channels"],
        input_device=settings.audio_input_device,
        output_device=settings.audio_output_device,
    )
    ptt = PushToTalk(platform=settings.platform, gpio_pin=settings.ptt_gpio)
    memory = Memory(max_turns=settings.memory.get("max_turns", 12))
    brain = Brain(settings, memory)
    stt = SpeechToText(settings)
    tts = TextToSpeech(settings)

    pygame.mixer.init()
    results: queue.Queue[Result] = queue.Queue()
    recording = False
    busy = False
    playing_path: Path | None = None

    face.set_mood(Mood.IDLE, f"{settings.name} ready · hold SPACE")

    def worker(wav_bytes: bytes) -> None:
        try:
            text = stt.transcribe(wav_bytes)
            if not text:
                results.put(Result(False, "didn't catch that · try again"))
                return
            results.put(Result(True, f"thinking · you: {text[:40]}", None))
            reply = brain.reply(text)
            mp3 = tts.synthesize_to_mp3_bytes(reply.text)
            path = _write_temp(mp3, ".mp3") if mp3 else None
            results.put(Result(True, f"{reply.provider}: {reply.text[:50]}", path, done=True))
        except Exception as exc:  # noqa: BLE001
            # Avoid logging exception payloads, which can contain request details.
            print(f"Error: {type(exc).__name__}", file=sys.stderr)
            results.put(Result(False, f"error: {type(exc).__name__}"))

    try:
        while face.pump():
            # Consume background results on the UI thread
            try:
                while True:
                    result = results.get_nowait()
                    if not result.ok:
                        busy = False
                        face.set_mood(Mood.IDLE, result.status)
                    elif result.mp3_path is None:
                        if result.done:
                            busy = False
                            face.set_mood(Mood.IDLE, result.status)
                        else:
                            face.set_mood(Mood.THINKING, result.status)
                    else:
                        playing_path = result.mp3_path
                        face.set_mood(Mood.TALKING, result.status)
                        pygame.mixer.music.load(str(playing_path))
                        pygame.mixer.music.play()
            except queue.Empty:
                pass

            if playing_path and not pygame.mixer.music.get_busy():
                playing_path.unlink(missing_ok=True)
                playing_path = None
                busy = False
                face.set_mood(Mood.IDLE, "hold SPACE to talk")

            pressed = ptt.is_pressed()
            if pressed and not recording and not busy:
                recording = True
                audio.start_recording()
                face.set_mood(Mood.LISTENING, "listening…")
            elif not pressed and recording:
                recording = False
                samples = audio.stop_recording()
                duration = len(samples) / settings.audio["sample_rate"]
                if duration < 0.3:
                    face.set_mood(Mood.IDLE, "too short · hold SPACE")
                    continue
                busy = True
                face.set_mood(Mood.THINKING, "transcribing…")
                wav = audio.to_wav_bytes(samples)
                threading.Thread(target=worker, args=(wav,), daemon=True).start()
    finally:
        if recording:
            audio.stop_recording()
        if playing_path:
            playing_path.unlink(missing_ok=True)
        face.close()


if __name__ == "__main__":
    main()
