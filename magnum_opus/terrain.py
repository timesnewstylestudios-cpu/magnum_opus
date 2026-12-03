# cython: language_level=3
"""Deterministic column generator.

Same seed and coordinates always yield the same column. Edits live in the
world, not here, so a save can store only the difference from this function.

Layers, from the inside out: mantle rock, crustal stone with depth-dependent
ores, a soil or sand veneer, then a biome surface. Latitude uses the globe's
+Y axis. The flat fallback maps the V index onto the same latitude range so
climate tests still apply.
"""

from __future__ import annotations

import math

from magnum_opus import materials as M
from magnum_opus.coords import latitude_radians
from magnum_opus.noise import fbm2, fbm3, hash4


def _surface(lat_deg: float, surf: int, sea: int, seed: int, face: int, u: int, v: int) -> int:
    # High latitude wins over the beach test so a polar shore is snow, not sand.
    if lat_deg >= 70.0:
        if hash4(seed, face, u, v, 3) % 4 == 0:
            return M.ICE
        return M.SNOW
    if surf <= sea:
        return M.SAND
    if lat_deg >= 55.0:
        return M.SNOW
    if lat_deg <= 18.0 and hash4(seed, face, u, v, 5) % 6 == 0:
        return M.SAND
    return M.GRASS


def _ore(seed: int, face: int, u: int, v: int, d: int, surf: int, lat_deg: float, mantle_top: int) -> int:
    roll = hash4(seed ^ 0xC0FFEE, face, u, v, d) % 10000
    depth_m = surf - d
    # Deep crust first. Gold is the deepest and the rarest.
    if mantle_top < d <= mantle_top + 2 and roll < 140:
        return M.GOLD_ORE
    if mantle_top < d <= mantle_top + 4 and roll < 320:
        return M.IRON_ORE
    if mantle_top + 2 <= d <= mantle_top + 6 and roll < 520:
        return M.COPPER_ORE
    if 2 <= depth_m <= 6 and roll < 780:
        return M.COAL
    if depth_m <= 4 and lat_deg < 32.0 and 780 <= roll < 980:
        return M.BAUXITE
    # Rare crustal traces used as dopants. They sit beside quartz, not in the gold band.
    if mantle_top < d <= mantle_top + 5 and 1400 <= roll < 1460:
        return M.PHOSPHORUS
    if mantle_top < d <= mantle_top + 5 and 1460 <= roll < 1520:
        return M.BORON
    if roll % 19 == 0:
        return M.QUARTZ
    return M.STONE


def generate_column(
    seed: int,
    face: int,
    u: int,
    v: int,
    face_size: int,
    depth: int,
    sea_level: int,
    mantle_top: int,
    mode: str,
) -> list[int]:
    """Return ``depth`` material ids. Index 0 is the innermost layer."""
    if mode == "globe":
        dx, dy, dz = _dir(face, u, v, face_size)
        lat = math.asin(max(-1.0, min(1.0, dy)))
        relief_n = fbm3(seed, dx * 3.0, dy * 3.0, dz * 3.0)
    else:
        lat = ((v + 0.5) / float(face_size) - 0.5) * math.pi
        relief_n = fbm2(seed + 99, u * 0.15, v * 0.15)
    lat_deg = abs(lat * (180.0 / math.pi))
    relief = int(round((relief_n - 0.5) * 4.0))
    surf = sea_level + relief
    if surf < mantle_top + 2:
        surf = mantle_top + 2
    if surf > depth - 2:
        surf = depth - 2
    mats = [M.AIR] * depth
    d = 0
    while d < depth:
        if d > surf and d <= sea_level:
            # Polar oceans carry a lid of sea ice instead of open water.
            mats[d] = M.ICE if lat_deg >= 66.0 else M.WATER
        elif d > surf:
            mats[d] = M.AIR
        elif d <= mantle_top:
            mats[d] = M.MANTLE
        elif d == surf:
            mats[d] = _surface(lat_deg, surf, sea_level, seed, face, u, v)
        elif d >= surf - 1 and surf >= sea_level:
            mats[d] = M.DIRT
        else:
            mats[d] = _ore(seed, face, u, v, d, surf, lat_deg, mantle_top)
        d += 1
    # A one-voxel shrub on some grassy land columns. Stays inside this column.
    if mats[surf] == M.GRASS and surf + 2 < depth and mats[surf + 1] == M.AIR and mats[surf + 2] == M.AIR:
        if hash4(seed, face, u, v, 77) % 1000 < 30:
            mats[surf + 1] = M.WOOD
            mats[surf + 2] = M.LEAVES
    return mats


def _dir(face: int, u: int, v: int, face_size: int) -> tuple[float, float, float]:
    # Local import keeps terrain importable even if coords import is cycled.
    # coords does not import terrain.
    from magnum_opus.coords import cell_center_direction

    return cell_center_direction(face, u, v, face_size)


def material_at(
    seed: int,
    pos: tuple[int, int, int, int],
    face_size: int,
    depth: int,
    sea_level: int,
    mantle_top: int,
    mode: str = "globe",
) -> int:
    face, u, v, d = pos
    if d < 0 or d >= depth:
        return M.AIR
    column = generate_column(seed, face, u, v, face_size, depth, sea_level, mantle_top, mode)
    return column[d]


def latitude_deg(face: int, u: int, v: int, face_size: int, mode: str) -> float:
    if mode == "globe":
        return abs(latitude_radians(face, u, v, face_size) * (180.0 / math.pi))
    return abs(((v + 0.5) / float(face_size) - 0.5) * 180.0)


def air_temperature_k(lat_deg: float, altitude_m: float) -> float:
    """Kelvin of the air at a column.

    300 K on the equator at sea level, 255 K at the pole. The lapse rate is
    the standard 6.5 K/km, which on this globe is a fraction of a degree
    unless the player is far above the sea. No weather, no quest.
    """
    lat = abs(lat_deg)
    if lat > 90.0:
        lat = 90.0
    polar = math.sin(lat * math.pi / 180.0) ** 2
    lapse = 0.0065 * altitude_m
    if lapse < 0.0:
        lapse = 0.0
    return 300.0 - 45.0 * polar - lapse
