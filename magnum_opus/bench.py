"""Compare a full mesh of the old 32-wide globe with streamed meshing of the default world.

    python -m magnum_opus.bench
"""

from __future__ import annotations

import time

from magnum_opus.config import VIEW_RADIUS
from magnum_opus.mesher import mesh_chunk
from magnum_opus.stream import chunks_near
from magnum_opus.textures import TILES_X, TILES_Y, build_atlas
from magnum_opus.world import World


def _mesh_keys(world, keys, tile_of, lamp_tile) -> tuple[int, int]:
    tris = 0
    used = 0
    for key in keys:
        _v, _n, _u, _c, indices = mesh_chunk(world, key, tile_of, TILES_X, TILES_Y, lamp_tile)
        if indices:
            used += 1
            tris += len(indices) // 3
    return used, tris


def main() -> None:
    _w, _h, _rgba, tile_of, lamp_tile = build_atlas()
    legacy = World(seed=1337, face_size=32, depth=16, inner_radius=8.0, sea_level=8, mantle_top=1)
    started = time.perf_counter()
    legacy_chunks = list(legacy.iter_chunk_keys())
    used, tris = _mesh_keys(legacy, legacy_chunks, tile_of, lamp_tile)
    legacy_s = time.perf_counter() - started
    print(
        f"before  face 32 full mesh   chunks {len(legacy_chunks)} drawn {used} tris {tris}  {legacy_s:.2f}s"
    )

    current = World(seed=1337)
    eye, _heading = current.spawn_pose()
    near = chunks_near(current, eye, VIEW_RADIUS)
    started = time.perf_counter()
    used, tris = _mesh_keys(current, near, tile_of, lamp_tile)
    streamed_s = time.perf_counter() - started
    total = sum(1 for _key in current.iter_chunk_keys())
    radius = current.inner_radius + (current.sea_level + 1) * current.block_size
    print(
        f"after   face {current.face_size} sea-r {radius:.0f}m  "
        f"view chunks {len(near)}/{total} drawn {used} tris {tris}  {streamed_s:.2f}s"
    )
    if legacy_s > 0:
        print(f"view mesh is {legacy_s / max(streamed_s, 1e-6):.1f}x the full small-planet mesh time (lower is faster)")


if __name__ == "__main__":
    main()
