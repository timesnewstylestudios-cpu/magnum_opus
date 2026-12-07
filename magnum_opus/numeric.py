# cython: language_level=3, boundscheck=False, wraparound=False
"""Typed numeric kernels for the nodal solver and the mesher.

The buffers are ``array.array`` so the pure-Python import and the optional
Cython build share one function. Cython sees the annotations as memoryviews.
CPython, because of ``from __future__ import annotations``, does not evaluate
them. Nothing here imports NumPy or Ursina.
"""

from __future__ import annotations

import array

try:
    import cython
except ImportError:  # the game runs without the optional package

    class cython:  # type: ignore[no-redef]
        compiled = False
        int = int
        double = float

        @staticmethod
        def boundscheck(_value):
            def deco(fn):
                return fn

            return deco

        @staticmethod
        def wraparound(_value):
            def deco(fn):
                return fn

            return deco


def zeros(kind: str, count: int) -> array.array:
    return array.array(kind, [0]) * count


@cython.boundscheck(False)
@cython.wraparound(False)
def gauss_flat(n: cython.int, mat: cython.double[:], rhs: cython.double[:]) -> None:
    """Partial-pivot elimination. ``mat`` is row-major ``n*n``. ``rhs`` becomes the answer."""
    col: cython.int = 0
    row: cython.int = 0
    c: cython.int = 0
    i: cython.int = 0
    j: cython.int = 0
    pivot_row: cython.int = 0
    base_row: cython.int = 0
    base_col: cython.int = 0
    base_i: cython.int = 0
    pivot: cython.double = 0.0
    pivot_abs: cython.double = 0.0
    mag: cython.double = 0.0
    factor: cython.double = 0.0
    total: cython.double = 0.0
    diag: cython.double = 0.0
    tmp: cython.double = 0.0
    while col < n:
        pivot_row = col
        pivot_abs = abs(mat[col * n + col])
        row = col + 1
        while row < n:
            mag = abs(mat[row * n + col])
            if mag > pivot_abs:
                pivot_abs = mag
                pivot_row = row
            row += 1
        if pivot_abs < 1.0e-18:
            col += 1
            continue
        if pivot_row != col:
            c = 0
            while c < n:
                tmp = mat[col * n + c]
                mat[col * n + c] = mat[pivot_row * n + c]
                mat[pivot_row * n + c] = tmp
                c += 1
            tmp = rhs[col]
            rhs[col] = rhs[pivot_row]
            rhs[pivot_row] = tmp
        pivot = mat[col * n + col]
        row = col + 1
        while row < n:
            factor = mat[row * n + col] / pivot
            if factor != 0.0:
                c = col
                base_row = row * n
                base_col = col * n
                while c < n:
                    mat[base_row + c] = mat[base_row + c] - factor * mat[base_col + c]
                    c += 1
                rhs[row] = rhs[row] - factor * rhs[col]
            row += 1
        col += 1
    i = n - 1
    while i >= 0:
        total = rhs[i]
        j = i + 1
        base_i = i * n
        while j < n:
            total = total - mat[base_i + j] * rhs[j]
            j += 1
        diag = mat[base_i + i]
        if diag < 0.0:
            mag = -diag
        else:
            mag = diag
        if mag > 1.0e-18:
            rhs[i] = total / diag
        else:
            rhs[i] = 0.0
        i -= 1


@cython.boundscheck(False)
@cython.wraparound(False)
def write_quad(
    nvert: cython.int,
    vx: cython.double[:],
    nx: cython.double[:],
    uvb: cython.double[:],
    col: cython.double[:],
    ix: cython.int[:],
    c0x: cython.double,
    c0y: cython.double,
    c0z: cython.double,
    c1x: cython.double,
    c1y: cython.double,
    c1z: cython.double,
    c2x: cython.double,
    c2y: cython.double,
    c2z: cython.double,
    c3x: cython.double,
    c3y: cython.double,
    c3z: cython.double,
    nx0: cython.double,
    ny0: cython.double,
    nz0: cython.double,
    u0: cython.double,
    v0: cython.double,
    u1: cython.double,
    v1: cython.double,
    u2: cython.double,
    v2: cython.double,
    u3: cython.double,
    v3: cython.double,
    r: cython.double,
    g: cython.double,
    b: cython.double,
    a: cython.double,
) -> cython.int:
    """Write one quad into flat buffers. Returns the next vertex index."""
    base: cython.int = nvert * 3
    uv_at: cython.int = nvert * 2
    color_at: cython.int = nvert * 4
    index_at: cython.int = nvert * 6 // 4
    t: cython.int = 0
    vx[base] = c0x
    vx[base + 1] = c0y
    vx[base + 2] = c0z
    vx[base + 3] = c1x
    vx[base + 4] = c1y
    vx[base + 5] = c1z
    vx[base + 6] = c2x
    vx[base + 7] = c2y
    vx[base + 8] = c2z
    vx[base + 9] = c3x
    vx[base + 10] = c3y
    vx[base + 11] = c3z
    t = 0
    while t < 4:
        nx[base + t * 3] = nx0
        nx[base + t * 3 + 1] = ny0
        nx[base + t * 3 + 2] = nz0
        t += 1
    uvb[uv_at] = u0
    uvb[uv_at + 1] = v0
    uvb[uv_at + 2] = u1
    uvb[uv_at + 3] = v1
    uvb[uv_at + 4] = u2
    uvb[uv_at + 5] = v2
    uvb[uv_at + 6] = u3
    uvb[uv_at + 7] = v3
    t = 0
    while t < 4:
        col[color_at + t * 4] = r
        col[color_at + t * 4 + 1] = g
        col[color_at + t * 4 + 2] = b
        col[color_at + t * 4 + 3] = a
        t += 1
    ix[index_at] = nvert
    ix[index_at + 1] = nvert + 1
    ix[index_at + 2] = nvert + 2
    ix[index_at + 3] = nvert
    ix[index_at + 4] = nvert + 2
    ix[index_at + 5] = nvert + 3
    return nvert + 4
