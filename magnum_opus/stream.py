# cython: language_level=3
"""View-radius chunk streaming.

Mesh arrays are plain lists, so a worker thread can build them without touching
the renderer. The client uploads a few finished meshes per frame and drops
entities past the unload radius. The cache keeps arrays for chunks the player
has already seen.

``sync_build`` does the same work on the calling thread for screenshots and
benchmarks.
"""

from __future__ import annotations

import queue
import threading

from magnum_opus.config import MESH_CACHE_LIMIT, UNLOAD_RADIUS, VIEW_RADIUS
from magnum_opus.geom import length, sub
from magnum_opus.mesher import mesh_chunk


def chunk_center(world, key: tuple) -> tuple[float, float, float]:
    face, cu, cv, cd = key
    cs = world.chunk_size
    u = cu * cs + cs // 2
    v = cv * cs + cs // 2
    d = cd * cs + cs // 2
    if u >= world.face_size:
        u = world.face_size - 1
    if v >= world.face_size:
        v = world.face_size - 1
    if d >= world.depth:
        d = world.depth - 1
    return world.cell_center((face, u, v, d))


def chunks_near(world, xyz: tuple[float, float, float], radius: float) -> list[tuple]:
    """Chunk keys whose centre lies inside ``radius`` metres of ``xyz``."""
    radius2 = radius * radius
    cell = world.world_to_cell(xyz)
    # Keep the chunk underfoot and the one outside it. Buried chunks farther
    # below the feet stay unmeshed until the player digs down to them.
    if cell is None:
        floor_d = world.sea_level
    else:
        floor_d = cell[3] - 1
    cs = world.chunk_size
    found: list[tuple[float, tuple]] = []
    for key in world.iter_chunk_keys():
        _face, _cu, _cv, cd = key
        if cd * cs + cs - 1 < floor_d:
            continue
        center = chunk_center(world, key)
        delta = sub(center, xyz)
        dist2 = delta[0] * delta[0] + delta[1] * delta[1] + delta[2] * delta[2]
        if dist2 <= radius2:
            found.append((dist2, key))
    found.sort()
    return [key for _dist, key in found]


class ChunkStreamer:
    def __init__(self, world, tile_of: dict, tiles_x: int, tiles_y: int, lamp_tile: int, background: bool = True) -> None:
        self.world = world
        self.tile_of = tile_of
        self.tiles_x = tiles_x
        self.tiles_y = tiles_y
        self.lamp_tile = lamp_tile
        self.cache: dict[tuple, tuple] = {}
        self.dirty: set[tuple] = set()
        self._queue: queue.Queue = queue.Queue()
        self.ready: queue.Queue = queue.Queue()
        self._enqueued: set[tuple] = set()
        self._stop = False
        self._thread = threading.Thread(target=self._loop, name="magnum-mesh", daemon=True)
        if background:
            self._thread.start()

    def close(self) -> None:
        self._stop = True

    def _loop(self) -> None:
        while not self._stop:
            try:
                key = self._queue.get(timeout=0.15)
            except queue.Empty:
                continue
            self._enqueued.discard(key)
            if key in self.cache and key not in self.dirty:
                self.ready.put(key)
                continue
            mesh = self._build(key)
            self.cache[key] = mesh
            self.dirty.discard(key)
            self._trim()
            self.ready.put(key)

    def _build(self, key: tuple):
        lock = getattr(self.world, "mesh_lock", None)
        if lock is not None:
            with lock:
                return mesh_chunk(self.world, key, self.tile_of, self.tiles_x, self.tiles_y, self.lamp_tile)
        return mesh_chunk(self.world, key, self.tile_of, self.tiles_x, self.tiles_y, self.lamp_tile)

    def _trim(self) -> None:
        extra = len(self.cache) - MESH_CACHE_LIMIT
        if extra <= 0:
            return
        # Drop arbitrary extras; the player will rebuild them if they walk back.
        for key in list(self.cache)[:extra]:
            self.cache.pop(key, None)

    def request(self, key: tuple) -> None:
        if key in self._enqueued:
            return
        if key in self.cache and key not in self.dirty:
            self.ready.put(key)
            return
        self._enqueued.add(key)
        self._queue.put(key)

    def invalidate(self, key: tuple) -> None:
        self.dirty.add(key)
        self.cache.pop(key, None)

    def sync_build(self, keys: list[tuple]) -> None:
        """Build on this thread. Used by screenshots and the benchmark."""
        for key in keys:
            if key in self.cache and key not in self.dirty:
                continue
            self.cache[key] = mesh_chunk(
                self.world, key, self.tile_of, self.tiles_x, self.tiles_y, self.lamp_tile
            )
            self.dirty.discard(key)

    def desired(self, xyz: tuple[float, float, float], radius: float = VIEW_RADIUS) -> list[tuple]:
        return chunks_near(self.world, xyz, radius)

    def too_far(self, xyz: tuple[float, float, float], key: tuple, radius: float = UNLOAD_RADIUS) -> bool:
        center = chunk_center(self.world, key)
        return length(sub(center, xyz)) > radius
