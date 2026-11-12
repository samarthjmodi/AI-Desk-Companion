from __future__ import annotations

import argparse

from companion.config import load_settings
from companion.llm import Brain
from companion.memory import Memory
from companion.tts import TextToSpeech


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask Shiro one question and speak the reply.")
    parser.add_argument("text", nargs="+", help="What to ask Shiro")
    args = parser.parse_args()

    settings = load_settings()
    brain = Brain(settings, Memory(max_turns=settings.memory.get("max_turns", 12)))
    reply = brain.reply(" ".join(args.text))
    print(f"{reply.provider}: {reply.text}")

    tts = TextToSpeech(settings)
    audio = tts.synthesize_to_mp3_bytes(reply.text)
    if audio:
        tts.play_mp3_bytes(audio)


if __name__ == "__main__":
    main()
