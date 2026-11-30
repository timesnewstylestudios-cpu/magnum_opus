"""Sun direction from a real-length day and a tilted year.

The planet mesh is fixed: its rotation axis is world +Y. The Sun moves.
At ``t = 0`` the model is at an equinox with the Sun on the +Z meridian
(noon on the centre of the +Z face). Declination follows a circular-orbit
approximation ``sin(dec) = sin(tilt) * sin(year phase)``, which peaks at the
axial tilt. There is no calendar mythology and no quest attached to the sky.
"""

from __future__ import annotations

import math

from magnum_opus.config import AXIAL_TILT_DEG, SOLAR_DAY_S, TROPICAL_YEAR_S

TILT_RAD = math.radians(AXIAL_TILT_DEG)


def sun_direction(sim_time_s: float) -> tuple[float, float, float]:
    """Unit vector pointing from the planet centre toward the Sun."""
    year_phase = (sim_time_s / TROPICAL_YEAR_S) * (2.0 * math.pi)
    decl = math.asin(math.sin(TILT_RAD) * math.sin(year_phase))
    hour = ((sim_time_s % SOLAR_DAY_S) / SOLAR_DAY_S) * (2.0 * math.pi)
    cos_d = math.cos(decl)
    return (
        cos_d * math.sin(hour),
        math.sin(decl),
        cos_d * math.cos(hour),
    )


def clock_hms(sim_time_s: float) -> tuple[int, int, int]:
    """Hours, minutes, seconds within the current solar day. Hour 0 is noon on +Z."""
    day = sim_time_s % SOLAR_DAY_S
    total = int(day)
    hours = total // 3600
    minutes = (total % 3600) // 60
    seconds = total % 60
    return hours, minutes, seconds


def day_of_year(sim_time_s: float) -> int:
    """1-based day index within the tropical year."""
    day = int(sim_time_s // SOLAR_DAY_S) % int(TROPICAL_YEAR_S // SOLAR_DAY_S)
    return day + 1


def subsolar_latitude_deg(sim_time_s: float) -> float:
    _x, y, _z = sun_direction(sim_time_s)
    return math.degrees(math.asin(max(-1.0, min(1.0, y))))
