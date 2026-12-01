"""Terminal session, port wiring, and the nibble of ADD the gates already build."""

from magnum_opus.adder import instantiate, read_sum, set_inputs
from magnum_opus.circuits import CircuitSim, grid_neighbor
from magnum_opus.cpu import CPU, assemble
from magnum_opus.materials import LAMP, SWITCH, TERMINAL
from magnum_opus.programs import ADD_TWO_SWITCHES, COUNTER_TO_LAMPS
from magnum_opus.terminal import TerminalSession
from magnum_opus.world import World


def _tiny():
    return World(seed=1, mode="flat", face_size=8, depth=4, sea_level=1, mantle_top=0)


def test_counter_toggles_the_output_lamp():
    world = _tiny()
    term = (0, 3, 3, 2)
    lamp = (0, 4, 3, 2)  # +U, port 0
    world.set_block(term, TERMINAL)
    world.set_block(lamp, LAMP)
    session = TerminalSession(COUNTER_TO_LAMPS)
    assert session.assemble_and_load()
    seen = set()
    # A slice is shorter than the whole loop, so several slices walk through OUT 0 and OUT 1.
    n = 0
    while n < 8:
        session.run_slice(world, term, steps=6)
        seen.add(world.lamp_lit(lamp))
        n += 1
    assert True in seen
    assert False in seen


def test_add_two_switch_inputs():
    world = _tiny()
    term = (0, 3, 3, 2)
    switch_a = (0, 4, 3, 2)  # +U = IN 0
    switch_b = (0, 2, 3, 2)  # -U = IN 1
    lamp = (0, 3, 4, 2)  # +V = OUT 2
    world.set_block(term, TERMINAL)
    world.set_block(switch_a, SWITCH, state=1)
    world.set_block(switch_b, SWITCH, state=1)
    world.set_block(lamp, LAMP)
    session = TerminalSession(ADD_TWO_SWITCHES)
    assert session.assemble_and_load()
    session.run_slice(world, term, steps=20)
    assert session.cpu.halted
    assert session.cpu.a == 2
    assert world.lamp_lit(lamp) is True

    world.set_block(switch_a, SWITCH, state=0)
    world.set_block(switch_b, SWITCH, state=0)
    session.reset_cpu()
    session.assemble_and_load()
    session.run_slice(world, term, steps=20)
    assert session.cpu.a == 0
    assert world.lamp_lit(lamp) is False


def test_editor_roundtrip_and_error():
    session = TerminalSession("LDI 1\nHLT\n")
    session.cursor = 0
    session.insert("; hi\n")
    assert session.source.startswith("; hi")
    session.backspace()
    assert session.assemble_and_load()
    session.source = "NOPE 1\n"
    assert session.assemble_and_load() is False
    assert "unknown" in session.message


def test_mom8_nibble_matches_the_gate_adder():
    """The ALU's low nibble is the ripple adder. The rest of the CPU stays emulated."""
    sim = CircuitSim(grid_neighbor)
    names = instantiate(sim, (0, 0, 0, 0), bits=4)
    a = 0
    while a < 16:
        b = 0
        while b < 16:
            set_inputs(sim, names, 4, a, b, 0)
            total, cout = read_sum(sim, names, 4)
            cpu = CPU()
            cpu.load(assemble(f"LDI {a}\nSTA 16\nLDI {b}\nADD 16\nHLT\n"))
            cpu.run()
            assert cpu.a == a + b
            assert (cpu.a & 15) == total
            # The gate adder's cout is the carry out of this nibble, which a
            # gate-level ALU would pass into the high nibble. MOM-8's C flag
            # is the carry out of the full 8-bit add, so it stays 0 here.
            assert cout == (1 if cpu.a >= 16 else 0)
            b += 1
        a += 1
