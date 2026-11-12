from __future__ import annotations

import asyncio
import io
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import edge_tts

from companion.config import Settings
from companion.speech_text import text_for_speech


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
        text = text_for_speech(text)
        if self.vidur_env == "dev":
            self._speak_with_macos_say(text)
            return None
        try:
            return asyncio.run(self._synthesize(text))
        except Exception:  # noqa: BLE001 - speak locally if the network voice is unavailable.
            self._speak_with_macos_say(text)
            return None

    def synthesize_for_browser(self, text: str) -> bytes:
        """Return playable audio without speaking through the Mac's speakers."""
        text = text_for_speech(text)
        if self.vidur_env != "dev":
            try:
                audio = asyncio.run(self._synthesize(text))
                if audio:
                    return audio
            except Exception:  # noqa: BLE001 - use the offline voice if Edge is unavailable.
                pass
        if sys.platform != "darwin" or shutil.which("say") is None:
            raise RuntimeError("macOS 'say' is unavailable for speech fallback")
        import av

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reply.aiff"
            subprocess.run(
                ["say", "-o", str(path), "-f", "-"],
                input=text,
                text=True,
                check=True,
                stdout=subprocess.DEVNULL,
            )
            mp3 = io.BytesIO()
            with av.open(str(path)) as source, av.open(mp3, mode="w", format="mp3") as output:
                stream = output.add_stream("libmp3lame", rate=24000)
                stream.layout = "mono"
                stream.bit_rate = 64000
                resampler = av.AudioResampler(format="fltp", layout="mono", rate=24000)
                for frame in source.decode(audio=0):
                    for converted in resampler.resample(frame):
                        for packet in stream.encode(converted):
                            output.mux(packet)
                for converted in resampler.resample(None):
                    for packet in stream.encode(converted):
                        output.mux(packet)
                for packet in stream.encode(None):
                    output.mux(packet)
            return mp3.getvalue()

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
