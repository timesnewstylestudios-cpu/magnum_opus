"""Time the mesher and the solvers, and say whether a Cython extension is loaded.

    python -m magnum_opus.bench_accel

Extensions are off unless you have built them with ``setup_cython.py``. This
module never builds them. The same functions run either way. Compare a run
before the build with a run after it. Delete the ``.so`` files to go back.
"""

from __future__ import annotations

import time

from magnum_opus.analog import add_source, solve_dc
from magnum_opus.circuits import XOR, CircuitSim, WIRE, grid_neighbor
from magnum_opus.mesher import mesh_chunk
from magnum_opus.textures import TILES_X, TILES_Y, build_atlas
from magnum_opus.world import World


def _extension(module) -> str:
    path = getattr(module, "__file__", "") or ""
    if path.endswith(".so") or ".cpython-" in path and path.endswith(".so"):
        return "cython"
    return "python"


def _best(fn, repeats: int = 3) -> float:
    best = 1.0e9
    n = 0
    while n < repeats:
        started = time.perf_counter()
        fn()
        best = min(best, time.perf_counter() - started)
        n += 1
    return best


def mesh_once() -> None:
    world = World(seed=1337, face_size=32, depth=16, inner_radius=8.0, sea_level=8, mantle_top=1)
    _w, _h, _rgba, tile_of, lamp = build_atlas()
    for key in world.iter_chunk_keys():
        mesh_chunk(world, key, tile_of, TILES_X, TILES_Y, lamp)


def solve_once() -> None:
    edges = []
    injections = []
    node = 0
    while node < 19:
        edges.append((node, node + 1, 100.0))
        node += 1
    add_source(edges, injections, 19, 0, 5.0, 1.0)
    n = 0
    while n < 2000:
        solve_dc(20, edges, injections, ground=0)
        n += 1


def gates_once() -> None:
    sim = CircuitSim(grid_neighbor)
    sim.place((0, 0, 0, 0), "switch", state=1)
    index = 0
    while index < 80:
        sim.place((0, index * 2 + 1, 0, 0), WIRE, facing=0)
        sim.place((0, index * 2 + 2, 0, 0), XOR, facing=0)
        index += 1
    sim.rebuild()
    n = 0
    while n < 40:
        sim.settle()
        n += 1


def main() -> None:
    import magnum_opus.analog as analog
    import magnum_opus.circuits as circuits
    import magnum_opus.mesher as mesher

    print(f"mesher   {_extension(mesher):7}  {mesher.__file__}")
    print(f"analog   {_extension(analog):7}  {analog.__file__}")
    print(f"circuits {_extension(circuits):7}  {circuits.__file__}")
    print(f"mesh face 32, all chunks     {_best(mesh_once):.3f}s")
    print(f"dc ladder 20 nodes x2000     {_best(solve_once):.3f}s")
    print(f"xor chain settle x40         {_best(gates_once):.3f}s")


if __name__ == "__main__":
    main()
