from __future__ import annotations

from dataclasses import dataclass
from itertools import cycle
from typing import Any

from anthropic import Anthropic
from openai import OpenAI

from companion.config import Settings
from companion.retrieval import FINANCE_DOMAINS, STOCK_QUESTION, lookup_question, safe_source_url


@dataclass(frozen=True)
class Source:
    title: str
    url: str


@dataclass(frozen=True)
class ProviderReply:
    text: str
    provider: str
    mood: str | None = None
    sources: tuple[Source, ...] = ()
    searched: bool = False


def unavailable_lookup() -> ProviderReply:
    return ProviderReply(
        "I couldn't verify that information online right now. Please try again in a moment.",
        provider="Offline", mood="curious",
    )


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
        self.settings = settings

    def reply(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, str]],
        llm_settings: dict[str, Any],
    ) -> ProviderReply:
        lookup = bool(llm_settings.get("requires_retrieval"))
        if lookup and not self.settings.web_search_enabled:
            return unavailable_lookup()
        request = dict(
            model=self.model, system=system_prompt,
            max_tokens=1200 if lookup else int(llm_settings.get("max_tokens", 200)),
            messages=list(messages),
        )
        client = self.client
        if lookup:
            client = client.with_options(timeout=self.settings.web_search_timeout_s)
            request["tools"] = [{"type": "web_search_20250305", "name": "web_search", "max_uses": self.settings.web_search_max_uses}]
            user_question = messages[-1]["content"]
            request["messages"][-1] = {"role": "user", "content": lookup_question(user_question)}
            if STOCK_QUESTION.search(user_question):
                request["tools"][0]["allowed_domains"] = FINANCE_DOMAINS
            request["tool_choice"] = {"type": "tool", "name": "web_search"}
        response = client.messages.create(**request)
        # Resume a paused server-side search once, preserving all tool blocks.
        if lookup and response.stop_reason == "pause_turn":
            request["messages"].append({"role": "assistant", "content": [block.model_dump(exclude_none=True) for block in response.content]})
            request["tool_choice"] = {"type": "auto"}
            response = client.messages.create(**request)
        if lookup and response.stop_reason != "end_turn":
            return unavailable_lookup()
        last_tool = -1
        for index, block in enumerate(response.content):
            if getattr(block, "type", None) in {"server_tool_use", "web_search_tool_result"}:
                last_tool = index
        text_blocks = [block for block in response.content[last_tool + 1:] if getattr(block, "type", None) == "text"]
        text = " ".join(block.text for block in text_blocks).strip()
        sources: list[Source] = []
        for block in text_blocks:
            for citation in getattr(block, "citations", None) or []:
                url = getattr(citation, "url", "")
                if url and safe_source_url(url) and all(source.url != url for source in sources):
                    sources.append(Source(title=getattr(citation, "title", None) or url, url=url))
        if lookup and not sources:
            return unavailable_lookup()
        if not text:
            raise RuntimeError("Claude returned an empty reply")
        return ProviderReply(text=text, provider="Claude", sources=tuple(sources[:5]), searched=lookup)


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

        lookup = bool(llm_settings.get("requires_retrieval"))
        if self.settings.llm_provider == "ollama":
            if lookup:
                return unavailable_lookup()
            assert self.ollama is not None
            return self.ollama.reply(**args)
        if self.settings.llm_provider == "claude":
            assert self.claude is not None
            if lookup:
                try:
                    return self.claude.reply(**args)
                except Exception:
                    return unavailable_lookup()
            return self.claude.reply(**args)

        claude_error: Exception | None = None
        if self.claude is not None:
            try:
                return self.claude.reply(**args)
            except Exception as exc:  # noqa: BLE001 - hybrid mode must fall back on any Claude error.
                claude_error = exc

        if lookup:
            return unavailable_lookup()

        assert self.ollama is not None
        try:
            return self.ollama.reply(**args)
        except Exception as ollama_error:
            claude_reason = type(claude_error).__name__ if claude_error else "missing API key"
            raise RuntimeError(
                f"Claude fallback failed ({claude_reason}); Ollama failed ({type(ollama_error).__name__})"
            ) from ollama_error
