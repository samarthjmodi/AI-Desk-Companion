"""Match the explicit wake phrase without sending passive audio to the brain."""
import re

SAMPLE_RATE = 16000
MAX_WAKE_BYTES = SAMPLE_RATE * 2 * 4
WAKE_PHRASE = re.compile(r"\bhey[\s,!.:;\-]+(?:shiroh?|shirou|shero|sheero|she[\s-]+row|sheer[\s-]+oh)\b", re.IGNORECASE)


def wake_match(text: str) -> tuple[bool, str]:
    match = WAKE_PHRASE.search(text)
    return (True, text[match.end():].strip(' ,.!?:;-')) if match else (False, '')
