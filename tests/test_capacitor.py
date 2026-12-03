"""A capacitor is open at DC, and with a resistor it clocks the CPU."""

import math

from magnum_opus.analog import (
    DEFAULT_CAP_FARAD,
    advance_relaxation,
    rc_half_period,
)
from magnum_opus.materials import BATTERY, CAPACITOR, CLOCK, COPPER, LAMP, RESISTOR, TERMINAL, WIRE
from magnum_opus.terminal import TerminalSession
from magnum_opus.world import World


def test_half_period_from_zero_and_the_steady_orbit():
    r_ohm = 1000.0
    farad = 1.0e-6
    first = rc_half_period(r_ohm, farad, 0.0, 4.0, 5.0)
    steady = rc_half_period(r_ohm, farad, 1.0, 4.0, 5.0)
    assert abs(first - r_ohm * farad * math.log(5.0)) < 1.0e-12
    assert abs(steady - r_ohm * farad * math.log(4.0)) < 1.0e-12

    volts, charging, edges = advance_relaxation(0.0, True, r_ohm, farad, first * 0.5)
    assert charging is True and edges == 0 and 0.0 < volts < 4.0

    volts, charging, edges = advance_relaxation(0.0, True, r_ohm, farad, first)
    assert charging is False and edges == 0 and abs(volts - 4.0) < 1.0e-6

    down = rc_half_period(r_ohm, farad, 4.0, 1.0, 0.0)
    volts, charging, edges = advance_relaxation(0.0, True, r_ohm, farad, first + down)
    assert charging is True and edges == 1 and abs(volts - 1.0) < 1.0e-6

    # Ten steady periods after that point. One rising edge each.
    period = steady + down
    volts, charging, edges = advance_relaxation(volts, charging, r_ohm, farad, period * 10.0)
    assert edges == 10
    assert charging is True and abs(volts - 1.0) < 1.0e-4


def test_capacitor_does_not_conduct_at_dc():
    world = World(seed=1, mode="flat", face_size=16, depth=4, sea_level=0, mantle_top=0)
    d = 2
    # Battery, copper, 100 ohm, copper. Then a capacitor hanging off the high node.
    world.set_block((0, 0, 0, d), COPPER, sync=False)
    world.set_block((0, 1, 0, d), BATTERY, facing=0, sync=False)
    world.set_block((0, 2, 0, d), COPPER, sync=False)
    world.set_block((0, 3, 0, d), RESISTOR, facing=0, sync=False)
    world.set_block((0, 4, 0, d), COPPER, sync=False)
    world.device_data[(0, 3, 0, d)] = {"ohms": 100.0}
    # Return path.
    for v in (1, 2):
        world.set_block((0, 4, v, d), COPPER, sync=False)
        world.set_block((0, 0, v, d), COPPER, sync=False)
    world.set_block((0, 1, 2, d), COPPER, sync=False)
    world.set_block((0, 2, 2, d), COPPER, sync=False)
    world.set_block((0, 3, 2, d), COPPER, sync=False)
    world.resync_circuit()
    before = world.analog.voltage[(0, 2, 0, d)]
    amps = world.analog.current[(0, 3, 0, d)]
    world.set_block((0, 2, 1, d), CAPACITOR, facing=2)
    world.resync_circuit()
    assert (0, 2, 1, d) not in world.analog.claimed
    assert abs(world.analog.voltage[(0, 2, 0, d)] - before) < 1.0e-6
    assert abs(world.analog.current[(0, 3, 0, d)] - amps) < 1.0e-9


def test_relaxation_clock_steps_the_terminal():
    world = World(seed=2, mode="flat", face_size=16, depth=4, sea_level=0, mantle_top=0)
    d = 2
    resistor = (0, 1, 1, d)
    cap = (0, 2, 1, d)
    wire = (0, 3, 1, d)
    lamp = (0, 4, 1, d)
    terminal = (0, 3, 2, d)
    world.set_block(resistor, RESISTOR, facing=0)
    world.set_block(cap, CAPACITOR, facing=1)
    world.set_block(wire, WIRE, facing=0)
    world.set_block(lamp, LAMP)
    world.set_block(terminal, TERMINAL)
    assert world.device_data[cap]["farad"] == DEFAULT_CAP_FARAD
    assert world.circuit.components[cap].kind == "clock"
    assert world.circuit.components[cap].period == 10**9
    # Charging from the start, so the lamp is already high. The digital clock
    # block is a different part and is not what is toggling.
    assert world.lamp_lit(lamp) is True

    session = TerminalSession()
    session.source = "LDI 7\nHLT\n"
    assert session.assemble_and_load()
    assert session.machine().a == 0
    # First charge from 0 V to 4 V is RC ln 5, then the discharge to 1 V is
    # RC ln 4, and that second flip is the rising edge.
    r_ohm = 1000.0
    farad = DEFAULT_CAP_FARAD
    first = rc_half_period(r_ohm, farad, 0.0, 4.0, 5.0)
    down = rc_half_period(r_ohm, farad, 4.0, 1.0, 0.0)
    edges = world.tick_rc(first + down)
    assert edges == 1
    assert world.rc_edges_for(terminal) == 1
    assert world.lamp_lit(lamp) is True
    session.step_once(world, terminal)
    assert session.machine().a == 7

    # The plain clock block still uses its own period. One tick must not flip it.
    clock = (0, 8, 1, d)
    world.set_block(clock, CLOCK)
    state = world.circuit.components[clock].state
    world.circuit.tick()
    assert world.circuit.components[clock].state == state
