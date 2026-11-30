"""Ripple-carry adder built from the same blocks a player places.

Gates sit on one depth. A bounded router may climb one block outward to cross
other nets, using the depth axis of a wire or a junction. Every placed block
is an ordinary world block: wire, junction, gate, switch, or lamp.

Port convention (roll 0, facing +U):

* input A is the cell behind the gate (−U)
* input B is the cell on the +V side
* the output drives the cell in front (+U)

``sum = A XOR B XOR Cin`` and ``cout = (A AND B) OR ((A XOR B) AND Cin)``.
Four of those, with Cout tied to the next Cin, are the 4-bit adder.
"""

from __future__ import annotations

from collections import deque

from magnum_opus.circuits import AND, JUNCTION, OR, SWITCH, WIRE, XOR, CircuitSim
from magnum_opus.materials import GATE_AND, GATE_OR, GATE_XOR
from magnum_opus.materials import JUNCTION as MAT_JUNCTION
from magnum_opus.materials import LAMP, SWITCH as MAT_SWITCH, WIRE as MAT_WIRE

BIT_PITCH_V = 16
BIT_WIDTH = 29


def adder_bounds(bits: int = 4) -> tuple[int, int]:
    """U and V span of the device cells, not counting the router's margin."""
    return BIT_WIDTH, bits * BIT_PITCH_V


def _bit(index: int) -> dict[str, tuple[int, int]]:
    bv = index * BIT_PITCH_V
    # Gates are spaced so each port has open lanes on both layers.
    xor1 = (8, bv + 2)
    and1 = (8, bv + 10)
    xor2 = (18, bv + 2)
    and2 = (18, bv + 10)
    or1 = (26, bv + 6)
    return {
        "xor1": xor1,
        "and1": and1,
        "xor2": xor2,
        "and2": and2,
        "or": or1,
        "a_sw": (0, bv + 2),
        "b_sw": (0, bv + 11),
        "cin_sw": (0, bv + 6),
        "sum_lamp": (20, bv + 2),
        "cout_lamp": (28, bv + 6),
        "a0": (xor1[0] - 1, xor1[1]),
        "a1": (and1[0] - 1, and1[1]),
        "b0": (xor1[0], xor1[1] + 1),
        "b1": (and1[0], and1[1] + 1),
        "x_out": (xor1[0] + 1, xor1[1]),
        "x_to_sum": (xor2[0] - 1, xor2[1]),
        "x_to_and": (and2[0] - 1, and2[1]),
        "c0": (xor2[0], xor2[1] + 1),
        "c1": (and2[0], and2[1] + 1),
        "and1_out": (and1[0] + 1, and1[1]),
        "or_a": (or1[0] - 1, or1[1]),
        "and2_out": (and2[0] + 1, and2[1]),
        "or_b": (or1[0], or1[1] + 1),
        "sum_pin": (xor2[0] + 1, xor2[1]),
        "cout_pin": (or1[0] + 1, or1[1]),
    }


def _neigh(cell: tuple[int, int, int]) -> tuple[tuple[int, int, int], ...]:
    u, v, layer = cell
    out = (
        (u + 1, v, layer),
        (u - 1, v, layer),
        (u, v + 1, layer),
        (u, v - 1, layer),
    )
    other = 1 - layer
    return out + ((u, v, other),)


def _halo(cells) -> set[tuple[int, int, int]]:
    """Cells face-adjacent to ``cells``, including the cells themselves.

    Conductors in different nets must not be face-adjacent: a wire unions with
    any conductor lying on its axis, whatever that neighbour's own axis is.
    """
    out: set[tuple[int, int, int]] = set()
    for cell in cells:
        if len(cell) == 2:
            cell = (cell[0], cell[1], 0)
        out.add(cell)
        for nb in _neigh(cell):
            out.add(nb)
    return out


