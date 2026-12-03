"""Ohm's law, series/parallel networks, copper versus iron, transistor NAND."""

from magnum_opus.analog import (
    BATTERY_RINT,
    BATTERY_VOLT,
    add_source,
    channel_ohms,
    choose_analog_mode,
    material_trace_ohm,
    rc_half_period,
    run_rc_clock,
    solve_dc,
    solve_mosfets,
    step_rc,
    trace_resistance,
)
from magnum_opus.materials import COPPER, IRON


def _current(volts, a, b, ohms):
    return (volts[a] - volts[b]) / ohms


def test_ohms_law():
    # 10 V across 10 ohm. Ground is node 0, load node is 1.
    edges = []
    injections = []
    add_source(edges, injections, 1, 0, 10.0, 0.001)
    edges.append((1, 0, 10.0))
    volts = solve_dc(2, edges, injections, ground=0)
    amps = _current(volts, 1, 0, 10.0)
    assert abs(amps - 1.0) < 0.02
    assert abs(volts[1] - 10.0) < 0.05
    power = amps * amps * 10.0
    assert abs(power - 10.0) < 0.5


def test_series_and_parallel():
    # Two 10 ohm in series between node 2 and ground, mid node 1. Source 10 V.
    edges = [(2, 1, 10.0), (1, 0, 10.0)]
    injections = []
    add_source(edges, injections, 2, 0, 10.0, 0.001)
    volts = solve_dc(3, edges, injections, ground=0)
    amps = _current(volts, 2, 1, 10.0)
    assert abs(amps - 0.5) < 0.02
    assert abs(volts[1] - 5.0) < 0.1

    # Two 10 ohm in parallel from node 1 to ground. Equivalent 5 ohm. Source 10 V.
    edges = [(1, 0, 10.0), (1, 0, 10.0)]
    injections = []
    add_source(edges, injections, 1, 0, 10.0, 0.001)
    volts = solve_dc(2, edges, injections, ground=0)
    # Total current leaves node 1 through both resistors.
    total = _current(volts, 1, 0, 10.0) + _current(volts, 1, 0, 10.0)
    assert abs(total - 2.0) < 0.05


def test_copper_beats_iron():
    r_cu = material_trace_ohm(COPPER)
    r_fe = material_trace_ohm(IRON)
    assert r_cu < r_fe
    # Ten metres of trace plus a 100 ohm load, 5 V source.
    def current_for(trace):
        edges = [(1, 0, trace * 10.0 + 100.0)]
        injections = []
        add_source(edges, injections, 1, 0, 5.0, 0.01)
        volts = solve_dc(2, edges, injections, ground=0)
        return _current(volts, 1, 0, trace * 10.0 + 100.0)

    assert current_for(r_cu) > current_for(r_fe) * 1.2
    # The ratio of the trace resistances matches the handbook resistivities.
    assert abs((r_fe / r_cu) - (9.7e-8 / 1.68e-8)) < 0.05


def test_relaxation_matches_mna_on_a_divider():
    edges = [(2, 1, 10.0), (1, 0, 10.0)]
    injections = []
    add_source(edges, injections, 2, 0, 10.0, 0.001)
    exact = solve_dc(3, edges, injections, 0, mode="mna")
    relaxed = solve_dc(3, edges, injections, 0, mode="relax")
    assert abs(exact[1] - relaxed[1]) < 0.05
    assert choose_analog_mode(0) == "boolean"
    assert choose_analog_mode(8) == "mna"
    assert choose_analog_mode(100) == "relax"


