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
import math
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
from magnum_opus.geom import add, cross, length, mul, normalize, sub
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


def _column_chunks(world, face: int, cu: int, cv: int, xyz, radius2: float, floor_d: int, found: dict) -> None:
    cs = world.chunk_size
    nu = (world.face_size + cs - 1) // cs
    if cu < 0 or cv < 0 or cu >= nu or cv >= nu or face < 0 or face >= world.faces:
        return
    nd = (world.depth + cs - 1) // cs
    cd = 0
    while cd < nd:
        if cd * cs + cs - 1 >= floor_d:
            key = (face, cu, cv, cd)
            if key not in found:
                center = chunk_center(world, key)
                delta = sub(center, xyz)
                dist2 = delta[0] * delta[0] + delta[1] * delta[1] + delta[2] * delta[2]
                if dist2 <= radius2:
                    found[key] = dist2
        cd += 1


def chunks_near(world, xyz: tuple[float, float, float], radius: float) -> list[tuple]:
    """Chunk keys whose centre lies inside ``radius`` metres of ``xyz``.

    The search is a tangent disk pulled onto the shell, plus the neighbouring
    column of each hit. It does not walk every chunk on the planet.
    """
    radius2 = radius * radius
    cell = world.world_to_cell(xyz)
    floor_d = world.sea_level if cell is None else cell[3] - 1
    found: dict = {}
    cs = world.chunk_size
    step = float(cs) if cs > 1 else 1.0
    if world.mode == "globe":
        up = normalize(xyz) if length(xyz) > 1.0e-6 else (0.0, 1.0, 0.0)
        helper = (1.0, 0.0, 0.0) if abs(up[0]) < 0.8 else (0.0, 1.0, 0.0)
        right = normalize(cross(up, helper))
        forward = normalize(cross(right, up))
        surface = world.inner_radius + (world.sea_level + 0.5) * world.block_size
        y = -radius
        while y <= radius + 0.01:
            x = -radius
            while x <= radius + 0.01:
                if x * x + y * y <= radius2:
                    point = add(xyz, add(mul(right, x), mul(forward, y)))
                    point = mul(normalize(point), surface)
                    hit = world.world_to_cell(point)
                    if hit is not None:
                        face, u, v, _d = hit
                        _column_chunks(world, face, u // cs, v // cs, xyz, radius2, floor_d, found)
                x += step
            y += step
    else:
        # Flat: the same disk in the XZ plane.
        y = -radius
        while y <= radius + 0.01:
            x = -radius
            while x <= radius + 0.01:
                if x * x + y * y <= radius2:
                    point = (xyz[0] + x, xyz[1], xyz[2] + y)
                    hit = world.world_to_cell(point)
                    if hit is not None:
                        face, u, v, _d = hit
                        _column_chunks(world, face, u // cs, v // cs, xyz, radius2, floor_d, found)
                x += step
            y += step
    # One ring of neighbours, so a chunk the disk stepped over is still found.
    seeds = list(found)
    for face, cu, cv, _cd in seeds:
        for du in (-1, 0, 1):
            for dv in (-1, 0, 1):
                _column_chunks(world, face, cu + du, cv + dv, xyz, radius2, floor_d, found)
    ordered = sorted(found.items(), key=lambda item: item[1])
    return [key for key, _dist in ordered]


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
        # Defaults match config.py. The settings screen replaces them together.
        self.full_load = FULL_LOAD_RADIUS
        self.full_unload = FULL_UNLOAD_RADIUS
        self.lod_load = LOD_LOAD_RADIUS
        self.lod_unload = LOD_UNLOAD_RADIUS
        self.view_radius = VIEW_RADIUS
        self.unload_radius = UNLOAD_RADIUS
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

    def apply_radii(self, radii: dict) -> None:
        self.lod_load = float(radii["lod_load"])
        self.lod_unload = float(radii["lod_unload"])
        self.full_load = float(radii["full_load"])
        self.full_unload = float(radii["full_unload"])
        self.view_radius = float(radii["view"])
        self.unload_radius = float(radii["unload"])

    def desired(self, xyz: tuple[float, float, float], radius: float | None = None) -> list[tuple]:
        if radius is None:
            radius = self.view_radius
        return chunks_near(self.world, xyz, radius)

    def too_far(self, xyz: tuple[float, float, float], key: tuple, radius: float | None = None) -> bool:
        if key and key[0] == "lod":
            return self.should_unload(xyz, key)
        if radius is None:
            radius = self.unload_radius
        center = chunk_center(self.world, key)
        return length(sub(center, xyz)) > radius

    def should_unload(self, xyz: tuple[float, float, float], key: tuple) -> bool:
        center = chunk_center(self.world, key)
        dist = length(sub(center, xyz))
        if key and key[0] == "lod":
            return dist > self.lod_unload
        return dist > self.full_unload

    def plan(
        self,
        xyz: tuple[float, float, float],
        forward: tuple[float, float, float] = (0.0, 0.0, 1.0),
        velocity: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> list[tuple]:
        """Far LOD first, so the limb appears before the full-resolution ring.

        Full chunks stay inside the near ring and are requested after the
        summaries. The search radius is the LOD ring, not the whole planet.
        """
        full: list[tuple[float, tuple]] = []
        far: list[tuple[float, tuple]] = []
        seen_columns: set[tuple] = set()
        reach = self.lod_load
        if self.world.mode == "globe":
            surface = self.world.inner_radius + (self.world.sea_level + 1) * self.world.block_size
            height = length(xyz) - surface
            if height > 2.0:
                # The geometric horizon moves out as you climb. Cap it so a
                # frame does not try to summarise a hemisphere.
                horizon = math.sqrt(max(0.0, 2.0 * surface * height + height * height))
                reach = min(600.0, max(self.lod_load, horizon * 1.05))
        for key in chunks_near(self.world, xyz, reach):
            center = chunk_center(self.world, key)
            dist = length(sub(center, xyz))
            if outside_frustum(xyz, center, forward, dist):
                continue
            if beyond_horizon(self.world, xyz, center):
                continue
            score = priority_score(dist, xyz, center, forward, velocity)
            if dist < self.full_load:
                full.append((score, key))
            face, cu, cv, _cd = key
            column = (face, cu, cv)
            if column in seen_columns:
                continue
            seen_columns.add(column)
            if dist < self.full_load:
                # The near ring is full resolution. A summary would z-fight it.
                continue
            level = lod_level_for(dist, self.full_load)
            cs = self.world.chunk_size
            if level > cs:
                level = cs
            far.append((dist, ("lod", face, cu, cv, level)))
        # Farther summaries first, then the nearest full chunks.
        far.sort(reverse=True)
        full.sort()
        return [key for _score, key in far] + [key for _score, key in full]
