"""Air temperature, body heat, and the energy store."""

from magnum_opus.physiology import (
    BODY_C,
    HEAT_TRANSFER_W_PER_M2_K,
    METABOLIC_W,
    SKIN_AREA_M2,
    STORE_J,
    Body,
)
from magnum_opus.terrain import air_temperature_k


def test_equator_is_warm_and_the_pole_is_cold():
    equator = air_temperature_k(0.0, 0.0)
    pole = air_temperature_k(90.0, 0.0)
    assert abs(equator - 300.0) < 1.0e-6
    assert abs(pole - 255.0) < 1.0e-6
    assert equator > pole
    # 6.5 K per kilometre.
    assert abs(air_temperature_k(0.0, 1000.0) - 293.5) < 1.0e-6


def test_resting_metabolism_balances_near_23_c():
    body = Body()
    # 100 W = h A (T - T_air) => T_air = 37 - 100/7.2 ≈ 23.1 C
    air = BODY_C - METABOLIC_W / (HEAT_TRANSFER_W_PER_M2_K * SKIN_AREA_M2)
    step = 0
    while step < 200:
        body.tick(30.0, air)
        step += 1
    assert abs(body.temp_c - BODY_C) < 0.2
    burned = METABOLIC_W * 200 * 30.0
    assert abs((STORE_J - body.energy_j) - burned) < 1.0


def test_cold_air_drops_body_temperature_and_an_empty_store_burns_less():
    warm = Body()
    cold = Body()
    warm.tick(3600.0, 23.0)
    cold.tick(3600.0, 0.0)
    assert cold.temp_c < warm.temp_c
    assert cold.temp_c < BODY_C
    empty = Body(energy_j=0.0, temp_c=BODY_C)
    before = empty.temp_c
    empty.tick(3600.0, 0.0)
    fed = Body(temp_c=BODY_C)
    fed.tick(3600.0, 0.0)
    # 20 W loses heat faster than 100 W in the same cold air.
    assert empty.temp_c < fed.temp_c < before
    assert empty.energy_j == 0.0
