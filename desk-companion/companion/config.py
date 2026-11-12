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
    vidur_env: str
    llm_provider: str
    anthropic_api_key: str | None
    claude_model: str
    llm_timeout_s: float
    whisper_model: str
    ollama_base_url: str
    ollama_model: str
    platform: str
    ptt_gpio: int
    audio_input_device: str | None
    audio_output_device: str | None
    web_search_enabled: bool = True
    web_search_max_uses: int = 2
    web_search_timeout_s: float = 45
    timezone: str = "America/Los_Angeles"


def load_settings(config_path: Path | None = None) -> Settings:
    load_dotenv(ROOT / ".env")
    path = config_path or (ROOT / "configs" / "default.yaml")
    with path.open() as f:
        raw = yaml.safe_load(f)

    vidur_env = os.getenv("VIDUR_ENV", "dev").lower()
    if vidur_env not in {"dev", "prod"}:
        raise ValueError("VIDUR_ENV must be 'dev' or 'prod'")

    llm_provider = os.getenv("LLM_PROVIDER", "hybrid").lower()
    # The checked-in scaffold and the owner's existing .env use "openai".
    # Route that legacy setting through Claude/Ollama while the local .env is
    # migrated by hand; this code never reads the old OpenAI key.
    if llm_provider == "openai":
        llm_provider = "hybrid"
    if llm_provider not in {"hybrid", "claude", "ollama"}:
        raise ValueError("LLM_PROVIDER must be 'hybrid', 'claude', or 'ollama'")

    return Settings(
        name=raw["name"],
        system_prompt=raw["system_prompt"].strip(),
        window=raw["window"],
        audio=raw["audio"],
        llm=raw["llm"],
        memory=raw["memory"],
        tts=raw["tts"],
        face=raw["face"],
        vidur_env=vidur_env,
        llm_provider=llm_provider,
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY") or None,
        claude_model=os.getenv("CLAUDE_MODEL", "claude-haiku-4-5-20251001"),
        llm_timeout_s=float(os.getenv("LLM_TIMEOUT_S", "8")),
        whisper_model=os.getenv("WHISPER_MODEL", "base.en"),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1"),
        ollama_model=os.getenv("OLLAMA_MODEL", "llama3.2"),
        platform=os.getenv("PLATFORM", "mac").lower(),
        ptt_gpio=int(os.getenv("PTT_GPIO", "17")),
        audio_input_device=os.getenv("AUDIO_INPUT_DEVICE") or None,
        audio_output_device=os.getenv("AUDIO_OUTPUT_DEVICE") or None,
        web_search_enabled=os.getenv("WEB_SEARCH_ENABLED", "true").lower() in {"1", "true", "yes"},
        web_search_max_uses=max(1, min(5, int(os.getenv("WEB_SEARCH_MAX_USES", "2")))),
        web_search_timeout_s=float(os.getenv("WEB_SEARCH_TIMEOUT_S", "45")),
        timezone=os.getenv("VIDUR_TIMEZONE", "America/Los_Angeles"),
    )
