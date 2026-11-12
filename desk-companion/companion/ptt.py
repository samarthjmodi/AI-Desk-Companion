from __future__ import annotations

import pygame


class PushToTalk:
    """Spacebar on Mac/dev; GPIO button when PLATFORM=pi."""

    def __init__(self, platform: str = "mac", gpio_pin: int = 17) -> None:
        self.platform = platform
        self.gpio_pin = gpio_pin
        self._button = None
        if platform == "pi":
            try:
                from gpiozero import Button  # type: ignore

                self._button = Button(gpio_pin, pull_up=True)
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(
                    "PLATFORM=pi but gpiozero is unavailable. "
                    "Install gpiozero on the Pi or use PLATFORM=mac."
                ) from exc

    def is_pressed(self) -> bool:
        if self._button is not None:
            return bool(self._button.is_pressed)
        keys = pygame.key.get_pressed()
        return bool(keys[pygame.K_SPACE])
