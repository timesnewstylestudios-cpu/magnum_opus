"""Keyboard and gamepad actions, as data.

The desktop client polls Panda3D gamepads and feeds axes through
:func:`apply_deadzone`. Button names match Panda's ``InputDevice`` buttons
and axes. Nothing here imports Panda, so the mapping is unit-tested headless.
"""

from __future__ import annotations

DEADZONE = 0.18

# Logical action <- gamepad control. Triggers are axes; the app treats a
# value above TRIGGER_PRESS as a hold.
GAMEPAD_BUTTONS = {
    "face_a": "radial_out",
    "face_b": "radial_in",
    "face_x": "toggle_fly",
    "face_y": "encyclopedia",
    "lshoulder": "hotbar_prev",
    "rshoulder": "hotbar_next",
    "dpad_up": "time_faster",
    "dpad_down": "time_slower",
    "dpad_left": "palette_prev",
    "dpad_right": "palette_next",
    "start": "save",
    "back": "load",
}

GAMEPAD_AXES = {
    "left_x": "strafe",
    "left_y": "forward",
    "right_x": "yaw",
    "right_y": "pitch",
    "left_trigger": "place",
    "right_trigger": "break",
}

TRIGGER_PRESS = 0.55


def apply_deadzone(x: float, y: float, deadzone: float = DEADZONE) -> tuple[float, float]:
    if abs(x) < deadzone:
        x = 0.0
    if abs(y) < deadzone:
        y = 0.0
    return x, y


def trigger_down(value: float, threshold: float = TRIGGER_PRESS) -> bool:
    return value >= threshold
