"""Tunable defaults for the first playable milestone.

1 block = 1 metre. The globe is a *scaled* Earth-like body: layering, climate,
day length, and axial tilt follow terrestrial relationships, while the radius
is small enough to walk. A true 6371 km Earth is not a voxel grid we can mesh.
"""

from __future__ import annotations

# Cube-sphere: each face is FACE_SIZE x FACE_SIZE columns.
# 2048 keeps the cube-face parameters dyadic (exact in binary floating point).
# Sea-level radius is INNER_RADIUS + (SEA_LEVEL + 1) metres = 1024 m,
# so a block at the face centre is 1 m. The ground horizon is about 60 m,
# four times the old 64 m globe, and the circumference is about 6.4 km.
FACE_SIZE = 2048
SHELL_DEPTH = 16
INNER_RADIUS = 1015.0
BLOCK_SIZE = 1.0
CHUNK_SIZE = 8

# Streaming. Full meshes stay close. LOD summaries cover the rest of the
# horizon. Unload radii are wider than load radii so a ring does not thrash.
VIEW_RADIUS = 56.0
UNLOAD_RADIUS = 84.0
FULL_LOAD_RADIUS = 12.0
FULL_UNLOAD_RADIUS = 20.0
# Past the standing horizon (~60 m) so the coarse rings reach the limb,
# with slack so a ring is not created and dropped in the same step.
LOD_LOAD_RADIUS = 96.0
LOD_UNLOAD_RADIUS = 128.0
MESH_PER_FRAME = 2
UPLOAD_BUDGET_S = 0.004
MESH_WORKERS = 2
MESH_CACHE_LIMIT = 1024

# v1 and v2 saves still load. New saves are format 3 (survival flag, item counts).
SAVE_FORMAT = 3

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

# Analog solver. At or under this many nodes, use Gaussian elimination.
# Above it, Gauss-Seidel. Zero analog nodes stays on the boolean path.
ANALOG_MNA_LIMIT = 40
# Cross-section of the trace a conductor block stands in for. 1e-8 m² is
# 0.01 mm², so R = ρ / 1e-8 and copper is about 1.7 ohm per metre.
TRACE_AREA_M2 = 1.0e-8

# Creative flight. A bit faster than the 100 m prototype so a 400 m loop
# is still a short flight.
FLY_SPEED = 22.0
WALK_SPEED = 4.5
EYE_HEIGHT = 1.62
MOUSE_SENSITIVITY = 90.0
GRAVITY = 9.81

SAVE_DIR_NAME = "saves"
DEFAULT_SAVE_NAME = "world.mop"
