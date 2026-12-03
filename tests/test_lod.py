"""LOD summaries, horizon culling, greedy meshes, and the priority queue."""

from pathlib import Path

from magnum_opus.geom import length, mul, normalize
from magnum_opus.lod import (
    beyond_horizon,
    downsample,
    edit_stamp,
    greedy_quads,
    horizon_angle,
    mesh_heightfield,
    outside_frustum,
    priority_score,
    read_summary,
    summarize_chunk,
    write_summary,
)
from magnum_opus.materials import AIR, GRASS, STONE
from magnum_opus.stream import ChunkStreamer
from magnum_opus.textures import TILES_X, TILES_Y, build_atlas
from magnum_opus.world import World


def test_horizon_grows_with_altitude_and_hides_the_far_side():
    low = horizon_angle(64.0, 65.7)
    high = horizon_angle(64.0, 120.0)
    assert high > low > 0.05
    world = World(seed=3, face_size=32, depth=16, inner_radius=8.0)
    eye, _heading = world.spawn_pose()
    # A point through the planet, opposite the eye, is past the limb.
    opposite = (-eye[0], -eye[1], -eye[2])
    assert beyond_horizon(world, eye, opposite)
    assert not beyond_horizon(world, eye, eye)


def test_frustum_and_priority_prefer_what_is_ahead():
    eye = (0.0, 0.0, 0.0)
    forward = (1.0, 0.0, 0.0)
    assert outside_frustum(eye, (-20.0, 0.0, 0.0), forward, 20.0)
    assert not outside_frustum(eye, (20.0, 0.0, 0.0), forward, 20.0)
    ahead = priority_score(30.0, eye, (30.0, 0.0, 0.0), forward, (1.0, 0.0, 0.0))
    behind = priority_score(30.0, eye, (-30.0, 0.0, 0.0), forward, (1.0, 0.0, 0.0))
    assert ahead < behind


def test_greedy_merge_and_downsample():
    mats = [GRASS] * 16
    heights = [8] * 16
    quads = greedy_quads(mats, heights, 4, 4)
    assert quads == [(0, 0, 4, 4, GRASS, 8)]
    mats[1] = STONE
    heights[1] = 8
    quads = greedy_quads(mats, heights, 4, 4)
    assert len(quads) >= 2
    small_m, small_h = downsample([AIR, STONE, AIR, AIR], [0, 5, 0, 0], 2, 2)
    assert small_m == [STONE] and small_h == [5]


def test_summary_disk_roundtrip_and_lod_mesh_has_a_skirt(tmp_path: Path):
    world = World(seed=9, face_size=32, depth=16, inner_radius=8.0)
    mats, heights = summarize_chunk(world, 0, 0, 0)
    assert len(mats) == 64
    assert any(mat != AIR for mat in mats)
    path = tmp_path / "sum.bin"
    stamp = edit_stamp(world, 0, 0, 0)
    write_summary(path, stamp, mats, heights)
    loaded = read_summary(path, stamp, 64)
    assert loaded is not None
    assert loaded[0] == mats and loaded[1] == heights
    assert read_summary(path, stamp + 1, 64) is None
    _w, _h, _rgba, tile_of, _lamp = build_atlas()
    mesh = mesh_heightfield(world, 0, 0, 0, mats, heights, 4, tile_of, TILES_X, TILES_Y)
    _v, _n, _u, _c, indices = mesh
    assert len(indices) > 6  # top plus skirts, more than one quad


def test_plan_draws_far_lod_first_and_unloads_with_hysteresis():
    world = World(seed=4, face_size=32, depth=16, inner_radius=8.0)
    _w, _h, _rgba, tile_of, lamp = build_atlas()
    streamer = ChunkStreamer(world, tile_of, TILES_X, TILES_Y, lamp, background=False, cache_dir=None)
    eye, heading = world.spawn_pose()
    jobs = streamer.plan(eye, heading, (0.0, 0.0, 0.0))
    assert jobs
    # Summaries are requested before full chunks so the limb is up first.
    assert jobs[0][0] == "lod"
    assert any(key[0] != "lod" for key in jobs)
    high = mul(normalize(eye), length(eye) + 50.0)
    jobs_high = streamer.plan(high, mul(normalize(high), -1.0), (0.0, 0.0, 0.0))
    assert any(key[0] == "lod" for key in jobs_high)
    streamer.sync_build(jobs[:6])
    assert jobs[0] in streamer.cache
    near = jobs[0]
    assert not streamer.should_unload(eye, near)
    far = (eye[0] * 8, eye[1] * 8, eye[2] * 8)
    assert length(far) > 0
    assert streamer.should_unload(far, near)
