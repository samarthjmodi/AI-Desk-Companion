from __future__ import annotations

import asyncio
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import edge_tts

from companion.config import Settings


class TextToSpeech:
    def __init__(self, settings: Settings) -> None:
        self.vidur_env = settings.vidur_env
        self.voice = settings.tts.get("voice", "en-US-JennyNeural")
        self.rate = settings.tts.get("rate", "+0%")

    async def _synthesize(self, text: str) -> bytes:
        communicate = edge_tts.Communicate(text, self.voice, rate=self.rate)
        chunks: list[bytes] = []
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                chunks.append(chunk["data"])
        return b"".join(chunks)

    @staticmethod
    def _speak_with_macos_say(text: str) -> None:
        if sys.platform != "darwin" or shutil.which("say") is None:
            raise RuntimeError("macOS 'say' is unavailable for speech fallback")
        subprocess.run(["say", text], check=True, stdout=subprocess.DEVNULL)

    def synthesize_to_mp3_bytes(self, text: str) -> bytes | None:
        if self.vidur_env == "dev":
            self._speak_with_macos_say(text)
            return None
        try:
            return asyncio.run(self._synthesize(text))
        except Exception:  # noqa: BLE001 - speak locally if the network voice is unavailable.
            self._speak_with_macos_say(text)
            return None

    @staticmethod
    def play_mp3_bytes(audio: bytes) -> None:
        if sys.platform != "darwin" or shutil.which("afplay") is None:
            raise RuntimeError("macOS 'afplay' is unavailable for MP3 playback")
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as audio_file:
            audio_file.write(audio)
            path = Path(audio_file.name)
        try:
            subprocess.run(["afplay", str(path)], check=True)
        finally:
            path.unlink(missing_ok=True)
