from __future__ import annotations

import math
from enum import Enum

import pygame


class Mood(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    TALKING = "talking"


COLORS = {
    Mood.IDLE: (40, 120, 220),
    Mood.LISTENING: (50, 200, 120),
    Mood.THINKING: (220, 160, 40),
    Mood.TALKING: (200, 80, 200),
}


class Face:
    def __init__(self, width: int, height: int, fps: int, colors: dict | None = None) -> None:
        pygame.init()
        pygame.display.set_caption("Desk Companion")
        self.screen = pygame.display.set_mode((width, height))
        self.clock = pygame.time.Clock()
        self.fps = fps
        self.width = width
        self.height = height
        self.mood = Mood.IDLE
        self.status = "Hold SPACE to talk"
        self.font = pygame.font.SysFont("Menlo", 18)
        self.t = 0.0
        if colors:
            for key, rgb in colors.items():
                mood_key = key.replace("_color", "")
                try:
                    COLORS[Mood(mood_key)] = tuple(rgb)  # type: ignore[index]
                except ValueError:
                    pass

    def set_mood(self, mood: Mood, status: str | None = None) -> None:
        self.mood = mood
        if status is not None:
            self.status = status

    def pump(self) -> bool:
        """Draw one frame. Returns False if user quit."""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                return False

        self.t += 1.0 / self.fps
        self.screen.fill((12, 14, 22))
        cx, cy = self.width // 2, self.height // 2 - 20
        color = COLORS[self.mood]

        # Head
        bounce = int(6 * math.sin(self.t * 2)) if self.mood == Mood.TALKING else 0
        pygame.draw.circle(self.screen, color, (cx, cy + bounce), 120)
        pygame.draw.circle(self.screen, (20, 22, 30), (cx, cy + bounce), 112)

        # Eyes
        eye_y = cy - 20 + bounce
        blink = abs(math.sin(self.t * 0.7)) < 0.05
        eye_h = 4 if blink else 28
        pygame.draw.ellipse(self.screen, color, (cx - 55, eye_y - eye_h // 2, 36, eye_h))
        pygame.draw.ellipse(self.screen, color, (cx + 19, eye_y - eye_h // 2, 36, eye_h))

        # Mouth
        if self.mood == Mood.LISTENING:
            r = 18 + int(8 * abs(math.sin(self.t * 6)))
            pygame.draw.circle(self.screen, color, (cx, cy + 45 + bounce), r, 3)
        elif self.mood == Mood.THINKING:
            pygame.draw.circle(self.screen, color, (cx, cy + 50 + bounce), 10)
        elif self.mood == Mood.TALKING:
            h = 12 + int(14 * abs(math.sin(self.t * 10)))
            pygame.draw.ellipse(self.screen, color, (cx - 25, cy + 40 + bounce, 50, h))
        else:
            pygame.draw.arc(
                self.screen,
                color,
                (cx - 30, cy + 30 + bounce, 60, 40),
                math.pi * 0.1,
                math.pi * 0.9,
                3,
            )

        label = self.font.render(f"{self.mood.value}  ·  {self.status}", True, (200, 210, 230))
        self.screen.blit(label, (16, self.height - 36))
        pygame.display.flip()
        self.clock.tick(self.fps)
        return True

    def close(self) -> None:
        pygame.quit()
