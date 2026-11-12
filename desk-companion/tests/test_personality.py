from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

from companion.config import load_settings
from companion.llm import Brain
from companion.memory import Memory
from companion.profile import ProfileStore
from companion.providers import ProviderReply


class PersonalityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "profile.json"
        self.settings = replace(load_settings(), vidur_env="dev")

    def brain(self) -> Brain:
        return Brain(self.settings, Memory(), ProfileStore(self.path))

    def test_tags_are_removed_before_speech_and_history(self) -> None:
        brain = self.brain()
        brain.router = Mock()
        brain.router.reply.return_value = ProviderReply(
            "[happy] Nice to meet you! [remember: The owner's name is Mira.]", "Claude"
        )
        result = brain.reply("My name is Mira. Please remember that.")
        self.assertEqual((result.text, result.mood), ("Nice to meet you!", "happy"))
        self.assertEqual(brain.memory.as_messages()[-1]["content"], result.text)
        self.assertEqual(ProfileStore(self.path).facts, ["The owner's name is Mira."])

    def test_new_brain_uses_saved_facts_in_prompt(self) -> None:
        ProfileStore(self.path).remember(["The owner's name is Mira."])
        restarted = self.brain()
        restarted.router = Mock()
        restarted.router.reply.return_value = ProviderReply("[curious] Your name is Mira.", "Claude")
        result = restarted.reply("What is my name?")
        prompt = restarted.router.reply.call_args.kwargs["system_prompt"]
        self.assertIn("The owner's name is Mira.", prompt)
        self.assertEqual(result.text, "Your name is Mira.")

    def test_duplicate_facts_and_empty_tags(self) -> None:
        profile = ProfileStore(self.path)
        profile.remember(["  Likes   tea. ", "likes tea.", ""])
        self.assertEqual(ProfileStore(self.path).facts, ["Likes tea."])
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_missing_mood_and_overlong_reply(self) -> None:
        brain = self.brain()
        brain.router = Mock()
        brain.router.reply.return_value = ProviderReply("One. Two! Three? Four.", "Ollama")
        result = brain.reply("hello")
        self.assertEqual(result.text, "One. Two! Three?")
        self.assertEqual(result.mood, "curious")
        self.assertLessEqual(brain.router.reply.call_args.kwargs["llm_settings"]["max_tokens"], 200)
        self.assertFalse(self.path.exists())

    def test_mock_cycles_all_five_moods_without_tags_in_speech(self) -> None:
        brain = self.brain()
        results = [brain.reply("hello") for _ in range(5)]
        self.assertEqual([reply.mood for reply in results], ["happy", "curious", "sleepy", "surprised", "sad"])
        self.assertTrue(all(not reply.text.startswith("[") for reply in results))
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
