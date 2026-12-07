"""Wheat stores sunlight. Eating is optional."""

from magnum_opus.growth import HARVEST_J, POWER_W, can_grow, eat, mature, tick_plant
from magnum_opus.materials import DIRT, WATER, WHEAT
from magnum_opus.physiology import Body
from magnum_opus.world import World


def _plot():
    world = World(mode="flat", seed=1, face_size=16, depth=6, inner_radius=4.0, sea_level=0, mantle_top=0)
    soil = (0, 4, 4, 1)
    crop = (0, 4, 4, 2)
    water = (0, 5, 4, 2)
    world.set_block(soil, DIRT, sync=False)
    world.set_block(crop, WHEAT, sync=False)
    world.set_block(water, WATER, sync=False)
    world.resync_circuit()
    return world, crop


def test_full_sun_stores_one_watt_and_night_stores_nothing():
    world, crop = _plot()
    assert can_grow(world, crop)
    # One hour of overhead sun.
    got = tick_plant(world, crop, 3600.0, 1.0)
    assert abs(got - POWER_W * 3600.0) < 1.0e-6
    assert abs(POWER_W - 1.0) < 1.0e-9
    night = tick_plant(world, crop, 3600.0, 0.0)
    assert abs(night - got) < 1.0e-9


def test_no_water_or_dirt_does_not_grow():
    world = World(mode="flat", seed=1, face_size=16, depth=6, inner_radius=4.0, sea_level=0, mantle_top=0)
    crop = (0, 4, 4, 2)
    world.set_block((0, 4, 4, 1), DIRT, sync=False)
    world.set_block(crop, WHEAT, sync=False)
    assert tick_plant(world, crop, 100.0, 1.0) == 0.0


def test_eating_moves_the_harvest_and_unripe_does_not():
    world, crop = _plot()
    body = Body(energy_j=0.0)
    assert eat(world, crop, body) == 0.0
    assert body.energy_j == 0.0
    tick_plant(world, crop, HARVEST_J / POWER_W, 1.0)
    assert mature(world, crop)
    got = eat(world, crop, body)
    assert abs(got - HARVEST_J) < 1.0e-3
    assert abs(body.energy_j - HARVEST_J) < 1.0e-3
    assert not mature(world, crop)
