"""A wheat plant that stores sunlight as chemical energy.

The voxel is not a cubic metre of grain. The leaf area is 0.05 m², about a
few leaves standing in the block. Full sun at the ground is taken as
1000 W/m². A field C3 crop turns about 2% of that into biomass, so the plant
stores 1 W when the sun is overhead, the block under it is dirt, and a face
touches water.

Ripe wheat is 20 g. Wheat flour is about 364 kcal per 100 g, which is
15.23 kJ/g, so the harvest is 304.6 kJ. At 1 W that is 84.6 hours of full
sun. Night, dry soil, and a missing water face store nothing. Eating is a
separate call. Nothing in here forces it, and an empty store does not stop
the player.
"""

from __future__ import annotations

from magnum_opus.geom import dot
from magnum_opus.materials import DIRT, WATER

LEAF_AREA_M2 = 0.05
FULL_SUN_W_PER_M2 = 1000.0
# Field efficiency on total sunlight, not the theoretical PAR ceiling.
C3_EFFICIENCY = 0.02
POWER_W = LEAF_AREA_M2 * FULL_SUN_W_PER_M2 * C3_EFFICIENCY
# USDA wheat flour, 364 kcal/100 g.
WHEAT_J_PER_G = 15230.0
HARVEST_MASS_G = 20.0
HARVEST_J = WHEAT_J_PER_G * HARVEST_MASS_G


def light_fraction(up: tuple[float, float, float], sun: tuple[float, float, float]) -> float:
    """1 when the sun is overhead, 0 at night. No atmosphere."""
    value = dot(up, sun)
    if value < 0.0:
        return 0.0
    if value > 1.0:
        return 1.0
    return value


def _has_water(world, pos: tuple) -> bool:
    direction = 0
    while direction < 6:
        nxt = world.step(pos, direction)
        if nxt is not None and world.get(nxt) == WATER:
            return True
        direction += 1
    return False


def _on_dirt(world, pos: tuple) -> bool:
    below = world.step(pos, 5)
    return below is not None and world.get(below) == DIRT


def can_grow(world, pos: tuple) -> bool:
    return _on_dirt(world, pos) and _has_water(world, pos)


def stored_j(world, pos: tuple) -> float:
    data = world.device_data.get(pos) or {}
    return float(data.get("growth_j", 0.0))


def mature(world, pos: tuple) -> bool:
    return stored_j(world, pos) + 1.0e-6 >= HARVEST_J


def tick_plant(world, pos: tuple, dt_s: float, light: float) -> float:
    """Add chemical joules. ``dt_s`` is world time, the same clock as the sun."""
    if dt_s <= 0.0 or light <= 0.0 or not can_grow(world, pos):
        return stored_j(world, pos)
    data = world.device_data.setdefault(pos, {})
    got = float(data.get("growth_j", 0.0)) + POWER_W * light * dt_s
    if got > HARVEST_J:
        got = HARVEST_J
    data["growth_j"] = got
    return got


def eat(world, pos: tuple, body) -> float:
    """Move a ripe harvest into the body store. Unripe plants are left alone."""
    if not mature(world, pos):
        return 0.0
    data = world.device_data.setdefault(pos, {})
    got = float(data.get("growth_j", 0.0))
    data["growth_j"] = 0.0
    body.energy_j += got
    return got
