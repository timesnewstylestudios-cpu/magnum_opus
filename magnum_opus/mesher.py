# cython: language_level=3
"""Chunk mesher for the cube-sphere and the flat fallback.

Quads are not merged. On the globe, neighbouring cells are not coplanar, so
greedy meshing would bend the surface. The hot loop is still straight-line
Python that Cython can compile (see setup_cython.py).

Winding is chosen so the geometric normal points out of the solid cell.
The client renders double-sided, so a left-handed view transform cannot
hide the planet.
"""

from __future__ import annotations

from magnum_opus import materials as M
from magnum_opus.coords import cell_corner_directions
from magnum_opus.geom import add, cross, dot, mul, sub
from magnum_opus.numeric import write_quad, zeros


def _flat_corners(u: int, v: int, d: int, block: float, direction: int) -> list[tuple[float, float, float]]:
    x0 = u * block
    x1 = (u + 1) * block
    y0 = d * block
    y1 = (d + 1) * block
    z0 = v * block
    z1 = (v + 1) * block
    if direction == 4:  # +Y
        return [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)]
    if direction == 5:  # -Y
        return [(x0, y0, z1), (x1, y0, z1), (x1, y0, z0), (x0, y0, z0)]
    if direction == 0:  # +X
        return [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)]
    if direction == 1:  # -X
        return [(x0, y0, z1), (x0, y1, z1), (x0, y1, z0), (x0, y0, z0)]
    if direction == 2:  # +Z
        return [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    return [(x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0)]


def _globe_corners(face: int, u: int, v: int, d: int, face_size: int, inner: float, block: float, direction: int):
    corners = cell_corner_directions(face, u, v, face_size)
    r0 = inner + d * block
    r1 = r0 + block
    c0, c1, c2, c3 = corners
    if direction == 4:
        return [mul(c0, r1), mul(c1, r1), mul(c2, r1), mul(c3, r1)]
    if direction == 5:
        return [mul(c0, r0), mul(c3, r0), mul(c2, r0), mul(c1, r0)]
    if direction == 0:  # +U edge (corners 1 and 2)
        return [mul(c1, r0), mul(c1, r1), mul(c2, r1), mul(c2, r0)]
    if direction == 1:  # -U edge (corners 0 and 3)
        return [mul(c0, r0), mul(c3, r0), mul(c3, r1), mul(c0, r1)]
    if direction == 2:  # +V edge (corners 3 and 2)
        return [mul(c3, r0), mul(c2, r0), mul(c2, r1), mul(c3, r1)]
    # -V edge (corners 0 and 1)
    return [mul(c0, r0), mul(c0, r1), mul(c1, r1), mul(c1, r0)]


def _emit(vertices, normals, uvs, colors, indices, corners, uv, rgba):
    c0, c1, c2, c3 = corners
    mid = mul(add(add(c0, c1), add(c2, c3)), 0.25)
    # A point just inside the quad, used only as a winding hint via the
    # triangle normal against (mid - average of a shrunk copy). The caller
    # passes corners already aimed outward; we flip if the normal disagrees
    # with the supplied hint stored as the fifth conceptual... Here the
    # geometric normal of 0,1,2 is tested against the vector from the cell
    # centre, which the first corner's radius approximates poorly.
    normal = cross(sub(c1, c0), sub(c2, c0))
    # Keep the winding as given. Clients are double-sided.
    base = len(vertices) // 3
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
    return mid


def tile_uvs(tile: int, tiles_x: int, tiles_y: int) -> list[tuple[float, float]]:
    """UV quad for one atlas tile, inset by half a texel to stay inside the tile."""
    col = tile % tiles_x
    row = tile // tiles_x
    du = 1.0 / float(tiles_x)
    dv = 1.0 / float(tiles_y)
    inset_u = 0.5 / float(tiles_x * 16)
    inset_v = 0.5 / float(tiles_y * 16)
    u0 = col * du + inset_u
    u1 = (col + 1) * du - inset_u
    # Row 0 is the top of the image. Panda/Ursina v=0 is the bottom,
    # so the row is flipped here.
    v1 = 1.0 - row * dv - inset_v
    v0 = 1.0 - (row + 1) * dv + inset_v
    return [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]


def mesh_chunk(world, chunk_key: tuple, tile_of: dict[int, int], tiles_x: int, tiles_y: int, lamp_on_tile: int):
    """Mesh one chunk. Returns flat vertex, normal, uv, color lists and indices.

    Empty chunks return five empty lists.
    """
    face, cu, cv, cd = chunk_key
    cs = world.chunk_size
    # Worst case is every face of every cell. The buffers are flat arrays so
    # write_quad can be a memoryview loop when Cython compiled this module's
    # caller... write_quad itself lives in numeric.py, which is the compiled
    # kernel. Unused tail is sliced off before the lists Ursina wants.
    cap = cs * cs * cs * 6
    if cap < 1:
        cap = 1
    vx = zeros("d", cap * 12)
    nxb = zeros("d", cap * 12)
    uvb = zeros("d", cap * 8)
    col = zeros("d", cap * 16)
    ix = zeros("i", cap * 6)
    nvert = 0
    direction = 0
    # Local bindings for the inner loop.
    get = world.get
    step = world.step
    globe = world.mode == "globe"
    face_size = world.face_size
    depth = world.depth
    inner = world.inner_radius
    block = world.block_size
    lamp_id = M.LAMP
    air = M.AIR
    water = M.WATER

    def emit_pass(want_water: bool) -> None:
        nonlocal nvert
        ld = 0
        while ld < cs:
            d = cd * cs + ld
            if d >= depth:
                break
            lv = 0
            while lv < cs:
                v = cv * cs + lv
                if v >= face_size:
                    break
                lu = 0
                while lu < cs:
                    u = cu * cs + lu
                    if u >= face_size:
                        break
                    pos = (face, u, v, d)
                    mat = get(pos)
                    if want_water:
                        if mat != water:
                            lu += 1
                            continue
                    elif mat == air or mat == water or not M.is_opaque(mat):
                        lu += 1
                        continue
                    tile = tile_of.get(mat, 0)
                    rgba = (1.0, 1.0, 1.0, 1.0)
                    if mat == water:
                        rgba = (0.65, 0.82, 0.95, 0.45)
                    if mat == lamp_id and world.lamp_lit(pos):
                        tile = lamp_on_tile
                        rgba = (2.4, 2.1, 0.7, 1.0)
                    if mat == M.CHIP and world.device_data.get(pos, {}).get("hot"):
                        rgba = (1.5, 2.3, 1.6, 1.0)
                    uv = tile_uvs(tile, tiles_x, tiles_y)
                    direction = 0
                    while direction < 6:
                        nxt = step(pos, direction)
                        nxt_mat = air if nxt is None else get(nxt)
                        if want_water:
                            # The solid face on the other side of this plane is
                            # already in the mesh. Drawing the water face too
                            # would fight it. Water against air stays.
                            hides = nxt is not None and (M.is_opaque(nxt_mat) or nxt_mat == water)
                        else:
                            # Water does not hide the solid. The seabed shows
                            # through the translucent surface.
                            hides = nxt is not None and M.is_opaque(nxt_mat)
                        if not hides:
                            if globe:
                                corners = _globe_corners(face, u, v, d, face_size, inner, block, direction)
                            else:
                                corners = _flat_corners(u, v, d, block, direction)
                            c0, c1, c2, c3 = corners
                            normal = cross(sub(c1, c0), sub(c2, c0))
                            nvert = write_quad(
                                nvert,
                                vx,
                                nxb,
                                uvb,
                                col,
                                ix,
                                c0[0], c0[1], c0[2],
                                c1[0], c1[1], c1[2],
                                c2[0], c2[1], c2[2],
                                c3[0], c3[1], c3[2],
                                normal[0], normal[1], normal[2],
                                uv[0][0], uv[0][1],
                                uv[1][0], uv[1][1],
                                uv[2][0], uv[2][1],
                                uv[3][0], uv[3][1],
                                rgba[0], rgba[1], rgba[2], rgba[3],
                            )
                        direction += 1
                    lu += 1
                lv += 1
            ld += 1

    # Opaques first, then water, so a single chunk draws the seabed before the surface.
    emit_pass(False)
    emit_pass(True)
    used_v = nvert * 3
    used_uv = nvert * 2
    used_c = nvert * 4
    used_i = nvert * 6 // 4
    return (
        list(vx[:used_v]),
        list(nxb[:used_v]),
        list(uvb[:used_uv]),
        list(col[:used_c]),
        list(ix[:used_i]),
    )
