"""Title, pause, and settings screens. No renderer imports.

The desktop client draws ``panel_text`` and performs the action token this
module returns. Headless tests drive the same object. ``menu_png`` is a
plain image of that text. The offscreen window does not draw Ursina's text
shader, and an untextured UI quad comes out white, so the screenshot and the
in-game panel both use this image.
"""

from __future__ import annotations

import io
from pathlib import Path

from magnum_opus.settings import (
    FOV_STEPS,
    RENDER_STEPS,
    SENS_STEPS,
    SIM_STEPS,
    Settings,
    cycle,
)


def menu_png(text: str) -> bytes:
    """Nearest-scaled bitmap of the menu so the letters stay readable."""
    from PIL import Image, ImageDraw

    width, height = 320, 200
    image = Image.new("RGB", (width, height), (12, 18, 22))
    draw = ImageDraw.Draw(image)
    draw.rectangle((1, 1, width - 2, height - 2), outline=(210, 170, 70))
    y = 12
    for line in text.split("\n"):
        draw.text((14, y), line, fill=(236, 230, 196))
        y += 14
        if y > height - 12:
            break
    image = image.resize((width * 4, height * 4), Image.Resampling.NEAREST)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def list_saves(folder: Path) -> list[str]:
    if not folder.is_dir():
        return []
    names = [path.name for path in folder.glob("*.mop")]
    names.sort()
    return names


class Menu:
    def __init__(self, settings: Settings, seed: int = 1337, survival: bool = False) -> None:
        self.settings = settings
        self.seed = int(seed)
        self.survival = bool(survival)
        self.screen = "title"
        self.stack = ["title"]
        self.index = 0
        self.saves: list[str] = []
        self.chosen_save = ""

    def rows(self) -> list[tuple[str, str]]:
        if self.screen == "title":
            return [
                ("new", "New world"),
                ("load", "Load world"),
                ("settings", "Settings"),
                ("quit", "Quit"),
            ]
        if self.screen == "pause":
            return [
                ("resume", "Resume"),
                ("settings", "Settings"),
                ("save", "Save"),
                ("title", "Return to title"),
            ]
        if self.screen == "new":
            mode = "Survival" if self.survival else "Creative"
            return [
                ("mode", f"Mode: {mode}"),
                ("seed", f"Seed: {self.seed}"),
                ("start", "Start"),
                ("back", "Back"),
            ]
        if self.screen == "load":
            rows = [("file", name) for name in self.saves]
            if not rows:
                rows.append(("empty", "No saves yet"))
            rows.append(("back", "Back"))
            return rows
        if self.screen == "settings":
            item = self.settings
            pad = "On" if item.gamepad else "Off"
            full = "On" if item.fullscreen else "Off"
            return [
                ("render_distance", f"Render distance: {item.render_distance:.0f} m"),
                ("fov", f"Field of view: {item.fov:.0f}"),
                ("mouse_sensitivity", f"Mouse sensitivity: {item.mouse_sensitivity:.0f}"),
                ("gamepad", f"Gamepad: {pad}"),
                ("sim_budget", f"Sim budget: {item.sim_budget} gates"),
                ("fullscreen", f"Fullscreen: {full}"),
                ("back", "Back"),
            ]
        return []

    def panel_text(self) -> str:
        titles = {
            "title": "Magnum Opus",
            "new": "New world",
            "load": "Load world",
            "settings": "Settings",
            "pause": "Paused",
            "play": "",
        }
        lines = [titles.get(self.screen, ""), ""]
        rows = self.rows()
        index = 0
        while index < len(rows):
            mark = ">" if index == self.index else " "
            lines.append(f"{mark} {rows[index][1]}")
            index += 1
        lines.append("")
        lines.append(self.hint())
        return "\n".join(lines)

    def hint(self) -> str:
        if self.screen == "settings":
            return "Up/down choose. Left/right change. Enter accepts. Esc back."
        if self.screen == "new":
            return "Left/right change mode and seed. Digits type a seed. Enter starts."
        if self.screen == "pause":
            return "Esc resumes."
        return "Up/down choose. Enter accepts. A gamepad uses the d-pad and A."

    def move(self, delta: int) -> None:
        rows = self.rows()
        if not rows:
            return
        self.index = (self.index + delta) % len(rows)

    def current_id(self) -> str:
        rows = self.rows()
        if not rows:
            return ""
        if self.index < 0 or self.index >= len(rows):
            self.index = 0
        return rows[self.index][0]

    def adjust(self, delta: int) -> None:
        row = self.current_id()
        item = self.settings
        if row == "render_distance":
            item.render_distance = float(cycle(item.render_distance, RENDER_STEPS, delta))
        elif row == "fov":
            item.fov = float(cycle(item.fov, FOV_STEPS, delta))
        elif row == "mouse_sensitivity":
            item.mouse_sensitivity = float(cycle(item.mouse_sensitivity, SENS_STEPS, delta))
        elif row == "sim_budget":
            item.sim_budget = int(cycle(item.sim_budget, SIM_STEPS, delta))
        elif row == "gamepad":
            item.gamepad = not item.gamepad
        elif row == "fullscreen":
            item.fullscreen = not item.fullscreen
        elif row == "mode":
            self.survival = not self.survival
        elif row == "seed":
            self.seed = max(0, self.seed + delta)

    def type_digit(self, digit: str) -> None:
        if self.screen != "new" or self.current_id() != "seed" or digit not in "0123456789":
            return
        text = str(self.seed)
        if text == "0":
            text = ""
        text += digit
        if len(text) > 9:
            text = text[:9]
        self.seed = int(text or "0")

    def backspace_seed(self) -> None:
        if self.screen != "new" or self.current_id() != "seed":
            return
        text = str(self.seed)[:-1]
        self.seed = int(text or "0")

    def open(self, screen: str) -> None:
        self.stack.append(screen)
        self.screen = screen
        self.index = 0

    def back(self) -> str:
        if len(self.stack) <= 1:
            return ""
        self.stack.pop()
        self.screen = self.stack[-1]
        self.index = 0
        return "back"

    def open_pause(self) -> None:
        self.stack = ["pause"]
        self.screen = "pause"
        self.index = 0

    def activate(self) -> str:
        row = self.current_id()
        if row in ("gamepad", "fullscreen", "mode"):
            self.adjust(1)
            return "changed"
        if row == "new":
            self.open("new")
            return ""
        if row == "load":
            self.open("load")
            return "refresh-saves"
        if row == "settings":
            self.open("settings")
            return ""
        if row == "quit":
            return "quit"
        if row == "start":
            return "start"
        if row == "back":
            return self.back()
        if row == "resume":
            self.screen = "play"
            self.stack = []
            return "resume"
        if row == "save":
            return "save-world"
        if row == "title":
            self.stack = ["title"]
            self.screen = "title"
            self.index = 0
            return "to-title"
        if row == "file":
            rows = self.rows()
            self.chosen_save = rows[self.index][1]
            return "load-file"
        if row == "empty":
            return ""
        return ""
