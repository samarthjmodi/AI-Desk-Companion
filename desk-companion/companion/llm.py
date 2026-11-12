from __future__ import annotations

import re

from companion.config import ROOT, Settings
from companion.memory import Memory
from companion.profile import ProfileStore
from companion.providers import ProviderReply, ProviderRouter
from companion.retrieval import date_context, needs_retrieval

MOODS = {"happy", "curious", "sleepy", "surprised", "sad"}
MOOD_TAG = re.compile(r"^\s*\[(happy|curious|sleepy|surprised|sad)\]\s*", re.IGNORECASE)
REMEMBER_TAG = re.compile(r"\[remember:\s*([^\]]*)\]", re.IGNORECASE)


class Brain:
    def __init__(self, settings: Settings, memory: Memory, profile: ProfileStore | None = None) -> None:
        self.settings = settings
        self.memory = memory
        self.router = ProviderRouter(settings)
        self._previous_retrieval = False
        # Offline development must not load or change the owner's production profile.
        profile_name = "profile.dev.json" if settings.vidur_env == "dev" else "profile.json"
        self.profile = profile if profile is not None else ProfileStore(ROOT / "data" / profile_name)

    def reply(self, user_text: str) -> ProviderReply:
        messages = [*self.memory.as_messages(), {"role": "user", "content": user_text}]
        lookup = needs_retrieval(user_text, self._previous_retrieval)
        result = self.router.reply(
            system_prompt=self.settings.system_prompt + self.profile.system_context() + date_context(self.settings.timezone),
            messages=messages,
            llm_settings={**self.settings.llm, "max_tokens": min(self.settings.llm.get("max_tokens", 200), 200), "requires_retrieval": lookup},
        )
        tag = MOOD_TAG.match(result.text)
        mood = tag.group(1).lower() if tag else result.mood
        if mood not in MOODS:
            mood = "curious"
        text = result.text[tag.end():] if tag else result.text
        facts = REMEMBER_TAG.findall(text)
        text = " ".join(REMEMBER_TAG.sub("", text).split())
        text = re.sub(r"\s+([,.;:!?])", r"\1", text)
        text = " ".join(re.split(r"(?<=[.!?])\s+", text)[:3])
        text = text or "I'm here with you."
        if not lookup:
            self.profile.remember(facts)
        self._previous_retrieval = lookup
        self.memory.add("user", user_text)
        self.memory.add("assistant", text)
        return ProviderReply(text=text, provider=result.provider, mood=mood, sources=result.sources, searched=result.searched)
