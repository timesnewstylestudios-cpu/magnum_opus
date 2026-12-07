# cython: language_level=3
"""DC circuits from the material table.

A conductor block is a 1 m trace of cross-section ``TRACE_AREA_M2`` (0.01 mm²),
so resistance is ``R = ρ L / A`` and copper is lower resistance than iron by
the real resistivity ratio. A 1 m² cube would be milliohms and would hide
every resistor. The trace area is the modeling choice; the resistivities are
the handbook values on the materials.

The solver is nodal. Voltage sources are Norton equivalents (a series internal
resistance plus a current injection). One node is ground. A tiny leak to
ground keeps a floating island from making the matrix singular.

Small networks use Gaussian elimination. Larger ones use Gauss-Seidel. A MOSFET
channel is a square-law resistance: off below threshold, and otherwise
proportional to 1/(Vgs - Vth)^2, matched to R_on at 4 V of overdrive. A
separate RC step integrates capacitors; a relaxation loop of that step is an
RC clock. Boolean gates stay on the event-driven path. ``docs/analog.md``
describes how the world picks.
"""

from __future__ import annotations

import math

from magnum_opus import materials as M
from magnum_opus.circuits import OPPOSITE, side_dir
from magnum_opus.config import ANALOG_MNA_LIMIT, TRACE_AREA_M2

LEAK_S = 1.0e-8
V_LOGIC = 2.5
VDD = 5.0
GATE_DRIVE_OHM = 100.0
LAMP_OHM = 220.0
BATTERY_VOLT = 1.5
BATTERY_RINT = 0.5
NMOS_VTH = 1.0
PMOS_VTH = 1.0
NMOS_RON = 50.0
NMOS_ROFF = 1.0e7
# Overdrive at which the square-law channel equals R_on. Id ∝ (Vgs - Vth)^2,
# so the equivalent resistance scales as 1 / overdrive^2.
NMOS_RON_OVERDRIVE = 4.0
DEFAULT_RESISTOR_OHM = 1000.0
# A marked 330 µF electrolytic, not the capacitance of the 1 m voxel.
# ε0 * 1 m² / 1 m is about 8.85 pF, which finishes inside one sim tick.
DEFAULT_CAP_FARAD = 330.0e-6
RC_V_LOW = 1.0
RC_V_HIGH = 4.0
RC_V_SUPPLY = 5.0


def trace_resistance(resistivity_ohm_m: float, length_m: float = 1.0, area_m2: float = TRACE_AREA_M2) -> float:
    """R = ρ L / A for the modeled trace."""
    if area_m2 <= 0.0 or length_m <= 0.0:
        return 1.0e12
    return resistivity_ohm_m * length_m / area_m2


def material_trace_ohm(mat_id: int) -> float:
    mat = M.get_material(mat_id)
    if mat_id == M.LAMP:
        return LAMP_OHM
    return trace_resistance(mat.resistivity_ohm_m)


def choose_analog_mode(node_count: int) -> str:
    """``boolean`` when there is nothing analog, else ``mna`` or ``relax``."""
    if node_count <= 0:
        return "boolean"
    if node_count <= ANALOG_MNA_LIMIT:
        return "mna"
    return "relax"


def channel_ohms(drive: float, vth: float, r_on: float, r_off: float) -> float:
    """Square-law channel resistance.

    ``drive`` is Vgs for an NMOS and Vsg for a PMOS. Below threshold the
    channel is ``r_off``. Above it, Id scales with overdrive squared, so

        R = R_on * (V_ref / overdrive)^2

    with ``V_ref`` = ``NMOS_RON_OVERDRIVE``. The result is clamped to
    ``[r_on / 4, r_off]`` so a huge overdrive cannot short the node.
    """
    if r_on <= 0.0:
        r_on = NMOS_RON
    if r_off < r_on:
        r_off = r_on
    overdrive = drive - vth
    if overdrive <= 1.0e-6:
        return r_off
    ref = NMOS_RON_OVERDRIVE
    ohms = r_on * (ref * ref) / (overdrive * overdrive)
    if ohms > r_off:
        return r_off
    floor = r_on * 0.25
    if ohms < floor:
        return floor
    return ohms


