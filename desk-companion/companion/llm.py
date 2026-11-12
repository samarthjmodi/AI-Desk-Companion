from __future__ import annotations

from companion.config import Settings
from companion.memory import Memory
from companion.providers import ProviderReply, ProviderRouter


class Brain:
    def __init__(self, settings: Settings, memory: Memory) -> None:
        self.settings = settings
        self.memory = memory
        self.router = ProviderRouter(settings)

    def reply(self, user_text: str) -> ProviderReply:
        messages = [*self.memory.as_messages(), {"role": "user", "content": user_text}]
        result = self.router.reply(
            system_prompt=self.settings.system_prompt,
            messages=messages,
            llm_settings=self.settings.llm,
        )
        self.memory.add("user", user_text)
        self.memory.add("assistant", result.text)
        return result
