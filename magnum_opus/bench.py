"""Compare a full mesh of the old 32-wide globe with streamed meshing of the default world.

    python -m magnum_opus.bench

The last lines are the distance-LOD loader: time to a first view, the slowest
chunk that would hitch a frame, and the mesh memory of that view.
"""

from __future__ import annotations

import time

from magnum_opus.geom import length, sub
from magnum_opus.lod import mesh_bytes
from magnum_opus.stream import ChunkStreamer, chunk_center
from magnum_opus.textures import TILES_X, TILES_Y, build_atlas
from magnum_opus.world import World


def _first_view(world, tile_of, lamp_tile, label: str) -> None:
    eye, heading = world.spawn_pose()
    streamer = ChunkStreamer(world, tile_of, TILES_X, TILES_Y, lamp_tile, background=False, cache_dir=None)
    started = time.perf_counter()
    jobs = streamer.plan(eye, heading, heading)
    hitch = 0.0
    farthest = 0.0
    for key in jobs:
        one = time.perf_counter()
        streamer.sync_build([key])
        hitch = max(hitch, time.perf_counter() - one)
        center = chunk_center(world, key)
        farthest = max(farthest, length(sub(center, eye)))
    elapsed = time.perf_counter() - started
    mem = 0
    for key in jobs:
        mem += mesh_bytes(streamer.cache.get(key, ()))
    full = sum(1 for key in jobs if not key or key[0] != "lod")
    lod_n = sum(1 for key in jobs if key and key[0] == "lod")
    radius = world.inner_radius + (world.sea_level + 1) * world.block_size
    print(
        f"{label}  face {world.face_size} sea-r {radius:.0f}m  "
        f"jobs {len(jobs)} full {full} lod {lod_n}  "
        f"{elapsed:.2f}s  farthest {farthest:.0f}m  "
        f"max chunk {hitch * 1000:.1f} ms  meshes {mem / 1e6:.2f} MB"
    )


def main() -> None:
    _w, _h, _rgba, tile_of, lamp_tile = build_atlas()
    before = World(seed=1337, face_size=128, depth=16, inner_radius=55.0, sea_level=8, mantle_top=1)
    _first_view(before, tile_of, lamp_tile, "before")
    after = World(seed=1337)
    _first_view(after, tile_of, lamp_tile, "after ")


if __name__ == "__main__":
    main()