def _inside(cell: tuple[int, int, int], bounds: tuple[int, int, int, int]) -> bool:
    u, v, layer = cell
    u0, v0, u1, v1 = bounds
    return layer in (0, 1) and u0 <= u <= u1 and v0 <= v <= v1


def _bfs(
    sources: set[tuple[int, int, int]],
    goals: set[tuple[int, int, int]],
    blocked: set[tuple[int, int, int]],
    bounds: tuple[int, int, int, int],
) -> list[tuple[int, int, int]] | None:
    if sources & goals:
        return []
    prev: dict[tuple[int, int, int], tuple[int, int, int] | None] = {s: None for s in sources}
    queue: deque[tuple[int, int, int]] = deque(sources)
    hit: tuple[int, int, int] | None = None
    while queue:
        cur = queue.popleft()
        for nb in _neigh(cur):
            if nb in prev or not _inside(nb, bounds):
                continue
            if nb in blocked and nb not in goals:
                continue
            prev[nb] = cur
            if nb in goals:
                hit = nb
                queue.clear()
                break
            queue.append(nb)
    if hit is None:
        return None
    path: list[tuple[int, int, int]] = []
    cur = hit
    while cur not in sources:
        path.append(cur)
        cur = prev[cur]  # type: ignore[assignment]
    return path


def _route(targets: list[tuple[int, int, int]], blocked: set[tuple[int, int, int]], bounds: tuple[int, int, int, int]) -> set[tuple[int, int, int]]:
    net = {targets[0]}
    for goal in targets[1:]:
        if goal in net:
            continue
        path = _bfs(net, {goal}, blocked, bounds)
        if path is None:
            raise RuntimeError(f"no route to {goal}")
        net.update(path)
    return net


def _touch(
    net: set[tuple[int, int, int]],
    terminal: tuple[int, int],
    blocked: set[tuple[int, int, int]],
    bounds: tuple[int, int, int, int],
) -> None:
    u, v = terminal
    goals = {(u, v, 1)}
    for nu, nv, _layer in _neigh((u, v, 0)):
        if _layer == 0:
            goals.add((nu, nv, 0))
    goals = {g for g in goals if g not in blocked or g in net}
    path = _bfs(net, goals, blocked, bounds)
    if path is None:
        raise RuntimeError(f"cannot touch terminal {terminal}")
    net.update(path)


def _classify(cell: tuple[int, int, int], net: set[tuple[int, int, int]]) -> tuple[str, int]:
    u, v, layer = cell
    horizontal = (u + 1, v, layer) in net or (u - 1, v, layer) in net
    vertical = (u, v + 1, layer) in net or (u, v - 1, layer) in net
    depth = (u, v, 1 - layer) in net
    axes = int(horizontal) + int(vertical) + int(depth)
    if axes > 1:
        return JUNCTION, 0
    if vertical:
        return WIRE, 2
    if depth:
        return WIRE, 4
    return WIRE, 0


