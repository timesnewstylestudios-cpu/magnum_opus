"""Small vector helpers. Tuples stay tuples so hot code stays allocation-light."""

from __future__ import annotations

import math


def add(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(a: tuple[float, float, float], s: float) -> tuple[float, float, float]:
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def length(a: tuple[float, float, float]) -> float:
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def normalize(a: tuple[float, float, float]) -> tuple[float, float, float]:
    mag = length(a)
    if mag < 1e-12:
        return (0.0, 1.0, 0.0)
    inv = 1.0 / mag
    return (a[0] * inv, a[1] * inv, a[2] * inv)


def reject(vector: tuple[float, float, float], axis: tuple[float, float, float]) -> tuple[float, float, float]:
    """Component of ``vector`` perpendicular to a unit ``axis``."""
    return sub(vector, mul(axis, dot(vector, axis)))


def rotate_around(
    vector: tuple[float, float, float],
    axis: tuple[float, float, float],
    angle: float,
) -> tuple[float, float, float]:
    """Right-handed Rodrigues rotation of ``vector`` about a unit ``axis``."""
    c = math.cos(angle)
    s = math.sin(angle)
    return add(
        add(mul(vector, c), mul(cross(axis, vector), s)),
        mul(axis, dot(axis, vector) * (1.0 - c)),
    )


def clamp(value: float, lo: float, hi: float) -> float:
    if value < lo:
        return lo
    if value > hi:
        return hi
    return value