def test_nmos_nand():
    """Resistor-transistor NAND: two NMOS in series, pull-up to 5 V.

    Nodes: 0 ground, 1 Vdd, 2 output, 3 mid, 4 gate A, 5 gate B.
    """
    def run(a_high: bool, b_high: bool) -> float:
        edges = [(1, 2, 1000.0)]
        injections = []
        add_source(edges, injections, 1, 0, 5.0, 0.05)
        # Stiff gate sources.
        add_source(edges, injections, 4, 0, 5.0 if a_high else 0.0, 1.0)
        add_source(edges, injections, 5, 0, 5.0 if b_high else 0.0, 1.0)
        mos = [
            {"source": 3, "drain": 2, "gate": 4, "kind": "n", "vth": 1.0, "r_on": 50.0, "r_off": 1.0e7},
            {"source": 0, "drain": 3, "gate": 5, "kind": "n", "vth": 1.0, "r_on": 50.0, "r_off": 1.0e7},
        ]
        volts, _channels = solve_mosfets(6, edges, injections, mos, ground=0)
        return volts[2]

    # NAND is low only when both inputs are high.
    assert run(False, False) > 4.0
    assert run(True, False) > 4.0
    assert run(False, True) > 4.0
    assert run(True, True) < 1.0


def test_square_law_quadruples_conductance_when_overdrive_doubles():
    # vth = 1. R at 2 V overdrive should be 4x R at 4 V overdrive.
    low = channel_ohms(3.0, 1.0, 50.0, 1.0e7)
    high = channel_ohms(5.0, 1.0, 50.0, 1.0e7)
    assert high < low
    assert abs((low / high) - 4.0) < 0.05
    assert channel_ohms(0.5, 1.0, 50.0, 1.0e7) == 1.0e7


def test_rc_step_is_one_time_constant():
    # After RC seconds aimed at 10 V from 0, the node is at about 6.32 V.
    got = step_rc(0.0, 10.0, 1000.0, 1.0e-3, 1.0)
    assert abs(got - 10.0 * (1.0 - 2.718281828 ** -1.0)) < 0.05


def test_rc_clock_period_matches_the_exponential():
    r_ohm = 1000.0
    c_farad = 1.0e-6
    half = rc_half_period(r_ohm, c_farad, 1.0, 4.0, 5.0)
    # Discharge from 4 V toward 0 V, stopping at 1 V, is the same RC ln 4.
    period = 2.0 * half
    dt = period / 40.0
    steps = int(period / dt * 8)
    _samples, flips = run_rc_clock(r_ohm, c_farad, dt, steps)
    assert len(flips) >= 6
    gaps = []
    index = 1
    while index < len(flips):
        gaps.append(flips[index] - flips[index - 1])
        index += 1
    mean = sum(gaps) / len(gaps)
    assert abs(mean - half) / half < 0.15


def test_world_battery_drives_a_resistor():
    """A placed battery and resistor form a loop the probe can read."""
    from magnum_opus.analog import BATTERY_VOLT
    from magnum_opus.materials import BATTERY, COPPER, RESISTOR
    from magnum_opus.world import World

    world = World(seed=1, mode="flat", face_size=8, depth=4, sea_level=1, mantle_top=0)
    # u: 0 wire, 1 battery facing +U, 2 wire, 3 resistor facing +U, 4 wire.
    # v=1 is the copper return to the negative terminal.
    d = 2
    cells = [
        (0, 0, COPPER, 0),
        (1, 0, BATTERY, 0),
        (2, 0, COPPER, 0),
        (3, 0, RESISTOR, 0),
        (4, 0, COPPER, 0),
        (4, 1, COPPER, 0),
        (4, 2, COPPER, 0),
        (3, 2, COPPER, 0),
        (2, 2, COPPER, 0),
        (1, 2, COPPER, 0),
        (0, 2, COPPER, 0),
        (0, 1, COPPER, 0),
    ]
    for u, v, mat, facing in cells:
        world.set_block((0, u, v, d), mat, facing=facing, sync=False)
    world.device_data[(0, 3, 0, d)] = {"ohms": 100.0}
    world.resync_circuit()
    assert world.sim_level in ("mna", "relax")
    amps = world.analog.current.get((0, 3, 0, d), 0.0)
    # 1.5 V across 100 ohm plus a few ohms of copper and the cell's internal resistance.
    assert 0.01 < amps < 0.02
    assert amps < BATTERY_VOLT / 100.0


def test_trace_resistance_scales_with_rho():
    assert abs(trace_resistance(1.68e-8) - 1.68) < 1e-9
    assert trace_resistance(2.0) == trace_resistance(1.0) * 2
