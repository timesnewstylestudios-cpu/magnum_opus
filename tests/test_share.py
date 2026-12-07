"""A world file and a circuit file each round-trip as one blob."""

from magnum_opus.materials import LAMP, STONE, SWITCH, WIRE
from magnum_opus.share import export_circuit, export_world, import_circuit, import_world
from magnum_opus.world import World


def test_world_file_keeps_the_seed_and_an_edit():
    world = World(seed=99, mode="flat", face_size=16, depth=4, inner_radius=4.0, sea_level=0, mantle_top=0)
    world.set_block((0, 3, 3, 2), STONE, sync=False)
    blob = export_world(world, {"note": "one file"})
    assert blob[:4] == b"MOP1"
    loaded, player = import_world(blob)
    assert loaded.seed == 99
    assert loaded.get((0, 3, 3, 2)) == STONE
    assert player["note"] == "one file"


def test_circuit_file_stamps_onto_another_world():
    src = World(mode="flat", seed=1, face_size=16, depth=4, inner_radius=4.0, sea_level=0, mantle_top=0)
    origin = (0, 2, 2, 1)
    wire = src.step(origin, 0)
    lamp = src.step(wire, 0)
    src.set_block(origin, SWITCH, facing=0, state=1, sync=False)
    src.set_block(wire, WIRE, facing=0, sync=False)
    src.set_block(lamp, LAMP, sync=False)
    blob = export_circuit(src, origin, du=4, dv=1, dd=1)
    assert blob[:4] == b"CIR1"
    dst = World(mode="flat", seed=2, face_size=16, depth=4, inner_radius=4.0, sea_level=0, mantle_top=0)
    there = (0, 8, 2, 1)
    assert import_circuit(dst, there, blob) == 3
    assert dst.get(there) == SWITCH
    moved = dst.step(dst.step(there, 0), 0)
    assert dst.get(moved) == LAMP
