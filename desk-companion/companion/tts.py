from __future__ import annotations

import asyncio
import edge_tts

from companion.config import Settings


class TextToSpeech:
    def __init__(self, settings: Settings) -> None:
        self.voice = settings.tts.get("voice", "en-US-JennyNeural")
        self.rate = settings.tts.get("rate", "+0%")

    async def _synthesize(self, text: str) -> bytes:
        communicate = edge_tts.Communicate(text, self.voice, rate=self.rate)
        chunks: list[bytes] = []
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                chunks.append(chunk["data"])
        return b"".join(chunks)

    def speak_to_mp3_bytes(self, text: str) -> bytes:
        return asyncio.run(self._synthesize(text))
