# cython: language_level=3
"""Distance terrain: chunk summaries, horizon culling, greedy LOD meshes.

A chunk does not have to be fully meshed to be seen. The summary is the
surface height and the top material of each column, stored beside the save
cache. Far rings draw that summary as a few large quads. The planet's
curvature hides everything past the horizon, so the full-resolution shell
only has to be ready just before the player walks into it.
"""

from __future__ import annotations

import math
from pathlib import Path

from magnum_opus import materials as M
from magnum_opus.coords import cell_corner_directions
from magnum_opus.geom import add, cross, dot, length, mul, normalize, sub
from magnum_opus.mesher import tile_uvs


def surface_radius(world) -> float:
    return world.inner_radius + (world.sea_level + 1) * world.block_size


def horizon_angle(surface_r: float, eye_r: float) -> float:
    """Radians from the point under the camera to the limb."""
    if surface_r <= 0.0:
        return math.pi
    height = eye_r - surface_r
    if height < 0.05:
        height = 1.7 if eye_r + 2.0 > surface_r else 0.05
        eye_r = surface_r + height
    ratio = surface_r / eye_r
    if ratio >= 1.0:
        return 0.15
    if ratio <= -1.0:
        return math.pi
    return math.acos(ratio)


def angular_separation(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    na = normalize(a)
    nb = normalize(b)
    return math.acos(max(-1.0, min(1.0, dot(na, nb))))


def beyond_horizon(world, eye: tuple[float, float, float], center: tuple[float, float, float]) -> bool:
    """True when the globe hides this point. Flat worlds have no limb."""
    if world.mode != "globe":
        return False
    eye_r = length(eye)
    surface = surface_radius(world)
    if eye_r < surface * 0.98:
        return False
    beta = angular_separation(eye, center)
    alpha = horizon_angle(surface, max(eye_r, surface + 0.05))
    # One chunk past the limb, so a cell that straddles the horizon still draws.
    # A fixed angle would be tens of metres on a large globe and show as a dark lip.
    chunk = (world.chunk_size / float(max(world.face_size, 1))) * 1.6
    return beta > alpha + chunk


def outside_frustum(
    eye: tuple[float, float, float],
    center: tuple[float, float, float],
    forward: tuple[float, float, float],
    dist: float,
) -> bool:
    """Drop chunks behind the look direction. The ground underfoot stays."""
    if dist < 12.0:
        return False
    if length(forward) < 1.0e-8:
        return False
    direction = normalize(sub(center, eye))
    return dot(direction, normalize(forward)) < 0.02


def priority_score(
    dist: float,
    eye: tuple[float, float, float],
    center: tuple[float, float, float],
    forward: tuple[float, float, float],
    velocity: tuple[float, float, float],
) -> float:
    """Lower is sooner. Distance, then look direction, then velocity."""
    if dist > 0.25:
        direction = normalize(sub(center, eye))
    elif length(forward) > 0.0:
        direction = normalize(forward)
    else:
        direction = (1.0, 0.0, 0.0)
    ahead = 0.0
    if length(forward) > 1.0e-8:
        ahead = max(0.0, dot(direction, normalize(forward)))
    moving = 0.0
    if length(velocity) > 0.4:
        moving = max(0.0, dot(direction, normalize(velocity)))
    return dist - 22.0 * ahead - 28.0 * moving


def lod_level_for(dist: float, full_radius: float) -> int:
    """Downsample factor for a column past the full-resolution ring."""
    span = dist - full_radius
    if span < 24.0:
        return 2
    if span < 64.0:
        return 4
    return 8


def greedy_quads(mats: list[int], heights: list[int], width: int, height: int) -> list[tuple]:
    """Merge a heightfield into rectangles of one material and one height.

    Returns ``(x, y, w, h, mat, level)`` in cell units of this grid.
    """
    used = [0] * (width * height)
    quads: list[tuple] = []
    y = 0
    while y < height:
        x = 0
        while x < width:
            index = y * width + x
            mat = mats[index]
            level = heights[index]
            if used[index] or mat == M.AIR:
                x += 1
                continue
            w = 1
            while x + w < width:
                nxt = y * width + x + w
                if used[nxt] or mats[nxt] != mat or heights[nxt] != level:
                    break
                w += 1
            h = 1
            while y + h < height:
                row_ok = True
                k = 0
                while k < w:
                    nxt = (y + h) * width + x + k
                    if used[nxt] or mats[nxt] != mat or heights[nxt] != level:
                        row_ok = False
                        break
                    k += 1
                if not row_ok:
                    break
                h += 1
            yy = 0
            while yy < h:
                xx = 0
                while xx < w:
                    used[(y + yy) * width + x + xx] = 1
                    xx += 1
                yy += 1
            quads.append((x, y, w, h, mat, level))
            x += w
        y += 1
    return quads


def downsample(mats: list[int], heights: list[int], size: int, factor: int) -> tuple[list[int], list[int]]:
    """Keep the highest solid sample in each ``factor`` square."""
    if factor < 1:
        factor = 1
    n = size // factor
    if n < 1:
        n = 1
        factor = size
    out_m: list[int] = []
    out_h: list[int] = []
    y = 0
    while y < n:
        x = 0
        while x < n:
            best_h = -1
            best_m = M.AIR
            dy = 0
            while dy < factor:
                dx = 0
                while dx < factor:
                    src = (y * factor + dy) * size + (x * factor + dx)
                    if src < len(heights) and heights[src] >= best_h and mats[src] != M.AIR:
                        best_h = heights[src]
                        best_m = mats[src]
                    dx += 1
                dy += 1
            if best_h < 0:
                best_h = 0
            out_m.append(best_m)
            out_h.append(best_h)
            x += 1
        y += 1
    return out_m, out_h


def summarize_chunk(world, face: int, cu: int, cv: int) -> tuple[list[int], list[int]]:
    """Surface material and height for every column in the chunk. Row-major, +V then +U."""
    cs = world.chunk_size
    u0 = cu * cs
    v0 = cv * cs
    mats: list[int] = []
    heights: list[int] = []
    v = 0
    while v < cs:
        u = 0
        while u < cs:
            uu = u0 + u
            vv = v0 + v
            if uu >= world.face_size or vv >= world.face_size:
                mats.append(M.AIR)
                heights.append(0)
            else:
                column = world.column(face, uu, vv)
                d = world.depth - 1
                top = M.AIR
                height = 0
                while d >= 0:
                    mat = world.edits.get((face, uu, vv, d), column[d])
                    if mat != M.AIR and M.is_solid(mat):
                        top = mat
                        height = d
                        break
                    d -= 1
                mats.append(top)
                heights.append(height)
            u += 1
        v += 1
    return mats, heights


def edit_stamp(world, face: int, cu: int, cv: int) -> int:
    cs = world.chunk_size
    acc = 0
    for pos, mat in world.edits.items():
        if pos[0] != face:
            continue
        if pos[1] // cs != cu or pos[2] // cs != cv:
            continue
        acc = (acc + pos[1] * 131 + pos[2] * 17 + pos[3] * 3 + int(mat) * 9) & 0xFFFFFFFF
    return acc


def summary_path(root: Path, world, face: int, cu: int, cv: int) -> Path:
    return root / str(world.seed) / f"f{face}_{cu}_{cv}.bin"


def write_summary(path: Path, stamp: int, mats: list[int], heights: list[int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = bytearray(8 + len(mats) + len(heights))
    raw[0] = stamp & 255
    raw[1] = (stamp >> 8) & 255
    raw[2] = (stamp >> 16) & 255
    raw[3] = (stamp >> 24) & 255
    raw[4] = len(mats) & 255
    raw[5] = (len(mats) >> 8) & 255
    index = 0
    while index < len(mats):
        raw[8 + index] = mats[index] & 255
        raw[8 + len(mats) + index] = heights[index] & 255
        index += 1
    path.write_bytes(raw)


def read_summary(path: Path, stamp: int, count: int) -> tuple[list[int], list[int]] | None:
    if not path.exists():
        return None
    raw = path.read_bytes()
    if len(raw) < 8 + count * 2:
        return None
    got = raw[0] | (raw[1] << 8) | (raw[2] << 16) | (raw[3] << 24)
    if got != (stamp & 0xFFFFFFFF):
        return None
    mats = list(raw[8 : 8 + count])
    heights = list(raw[8 + count : 8 + count * 2])
    return mats, heights


def _max_depth(world, face: int, cells: tuple) -> int:
    best = -1
    for u, v in cells:
        if u < 0 or v < 0 or u >= world.face_size or v >= world.face_size:
            continue
        level = world.surface_depth(face, u, v)
        if level > best:
            best = level
    return best


def _neighbor_floor(world, face: int, iu: int, iv: int, u0: int, v0: int, cs: int, level: int) -> int:
    """Lowest neighbour ground at a chunk-edge corner, or this rectangle's height."""
    floors = []
    if iu == u0:
        floors.append(_max_depth(world, face, ((iu - 1, iv), (iu - 1, iv - 1))))
    if iu == u0 + cs:
        floors.append(_max_depth(world, face, ((iu, iv), (iu, iv - 1))))
    if iv == v0:
        floors.append(_max_depth(world, face, ((iu, iv - 1), (iu - 1, iv - 1))))
    if iv == v0 + cs:
        floors.append(_max_depth(world, face, ((iu, iv), (iu - 1, iv))))
    floor = level
    for value in floors:
        if 0 <= value < floor:
            floor = value
    return floor


def _rect_corners(world, face: int, u: int, v: int, du: int, dv: int, radius: float):
    if world.mode != "globe":
        block = world.block_size
        y = radius
        return [
            (u * block, y, v * block),
            ((u + du) * block, y, v * block),
            ((u + du) * block, y, (v + dv) * block),
            (u * block, y, (v + dv) * block),
        ]
    fs = world.face_size
    du = max(1, du)
    dv = max(1, dv)
    u1 = min(fs - 1, u + du - 1)
    v1 = min(fs - 1, v + dv - 1)
    c0 = cell_corner_directions(face, u, v, fs)[0]
    c1 = cell_corner_directions(face, u1, v, fs)[1]
    c2 = cell_corner_directions(face, u1, v1, fs)[2]
    c3 = cell_corner_directions(face, u, v1, fs)[3]
    return [mul(c0, radius), mul(c1, radius), mul(c2, radius), mul(c3, radius)]


def _emit(vertices, normals, uvs, colors, indices, corners, uv, rgba) -> None:
    c0, c1, c2, c3 = corners
    base = len(vertices) // 3
    normal = cross(sub(c1, c0), sub(c2, c0))
    if normal[0] * normal[0] + normal[1] * normal[1] + normal[2] * normal[2] < 1.0e-12:
        normal = (0.0, 1.0, 0.0)
    for corner in (c0, c1, c2, c3):
        vertices.append(corner[0])
        vertices.append(corner[1])
        vertices.append(corner[2])
        normals.append(normal[0])
        normals.append(normal[1])
        normals.append(normal[2])
    for pair in uv:
        uvs.append(pair[0])
        uvs.append(pair[1])
    i = 0
    while i < 4:
        colors.append(rgba[0])
        colors.append(rgba[1])
        colors.append(rgba[2])
        colors.append(rgba[3])
        i += 1
    indices.append(base)
    indices.append(base + 1)
    indices.append(base + 2)
    indices.append(base)
    indices.append(base + 2)
    indices.append(base + 3)


def mesh_heightfield(
    world,
    face: int,
    cu: int,
    cv: int,
    mats: list[int],
    heights: list[int],
    factor: int,
    tile_of: dict,
    tiles_x: int,
    tiles_y: int,
) -> tuple:
    """Greedy LOD mesh plus a short skirt on each rectangle so rings meet."""
    cs = world.chunk_size
    grid = max(1, cs // factor)
    local_m, local_h = downsample(mats, heights, cs, factor)
    quads = greedy_quads(local_m, local_h, grid, grid)
    vertices: list[float] = []
    normals: list[float] = []
    uvs: list[float] = []
    colors: list[float] = []
    indices: list[int] = []
    u0 = cu * cs
    v0 = cv * cs
    # A short lip only on the chunk border. A skirt on every greedy quad
    # stood up at the limb as a dark slab, because those walls used one
    # normal for the whole planet.
    skirt = world.block_size * 0.2
    for x, y, w, h, mat, level in quads:
        tile = tile_of.get(mat, 0)
        uv = tile_uvs(tile, tiles_x, tiles_y)
        rgb = M.get_material(mat).rgb
        rgba = (rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0, 1.0)
        uu = u0 + x * factor
        vv = v0 + y * factor
        du = w * factor
        dv = h * factor
        # Each corner uses the columns that meet there, not this rectangle's
        # single height. The neighbour chunk computes the same corners.
        # The top stays one height, so a tree does not tent the rectangle.
        # The skirt, not the top, closes the step down to the neighbour.
        if world.mode == "globe":
            radius = world.inner_radius + (level + 1) * world.block_size
        else:
            radius = (level + 1) * world.block_size
        top = _rect_corners(world, face, uu, vv, du, dv, radius)
        _emit(vertices, normals, uvs, colors, indices, top, uv, rgba)
        # Border edges only: 0 is -V, 1 is +U, 2 is +V, 3 is -U.
        border = []
        if y == 0:
            border.append(0)
        if x + w == grid:
            border.append(1)
        if y + h == grid:
            border.append(2)
        if x == 0:
            border.append(3)
        if not border:
            continue
        points = ((uu, vv), (uu + du, vv), (uu + du, vv + dv), (uu, vv + dv))
        dropped = []
        i = 0
        while i < 4:
            # The neighbour on the far side of this edge. Drop to its ground
            # when it is lower. The lower chunk keeps only the short lip.
            floor = _neighbor_floor(world, face, points[i][0], points[i][1], u0, v0, cs, level)
            drop = (level - floor) * world.block_size
            if drop < skirt:
                drop = skirt
            if world.mode == "globe":
                direction = normalize(top[i])
                low = radius - drop
                dropped.append(mul(direction, low))
            else:
                corner = top[i]
                dropped.append((corner[0], corner[1] - drop, corner[2]))
            i += 1
        lip = (rgba[0] * 0.85, rgba[1] * 0.85, rgba[2] * 0.85, 1.0)
        for edge in border:
            nxt = (edge + 1) % 4
            wall = (top[edge], top[nxt], dropped[nxt], dropped[edge])
            _emit(vertices, normals, uvs, colors, indices, wall, uv, lip)
    return vertices, normals, uvs, colors, indices


def mesh_bytes(mesh: tuple) -> int:
    if not mesh:
        return 0
    vertices, normals, uvs, colors, indices = mesh
    return (len(vertices) + len(normals) + len(uvs) + len(colors) + len(indices)) * 8