def plan_adder(bits: int = 4) -> dict:
    """Route ``bits`` full adders. Local cells are ``(u, v, layer)``."""
    bits_xy = [_bit(i) for i in range(bits)]
    occupied: set[tuple[int, int, int]] = set()
    gates: list[tuple[tuple[int, int, int], str]] = []
    switches: list[tuple[tuple[int, int], str]] = []
    lamps: list[tuple[tuple[int, int], str]] = []

    def occ(xy: tuple[int, int]) -> None:
        occupied.add((xy[0], xy[1], 0))

    for index, bit in enumerate(bits_xy):
        for name, kind in (("xor1", XOR), ("and1", AND), ("xor2", XOR), ("and2", AND), ("or", OR)):
            gates.append(((bit[name][0], bit[name][1], 0), kind))
            occ(bit[name])
        switches.append((bit["a_sw"], f"A{index}"))
        switches.append((bit["b_sw"], f"B{index}"))
        occ(bit["a_sw"])
        occ(bit["b_sw"])
        if index == 0:
            switches.append((bit["cin_sw"], "Cin"))
            occ(bit["cin_sw"])
        lamps.append((bit["sum_lamp"], f"S{index}"))
        lamps.append((bit["cout_lamp"], f"C{index}"))
        occ(bit["sum_lamp"])
        occ(bit["cout_lamp"])

    def pin(xy: tuple[int, int]) -> tuple[int, int, int]:
        return (xy[0], xy[1], 0)

    nets: list[tuple[str, list[tuple[int, int, int]], tuple[int, int] | None]] = []
    for index, bit in enumerate(bits_xy):
        nets.append((f"A{index}", [pin(bit["a0"]), pin(bit["a1"])], bit["a_sw"]))
        nets.append((f"B{index}", [pin(bit["b0"]), pin(bit["b1"])], bit["b_sw"]))
        nets.append((f"X{index}", [pin(bit["x_out"]), pin(bit["x_to_sum"]), pin(bit["x_to_and"])], None))
        nets.append((f"D{index}", [pin(bit["and1_out"]), pin(bit["or_a"])], None))
        nets.append((f"E{index}", [pin(bit["and2_out"]), pin(bit["or_b"])], None))
        nets.append((f"S{index}", [pin(bit["sum_pin"])], None))
        if index == 0:
            nets.append(("Cin", [pin(bit["c0"]), pin(bit["c1"])], bit["cin_sw"]))
        else:
            prev = bits_xy[index - 1]
            nets.append((f"carry{index}", [pin(prev["cout_pin"]), pin(bit["c0"]), pin(bit["c1"])], None))
    if bits:
        nets.append((f"C{bits - 1}", [pin(bits_xy[-1]["cout_pin"])], None))

    reserved = {cell for _n, targets, _t in nets for cell in targets}
    overlap = {c for c in reserved if c in occupied}
    if overlap:
        raise RuntimeError(f"pin overlaps a device at {sorted(overlap)[:4]}")

    us = [c[0] for c in reserved | occupied]
    vs = [c[1] for c in reserved | occupied]
    margin = 3
    bounds = (min(us) - margin, min(vs) - margin, max(us) + margin, max(vs) + margin)

    routed: list[tuple[str, set[tuple[int, int, int]]]] = []
    used: set[tuple[int, int, int]] = set()
    switch_cells = {(u, v, 0) for (u, v), _label in switches}
    lamp_cells = {(u, v, 0) for (u, v), _label in lamps}
    for name, targets, terminal in nets:
        target_set = set(targets)
        foreign_pins = reserved - target_set
        foreign_switches = set(switch_cells)
        if terminal is not None:
            foreign_switches.discard((terminal[0], terminal[1], 0))
        blocked = _halo(used) | _halo(foreign_pins) | _halo(foreign_switches) | _halo(lamp_cells) | occupied
        blocked -= target_set
        try:
            net = _route(targets, blocked, bounds)
            if terminal is not None:
                _touch(net, terminal, blocked, bounds)
        except RuntimeError as exc:
            raise RuntimeError(f"routing {name}: {exc}") from exc
        clash = (net & occupied) | (net & used) | ((net - target_set) & reserved)
        if clash:
            raise RuntimeError(f"routing {name} collided at {sorted(clash)[:4]}")
        # Face-adjacency to a foreign conductor would electrically short the nets.
        foreign = _halo(used) | _halo(foreign_pins)
        short = {cell for cell in net if cell in foreign and cell not in target_set}
        if short:
            raise RuntimeError(f"routing {name} would short at {sorted(short)[:4]}")
        used |= net
        routed.append((name, net))

    wires: list[tuple[tuple[int, int, int], str, int]] = []
    for _name, net in routed:
        for cell in sorted(net):
            kind, facing = _classify(cell, net)
            wires.append((cell, kind, facing))
    return {"gates": gates, "switches": switches, "lamps": lamps, "wires": wires, "bits": bits}


