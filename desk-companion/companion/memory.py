from __future__ import annotations


class Memory:
    def __init__(self, max_turns: int = 12) -> None:
        self.max_turns = max_turns
        self._messages: list[dict[str, str]] = []

    def add(self, role: str, content: str) -> None:
        self._messages.append({"role": role, "content": content})
        # each turn = user + assistant ≈ 2 messages
        max_msgs = self.max_turns * 2
        if len(self._messages) > max_msgs:
            self._messages = self._messages[-max_msgs:]

    def as_messages(self) -> list[dict[str, str]]:
        return list(self._messages)

    def clear(self) -> None:
        self._messages.clear()
