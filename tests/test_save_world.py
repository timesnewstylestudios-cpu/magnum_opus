"""Saves, edits, flat wrap, flight, astronomy, inventory, gamepad map."""

import math

from magnum_opus.astronomy import sun_direction, subsolar_latitude_deg
from magnum_opus.config import AXIAL_TILT_DEG, SOLAR_DAY_S, TROPICAL_YEAR_S
from magnum_opus.coords import cell_center_direction
from magnum_opus.flight import Flyer, horizon_pitch_error
from magnum_opus.geom import dot, length, normalize
from magnum_opus.input_map import GAMEPAD_AXES, GAMEPAD_BUTTONS, apply_deadzone, trigger_down
from magnum_opus.inventory import Inventory
from magnum_opus.materials import AIR, LAMP, POWER, STONE, SWITCH, WIRE
from magnum_opus.savefile import SaveError, dumps, loads
from magnum_opus.world import World, world_from_state


def test_roundtrip_save_keeps_edits_and_player():
    world = World(seed=5, mode="globe")
    pos = (4, 3, 3, 10)
    world.set_block(pos, STONE)
    world.time_s = 1234.5
    state = world.to_state({"pos": [1, 2, 3], "flying": True})
    blob = dumps(state)
    assert blob.startswith(b"MOP1")
    assert len(blob) < len(str(state)) + 64 or len(blob) < 5000
    restored, player = world_from_state(loads(blob))
    assert restored.seed == 5
    assert restored.get(pos) == STONE
    assert restored.time_s == 1234.5
    assert player["flying"] is True
    # Unedited column matches a fresh world.
    other = (2, 8, 9, 4)
    fresh = World(seed=5, mode="globe")
    assert restored.get(other) == fresh.get(other)


def test_format1_save_migrates_and_keeps_a_small_planet():
    import json
    import zlib

    from magnum_opus.materials import STONE as STONE_ID
    from magnum_opus.savefile import MAGIC

    state = {
        "format": 1,
        "mode": "globe",
        "seed": 3,
        "face_size": 32,
        "depth": 16,
        "inner_radius": 8.0,
        "block_size": 1.0,
        "sea_level": 8,
        "mantle_top": 1,
        "time_s": 10.0,
        "time_scale": 1.0,
        "player": {"flying": True},
        "edits": [[4, 1, 1, 4, STONE_ID]],
        "aux": [],
    }
    blob = MAGIC + zlib.compress(json.dumps(state).encode("utf-8"))
    loaded = loads(blob)
    assert loaded["format"] == 3
    assert loaded["migrated_from"] == 1
    assert loaded["survival"] is False
    world, player = world_from_state(loaded)
    assert world.face_size == 32
    assert world.inner_radius == 8.0
    assert world.get((4, 1, 1, 4)) == STONE_ID
    assert player["flying"] is True


def test_default_globe_circumference_is_hundreds_of_metres():
    world = World()
    radius = world.inner_radius + (world.sea_level + 1) * world.block_size
    assert 2.0 * math.pi * radius > 350.0


def test_bad_save_is_rejected():
    try:
        loads(b"nope")
        assert False
    except SaveError:
        pass
    try:
        loads(b"MOP1" + b"not zlib")
        assert False
    except SaveError:
        pass


def test_switch_and_lamp_survive_a_save():
    world = World(seed=3, mode="flat", face_size=16, depth=8, sea_level=3, mantle_top=1)
    world.set_block((0, 1, 1, 4), POWER)
    world.set_block((0, 2, 1, 4), WIRE, facing=0)
    world.set_block((0, 3, 1, 4), LAMP)
    assert world.lamp_lit((0, 3, 1, 4)) is True
    blob = dumps(world.to_state({"pos": [0, 0, 0]}))
    restored, _player = world_from_state(loads(blob))
    assert restored.lamp_lit((0, 3, 1, 4)) is True
    # A switch that is off does not light a lamp, and the bit round-trips.
    restored.set_block((0, 5, 1, 4), SWITCH, state=0)
    restored.set_block((0, 6, 1, 4), WIRE, facing=0)
    restored.set_block((0, 7, 1, 4), LAMP)
    assert restored.lamp_lit((0, 7, 1, 4)) is False
    assert restored.toggle_switch_at((0, 5, 1, 4)) is True
    assert restored.lamp_lit((0, 7, 1, 4)) is True


