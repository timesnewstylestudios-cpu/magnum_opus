# cython: language_level=3
"""Chunk streaming with a priority queue, a worker pool, and LOD rings.

Full-resolution meshes are requested only inside a short radius, with a
wider unload radius so a chunk is not built and dropped in the same step.
Past that, a cached surface summary is drawn as a greedy heightfield.
Workers pull the lowest score first: near, in front of the look direction,
and along the velocity.
"""

from __future__ import annotations

import heapq
import queue
import threading
from pathlib import Path

from magnum_opus.config import (
    FULL_LOAD_RADIUS,
    FULL_UNLOAD_RADIUS,
    LOD_LOAD_RADIUS,
    LOD_UNLOAD_RADIUS,
    MESH_CACHE_LIMIT,
    MESH_WORKERS,
    UNLOAD_RADIUS,
    VIEW_RADIUS,
)
from magnum_opus.geom import length, sub
from magnum_opus.lod import (
    beyond_horizon,
    edit_stamp,
    lod_level_for,
    mesh_heightfield,
    outside_frustum,
    priority_score,
    read_summary,
    summarize_chunk,
    summary_path,
    write_summary,
)
from magnum_opus.mesher import mesh_chunk


def chunk_center(world, key: tuple) -> tuple[float, float, float]:
    if key and key[0] == "lod":
        _tag, face, cu, cv, _level = key
        cs = world.chunk_size
        u = min(world.face_size - 1, cu * cs + cs // 2)
        v = min(world.face_size - 1, cv * cs + cs // 2)
        d = min(world.depth - 1, world.sea_level)
        return world.cell_center((face, u, v, d))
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
    def __init__(
        self,
        world,
        tile_of: dict,
        tiles_x: int,
        tiles_y: int,
        lamp_tile: int,
        background: bool = True,
        workers: int = MESH_WORKERS,
        cache_dir: str | None = "cache/lod",
    ) -> None:
        self.world = world
        self.tile_of = tile_of
        self.tiles_x = tiles_x
        self.tiles_y = tiles_y
        self.lamp_tile = lamp_tile
        self.cache: dict[tuple, tuple] = {}
        self.summaries: dict[tuple, tuple] = {}
        self.dirty: set[tuple] = set()
        self.ready: queue.Queue = queue.Queue()
        self._enqueued: set[tuple] = set()
        self._heap: list = []
        self._seq = 0
        self._cv = threading.Condition()
        self._stop = False
        self._cache_lock = threading.Lock()
        self.cache_dir = None if cache_dir is None else Path(cache_dir)
        self._threads: list[threading.Thread] = []
        if background:
            count = workers if workers > 0 else 1
            index = 0
            while index < count:
                thread = threading.Thread(target=self._loop, name=f"magnum-mesh-{index}", daemon=True)
                thread.start()
                self._threads.append(thread)
                index += 1

    def close(self) -> None:
        self._stop = True
        with self._cv:
            self._cv.notify_all()

    def _loop(self) -> None:
        while not self._stop:
            with self._cv:
                while not self._heap and not self._stop:
                    self._cv.wait(timeout=0.15)
                if self._stop or not self._heap:
                    continue
                _score, _seq, key = heapq.heappop(self._heap)
                self._enqueued.discard(key)
            if key in self.cache and key not in self.dirty:
                self.ready.put(key)
                continue
            mesh = self._build(key)
            with self._cache_lock:
                self.cache[key] = mesh
                self.dirty.discard(key)
                self._trim()
            self.ready.put(key)

    def _build(self, key: tuple):
        lock = getattr(self.world, "mesh_lock", None)
        if lock is not None:
            with lock:
                return self._build_unlocked(key)
        return self._build_unlocked(key)

    def _build_unlocked(self, key: tuple):
        if key and key[0] == "lod":
            _tag, face, cu, cv, level = key
            mats, heights = self._summary(face, cu, cv)
            return mesh_heightfield(
                self.world,
                face,
                cu,
                cv,
                mats,
                heights,
                int(level),
                self.tile_of,
                self.tiles_x,
                self.tiles_y,
            )
        return mesh_chunk(self.world, key, self.tile_of, self.tiles_x, self.tiles_y, self.lamp_tile)

    def _summary(self, face: int, cu: int, cv: int):
        key = (face, cu, cv)
        found = self.summaries.get(key)
        stamp = edit_stamp(self.world, face, cu, cv)
        if found is not None and found[0] == stamp:
            return found[1], found[2]
        if self.cache_dir is not None:
            path = summary_path(self.cache_dir, self.world, face, cu, cv)
            loaded = read_summary(path, stamp, self.world.chunk_size * self.world.chunk_size)
            if loaded is not None:
                self.summaries[key] = (stamp, loaded[0], loaded[1])
                return loaded
        mats, heights = summarize_chunk(self.world, face, cu, cv)
        self.summaries[key] = (stamp, mats, heights)
        if self.cache_dir is not None:
            write_summary(summary_path(self.cache_dir, self.world, face, cu, cv), stamp, mats, heights)
        return mats, heights

    def drop_summary(self, face: int, cu: int, cv: int) -> None:
        self.summaries.pop((face, cu, cv), None)
        if self.cache_dir is None:
            return
        path = summary_path(self.cache_dir, self.world, face, cu, cv)
        if path.exists():
            path.unlink()

    def _trim(self) -> None:
        extra = len(self.cache) - MESH_CACHE_LIMIT
        if extra <= 0:
            return
        for key in list(self.cache)[:extra]:
            self.cache.pop(key, None)

    def request(self, key: tuple, score: float = 0.0) -> None:
        with self._cv:
            if key in self._enqueued:
                return
            if key in self.cache and key not in self.dirty:
                self.ready.put(key)
                self._cv.notify()
                return
            self._enqueued.add(key)
            heapq.heappush(self._heap, (score, self._seq, key))
            self._seq += 1
            self._cv.notify()

    def invalidate(self, key: tuple) -> None:
        self.dirty.add(key)
        with self._cache_lock:
            self.cache.pop(key, None)
        if key and key[0] == "lod":
            self.drop_summary(key[1], key[2], key[3])

    def sync_build(self, keys: list[tuple]) -> None:
        """Build on this thread. Used by screenshots and the benchmark."""
        for key in keys:
            if key in self.cache and key not in self.dirty:
                continue
            mesh = self._build(key)
            with self._cache_lock:
                self.cache[key] = mesh
                self.dirty.discard(key)

    def desired(self, xyz: tuple[float, float, float], radius: float = VIEW_RADIUS) -> list[tuple]:
        return chunks_near(self.world, xyz, radius)

    def too_far(self, xyz: tuple[float, float, float], key: tuple, radius: float = UNLOAD_RADIUS) -> bool:
        if key and key[0] == "lod":
            return self.should_unload(xyz, key)
        center = chunk_center(self.world, key)
        return length(sub(center, xyz)) > radius

    def should_unload(self, xyz: tuple[float, float, float], key: tuple) -> bool:
        center = chunk_center(self.world, key)
        dist = length(sub(center, xyz))
        if key and key[0] == "lod":
            return dist > LOD_UNLOAD_RADIUS
        return dist > FULL_UNLOAD_RADIUS

    def plan(
        self,
        xyz: tuple[float, float, float],
        forward: tuple[float, float, float] = (0.0, 0.0, 1.0),
        velocity: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> list[tuple]:
        """Full chunks inside the near ring, then LOD keys out to the horizon."""
        jobs: list[tuple[float, tuple]] = []
        for key in chunks_near(self.world, xyz, FULL_LOAD_RADIUS):
            center = chunk_center(self.world, key)
            dist = length(sub(center, xyz))
            if outside_frustum(xyz, center, forward, dist):
                continue
            jobs.append((priority_score(dist, xyz, center, forward, velocity), key))
        cs = self.world.chunk_size
        nu = (self.world.face_size + cs - 1) // cs
        nv = (self.world.face_size + cs - 1) // cs
        face = 0
        while face < self.world.faces:
            cv = 0
            while cv < nv:
                cu = 0
                while cu < nu:
                    u = min(self.world.face_size - 1, cu * cs + cs // 2)
                    v = min(self.world.face_size - 1, cv * cs + cs // 2)
                    d = min(self.world.depth - 1, self.world.sea_level)
                    center = self.world.cell_center((face, u, v, d))
                    dist = length(sub(center, xyz))
                    if FULL_LOAD_RADIUS <= dist <= LOD_LOAD_RADIUS and not beyond_horizon(self.world, xyz, center):
                        if not outside_frustum(xyz, center, forward, dist):
                            level = lod_level_for(dist, FULL_LOAD_RADIUS)
                            # Chunks are 8 wide, so an 8x ring is one quad.
                            if level > cs:
                                level = cs
                            key = ("lod", face, cu, cv, level)
                            jobs.append((priority_score(dist, xyz, center, forward, velocity) + 0.01, key))
                    cu += 1
                cv += 1
            face += 1
        jobs.sort()
        return [key for _score, key in jobs]
