from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch

from companion.config import load_settings
from companion.speech_text import text_for_speech
from companion.tts import TextToSpeech


class SpeechTextTests(unittest.TestCase):
    def test_unicode_emoji_sequences_are_not_spoken(self) -> None:
        self.assertEqual(text_for_speech("Hello 👋🏽! Family 👨‍👩‍👧‍👦 and love ❤️ 🇮🇳."), "Hello! Family and love.")
        self.assertEqual(text_for_speech("Hi😊there"), "Hi there")

    def test_ascii_emoticons_and_text_faces_are_removed(self) -> None:
        self.assertEqual(text_for_speech("Great:) Thanks ;-) <3 ^_^ ¯\\_(ツ)_/¯"), "Great Thanks")
        self.assertEqual(text_for_speech("Okay :D xD T_T ಠ_ಠ"), "Okay")

    def test_words_numbers_and_urls_are_preserved(self) -> None:
        text = "Café नमस्ते. Call at 8:30; https://example.com/path costs $5. x<3 and 8/2."
        self.assertEqual(text_for_speech(text), text)

    def test_internal_tags_and_emoji_only_output(self) -> None:
        self.assertEqual(text_for_speech("[happy] Hello! [remember: Likes tea.]"), "Hello!")
        self.assertEqual(text_for_speech("😊 :)"), "I'm here with you.")
        self.assertEqual(text_for_speech("Thanks :smile: :thumbs_up:"), "Thanks")

    def test_cloud_and_desktop_synthesis_receive_only_words(self) -> None:
        settings = replace(load_settings(), vidur_env="prod")
        tts = TextToSpeech(settings)
        tts._synthesize = AsyncMock(return_value=b"audio")
        self.assertEqual(tts.synthesize_for_browser("Hi 😊 :)"), b"audio")
        tts._synthesize.assert_awaited_with("Hi")
        self.assertEqual(tts.synthesize_to_mp3_bytes("Thanks 👋"), b"audio")
        tts._synthesize.assert_awaited_with("Thanks")

    def test_dev_voice_receives_clean_text(self) -> None:
        tts = TextToSpeech(replace(load_settings(), vidur_env="dev"))
        with patch.object(tts, "_speak_with_macos_say") as speak:
            tts.synthesize_to_mp3_bytes("Hello! :)")
            speak.assert_called_once_with("Hello!")


if __name__ == "__main__":
    unittest.main()
