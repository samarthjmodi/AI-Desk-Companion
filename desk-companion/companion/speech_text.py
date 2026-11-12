from __future__ import annotations

import re

import emoji

EMOTICONS = re.compile(
    r"(?<![:/])(?:[:;=][-^']?[)(DPp/\\]|(?<!\w)[8xX][-^']?[)(DPp]"
    r"|(?<!\w)<3|\^[_-]?\^|(?<!\w)(?:[Tt]_[Tt]|[oO]_[oO]|-_-))(?![\w/])"
)
TEXT_FACES = re.compile(r"¯\\_\(ツ\)_/¯|[ಠಥ][_.][ಠಥ]")
INTERNAL_TAGS = re.compile(r"\[(?:happy|curious|sleepy|surprised|sad|remember:[^\]]*)\]", re.IGNORECASE)
SHORTCODES = re.compile(r":[A-Za-z0-9_+\-]+:")


def text_for_speech(text: str) -> str:
    """Keep words and normal punctuation; never verbalize decorative faces."""
    text = INTERNAL_TAGS.sub(" ", text)
    text = TEXT_FACES.sub(" ", text)
    text = SHORTCODES.sub(
        lambda match: " " if emoji.emojize(match.group(), language="alias") != match.group() else match.group(),
        text,
    )
    text = emoji.replace_emoji(text, replace=" ")
    text = EMOTICONS.sub(" ", text)
    text = " ".join(text.split())
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    return text or "I'm here with you."