def step_rc(volts: float, target: float, r_ohm: float, c_farad: float, dt: float) -> float:
    """Exact step of a series RC toward ``target``. v(t) = target + (v0 - target) e^{-t/RC}."""
    if dt <= 0.0:
        return volts
    if c_farad <= 0.0 or r_ohm <= 0.0:
        return target
    tau = r_ohm * c_farad
    return target + (volts - target) * math.exp(-dt / tau)


def run_rc_clock(
    r_ohm: float,
    c_farad: float,
    dt: float,
    steps: int,
    v_low: float = 1.0,
    v_high: float = 4.0,
    v_supply: float = 5.0,
) -> tuple[list[float], list[float]]:
    """Relaxation oscillator: charge toward the rail, flip at the thresholds.

    Returns the voltage samples and the times at which the supply flipped.
    The half-period is RC * ln((V_supply - V_start) / (V_supply - V_end)).
    """
    volts = 0.0
    charging = True
    samples: list[float] = []
    flips: list[float] = []
    t = 0.0
    n = 0
    while n < steps:
        target = v_supply if charging else 0.0
        volts = step_rc(volts, target, r_ohm, c_farad, dt)
        samples.append(volts)
        if charging and volts >= v_high:
            charging = False
            flips.append(t)
        elif (not charging) and volts <= v_low:
            charging = True
            flips.append(t)
        t += dt
        n += 1
    return samples, flips


def _seconds_until(volts: float, thresh: float, target: float, tau: float) -> float | None:
    """Time for an exponential from ``volts`` toward ``target`` to reach ``thresh``."""
    if tau <= 0.0:
        return None
    den = volts - target
    num = thresh - target
    if den == 0.0:
        return None
    ratio = num / den
    if ratio <= 0.0 or ratio >= 1.0:
        return None
    return -tau * math.log(ratio)


def advance_relaxation(
    volts: float,
    charging: bool,
    r_ohm: float,
    c_farad: float,
    dt: float,
    v_low: float = RC_V_LOW,
    v_high: float = RC_V_HIGH,
    v_supply: float = RC_V_SUPPLY,
) -> tuple[float, bool, int]:
    """Advance the relaxation oscillator by ``dt``.

    Charges toward ``v_supply`` and flips at ``v_high``. Discharges toward 0 V
    and flips at ``v_low``. Returns ``(volts, charging, rising_edges)``. A
    rising edge is the flip onto the charging half. Whole periods are skipped
    in closed form, so a fast RC does not loop once per half-cycle. The
    capacitor is not part of the DC matrix: this is the transient on its own.
    """
    charging = bool(charging)
    volts = float(volts)
    if dt <= 0.0:
        return volts, charging, 0
    if r_ohm <= 0.0 or c_farad <= 0.0:
        return (v_supply if charging else 0.0), charging, 0
    tau = r_ohm * c_farad
    t_up = _seconds_until(v_low, v_high, v_supply, tau)
    t_down = _seconds_until(v_high, v_low, 0.0, tau)
    period = (t_up + t_down) if t_up is not None and t_down is not None else None
    edges = 0
    steps = 0
    while dt > 1.0e-15 and steps < 64:
        steps += 1
        target = v_supply if charging else 0.0
        thresh = v_high if charging else v_low
        past = (charging and volts >= thresh) or ((not charging) and volts <= thresh)
        if past:
            volts = thresh
            charging = not charging
            if charging:
                edges += 1
            continue
        t_cross = _seconds_until(volts, thresh, target, tau)
        if t_cross is None or t_cross > dt:
            return step_rc(volts, target, r_ohm, c_farad, dt), charging, edges
        volts = thresh
        dt -= t_cross
        charging = not charging
        if charging:
            edges += 1
        if period is not None and period > 0.0 and volts in (v_low, v_high) and dt >= period:
            cycles = int(dt / period)
            if cycles > 100000:
                cycles = 100000
            edges += cycles
            dt -= cycles * period
    return volts, charging, edges


