"""Flat Gaussian elimination matches a 2-by-2, and a quad lands in the buffers."""

from magnum_opus.numeric import gauss_flat, write_quad, zeros


def test_gauss_flat_solves_a_2_by_2():
    # 2x + y = 5, x + 3y = 5 -> x = 2, y = 1
    mat = zeros("d", 4)
    mat[0] = 2.0
    mat[1] = 1.0
    mat[2] = 1.0
    mat[3] = 3.0
    rhs = zeros("d", 2)
    rhs[0] = 5.0
    rhs[1] = 5.0
    gauss_flat(2, mat, rhs)
    assert abs(rhs[0] - 2.0) < 1.0e-9
    assert abs(rhs[1] - 1.0) < 1.0e-9


def test_write_quad_indices_and_a_corner():
    vx = zeros("d", 12)
    nx = zeros("d", 12)
    uv = zeros("d", 8)
    col = zeros("d", 16)
    ix = zeros("i", 6)
    nxt = write_quad(
        0, vx, nx, uv, col, ix,
        0.0, 0.0, 0.0,
        1.0, 0.0, 0.0,
        1.0, 1.0, 0.0,
        0.0, 1.0, 0.0,
        0.0, 0.0, 1.0,
        0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0, 1.0,
        0.2, 0.4, 0.6, 1.0,
    )
    assert nxt == 4
    assert abs(vx[3] - 1.0) < 1.0e-9
    assert list(ix) == [0, 1, 2, 0, 2, 3]
    assert abs(col[3] - 1.0) < 1.0e-9
