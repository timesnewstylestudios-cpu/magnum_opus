"""Player settings stored outside the world save.

The file lives in the platform config directory so a Windows install and a
Linux one do not share a path. The world file stays portable. Missing keys
and a broken file fall back to the defaults, which match the radii, field of
view, and gate budget the game used before this screen existed.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

# LOD ring at the default. Full meshes and the loader disk scale with it,
# and 96 / 12 / 56 are the radii in config.py.
DEFAULT_RENDER_DISTANCE = 96.0
RENDER_MIN = 32.0
RENDER_MAX = 512.0
RENDER_STEPS = (48.0, 72.0, 96.0, 144.0, 192.0, 288.0, 384.0)

DEFAULT_FOV = 80.0
FOV_MIN = 50.0
FOV_MAX = 110.0
FOV_STEPS = (60.0, 70.0, 80.0, 90.0, 100.0, 110.0)

DEFAULT_SENSITIVITY = 90.0
SENS_MIN = 10.0
SENS_MAX = 400.0
SENS_STEPS = (20.0, 45.0, 90.0, 140.0, 200.0, 280.0)

DEFAULT_SIM_BUDGET = 48
SIM_MIN = 8
SIM_MAX = 512
SIM_STEPS = (16, 32, 48, 96, 192, 384)


@dataclass
class Settings:
    render_distance: float = DEFAULT_RENDER_DISTANCE
    fov: float = DEFAULT_FOV
    mouse_sensitivity: float = DEFAULT_SENSITIVITY
    gamepad: bool = True
    sim_budget: int = DEFAULT_SIM_BUDGET
    fullscreen: bool = False

    def clamped(self) -> Settings:
        return Settings(
            render_distance=_clamp(self.render_distance, RENDER_MIN, RENDER_MAX),
            fov=_clamp(self.fov, FOV_MIN, FOV_MAX),
            mouse_sensitivity=_clamp(self.mouse_sensitivity, SENS_MIN, SENS_MAX),
            gamepad=bool(self.gamepad),
            sim_budget=int(_clamp(self.sim_budget, SIM_MIN, SIM_MAX)),
            fullscreen=bool(self.fullscreen),
        )

    def to_dict(self) -> dict:
        item = self.clamped()
        return {
            "render_distance": item.render_distance,
            "fov": item.fov,
            "mouse_sensitivity": item.mouse_sensitivity,
            "gamepad": item.gamepad,
            "sim_budget": item.sim_budget,
            "fullscreen": item.fullscreen,
        }


def _clamp(value: float, low: float, high: float) -> float:
    if value < low:
        return low
    if value > high:
        return high
    return value


def cycle(value: float, steps: tuple, delta: int):
    """Step to the next entry. A value between entries snaps to the nearest first."""
    if not steps:
        return value
    best = 0
    index = 0
    while index < len(steps):
        if abs(steps[index] - value) < abs(steps[best] - value):
            best = index
        index += 1
    return steps[(best + delta) % len(steps)]


def radii_for(render_distance: float) -> dict[str, float]:
    """LOD ring, full-mesh ring, and the loader disk.

    At 96 m the three match ``config.py``: LOD 96, full meshes 12, loader 56.
    Unload radii stay wider by the same ratios so a ring does not thrash.
    """
    lod = _clamp(float(render_distance), RENDER_MIN, RENDER_MAX)
    scale = lod / DEFAULT_RENDER_DISTANCE
    full = max(8.0, 12.0 * scale)
    view = max(16.0, 56.0 * scale)
    return {
        "lod_load": lod,
        "lod_unload": lod * (128.0 / 96.0),
        "full_load": full,
        "full_unload": full * (20.0 / 12.0),
        "view": view,
        "unload": view * (84.0 / 56.0),
    }


def config_dir(platform: str | None = None, env: dict | None = None, home: Path | None = None) -> Path:
    """Per-user config directory. Windows uses ``%APPDATA%``."""
    platform = sys.platform if platform is None else platform
    env = os.environ if env is None else env
    home = Path.home() if home is None else home
    if platform.startswith("win"):
        base = env.get("APPDATA") or str(home / "AppData" / "Roaming")
        return Path(base) / "MagnumOpus"
    if platform == "darwin":
        return home / "Library" / "Application Support" / "MagnumOpus"
    xdg = env.get("XDG_CONFIG_HOME")
    root = Path(xdg) if xdg else home / ".config"
    return root / "magnum-opus"


def config_path(platform: str | None = None, env: dict | None = None, home: Path | None = None) -> Path:
    return config_dir(platform, env, home) / "settings.json"


def from_dict(raw: dict) -> Settings:
    base = Settings()
    if not isinstance(raw, dict):
        return base
    try:
        render = float(raw.get("render_distance", base.render_distance))
        fov = float(raw.get("fov", base.fov))
        sens = float(raw.get("mouse_sensitivity", base.mouse_sensitivity))
        budget = int(raw.get("sim_budget", base.sim_budget))
    except (TypeError, ValueError):
        return base
    return Settings(
        render_distance=render,
        fov=fov,
        mouse_sensitivity=sens,
        gamepad=bool(raw.get("gamepad", base.gamepad)),
        sim_budget=budget,
        fullscreen=bool(raw.get("fullscreen", base.fullscreen)),
    ).clamped()


def load_settings(path: Path | None = None) -> Settings:
    target = config_path() if path is None else path
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return Settings()
    return from_dict(raw)


def save_settings(settings: Settings, path: Path | None = None) -> Path:
    target = config_path() if path is None else path
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(settings.to_dict(), indent=2) + "\n"
    target.write_text(payload, encoding="utf-8")
    return target
