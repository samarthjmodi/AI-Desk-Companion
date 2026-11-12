from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Settings:
    name: str
    system_prompt: str
    window: dict[str, Any]
    audio: dict[str, Any]
    llm: dict[str, Any]
    memory: dict[str, Any]
    tts: dict[str, Any]
    face: dict[str, Any]
    llm_provider: str
    openai_api_key: str | None
    openai_model: str
    ollama_base_url: str
    ollama_model: str
    stt_provider: str
    platform: str
    ptt_gpio: int
    audio_input_device: str | None
    audio_output_device: str | None


def load_settings(config_path: Path | None = None) -> Settings:
    load_dotenv(ROOT / ".env")
    path = config_path or (ROOT / "configs" / "default.yaml")
    with path.open() as f:
        raw = yaml.safe_load(f)

    return Settings(
        name=raw["name"],
        system_prompt=raw["system_prompt"].strip(),
        window=raw["window"],
        audio=raw["audio"],
        llm=raw["llm"],
        memory=raw["memory"],
        tts=raw["tts"],
        face=raw["face"],
        llm_provider=os.getenv("LLM_PROVIDER", "openai").lower(),
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1"),
        ollama_model=os.getenv("OLLAMA_MODEL", "llama3.2"),
        stt_provider=os.getenv("STT_PROVIDER", "openai").lower(),
        platform=os.getenv("PLATFORM", "mac").lower(),
        ptt_gpio=int(os.getenv("PTT_GPIO", "17")),
        audio_input_device=os.getenv("AUDIO_INPUT_DEVICE") or None,
        audio_output_device=os.getenv("AUDIO_OUTPUT_DEVICE") or None,
    )
