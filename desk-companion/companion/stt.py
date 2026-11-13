from __future__ import annotations

import tempfile
import threading

import numpy as np
from pathlib import Path

from companion.config import Settings


class SpeechToText:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._model = None
        self._lock = threading.Lock()

    def _get_model(self):
        if self._model is None:
            from faster_whisper import WhisperModel

            self._model = WhisperModel(
                self.settings.whisper_model,
                device="cpu",
                compute_type="int8",
            )
        return self._model

    @staticmethod
    def _audio_suffix(audio_bytes: bytes, content_type: str | None) -> str:
        media_type = (content_type or "").lower().split(";", 1)[0].strip()
        if media_type in {"audio/mp4", "video/mp4", "audio/m4a"} or audio_bytes[4:8] == b"ftyp":
            return ".mp4"
        if media_type in {"audio/webm", "video/webm"} or audio_bytes.startswith(b"\x1aE\xdf\xa3"):
            return ".webm"
        return ".wav"

    def transcribe(self, audio_bytes: bytes, content_type: str | None = None) -> str:
        if self.settings.vidur_env == "dev":
            return "Hi Shiro, how are you today?"
        if not audio_bytes:
            return ""

        suffix = self._audio_suffix(audio_bytes, content_type)
        path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as audio_file:
                audio_file.write(audio_bytes)
                path = Path(audio_file.name)
            with self._lock:
                segments, _info = self._get_model().transcribe(str(path), beam_size=5)
                return " ".join(segment.text.strip() for segment in segments).strip()
        finally:
            if path is not None:
                path.unlink(missing_ok=True)


    def transcribe_wake(self, pcm: bytes) -> str:
        """16 kHz mono PCM16, held only in memory and never sent to a provider."""
        if self.settings.vidur_env == "dev":
            return ""
        samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
        if not len(samples) or np.sqrt(np.mean(samples ** 2)) < 0.004:
            return ""
        with self._lock:
            segments, _ = self._get_model().transcribe(
                samples, language="en", beam_size=1, condition_on_previous_text=False,
                initial_prompt="Shiro", vad_filter=True,
                vad_parameters={"min_speech_duration_ms":200,"min_silence_duration_ms":300},
            )
            return " ".join(segment.text.strip() for segment in segments
                            if segment.avg_logprob >= -0.8 and segment.no_speech_prob < 0.6).strip()