def _walk(origin: tuple, u: int, v: int, layer: int, step) -> tuple:
    """Walk +U/−U, then +V/−V, then radially outward.

    The router is allowed to use a negative U or V margin so a net can pass
    beside a switch that sits on the zero line. Dropping that sign would stack
    the wire onto the switch and short the nets.
    """
    pos = origin

    def move(direction: int, count: int) -> None:
        nonlocal pos
        n = 0
        while n < count:
            nxt = step(pos, direction)
            if nxt is None:
                raise RuntimeError("adder walked off the shell; stamp it lower or inward from an edge")
            pos = nxt
            n += 1

    move(0 if u >= 0 else 1, abs(u))
    move(2 if v >= 0 else 3, abs(v))
    if layer < 0:
        raise RuntimeError("via layer must be outward")
    move(4, layer)
    return pos


def instantiate(sim: CircuitSim, origin: tuple, bits: int = 4, step=None) -> dict[str, tuple]:
    """Place a routed adder into ``sim``. Returns named switch and lamp positions."""
    if step is None:
        step = sim.neighbor
    plan = plan_adder(bits)
    names: dict[str, tuple] = {}
    for (u, v), label in plan["switches"]:
        pos = _walk(origin, u, v, 0, step)
        sim.place(pos, SWITCH, facing=0, state=0)
        names[label] = pos
    for (u, v, layer), kind in plan["gates"]:
        sim.place(_walk(origin, u, v, layer, step), kind, facing=0, roll=0)
    for (u, v), label in plan["lamps"]:
        pos = _walk(origin, u, v, 0, step)
        sim.place(pos, "lamp", facing=0)
        names[label] = pos
    for (u, v, layer), kind, facing in plan["wires"]:
        sim.place(_walk(origin, u, v, layer, step), kind, facing=facing, roll=0)
    sim.rebuild()
    return names


def _plan_locals(plan: dict) -> list[tuple[int, int, int]]:
    cells: list[tuple[int, int, int]] = []
    for (u, v), _label in plan["switches"]:
        cells.append((u, v, 0))
    for (u, v, layer), _kind in plan["gates"]:
        cells.append((u, v, layer))
    for (u, v), _label in plan["lamps"]:
        cells.append((u, v, 0))
    for (u, v, layer), _kind, _facing in plan["wires"]:
        cells.append((u, v, layer))
    return cells


def placement_is_injective(world, origin: tuple, bits: int = 4, plan: dict | None = None) -> bool:
    """True when every routed cell lands on a distinct world cell."""
    if plan is None:
        plan = plan_adder(bits)
    seen: set[tuple] = set()
    for u, v, layer in _plan_locals(plan):
        try:
            pos = _walk(origin, u, v, layer, world.step)
        except RuntimeError:
            return False
        if pos in seen:
            return False
        seen.add(pos)
    return True


def find_stamp_origin(world, bits: int = 4) -> tuple:
    """An origin where the adder does not fold over a cube edge onto itself.

    The strip is wider than one face is tall, so it crosses an edge. Crossing
    is fine; landing two local cells on one world cell is not. Depth is two
    steps below the outer shell so the via layer still fits.
    """
    depth = world.depth - 2
    if depth < 1:
        depth = 0
    plan = plan_adder(bits)
    face = 0
    while face < world.faces:
        u0 = 0
        while u0 <= 2 and u0 < world.face_size:
            v0 = 0
            while v0 <= 6 and v0 < world.face_size:
                origin = (face, u0, v0, depth)
                if placement_is_injective(world, origin, bits, plan=plan):
                    return origin
                v0 += 1
            u0 += 1
        face += 1
    raise RuntimeError("no open strip for the adder on this world")