def test_flat_world_wraps_and_ray_hits():
    world = World(seed=1, mode="flat", face_size=8, depth=6, sea_level=2, mantle_top=0)
    wrapped = world.step((0, 0, 0, 2), 1)  # -U
    assert wrapped[1] == 7
    # Break a surface block and read air back.
    face, u, v = 0, 2, 2
    d = world.surface_depth(face, u, v)
    world.set_block((face, u, v, d), AIR)
    assert world.get((face, u, v, d)) == AIR
    center = world.cell_center((face, u, v, min(d + 2, 5)))
    hit = world.raycast(center, (0.0, -1.0, 0.0), max_dist=10.0, step_m=0.1)
    assert hit is not None
    assert hit[0][3] < center[1]


def test_globe_cell_contains_its_center():
    world = World(seed=1, mode="globe")
    pos = (3, 10, 12, 8)
    center = world.cell_center(pos)
    assert world.world_to_cell(center) == pos
    # A point just outside the shell is not a cell.
    assert world.world_to_cell((0.0, 0.0, 0.0)) is None


def test_spawn_is_outside_the_shell_solid():
    world = World(seed=11, mode="globe")
    eye, heading = world.spawn_pose()
    assert abs(length(heading) - 1.0) < 1e-6
    assert abs(dot(normalize(eye), heading)) < 0.2
    cell = world.world_to_cell(eye)
    # Eye is in air, or just outside the outer radius (also fine).
    if cell is not None:
        assert world.get(cell) == AIR


def test_parallel_transport_keeps_the_horizon():
    direction = cell_center_direction(4, 16, 16, 32)
    start = tuple(c * 20.0 for c in direction)
    # Head east-ish: reject world +X onto the tangent plane.
    east = (1.0, 0.0, 0.0)
    heading = normalize((east[0], east[1], east[2]))
    from magnum_opus.geom import reject

    heading = normalize(reject(heading, normalize(start)))
    error = horizon_pitch_error(start, heading, distance=8.0, steps=20)
    assert error < 0.05


def test_sun_equinox_and_tilt():
    sun = sun_direction(0.0)
    assert abs(sun[1]) < 1e-9
    assert sun[2] > 0.9
    # A quarter year later, at local noon (hour angle 0), declination is the tilt.
    # Pick the multiple of a day nearest the quarter year so the hour angle is ~0.
    quarter = TROPICAL_YEAR_S / 4.0
    noon = round(quarter / SOLAR_DAY_S) * SOLAR_DAY_S
    # The formula's declination depends on year phase, not on rounding to noon,
    # so compare the analytic peak rather than the rounded instant.
    peak = sun_direction(quarter)
    # At exactly year/4, hour angle is not zero, but |latitude| of the sun is the tilt.
    assert abs(abs(subsolar_latitude_deg(quarter)) - AXIAL_TILT_DEG) < 0.05
    assert abs(length(peak) - 1.0) < 1e-9
    # One solar day brings the same right ascension.
    later = sun_direction(SOLAR_DAY_S)
    # One solar day later the hour angle matches; declination has moved by
    # one day's worth of orbit, a small fraction of the tilt.
    assert abs(later[0] - sun[0]) < 1e-3
    assert abs(later[2] - sun[2]) < 1e-3


def test_flyer_moves_along_heading():
    flyer = Flyer((0.0, 20.0, 0.0), (1.0, 0.0, 0.0), pitch=0.0)
    before = flyer.pos
    flyer.integrate_fly(0.0, 0.0, 1.0, dt=0.5, speed=4.0, min_radius=5.0)
    assert length(flyer.pos) > 5.0
    assert flyer.pos != before
    # Still looking at the horizon: forward ⟂ up.
    up = flyer.up()
    assert abs(dot(flyer.forward(up), up)) < 1e-6


def test_inventory_survival_scaffold():
    bag = Inventory(creative=False)
    assert bag.can_place(STONE) is False
    bag.give(STONE, 2)
    assert bag.can_place(STONE) is True
    bag.consume(STONE)
    assert bag.count(STONE) == 1
    creative = Inventory(creative=True)
    assert creative.can_place(STONE) is True
    creative.consume(STONE)
    assert creative.can_place(STONE) is True


def test_gamepad_deadzone_and_names():
    assert apply_deadzone(0.05, -0.9) == (0.0, -0.9)
    assert trigger_down(0.2) is False
    assert trigger_down(0.8) is True
    assert "face_a" in GAMEPAD_BUTTONS
    assert "left_x" in GAMEPAD_AXES
    assert "right_trigger" in GAMEPAD_AXES
