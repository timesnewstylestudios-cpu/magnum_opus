"""The placed latch is the circuit sim. Cutting a wire breaks it."""

from magnum_opus.gate_cpu import lamp_bit, latch_qn, lockstep_latch, set_inputs, stamp_latch
from magnum_opus.materials import AIR
from magnum_opus.world import World


def test_placed_latch_matches_the_equation_until_the_wire_is_cut():
    world = World(mode="flat", seed=1, face_size=32, depth=4, inner_radius=8.0, sea_level=0, mantle_top=0)
    layout = stamp_latch(world, (0, 2, 2, 1))
    assert lockstep_latch(world, layout) == []
    # en=1, d=1, q=0 should light the lamp through the bus wire.
    set_inputs(world, layout, q=0, d=1, en=1)
    assert lamp_bit(world, layout) == latch_qn(0, 1, 1) == 1
    world.set_block(layout["bus5"], AIR)
    set_inputs(world, layout, q=0, d=1, en=1)
    assert lamp_bit(world, layout) == 0