def stamp_world(world, origin: tuple, bits: int = 4) -> dict[str, tuple]:
    """Write the adder into a voxel world and rebuild the circuit once."""
    plan = plan_adder(bits)
    names: dict[str, tuple] = {}
    step = world.step
    kind_to_mat = {XOR: GATE_XOR, AND: GATE_AND, OR: GATE_OR}

    for (u, v), label in plan["switches"]:
        pos = _walk(origin, u, v, 0, step)
        world.set_block(pos, MAT_SWITCH, facing=0, state=0, sync=False)
        names[label] = pos
    for (u, v, layer), kind in plan["gates"]:
        world.set_block(_walk(origin, u, v, layer, step), kind_to_mat[kind], facing=0, sync=False)
    for (u, v), label in plan["lamps"]:
        pos = _walk(origin, u, v, 0, step)
        world.set_block(pos, LAMP, sync=False)
        names[label] = pos
    for (u, v, layer), kind, facing in plan["wires"]:
        mat = MAT_JUNCTION if kind == JUNCTION else MAT_WIRE
        world.set_block(_walk(origin, u, v, layer, step), mat, facing=facing, sync=False)
    world.resync_circuit()
    return names


def ascii_layout(bits: int = 1) -> str:
    """Two text maps (layer 0 and the via layer). +U right, +V down."""
    plan = plan_adder(bits)
    layers = []
    layer_i = 0
    while layer_i < 2:
        glyphs: dict[tuple[int, int], str] = {}
        for (u, v, layer), kind, facing in plan["wires"]:
            if layer != layer_i:
                continue
            if kind == JUNCTION:
                glyphs[(u, v)] = "+"
            elif facing == 2:
                glyphs[(u, v)] = "|"
            elif facing == 4:
                glyphs[(u, v)] = "v"
            else:
                glyphs[(u, v)] = "-"
        if layer_i == 0:
            for (u, v, _layer), kind in plan["gates"]:
                glyphs[(u, v)] = {"xor": "X", "and": "&", "or": "O"}[kind]
            for (u, v), label in plan["switches"]:
                glyphs[(u, v)] = "A" if label.startswith("A") else ("B" if label.startswith("B") else "C")
            for (u, v), label in plan["lamps"]:
                glyphs[(u, v)] = "S" if label.startswith("S") else "K"
        if not glyphs:
            layers.append(f"layer {layer_i}: (empty)")
            layer_i += 1
            continue
        us = [u for u, _v in glyphs]
        vs = [v for _u, v in glyphs]
        rows = [f"layer {layer_i}"]
        v = min(vs)
        while v <= max(vs):
            row = []
            u = min(us)
            while u <= max(us):
                row.append(glyphs.get((u, v), "."))
                u += 1
            rows.append("".join(row))
            v += 1
        layers.append("\n".join(rows))
        layer_i += 1
    legend = "A/B/C switches  X xor  & and  O or  S sum  K carry  - | wires  v via  + junction"
    return legend + "\n" + "\n".join(layers) + "\n"


def set_inputs(sim: CircuitSim, names: dict[str, tuple], bits: int, a: int, b: int, cin: int = 0) -> None:
    """Drive switches. ``a`` and ``b`` are little-endian bitfields."""
    sim.ensure()
    sim.set_switch(names["Cin"], cin & 1, settle=False)
    index = 0
    while index < bits:
        sim.set_switch(names[f"A{index}"], (a >> index) & 1, settle=False)
        sim.set_switch(names[f"B{index}"], (b >> index) & 1, settle=False)
        index += 1
    sim.net_cache.clear()
    sim._settled = False
    sim.settle()


def read_sum(sim: CircuitSim, names: dict[str, tuple], bits: int) -> tuple[int, int]:
    """``(sum_bitfield, final_cout)`` from the lamps. Little-endian."""
    total = 0
    index = 0
    while index < bits:
        if sim.lamp_on(names[f"S{index}"]):
            total |= 1 << index
        index += 1
    cout = 1 if sim.lamp_on(names[f"C{bits - 1}"]) else 0
    return total, cout
