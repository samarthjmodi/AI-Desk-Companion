from __future__ import annotations

from openai import OpenAI

from companion.config import Settings
from companion.memory import Memory


class Brain:
    def __init__(self, settings: Settings, memory: Memory) -> None:
        self.settings = settings
        self.memory = memory

        if settings.llm_provider == "ollama":
            self.client = OpenAI(
                base_url=settings.ollama_base_url,
                api_key="ollama",
            )
            self.model = settings.ollama_model
        elif settings.llm_provider == "openai":
            if not settings.openai_api_key:
                raise RuntimeError("OPENAI_API_KEY required for OpenAI LLM")
            self.client = OpenAI(api_key=settings.openai_api_key)
            self.model = settings.openai_model
        else:
            raise RuntimeError(f"Unsupported LLM_PROVIDER: {settings.llm_provider}")

    def reply(self, user_text: str) -> str:
        self.memory.add("user", user_text)
        messages = [
            {"role": "system", "content": self.settings.system_prompt},
            *self.memory.as_messages(),
        ]
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.settings.llm.get("temperature", 0.7),
            max_tokens=self.settings.llm.get("max_tokens", 250),
        )
        text = (resp.choices[0].message.content or "").strip()
        self.memory.add("assistant", text)
        return text
