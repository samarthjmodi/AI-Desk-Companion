from __future__ import annotations

from dataclasses import dataclass
from itertools import cycle
from typing import Any

from anthropic import Anthropic
from openai import OpenAI

from companion.config import Settings


@dataclass(frozen=True)
class ProviderReply:
    text: str
    provider: str
    mood: str | None = None


class MockProvider:
    """Offline replies for development, with a rotating expression label."""

    _replies = (
        ("happy", "Hey! It's good to see you. What's on your mind?"),
        ("curious", "That's interesting. Tell me a little more."),
        ("sleepy", "I'm here with you. Let's take this one step at a time."),
        ("surprised", "Oh, I didn't expect that! What happened next?"),
        ("sad", "That sounds hard. I'm glad you told me."),
    )

    def __init__(self) -> None:
        self._replies = cycle(self._replies)

    def reply(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, str]],
        llm_settings: dict[str, Any],
    ) -> ProviderReply:
        del system_prompt, messages, llm_settings
        mood, text = next(self._replies)
        return ProviderReply(text=f"[{mood}] {text}", provider="Mock", mood=mood)


class ClaudeProvider:
    def __init__(self, settings: Settings) -> None:
        if not settings.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not configured")
        self.client = Anthropic(
            api_key=settings.anthropic_api_key,
            timeout=settings.llm_timeout_s,
            max_retries=0,
        )
        self.model = settings.claude_model

    def reply(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, str]],
        llm_settings: dict[str, Any],
    ) -> ProviderReply:
        response = self.client.messages.create(
            model=self.model,
            system=system_prompt,
            max_tokens=int(llm_settings.get("max_tokens", 250)),
            messages=messages,
        )
        text = "".join(
            block.text for block in response.content if getattr(block, "type", None) == "text"
        ).strip()
        if not text:
            raise RuntimeError("Claude returned an empty reply")
        return ProviderReply(text=text, provider="Claude")


class OllamaProvider:
    def __init__(self, settings: Settings) -> None:
        self.client = OpenAI(
            base_url=settings.ollama_base_url,
            api_key="ollama",
            timeout=settings.llm_timeout_s,
            max_retries=0,
        )
        self.model = settings.ollama_model

    def reply(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, str]],
        llm_settings: dict[str, Any],
    ) -> ProviderReply:
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "system", "content": system_prompt}, *messages],
            temperature=llm_settings.get("temperature", 0.7),
            max_tokens=int(llm_settings.get("max_tokens", 250)),
        )
        text = (response.choices[0].message.content or "").strip()
        if not text:
            raise RuntimeError("Ollama returned an empty reply")
        return ProviderReply(text=text, provider="Ollama")


class ProviderRouter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.mock = MockProvider() if settings.vidur_env == "dev" else None
        self.claude = None
        self.ollama = None
        if self.mock is None:
            if settings.llm_provider in {"hybrid", "claude"} and settings.anthropic_api_key:
                self.claude = ClaudeProvider(settings)
            if settings.llm_provider in {"hybrid", "ollama"}:
                self.ollama = OllamaProvider(settings)
            if settings.llm_provider == "claude" and self.claude is None:
                raise RuntimeError("ANTHROPIC_API_KEY is required when LLM_PROVIDER=claude")

    def reply(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, str]],
        llm_settings: dict[str, Any],
    ) -> ProviderReply:
        args = {
            "system_prompt": system_prompt,
            "messages": messages,
            "llm_settings": llm_settings,
        }
        if self.mock is not None:
            return self.mock.reply(**args)

        if self.settings.llm_provider == "ollama":
            assert self.ollama is not None
            return self.ollama.reply(**args)
        if self.settings.llm_provider == "claude":
            assert self.claude is not None
            return self.claude.reply(**args)

        claude_error: Exception | None = None
        if self.claude is not None:
            try:
                return self.claude.reply(**args)
            except Exception as exc:  # noqa: BLE001 - hybrid mode must fall back on any Claude error.
                claude_error = exc

        assert self.ollama is not None
        try:
            return self.ollama.reply(**args)
        except Exception as ollama_error:
            claude_reason = type(claude_error).__name__ if claude_error else "missing API key"
            raise RuntimeError(
                f"Claude fallback failed ({claude_reason}); Ollama failed ({type(ollama_error).__name__})"
            ) from ollama_error
