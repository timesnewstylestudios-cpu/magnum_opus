"""Tunable defaults for the first playable milestone.

1 block = 1 metre. The globe is a *scaled* Earth-like body: layering, climate,
day length, and axial tilt follow terrestrial relationships, while the radius
is small enough to walk. A true 6371 km Earth is not a voxel grid we can mesh.
"""

from __future__ import annotations

# Cube-sphere: each face is FACE_SIZE x FACE_SIZE columns.
# 32 is a power of two so cube-face parameters stay exact in float32/float64.
FACE_SIZE = 32
SHELL_DEPTH = 16
INNER_RADIUS = 8.0
BLOCK_SIZE = 1.0
CHUNK_SIZE = 8

# d index whose top sits at "sea level". Water fills air below this.
SEA_LEVEL = 8
# Layers with d <= MANTLE_TOP are mantle rock (forsterite-like), not crust.
MANTLE_TOP = 1

DEFAULT_SEED = 1337
DEFAULT_MODE = "globe"  # "globe" or "flat"

# Real mean solar day and mean tropical year, in seconds.
SOLAR_DAY_S = 86400.0
TROPICAL_YEAR_S = 365.2425 * SOLAR_DAY_S
AXIAL_TILT_DEG = 23.439

# 1.0 keeps the Sun on a real Earth clock. The HUD keys multiply this so a
# session can still watch a sunset. The underlying model is always SI seconds.
DEFAULT_TIME_SCALE = 1.0

# Circuit simulation. Above this many live gates (or when a frame runs long),
# acyclic clusters are compiled to verified truth tables.
SIM_GATE_BUDGET = 48
SIM_TICK_HZ = 10.0

# Creative flight.
FLY_SPEED = 12.0
WALK_SPEED = 4.5
EYE_HEIGHT = 1.62
MOUSE_SENSITIVITY = 90.0
GRAVITY = 9.81

SAVE_DIR_NAME = "saves"
DEFAULT_SAVE_NAME = "world.mop"
