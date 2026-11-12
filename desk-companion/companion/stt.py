from __future__ import annotations

import io

from openai import OpenAI

from companion.config import Settings


class SpeechToText:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        if settings.stt_provider == "openai":
            if not settings.openai_api_key:
                raise RuntimeError("OPENAI_API_KEY required for STT")
            self.client = OpenAI(api_key=settings.openai_api_key)
        else:
            raise RuntimeError(f"Unsupported STT_PROVIDER: {settings.stt_provider}")

    def transcribe(self, wav_bytes: bytes) -> str:
        audio = io.BytesIO(wav_bytes)
        audio.name = "speech.wav"
        result = self.client.audio.transcriptions.create(
            model="whisper-1",
            file=audio,
        )
        return (result.text or "").strip()
