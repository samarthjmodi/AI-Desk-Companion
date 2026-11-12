from __future__ import annotations

import io
import tempfile
from pathlib import Path

import numpy as np
import sounddevice as sd
import soundfile as sf


def _device_id(name_or_id: str | None, kind: str) -> int | None:
    if name_or_id is None:
        return None
    if name_or_id.isdigit():
        return int(name_or_id)
    name_or_id_l = name_or_id.lower()
    for i, dev in enumerate(sd.query_devices()):
        if name_or_id_l in str(dev["name"]).lower():
            if kind == "input" and dev["max_input_channels"] > 0:
                return i
            if kind == "output" and dev["max_output_channels"] > 0:
                return i
    raise RuntimeError(f"Audio {kind} device not found: {name_or_id}")


class AudioIO:
    def __init__(
        self,
        sample_rate: int = 16000,
        channels: int = 1,
        input_device: str | None = None,
        output_device: str | None = None,
    ) -> None:
        self.sample_rate = sample_rate
        self.channels = channels
        self.input_device = _device_id(input_device, "input")
        self.output_device = _device_id(output_device, "output")
        self._buffer: list[np.ndarray] = []
        self._stream: sd.InputStream | None = None

    def start_recording(self) -> None:
        self._buffer = []

        def callback(indata, frames, time, status) -> None:  # noqa: ARG001
            self._buffer.append(indata.copy())

        self._stream = sd.InputStream(
            samplerate=self.sample_rate,
            channels=self.channels,
            dtype="float32",
            device=self.input_device,
            callback=callback,
        )
        self._stream.start()

    def stop_recording(self) -> np.ndarray:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        if not self._buffer:
            return np.zeros((0, self.channels), dtype=np.float32)
        return np.concatenate(self._buffer, axis=0)

    def to_wav_bytes(self, audio: np.ndarray) -> bytes:
        buf = io.BytesIO()
        sf.write(buf, audio, self.sample_rate, format="WAV", subtype="PCM_16")
        return buf.getvalue()

    def play_file(self, path: Path) -> None:
        data, rate = sf.read(str(path), dtype="float32")
        sd.play(data, rate, device=self.output_device)
        sd.wait()

    def play_wav_bytes(self, wav_bytes: bytes) -> None:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=True) as tmp:
            tmp.write(wav_bytes)
            tmp.flush()
            self.play_file(Path(tmp.name))
