"""Gate truth, wires, clocks, oscillation bound, and compiled clusters."""

from magnum_opus.circuits import AND, CLOCK, JUNCTION, LAMP, NAND, NOT, OR, POWER, SWITCH, WIRE, XOR, CircuitSim, apply_gate, grid_neighbor


def sim():
    return CircuitSim(grid_neighbor)


def P(u, v=0, d=0):
    return (0, u, v, d)


def test_apply_gate_truth_tables():
    pairs = [(0, 0), (0, 1), (1, 0), (1, 1)]
    for a, b in pairs:
        assert apply_gate(AND, [a, b]) == (a & b)
        assert apply_gate(OR, [a, b]) == (a | b)
        assert apply_gate(XOR, [a, b]) == (a ^ b)
        assert apply_gate(NAND, [a, b]) == (0 if a & b else 1)
    assert apply_gate(NOT, [0]) == 1
    assert apply_gate(NOT, [1]) == 0


def test_each_binary_gate_in_a_net():
    # Gate at u=2,v=0 facing +U.
    # Input A is the wire behind it. Input B is the +V neighbour.
    for kind, expect in (
        (AND, lambda a, b: a & b),
        (OR, lambda a, b: a | b),
        (XOR, lambda a, b: a ^ b),
        (NAND, lambda a, b: 0 if a & b else 1),
    ):
        for a in (0, 1):
            for b in (0, 1):
                s = sim()
                s.place(P(0, 0), SWITCH, state=a)
                s.place(P(1, 0), WIRE, facing=0)
                s.place(P(2, 2), SWITCH, state=b)
                s.place(P(2, 1), WIRE, facing=2)
                s.place(P(2, 0), kind, facing=0)
                s.place(P(3, 0), WIRE, facing=0)
                s.place(P(4, 0), LAMP)
                s.rebuild()
                s.settle()
                assert s.lamp_on(P(4, 0)) is bool(expect(a, b)), (kind, a, b, s.lamp_on(P(4, 0)))


def test_not_gate_and_power():
    s = sim()
    s.place(P(0), POWER)
    s.place(P(1), WIRE, facing=0)
    s.place(P(2), NOT, facing=0)
    s.place(P(3), WIRE, facing=0)
    s.place(P(4), LAMP)
    s.rebuild()
    s.settle()
    assert s.lamp_on(P(4)) is False
    s.remove(P(0))
    s.rebuild()
    s.settle()
    # Floating input is 0, so NOT drives 1.
    assert s.lamp_on(P(4)) is True


def test_directional_wires_do_not_short_parallel_runs():
    s = sim()
    s.place(P(0, 0), SWITCH, state=1)
    s.place(P(1, 0), WIRE, facing=0)
    s.place(P(2, 0), LAMP)
    s.place(P(1, 1), WIRE, facing=0)
    s.place(P(2, 1), LAMP)
    s.rebuild()
    s.settle()
    assert s.lamp_on(P(2, 0)) is True
    assert s.lamp_on(P(2, 1)) is False


def test_junction_ties_a_corner():
    s = sim()
    s.place(P(0, 0), POWER)
    s.place(P(1, 0), WIRE, facing=0)
    s.place(P(2, 0), JUNCTION)
    s.place(P(2, 1), WIRE, facing=2)
    s.place(P(2, 2), LAMP)
    s.rebuild()
    s.settle()
    assert s.lamp_on(P(2, 2)) is True


def test_switch_toggle():
    s = sim()
    s.place(P(0), SWITCH, state=0)
    s.place(P(1), WIRE, facing=0)
    s.place(P(2), LAMP)
    s.rebuild()
    s.settle()
    assert s.lamp_on(P(2)) is False
    s.set_switch(P(0), 1)
    assert s.lamp_on(P(2)) is True


def test_clock_toggles():
    s = sim()
    s.place(P(0), CLOCK, period=2)
    s.place(P(1), WIRE, facing=0)
    s.place(P(2), LAMP)
    s.rebuild()
    s.settle()
    first = s.lamp_on(P(2))
    s.tick()
    assert s.lamp_on(P(2)) is first
    s.tick()
    assert s.lamp_on(P(2)) is (not first)


def test_oscillation_is_bounded():
    s = sim()
    s.place(P(1, 1), NOT, facing=0)
    # Output cell (2,1) loops back to input cell (0,1).
    for pos, facing in (
        (P(2, 1), 0),
        (P(2, 2), 0),
        (P(1, 2), 0),
        (P(0, 2), 0),
        (P(0, 1), 2),
    ):
        s.place(pos, JUNCTION if pos in (P(2, 1), P(2, 2), P(0, 2)) else WIRE, facing=facing)
    s.rebuild()
    info = s.settle()
    assert info.events < s.max_events


def test_compiled_chain_matches_event_sim():
    s = sim()
    # XOR with a floating side input is a buffer (xor 0).
    s.place(P(-1), SWITCH, state=1)
    i = 0
    while i < 12:
        s.place(P(i * 2), XOR, facing=0)
        s.place(P(i * 2 + 1), WIRE, facing=0)
        i += 1
    s.place(P(24), LAMP)
    s.rebuild()
    s.settle()
    assert s.lamp_on(P(24)) is True
    installed = s.adapt(budget=1, force=True)
    assert installed >= 1
    assert s.compiled
    assert all(unit.verified for unit in s.compiled)
    assert s.lamp_on(P(24)) is True
    s.set_switch(P(-1), 0)
    assert s.lamp_on(P(24)) is False
    s.set_switch(P(-1), 1)
    assert s.lamp_on(P(24)) is True