def series_resistor_ohms(world, pos: tuple) -> float | None:
    """Ohms of the resistor on the capacitor's facing axis, if one is there."""
    facing = world.aux.get(pos, 0) & 7
    for direction in (facing, OPPOSITE[facing]):
        nxt = world.step(pos, direction)
        if nxt is None or world.get(nxt) != M.RESISTOR:
            continue
        ohms = float(world.device_data.get(nxt, {}).get("ohms", DEFAULT_RESISTOR_OHM))
        if ohms <= 0.0:
            ohms = DEFAULT_RESISTOR_OHM
        return ohms
    return None


def rc_half_period(r_ohm: float, c_farad: float, v_start: float, v_end: float, v_supply: float) -> float:
    """Time for an exponential from ``v_start`` to ``v_end`` aimed at ``v_supply``."""
    num = v_supply - v_start
    den = v_supply - v_end
    if r_ohm <= 0.0 or c_farad <= 0.0 or num == 0.0 or den == 0.0:
        return 0.0
    if num / den <= 0.0:
        return 0.0
    return r_ohm * c_farad * math.log(num / den)


def solve_dc(
    node_count: int,
    edges: list[tuple[int, int, float]],
    injections: list[tuple[int, float]],
    ground: int,
    mode: str = "mna",
) -> list[float]:
    """Node voltages. ``edges`` are (a, b, ohms). Current injections are amperes into a node.

    ``ground`` is held at 0 V. Resistances must be positive.
    """
    if node_count <= 0:
        return []
    if ground < 0 or ground >= node_count:
        ground = 0
    if mode == "relax":
        return _relax(node_count, edges, injections, ground, iters=120)
    return _mna(node_count, edges, injections, ground)


def _conductance(node_count: int, edges: list[tuple[int, int, float]]) -> list[list[float]]:
    """Sparse-as-dense neighbour conductance: diag[i] is sum of G, off[i][j] is G_ij."""
    diag = [LEAK_S] * node_count
    off: list[dict[int, float]] = [dict() for _ in range(node_count)]
    for a, b, ohms in edges:
        if ohms <= 0.0 or a == b:
            continue
        if a < 0 or b < 0 or a >= node_count or b >= node_count:
            continue
        g = 1.0 / ohms
        diag[a] += g
        diag[b] += g
        off[a][b] = off[a].get(b, 0.0) + g
        off[b][a] = off[b].get(a, 0.0) + g
    return [diag, off]  # type: ignore[return-value]


def _injection_vector(node_count: int, injections: list[tuple[int, float]]) -> list[float]:
    current = [0.0] * node_count
    for node, amps in injections:
        if 0 <= node < node_count:
            current[node] += amps
    return current


def _mna(
    node_count: int,
    edges: list[tuple[int, int, float]],
    injections: list[tuple[int, float]],
    ground: int,
) -> list[float]:
    packed = _conductance(node_count, edges)
    diag: list[float] = packed[0]  # type: ignore[assignment]
    off: list[dict[int, float]] = packed[1]  # type: ignore[assignment]
    current = _injection_vector(node_count, injections)
    unknowns = [i for i in range(node_count) if i != ground]
    m = len(unknowns)
    if m == 0:
        return [0.0] * node_count
    index = {node: row for row, node in enumerate(unknowns)}
    matrix = [[0.0] * m for _ in range(m)]
    rhs = [0.0] * m
    row = 0
    while row < m:
        node = unknowns[row]
        matrix[row][row] = diag[node]
        for other, g in off[node].items():
            if other == ground:
                continue
            matrix[row][index[other]] -= g
        rhs[row] = current[node]
        row += 1
    solved = _gauss(matrix, rhs)
    volts = [0.0] * node_count
    row = 0
    while row < m:
        volts[unknowns[row]] = solved[row]
        row += 1
    volts[ground] = 0.0
    return volts


