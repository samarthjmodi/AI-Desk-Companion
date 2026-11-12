from __future__ import annotations

import sys
import time
from dataclasses import replace
from pathlib import Path
from typing import Callable

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

from companion.audio_io import AudioIO  # noqa: E402
from companion.config import load_settings  # noqa: E402
from companion.providers import ClaudeProvider, OllamaProvider  # noqa: E402
from companion.stt import SpeechToText  # noqa: E402
from companion.tts import TextToSpeech  # noqa: E402


def run_check(name: str, operation: Callable[[], str | None]) -> bool:
    try:
        detail = operation()
        suffix = f": {detail}" if detail else ""
        print(f"PASS {name}{suffix}")
        return True
    except Exception as exc:  # noqa: BLE001 - each setup check reports its own failure.
        print(f"FAIL {name} ({type(exc).__name__})")
        return False


def main() -> None:
    settings = load_settings()
    production_settings = replace(settings, vidur_env="prod")
    audio = AudioIO(
        sample_rate=settings.audio["sample_rate"],
        channels=settings.audio["channels"],
        input_device=settings.audio_input_device,
        output_device=settings.audio_output_device,
    )
    recorded_audio: bytes | None = None
    checks: list[bool] = []

    def record_two_seconds() -> str:
        nonlocal recorded_audio
        audio.start_recording()
        try:
            time.sleep(2)
            samples = audio.stop_recording()
        except Exception:
            audio.stop_recording()
            raise
        recorded_audio = audio.to_wav_bytes(samples)
        if not recorded_audio:
            raise RuntimeError("No audio was recorded")
        return "recorded 2 seconds"

    checks.append(run_check("Microphone recording", record_two_seconds))

    def transcribe_recording() -> str:
        if not recorded_audio:
            raise RuntimeError("Microphone recording did not succeed")
        transcript = SpeechToText(production_settings).transcribe(recorded_audio, "audio/wav")
        if not transcript:
            raise RuntimeError("No speech was recognized")
        return transcript

    checks.append(run_check("Local faster-whisper transcription", transcribe_recording))

    prompt_messages = [{"role": "user", "content": "Reply with the word hello."}]
    checks.append(
        run_check(
            "Claude API",
            lambda: ClaudeProvider(production_settings)
            .reply(
                system_prompt=settings.system_prompt,
                messages=prompt_messages,
                llm_settings={"max_tokens": 40},
            )
            .provider,
        )
    )
    checks.append(
        run_check(
            "Ollama",
            lambda: OllamaProvider(production_settings)
            .reply(
                system_prompt=settings.system_prompt,
                messages=prompt_messages,
                llm_settings={"max_tokens": 40},
            )
            .provider,
        )
    )

    def speak_test_line() -> str:
        tts = TextToSpeech(production_settings)
        audio_bytes = tts.synthesize_to_mp3_bytes("Vidur setup check.")
        if audio_bytes:
            tts.play_mp3_bytes(audio_bytes)
        return "spoken setup check"

    checks.append(run_check("Voice output", speak_test_line))
    if not all(checks):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
