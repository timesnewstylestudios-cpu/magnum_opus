"""Cube-sphere coordinates for a 6-faced voxel planet.

Blocks live in ``(face, u, v, depth)``. ``depth`` 0 is the innermost shell
layer and increases radially outward. Tangential neighbours walk across face
edges, so wires and terrain are continuous.

The mapping is a normalized cube (gnomonic on each face): every direction
belongs to exactly one column, and the inverse used by picking is exact.
Blocks are slightly larger near face corners than at face centres. At sea
level on the default planet the centre-of-face block is about 1 metre across,
matching "1 block = 1 m".

Local frames are right-handed with U × V = outward normal.
"""

from __future__ import annotations

import math

from magnum_opus.geom import normalize

# face index -> outward normal name, for HUD and tests
FACE_NAMES = ("+Y", "-Y", "+X", "-X", "+Z", "-Z")

# direction indices
POS_U = 0
NEG_U = 1
POS_V = 2
NEG_V = 3
POS_D = 4  # radially outward
NEG_D = 5  # radially inward
OPPOSITE = (NEG_U, POS_U, NEG_V, POS_V, NEG_D, POS_D)
DIR_NAMES = ("+U", "-U", "+V", "-V", "+out", "+in")


def face_to_cube(face: int, s: float, t: float) -> tuple[float, float, float]:
    """Map face parameters s,t in [-1, 1] to a point on the cube."""
    if face == 0:  # +Y, U = +X, V = -Z
        return (s, 1.0, -t)
    if face == 1:  # -Y, U = +X, V = +Z
        return (s, -1.0, t)
    if face == 2:  # +X, U = +Y, V = +Z
        return (1.0, s, t)
    if face == 3:  # -X, U = +Y, V = -Z
        return (-1.0, s, -t)
    if face == 4:  # +Z, U = +X, V = +Y
        return (s, t, 1.0)
    if face == 5:  # -Z, U = +X, V = -Y
        # V points toward -Y so the shared edge with +Y is this face's -V
        # boundary. Crossing +V on +Y then returns along -V here.
        return (s, -t, -1.0)
    raise ValueError(f"bad face {face}")


def cube_to_st(face: int, x: float, y: float, z: float) -> tuple[float, float]:
    """Inverse of ``face_to_cube`` for a point already on that cube face."""
    if face == 0:
        return (x, -z)
    if face == 1:
        return (x, z)
    if face == 2:
        return (y, z)
    if face == 3:
        return (y, -z)
    if face == 4:
        return (x, y)
    if face == 5:
        return (x, -y)
    raise ValueError(f"bad face {face}")


def cube_to_cell(x: float, y: float, z: float, face_size: int) -> tuple[int, int, int]:
    """Direction (any scale) -> ``(face, u, v)``.

    Ties on an edge prefer Y, then Z, then X, so a point belongs to one column.
    Cell centres produced by ``step_uv`` land strictly inside a face.
    """
    ax = abs(x)
    ay = abs(y)
    az = abs(z)
    eps = 1e-9
    if ay >= ax - eps and ay >= az - eps:
        face = 0 if y >= 0.0 else 1
        scale = ay if ay > eps else 1.0
    elif az >= ax - eps:
        face = 4 if z >= 0.0 else 5
        scale = az if az > eps else 1.0
    else:
        face = 2 if x >= 0.0 else 3
        scale = ax if ax > eps else 1.0
    inv = 1.0 / scale
    s, t = cube_to_st(face, x * inv, y * inv, z * inv)
    uf = (s + 1.0) * 0.5 * face_size
    vf = (t + 1.0) * 0.5 * face_size
    u = int(math.floor(uf + 1e-7))
    v = int(math.floor(vf + 1e-7))
    if u < 0:
        u = 0
    elif u >= face_size:
        u = face_size - 1
    if v < 0:
        v = 0
    elif v >= face_size:
        v = face_size - 1
    return face, u, v


def cell_center_st(u: int, v: int, face_size: int) -> tuple[float, float]:
    s = (u + 0.5) / face_size * 2.0 - 1.0
    t = (v + 0.5) / face_size * 2.0 - 1.0
    return s, t


def cell_center_direction(face: int, u: int, v: int, face_size: int) -> tuple[float, float, float]:
    s, t = cell_center_st(u, v, face_size)
    return normalize(face_to_cube(face, s, t))


def cell_corner_directions(face: int, u: int, v: int, face_size: int) -> list[tuple[float, float, float]]:
    """Unit directions of the four tangential corners, order (u,v), (+u), (+u+v), (+v)."""
    corners: list[tuple[float, float, float]] = []
    for iu, iv in ((u, v), (u + 1, v), (u + 1, v + 1), (u, v + 1)):
        s = iu / face_size * 2.0 - 1.0
        t = iv / face_size * 2.0 - 1.0
        corners.append(normalize(face_to_cube(face, s, t)))
    return corners


def step_uv(face: int, u: int, v: int, du: int, dv: int, face_size: int) -> tuple[int, int, int]:
    """Move ``du`` columns in +U and ``dv`` columns in +V, crossing faces."""
    s, t = cell_center_st(u, v, face_size)
    s += du * (2.0 / face_size)
    t += dv * (2.0 / face_size)
    x, y, z = face_to_cube(face, s, t)
    return cube_to_cell(x, y, z, face_size)


def step_globe(
    pos: tuple[int, int, int, int],
    direction: int,
    face_size: int,
    depth: int,
) -> tuple[int, int, int, int] | None:
    """Neighbour of a globe cell. ``None`` when the step leaves the shell radially."""
    face, u, v, d = pos
    if direction == POS_D:
        if d + 1 >= depth:
            return None
        return (face, u, v, d + 1)
    if direction == NEG_D:
        if d - 1 < 0:
            return None
        return (face, u, v, d - 1)
    if direction == POS_U:
        nf, nu, nv = step_uv(face, u, v, 1, 0, face_size)
    elif direction == NEG_U:
        nf, nu, nv = step_uv(face, u, v, -1, 0, face_size)
    elif direction == POS_V:
        nf, nu, nv = step_uv(face, u, v, 0, 1, face_size)
    elif direction == NEG_V:
        nf, nu, nv = step_uv(face, u, v, 0, -1, face_size)
    else:
        raise ValueError(f"bad direction {direction}")
    return (nf, nu, nv, d)


def step_flat(
    pos: tuple[int, int, int, int],
    direction: int,
    face_size: int,
    depth: int,
) -> tuple[int, int, int, int] | None:
    """Toroidal flat fallback. U/V wrap; depth does not."""
    _face, u, v, d = pos
    if direction == POS_U:
        u = (u + 1) % face_size
    elif direction == NEG_U:
        u = (u - 1) % face_size
    elif direction == POS_V:
        v = (v + 1) % face_size
    elif direction == NEG_V:
        v = (v - 1) % face_size
    elif direction == POS_D:
        if d + 1 >= depth:
            return None
        d += 1
    elif direction == NEG_D:
        if d - 1 < 0:
            return None
        d -= 1
    else:
        raise ValueError(f"bad direction {direction}")
    return (0, u, v, d)


def latitude_radians(face: int, u: int, v: int, face_size: int) -> float:
    """Planet axis is +Y. Returns latitude in radians, +north."""
    _x, y, _z = cell_center_direction(face, u, v, face_size)
    if y > 1.0:
        y = 1.0
    elif y < -1.0:
        y = -1.0
    return math.asin(y)