def _gauss(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    """Partial-pivot Gaussian elimination. ``matrix`` and ``rhs`` are consumed."""
    m = len(rhs)
    col = 0
    while col < m:
        pivot_row = col
        pivot_abs = abs(matrix[col][col])
        row = col + 1
        while row < m:
            mag = abs(matrix[row][col])
            if mag > pivot_abs:
                pivot_abs = mag
                pivot_row = row
            row += 1
        if pivot_abs < 1.0e-18:
            col += 1
            continue
        if pivot_row != col:
            matrix[col], matrix[pivot_row] = matrix[pivot_row], matrix[col]
            rhs[col], rhs[pivot_row] = rhs[pivot_row], rhs[col]
        pivot = matrix[col][col]
        row = col + 1
        while row < m:
            factor = matrix[row][col] / pivot
            if factor != 0.0:
                c = col
                while c < m:
                    matrix[row][c] -= factor * matrix[col][c]
                    c += 1
                rhs[row] -= factor * rhs[col]
            row += 1
        col += 1
    answer = [0.0] * m
    i = m - 1
    while i >= 0:
        total = rhs[i]
        j = i + 1
        while j < m:
            total -= matrix[i][j] * answer[j]
            j += 1
        diag = matrix[i][i]
        answer[i] = total / diag if abs(diag) > 1.0e-18 else 0.0
        i -= 1
    return answer


def _relax(
    node_count: int,
    edges: list[tuple[int, int, float]],
    injections: list[tuple[int, float]],
    ground: int,
    iters: int,
) -> list[float]:
    packed = _conductance(node_count, edges)
    diag: list[float] = packed[0]  # type: ignore[assignment]
    off: list[dict[int, float]] = packed[1]  # type: ignore[assignment]
    current = _injection_vector(node_count, injections)
    volts = [0.0] * node_count
    step = 0
    while step < iters:
        i = 0
        while i < node_count:
            if i == ground:
                volts[i] = 0.0
            else:
                acc = current[i]
                for other, g in off[i].items():
                    acc += g * volts[other]
                denom = diag[i]
                volts[i] = acc / denom if denom > 1.0e-18 else 0.0
            i += 1
        step += 1
    volts[ground] = 0.0
    return volts


def add_source(
    edges: list[tuple[int, int, float]],
    injections: list[tuple[int, float]],
    plus: int,
    minus: int,
    volts: float,
    r_internal: float,
) -> None:
    """Norton form of an ideal voltage source in series with ``r_internal``."""
    if r_internal <= 0.0:
        r_internal = 1.0e-3
    edges.append((plus, minus, r_internal))
    g = 1.0 / r_internal
    injections.append((plus, volts * g))
    injections.append((minus, -volts * g))


def solve_mosfets(
    node_count: int,
    fixed_edges: list[tuple[int, int, float]],
    injections: list[tuple[int, float]],
    mosfets: list[dict],
    ground: int,
    mode: str = "mna",
) -> tuple[list[float], list[float]]:
    """Return voltages and the channel resistance used for each MOSFET.

    Each MOSFET dict has source, drain, gate, kind ('n' or 'p'), vth, r_on, r_off.
    """
    channels = [float(dev["r_off"]) for dev in mosfets]
    volts = [0.0] * node_count
    sweep = 0
    while sweep < 8:
        edges = list(fixed_edges)
        index = 0
        while index < len(mosfets):
            dev = mosfets[index]
            edges.append((int(dev["source"]), int(dev["drain"]), channels[index]))
            index += 1
        volts = solve_dc(node_count, edges, injections, ground, mode=mode)
        changed = False
        index = 0
        while index < len(mosfets):
            dev = mosfets[index]
            vg = volts[int(dev["gate"])]
            vs = volts[int(dev["source"])]
            if dev["kind"] == "p":
                drive = vs - vg
            else:
                drive = vg - vs
            new_r = channel_ohms(drive, float(dev["vth"]), float(dev["r_on"]), float(dev["r_off"]))
            # A tiny deadband so the sweep settles instead of hunting a float.
            if abs(new_r - channels[index]) / max(channels[index], 1.0) > 0.02:
                channels[index] = new_r
                changed = True
            index += 1
        if not changed and sweep > 0:
            break
        sweep += 1
    return volts, channels


class AnalogField:
    """Analog network mined from a world's edits."""

    def __init__(self) -> None:
        self.voltage: dict[tuple, float] = {}
        self.current: dict[tuple, float] = {}
        self.power: dict[tuple, float] = {}
        self.lamps: dict[tuple, bool] = {}
        self.claimed: set[tuple] = set()
        self.node_count = 0
        self.mode = "boolean"
        self.ground_pos: tuple | None = None

    def clear(self) -> None:
        self.voltage.clear()
        self.current.clear()
        self.power.clear()
        self.lamps.clear()
        self.claimed.clear()
        self.node_count = 0
        self.mode = "boolean"
        self.ground_pos = None

    def rebuild(self, world, gate_voltage_fn=None) -> None:
        """Flood from batteries, resistors, and transistors through conductors and solve.

        ``gate_voltage_fn(pos) -> float | None`` drives an analog node from a
        boolean gate output (0 V or ``VDD``) through ``GATE_DRIVE_OHM``.
        """
        self.clear()
        claimed = _flood(world)
        if not claimed:
            return
        self.claimed = claimed
        nodes: dict[tuple, int] = {}
        body = set()
        for pos in claimed:
            kind = M.circuit_kind(world.get(pos))
            if kind in ("battery", "resistor", "nmos", "pmos"):
                body.add(pos)
        for pos in claimed:
            if pos not in body:
                nodes[pos] = len(nodes)
        # Terminals that sit on air are dropped; terminals on conductors join.
        edges: list[tuple[int, int, float]] = []
        edge_owner: list[tuple] = []
        injections: list[tuple[int, float]] = []
        seen_pair: set[tuple] = set()
        for pos, index in nodes.items():
            here = material_trace_ohm(world.get(pos))
            direction = 0
            while direction < 6:
                nxt = world.step(pos, direction)
                if nxt is None or nxt not in nodes or nxt <= pos:
                    direction += 1
                    continue
                key = (pos, nxt) if pos < nxt else (nxt, pos)
                if key in seen_pair:
                    direction += 1
                    continue
                seen_pair.add(key)
                other = material_trace_ohm(world.get(nxt))
                ohms = 0.5 * (here + other)
                edges.append((index, nodes[nxt], ohms))
                edge_owner.append(pos)
                direction += 1
        ground = _pick_ground(world, claimed, nodes)
        if ground is None and nodes:
            ground = next(iter(nodes.values()))
        mos: list[dict] = []
        for pos in list(claimed):
            kind = M.circuit_kind(world.get(pos))
            facing, _state, roll = _aux(world, pos)
            if kind == "battery":
                plus = world.step(pos, facing)
                minus = world.step(pos, OPPOSITE[facing])
                if plus in nodes and minus in nodes:
                    add_source(edges, injections, nodes[plus], nodes[minus], BATTERY_VOLT, BATTERY_RINT)
                    edge_owner.append(pos)
            elif kind == "resistor":
                a = world.step(pos, facing)
                b = world.step(pos, OPPOSITE[facing])
                if a in nodes and b in nodes:
                    ohms = float(world.device_data.get(pos, {}).get("ohms", DEFAULT_RESISTOR_OHM))
                    if ohms <= 0.0:
                        ohms = DEFAULT_RESISTOR_OHM
                    edges.append((nodes[a], nodes[b], ohms))
                    edge_owner.append(pos)
            elif kind in ("nmos", "pmos"):
                drain = world.step(pos, facing)
                source = world.step(pos, OPPOSITE[facing])
                gate = world.step(pos, side_dir(facing, roll))
                if drain in nodes and source in nodes and gate in nodes:
                    mos.append(
                        {
                            "source": nodes[source],
                            "drain": nodes[drain],
                            "gate": nodes[gate],
                            "kind": "p" if kind == "pmos" else "n",
                            "vth": PMOS_VTH if kind == "pmos" else NMOS_VTH,
                            "r_on": NMOS_RON,
                            "r_off": NMOS_ROFF,
                            "pos": pos,
                        }
                    )
        if gate_voltage_fn is not None:
            for pos, index in nodes.items():
                level = gate_voltage_fn(pos)
                if level is None:
                    continue
                # Stiff drive to ground (0 V) or VDD.
                target = VDD if level else 0.0
                # A private ground-referenced source: resistor to ground plus injection.
                # Ground node may not be 0 index. Connect to the ground node.
                if ground is None:
                    continue
                gnode = ground
                add_source(edges, injections, index, gnode, target, GATE_DRIVE_OHM)
        self.node_count = len(nodes)
        self.mode = choose_analog_mode(self.node_count)
        if self.node_count == 0 or ground is None:
            self.mode = "boolean"
            return
        if mos:
            volts, _channels = solve_mosfets(self.node_count, edges, injections, mos, ground, mode=self.mode if self.mode != "boolean" else "mna")
        else:
            volts = solve_dc(self.node_count, edges, injections, ground, mode=self.mode if self.mode != "boolean" else "mna")
        inv = {index: pos for pos, index in nodes.items()}
        i = 0
        while i < len(volts):
            self.voltage[inv[i]] = volts[i]
            i += 1
        self.ground_pos = inv.get(ground)
        lamp_power: dict[tuple, float] = {}
        e = 0
        while e < len(edge_owner) and e < len(edges):
            a, b, ohms = edges[e]
            owner = edge_owner[e]
            if ohms > 0.0 and a < len(volts) and b < len(volts):
                amps = (volts[a] - volts[b]) / ohms
                self.current[owner] = self.current.get(owner, 0.0) + abs(amps)
                dissipated = amps * amps * ohms
                self.power[owner] = self.power.get(owner, 0.0) + dissipated
                for end in (a, b):
                    cell = inv.get(end)
                    if cell is not None and world.get(cell) == M.LAMP:
                        lamp_power[cell] = lamp_power.get(cell, 0.0) + dissipated
            e += 1
        for pos, dissipated in lamp_power.items():
            self.power[pos] = dissipated
            self.lamps[pos] = dissipated > 0.02
        self.mode = choose_analog_mode(self.node_count)

    def bit(self, pos: tuple) -> int | None:
        """Logic level of an analog node, or None if this cell is not analog."""
        if pos not in self.voltage:
            return None
        return 1 if self.voltage[pos] >= V_LOGIC else 0

    def lamp_on(self, pos: tuple) -> bool:
        return bool(self.lamps.get(pos, False))


def _aux(world, pos: tuple) -> tuple[int, int, int]:
    raw = world.aux.get(pos, 0)
    return raw & 7, (raw >> 3) & 1, (raw >> 4) & 1


def _conductive(mat_id: int) -> bool:
    kind = M.circuit_kind(mat_id)
    if kind in ("wire", "junction", "battery", "resistor", "nmos", "pmos", "lamp"):
        return True
    return mat_id in (M.COPPER, M.IRON, M.ALUMINUM, M.GOLD)


def _flood(world) -> set[tuple]:
    seeds = []
    for pos, mat in world.edits.items():
        kind = M.circuit_kind(mat)
        if kind in ("battery", "resistor", "nmos", "pmos"):
            seeds.append(pos)
    claimed: set[tuple] = set()
    stack = list(seeds)
    while stack:
        pos = stack.pop()
        if pos in claimed:
            continue
        mat = world.get(pos)
        if not _conductive(mat) and M.circuit_kind(mat) not in ("battery", "resistor", "nmos", "pmos"):
            continue
        claimed.add(pos)
        direction = 0
        while direction < 6:
            nxt = world.step(pos, direction)
            if nxt is not None and nxt not in claimed and _conductive(world.get(nxt)):
                stack.append(nxt)
            direction += 1
    return claimed


def _pick_ground(world, claimed: set[tuple], nodes: dict[tuple, int]) -> int | None:
    """Negative terminal of the first battery, else the first node."""
    for pos in sorted(claimed):
        if M.circuit_kind(world.get(pos)) != "battery":
            continue
        facing, _state, _roll = _aux(world, pos)
        minus = world.step(pos, OPPOSITE[facing])
        if minus in nodes:
            return nodes[minus]
    if not nodes:
        return None
    return nodes[sorted(nodes)[0]]
