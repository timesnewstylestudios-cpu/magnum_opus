"""Cube-sphere topology: inverse, reciprocal steps, welded corners."""

from magnum_opus.config import FACE_SIZE, SHELL_DEPTH
from magnum_opus.coords import (
    OPPOSITE,
    cell_center_direction,
    cell_center_st,
    cell_corner_directions,
    cube_to_cell,
    face_to_cube,
    step_globe,
)
from magnum_opus.geom import dot, length, sub


def _grid(limit: int) -> list[int]:
    """Borders plus a stride, so a larger face does not scan every cell."""
    step = max(1, limit // 32)
    values = list(range(0, limit, step))
    if values[-1] != limit - 1:
        values.append(limit - 1)
    return values


def test_cell_centers_roundtrip():
    face = 0
    columns = _grid(FACE_SIZE)
    while face < 6:
        for u in columns:
            for v in columns:
                s, t = cell_center_st(u, v, FACE_SIZE)
                x, y, z = face_to_cube(face, s, t)
                got = cube_to_cell(x, y, z, FACE_SIZE)
                assert got == (face, u, v), (face, u, v, got)
        face += 1


def test_steps_are_symmetric_and_in_range():
    """Every step has a return step.

    On a cube face the return is the opposite local index. Across an edge the
    neighbouring face's axis can point back along the same index, because both
    frames aim their +V (or +U) at the shared edge. Symmetry is what culling
    and wires need; the index is not always ``OPPOSITE[direction]``.
    """
    depth = SHELL_DEPTH
    columns = _grid(FACE_SIZE)
    face = 0
    while face < 6:
        for u in columns:
            for v in columns:
                for d in (0, depth // 2, depth - 1):
                    direction = 0
                    while direction < 6:
                        pos = (face, u, v, d)
                        nxt = step_globe(pos, direction, FACE_SIZE, depth)
                        if nxt is None:
                            assert direction >= 4
                        else:
                            nf, nu, nv, nd = nxt
                            assert 0 <= nf < 6
                            assert 0 <= nu < FACE_SIZE and 0 <= nv < FACE_SIZE
                            assert 0 <= nd < depth
                            back_dirs = [
                                d2
                                for d2 in range(6)
                                if step_globe(nxt, d2, FACE_SIZE, depth) == pos
                            ]
                            assert back_dirs, (pos, direction, nxt)
                            if nf == face:
                                assert OPPOSITE[direction] in back_dirs
                        direction += 1
        face += 1


def test_edge_corners_weld():
    """The +U edge of a cell matches two corners of the neighbour across that edge."""
    mismatches = 0
    checked = 0
    border = _grid(FACE_SIZE)
    face = 0
    while face < 6:
        for u in border:
            for v in border:
                if u != FACE_SIZE - 1 and v != 0:
                    continue
                pos = (face, u, v, 0)
                nxt = step_globe(pos, 0, FACE_SIZE, SHELL_DEPTH)  # +U
                ours = cell_corner_directions(face, u, v, FACE_SIZE)
                theirs = cell_corner_directions(nxt[0], nxt[1], nxt[2], FACE_SIZE)
                # Corners 1 and 2 are the +U edge.
                for corner in (ours[1], ours[2]):
                    best = min(length(sub(corner, other)) for other in theirs)
                    checked += 1
                    if best > 1e-6:
                        mismatches += 1
        face += 1
    assert checked > 0
    assert mismatches == 0


def test_directions_are_unit_and_span_latitudes():
    north = cell_center_direction(0, FACE_SIZE // 2, FACE_SIZE // 2, FACE_SIZE)
    assert abs(length(north) - 1.0) < 1e-9
    assert north[1] > 0.9
    equator = cell_center_direction(4, FACE_SIZE // 2, FACE_SIZE // 2, FACE_SIZE)
    assert abs(equator[1]) < 0.05
    assert dot(north, equator) < 0.2
