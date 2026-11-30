# cython: language_level=3
"""Deterministic hashes and value noise.

Python's builtin ``hash`` is salted per process, so terrain uses this mix.
The functions are straight-line on purpose: Cython can compile this module
unchanged (see ``setup_cython.py``).
"""

from __future__ import annotations

import math


def mix32(x: int) -> int:
    x &= 0xFFFFFFFF
    x ^= (x >> 16)
    x = (x * 0x7FEB352D) & 0xFFFFFFFF
    x ^= (x >> 15)
    x = (x * 0x846CA68B) & 0xFFFFFFFF
    x ^= (x >> 16)
    return x


def hash4(seed: int, a: int, b: int, c: int, d: int = 0) -> int:
    h = mix32(seed)
    h = mix32(h ^ mix32(a))
    h = mix32(h ^ mix32(b))
    h = mix32(h ^ mix32(c))
    h = mix32(h ^ mix32(d + 0x9E3779B9))
    return h


def unit_float(seed: int, a: int, b: int, c: int = 0, d: int = 0) -> float:
    return (hash4(seed, a, b, c, d) & 0xFFFFFF) / float(0x1000000)


def _smooth(t: float) -> float:
    return t * t * (3.0 - 2.0 * t)


def value_noise_3d(seed: int, x: float, y: float, z: float) -> float:
    """Trilinear value noise in [0, 1]."""
    x0 = int(math.floor(x))
    y0 = int(math.floor(y))
    z0 = int(math.floor(z))
    tx = _smooth(x - x0)
    ty = _smooth(y - y0)
    tz = _smooth(z - z0)
    c000 = unit_float(seed, x0, y0, z0)
    c100 = unit_float(seed, x0 + 1, y0, z0)
    c010 = unit_float(seed, x0, y0 + 1, z0)
    c110 = unit_float(seed, x0 + 1, y0 + 1, z0)
    c001 = unit_float(seed, x0, y0, z0 + 1)
    c101 = unit_float(seed, x0 + 1, y0, z0 + 1)
    c011 = unit_float(seed, x0, y0 + 1, z0 + 1)
    c111 = unit_float(seed, x0 + 1, y0 + 1, z0 + 1)
    x00 = c000 + (c100 - c000) * tx
    x10 = c010 + (c110 - c010) * tx
    x01 = c001 + (c101 - c001) * tx
    x11 = c011 + (c111 - c011) * tx
    y0v = x00 + (x10 - x00) * ty
    y1v = x01 + (x11 - x01) * ty
    return y0v + (y1v - y0v) * tz


def value_noise_2d(seed: int, x: float, y: float) -> float:
    x0 = int(math.floor(x))
    y0 = int(math.floor(y))
    tx = _smooth(x - x0)
    ty = _smooth(y - y0)
    c00 = unit_float(seed, x0, y0, 0)
    c10 = unit_float(seed, x0 + 1, y0, 0)
    c01 = unit_float(seed, x0, y0 + 1, 0)
    c11 = unit_float(seed, x0 + 1, y0 + 1, 0)
    x0v = c00 + (c10 - c00) * tx
    x1v = c01 + (c11 - c01) * tx
    return x0v + (x1v - x0v) * ty


def fbm3(seed: int, x: float, y: float, z: float, octaves: int = 4) -> float:
    amp = 1.0
    freq = 1.0
    total = 0.0
    norm = 0.0
    i = 0
    while i < octaves:
        total += amp * value_noise_3d(seed + i * 1013, x * freq, y * freq, z * freq)
        norm += amp
        amp *= 0.5
        freq *= 2.0
        i += 1
    if norm <= 0.0:
        return 0.0
    return total / norm


def fbm2(seed: int, x: float, y: float, octaves: int = 4) -> float:
    amp = 1.0
    freq = 1.0
    total = 0.0
    norm = 0.0
    i = 0
    while i < octaves:
        total += amp * value_noise_2d(seed + i * 1013, x * freq, y * freq)
        norm += amp
        amp *= 0.5
        freq *= 2.0
        i += 1
    if norm <= 0.0:
        return 0.0
    return total / norm
