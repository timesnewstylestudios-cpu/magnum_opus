"""The in-game ripple adder, including the compiled-sim path."""

from magnum_opus.adder import adder_bounds, instantiate, read_sum, set_inputs
from magnum_opus.circuits import CircuitSim, grid_neighbor


def _check(bits: int, compile_budget: int | None) -> None:
    sim = CircuitSim(grid_neighbor)
    names = instantiate(sim, (0, 0, 0, 4), bits=bits)
    if compile_budget is not None:
        sim.adapt(budget=compile_budget, force=True)
        assert sim.compiled
        assert all(unit.verified for unit in sim.compiled)
    a = 0
    while a < (1 << bits):
        b = 0
        while b < (1 << bits):
            for cin in (0, 1):
                set_inputs(sim, names, bits, a, b, cin)
                got, cout = read_sum(sim, names, bits)
                expected = a + b + cin
                assert got == expected & ((1 << bits) - 1)
                assert cout == (1 if expected >> bits else 0)
            b += 1
        a += 1


def test_one_bit_adder_all_inputs():
    _check(1, None)


def test_four_bit_adder_all_inputs():
    _check(4, None)


def test_four_bit_adder_still_adds_when_compiled():
    _check(4, 1)


def test_bounds_fit_a_route():
    width, height = adder_bounds(4)
    assert width > 0 and height > 0


def test_globe_stamp_adds():
    """The same blocks, written into the planet, still add."""
    from magnum_opus.adder import find_stamp_origin, stamp_world
    from magnum_opus.world import World

    world = World(seed=2)
    origin = find_stamp_origin(world, bits=4)
    names = stamp_world(world, origin, bits=4)
    assert len(world.circuit.gate_out) == 20
    sim = world.circuit
    for a, b, cin in ((0, 0, 0), (1, 2, 0), (7, 9, 1), (15, 15, 1), (8, 8, 0)):
        sim.set_switch(names["Cin"], cin, settle=False)
        bit = 0
        while bit < 4:
            sim.set_switch(names[f"A{bit}"], (a >> bit) & 1, settle=False)
            sim.set_switch(names[f"B{bit}"], (b >> bit) & 1, settle=False)
            bit += 1
        sim.net_cache.clear()
        sim._settled = False
        sim.settle()
        total = 0
        bit = 0
        while bit < 4:
            if sim.lamp_on(names[f"S{bit}"]):
                total |= 1 << bit
            bit += 1
        cout = 1 if sim.lamp_on(names["C3"]) else 0
        expected = a + b + cin
        assert total == expected & 15
        assert cout == (1 if expected >= 16 else 0)
