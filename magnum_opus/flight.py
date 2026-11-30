"""Planet-relative looking and movement, independent of the renderer.

The player's up axis is the local radial normal (away from the centre).
Heading is parallel-transported when the player moves, so pitch relative to
the horizon stays put while the feet follow the curve.
"""

from __future__ import annotations

import math

from magnum_opus.geom import add, clamp, cross, dot, length, mul, normalize, reject, rotate_around


class Flyer:
    """Creative/walking body on a sphere or on a flat world.

    ``heading`` is a unit tangent vector (the horizontal look direction).
    ``pitch`` is radians above the local horizon, positive toward the sky.
    On a flat world pass ``up_override=(0, 1, 0)`` and ignore radial transport
    by using :meth:`relocate_flat`.
    """

    def __init__(
        self,
        pos: tuple[float, float, float],
        heading: tuple[float, float, float],
        pitch: float = 0.0,
        flying: bool = True,
    ) -> None:
        self.pos = pos
        self.heading = normalize(heading)
        self.pitch = pitch
        self.flying = flying
        self.vertical_speed = 0.0

    def up(self, up_override: tuple[float, float, float] | None = None) -> tuple[float, float, float]:
        if up_override is not None:
            return up_override
        return normalize(self.pos)

    def level_heading(self, up: tuple[float, float, float]) -> tuple[float, float, float]:
        tangent = reject(self.heading, up)
        if length(tangent) < 1e-6:
            # Heading collapsed onto the normal (crossed a pole). Pick +Z, then +X.
            tangent = reject((0.0, 0.0, 1.0), up)
            if length(tangent) < 1e-6:
                tangent = reject((1.0, 0.0, 0.0), up)
        self.heading = normalize(tangent)
        return self.heading

    def forward(self, up: tuple[float, float, float]) -> tuple[float, float, float]:
        heading = self.level_heading(up)
        return normalize(add(mul(heading, math.cos(self.pitch)), mul(up, math.sin(self.pitch))))

    def look(self, yaw_delta: float, pitch_delta: float, up: tuple[float, float, float]) -> None:
        """``yaw_delta`` rotates heading about the local up axis (right-handed)."""
        self.heading = normalize(rotate_around(self.level_heading(up), up, yaw_delta))
        self.pitch = clamp(self.pitch + pitch_delta, -1.45, 1.45)

    def relocate(self, new_pos: tuple[float, float, float]) -> None:
        """Move on the globe and carry the heading with the surface."""
        up = normalize(new_pos)
        self.pos = new_pos
        self.level_heading(up)

    def relocate_flat(self, new_pos: tuple[float, float, float]) -> None:
        self.pos = new_pos
        self.level_heading((0.0, 1.0, 0.0))

    def wish_direction(
        self,
        strafe: float,
        vertical: float,
        forward_amt: float,
        up: tuple[float, float, float],
        fly: bool,
    ) -> tuple[float, float, float]:
        """Camera-relative wish vector. ``strafe`` is to the player's right.

        Right is ``forward × up`` in this right-handed world frame so that,
        with up = +Y and forward = +Z, right = +X.
        """
        fwd = self.forward(up)
        right = normalize(cross(fwd, up))
        wish = add(add(mul(right, strafe), mul(fwd, forward_amt)), mul(up, vertical if fly else 0.0))
        if not fly:
            wish = reject(wish, up)
        mag = length(wish)
        if mag < 1e-8:
            return (0.0, 0.0, 0.0)
        # Cap so diagonal input is not faster than cardinal input.
        if mag > 1.0:
            wish = mul(wish, 1.0 / mag)
        return wish

    def integrate_fly(
        self,
        strafe: float,
        vertical: float,
        forward_amt: float,
        dt: float,
        speed: float,
        min_radius: float,
        up_override: tuple[float, float, float] | None = None,
    ) -> None:
        up = self.up(up_override)
        wish = self.wish_direction(strafe, vertical, forward_amt, up, fly=True)
        new_pos = add(self.pos, mul(wish, speed * dt))
        if up_override is None:
            radius = length(new_pos)
            if radius < min_radius:
                new_pos = mul(normalize(new_pos), min_radius)
            self.relocate(new_pos)
        else:
            self.relocate_flat(new_pos)

    def integrate_walk(
        self,
        strafe: float,
        forward_amt: float,
        dt: float,
        speed: float,
        gravity: float,
        up_override: tuple[float, float, float] | None = None,
    ) -> tuple[float, float, float]:
        """Return the unconstrained displacement for the caller to collide.

        Gravity accelerates ``vertical_speed`` inward (opposite the local up).
        """
        up = self.up(up_override)
        self.vertical_speed -= gravity * dt
        wish = self.wish_direction(strafe, 0.0, forward_amt, up, fly=False)
        delta = add(mul(wish, speed * dt), mul(up, self.vertical_speed * dt))
        return delta


def horizon_pitch_error(
    start: tuple[float, float, float],
    heading: tuple[float, float, float],
    distance: float,
    steps: int = 16,
) -> float:
    """How far pitch drifts from 0 after parallel-transport along an arc.

    Used by tests. A perfect transport of a horizon stare stays near 0.
    """
    flyer = Flyer(start, heading, pitch=0.0, flying=True)
    up = normalize(start)
    fwd = normalize(reject(heading, up))
    step = distance / float(steps)
    for _ in range(steps):
        up = flyer.up()
        fwd = flyer.level_heading(up)
        flyer.relocate(add(flyer.pos, mul(fwd, step)))
        # Keep a constant radius.
        flyer.relocate(mul(normalize(flyer.pos), length(start)))
    up = flyer.up()
    forward = flyer.forward(up)
    # Angle above the horizon: asin(dot(forward, up)). Pitch was 0.
    return abs(math.asin(max(-1.0, min(1.0, dot(forward, up)))))
