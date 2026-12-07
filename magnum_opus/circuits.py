# cython: language_level=3
"""Event-driven digital circuits, with verified truth-table compilation.

See ``docs/circuits.md`` for the player-facing rules and the adaptation policy.
This module does not import the renderer.

Signal model
------------
* Power, switches, and clocks are sources. A source drives every adjacent wire.
* Wires conduct only along their axis (facing 0/1 = U, 2/3 = V, 4/5 = depth).
* Junctions tie all six neighbours.
* A binary gate reads input A from the face opposite its output and input B
  from the side given by ``roll``. A NOT gate reads only the opposite face.
* Gate outputs update one propagation step later (the event queue). Loops are
  bounded by a per-gate flip limit.
* Several drivers on one net combine with wired-OR. Contention is not analog.

Compilation
-----------
When the live gate count exceeds a budget, acyclic clusters whose external
inputs fit in 8 bits are simulated exhaustively. A cluster is installed only
if a topological (behavioral) evaluation matches iterative relaxation on every
input combination. Installed clusters replace their gates with a lookup.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass


OPPOSITE = (1, 0, 3, 2, 5, 4)
# Side-B direction for roll 0, indexed by facing.
SIDE = (2, 2, 0, 0, 0, 0)

WIRE = "wire"
JUNCTION = "junction"
POWER = "power"
SWITCH = "switch"
LAMP = "lamp"
CLOCK = "clock"
NOT = "not"
AND = "and"
OR = "or"
XOR = "xor"
NAND = "nand"

GATES = frozenset({NOT, AND, OR, XOR, NAND})
SOURCES = frozenset({POWER, SWITCH, CLOCK})
CONDUCTORS = frozenset({WIRE, JUNCTION})
BINARY = frozenset({AND, OR, XOR, NAND})


def axis_pair(facing: int) -> tuple[int, int]:
    if facing <= 1:
        return (0, 1)
    if facing <= 3:
        return (2, 3)
    return (4, 5)


def side_dir(facing: int, roll: int) -> int:
    side = SIDE[facing]
    if roll:
        return OPPOSITE[side]
    return side


def apply_gate(kind: str, inputs: list[int]) -> int:
    if kind == NOT:
        return 0 if (inputs[0] if inputs else 0) else 1
    a = inputs[0] if inputs else 0
    b = inputs[1] if len(inputs) > 1 else 0
    if kind == AND:
        return a & b
    if kind == OR:
        return a | b
    if kind == XOR:
        return a ^ b
    if kind == NAND:
        return 0 if (a & b) else 1
    return 0


@dataclass
class Component:
    kind: str
    facing: int = 0
    roll: int = 0
    state: int = 0
    period: int = 4
    tick_acc: int = 0


@dataclass
class CompiledUnit:
    """A verified combinational cluster reduced to a truth table."""

    inputs: list[tuple]
    outputs: list[tuple]
    truth: dict[int, int]
    verified: bool = True


@dataclass
class SettleInfo:
    events: int = 0
    oscillating: bool = False
    compiled_units: int = 0


class CircuitSim:
    def __init__(self, neighbor) -> None:
        self.neighbor = neighbor
        self.components: dict[tuple, Component] = {}
        self.gate_out: dict[tuple, int] = {}
        self.wire_net: dict[tuple, int] = {}
        self.net_drivers: dict[int, list[tuple]] = {}
        self.gate_inputs: dict[tuple, list[tuple]] = {}
        self.consumers: dict[tuple, list[tuple]] = {}
        self.source_consumers: dict[tuple, list[tuple]] = {}
        self.gate_nets: dict[tuple, list[int]] = {}
        self.live_gates: list[tuple] = []
        self.compiled: list[CompiledUnit] = []
        self.compiled_gates: set[tuple] = set()
        self.net_cache: dict[int, int] = {}
        self.budget = 48
        self.flip_limit = 12
        self.max_events = 50000
        self.last = SettleInfo()
        self._dirty = False
        self._settled = False
        self._pending: list[tuple] = []
        # Optional (pos) -> 0/1/None. Analog nodes feed gate inputs through this.
        self.external_level = None

    # --- editing ---------------------------------------------------------

    def place(
        self,
        pos: tuple,
        kind: str,
        facing: int = 0,
        roll: int = 0,
        state: int = 0,
        period: int = 4,
    ) -> None:
        self.components[pos] = Component(kind, facing & 7, 1 if roll else 0, 1 if state else 0, max(1, period), 0)
        self._dirty = True
        self._settled = False

    def remove(self, pos: tuple) -> None:
        if pos in self.components:
            del self.components[pos]
            self._dirty = True
            self._settled = False

    def clear(self) -> None:
        self.components.clear()
        self._dirty = True
        self._settled = False

    def set_clock(self, pos: tuple, value: int, settle: bool = True) -> None:
        """Drive a clock source from outside. The period counter is not used."""
        self.ensure()
        comp = self.components.get(pos)
        if comp is None or comp.kind != CLOCK:
            return
        new = 1 if value else 0
        if comp.state == new:
            return
        comp.state = new
        comp.tick_acc = 0
        self.net_cache.clear()
        self._settled = False
        if settle:
            self.settle(seeds=self.source_consumers.get(pos, []))

    def set_switch(self, pos: tuple, value: int, settle: bool = True) -> None:
        self.ensure()
        comp = self.components[pos]
        if comp.kind != SWITCH:
            raise ValueError("set_switch on a non-switch")
        comp.state = 1 if value else 0
        self.net_cache.clear()
        self._settled = False
        if settle:
            seeds = self.source_consumers.get(pos, [])
            self.settle(seeds=seeds)

    def toggle_switch(self, pos: tuple) -> int:
        self.ensure()
        comp = self.components[pos]
        self.set_switch(pos, 0 if comp.state else 1)
        return self.components[pos].state

    def ensure(self) -> None:
        if self._dirty:
            self.rebuild()

    # --- graph -----------------------------------------------------------

    def rebuild(self) -> None:
        self._dirty = False
        self._settled = False
        self.compiled = []
        self.compiled_gates = set()
        self.net_cache = {}
        self._build_wire_nets()
        self._build_gate_inputs()
        self.gate_out = {p: 0 for p, c in self.components.items() if c.kind in GATES}
        self.live_gates = list(self.gate_out.keys())
        self._index_consumers()

    def _build_wire_nets(self) -> None:
        parent: dict[tuple, tuple] = {}

        def find(a: tuple) -> tuple:
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        def union(a: tuple, b: tuple) -> None:
            ra = find(a)
            rb = find(b)
            if ra != rb:
                parent[rb] = ra

        for pos, comp in self.components.items():
            if comp.kind in CONDUCTORS:
                parent[pos] = pos
        for pos, comp in self.components.items():
            if comp.kind == WIRE:
                for direction in axis_pair(comp.facing):
                    nxt = self.neighbor(pos, direction)
                    if nxt in parent:
                        union(pos, nxt)
            elif comp.kind == JUNCTION:
                direction = 0
                while direction < 6:
                    nxt = self.neighbor(pos, direction)
                    if nxt in parent:
                        union(pos, nxt)
                    direction += 1
        roots: dict[tuple, int] = {}
        self.wire_net = {}
        for pos in parent:
            root = find(pos)
            if root not in roots:
                roots[root] = len(roots)
            self.wire_net[pos] = roots[root]
        drivers: dict[int, list[tuple]] = {i: [] for i in range(len(roots))}
        seen: dict[int, set[tuple]] = {i: set() for i in range(len(roots))}
        for pos, net in self.wire_net.items():
            direction = 0
            while direction < 6:
                nxt = self.neighbor(pos, direction)
                comp = self.components.get(nxt) if nxt is not None else None
                key = None
                if comp is not None and comp.kind in SOURCES:
                    key = ("source", nxt)
                elif comp is not None and comp.kind in GATES and self.neighbor(nxt, comp.facing) == pos:
                    # Geometric, not direction-index, so a face-edge where the
                    # local axis flips still counts the gate as the driver.
                    key = ("gate", nxt)
                if key is not None and key not in seen[net]:
                    seen[net].add(key)
                    drivers[net].append(key)
                direction += 1
        # Sources also push into any conductor they can step onto. The scan
        # above only sees the wire's own steps, which is not always the inverse
        # step across a cube edge.
        for pos, comp in self.components.items():
            if comp.kind not in SOURCES:
                continue
            direction = 0
            while direction < 6:
                nxt = self.neighbor(pos, direction)
                net = self.wire_net.get(nxt) if nxt is not None else None
                if net is not None:
                    key = ("source", pos)
                    if key not in seen[net]:
                        seen[net].add(key)
                        drivers[net].append(key)
                direction += 1
        self.net_drivers = drivers
        self.gate_nets = {p: [] for p, c in self.components.items() if c.kind in GATES}
        for net, drvs in drivers.items():
            for kind, ident in drvs:
                if kind == "gate":
                    self.gate_nets.setdefault(ident, []).append(net)

    def _look_signal(self, pos: tuple, direction: int) -> tuple:
        nxt = self.neighbor(pos, direction)
        if nxt is None:
            return ("const", 0)
        comp = self.components.get(nxt)
        if self.external_level is not None:
            ext = self.external_level(nxt)
            if ext is not None and (comp is None or comp.kind in CONDUCTORS or comp.kind == "lamp"):
                return ("const", 1 if ext else 0)
        if comp is None:
            return ("const", 0)
        if comp.kind in CONDUCTORS:
            return ("wire", self.wire_net[nxt])
        if comp.kind in SOURCES:
            return ("source", nxt)
        if comp.kind in GATES and self.neighbor(nxt, comp.facing) == pos:
            return ("gate", nxt)
        return ("const", 0)

    def _build_gate_inputs(self) -> None:
        self.gate_inputs = {}
        for pos, comp in self.components.items():
            if comp.kind not in GATES:
                continue
            if comp.kind == NOT:
                dirs = (OPPOSITE[comp.facing],)
            else:
                dirs = (OPPOSITE[comp.facing], side_dir(comp.facing, comp.roll))
            self.gate_inputs[pos] = [self._look_signal(pos, d) for d in dirs]

    def _pred_gates(self, gate: tuple) -> list[tuple]:
        found: list[tuple] = []
        for sig in self.gate_inputs.get(gate, []):
            for kind, ident in self._drivers_of(sig):
                if kind == "gate":
                    found.append(ident)
        return found

    def _drivers_of(self, sig: tuple) -> list[tuple]:
        kind, ident = sig
        if kind == "gate":
            return [("gate", ident)]
        if kind == "source":
            return [("source", ident)]
        if kind == "wire":
            return list(self.net_drivers.get(ident, []))
        return []

    def _index_consumers(self) -> None:
        self.consumers = {p: [] for p in self.gate_out}
        self.source_consumers = {p: [] for p, c in self.components.items() if c.kind in SOURCES}
        for gate, sigs in self.gate_inputs.items():
            for sig in sigs:
                for kind, ident in self._drivers_of(sig):
                    if kind == "gate":
                        bucket = self.consumers.setdefault(ident, [])
                        if gate not in bucket:
                            bucket.append(gate)
                    elif kind == "source":
                        bucket = self.source_consumers.setdefault(ident, [])
                        if gate not in bucket:
                            bucket.append(gate)

    # --- levels ----------------------------------------------------------

    def _source_level(self, pos: tuple) -> int:
        comp = self.components[pos]
        if comp.kind == POWER:
            return 1
        return 1 if comp.state else 0

    def _invalidate_gate(self, gate: tuple) -> None:
        for net in self.gate_nets.get(gate, []):
            self.net_cache.pop(net, None)

    def _wire_level(self, net: int) -> int:
        cached = self.net_cache.get(net)
        if cached is not None:
            return cached
        val = 0
        for kind, ident in self.net_drivers.get(net, []):
            if kind == "source" and self._source_level(ident):
                val = 1
                break
            if kind == "gate" and self.gate_out.get(ident, 0):
                val = 1
                break
        self.net_cache[net] = val
        return val

    def signal_level(self, sig: tuple) -> int:
        kind, ident = sig
        if kind == "const":
            return 1 if ident else 0
        if kind == "source":
            return self._source_level(ident)
        if kind == "gate":
            return self.gate_out.get(ident, 0)
        if kind == "wire":
            return self._wire_level(ident)
        return 0

    def _desired(self, gate: tuple) -> int:
        comp = self.components[gate]
        vals = [self.signal_level(sig) for sig in self.gate_inputs[gate]]
        return apply_gate(comp.kind, vals)

    def lamp_on(self, pos: tuple) -> bool:
        self.ensure()
        if not self._settled:
            self.settle()
        direction = 0
        while direction < 6:
            if self.signal_level(self._look_signal(pos, direction)):
                return True
            direction += 1
        return False

    def gate_output(self, pos: tuple) -> int:
        self.ensure()
        if not self._settled:
            self.settle()
        return self.gate_out.get(pos, 0)

    # --- settle ----------------------------------------------------------

    def settle(self, seeds: list[tuple] | None = None) -> SettleInfo:
        self.ensure()
        self._pending = []
        events = 0
        oscillating = False
        flips: dict[tuple, int] = {}
        self._refresh_compiled()
        if seeds is None:
            queue = deque(self.live_gates)
        else:
            queue = deque(g for g in seeds if g in self.gate_out and g not in self.compiled_gates)
        for extra in self._pending:
            if extra not in queue:
                queue.append(extra)
        self._pending = []
        queued = set(queue)
        while queue:
            gate = queue.popleft()
            queued.discard(gate)
            if gate in self.compiled_gates or gate not in self.gate_out:
                continue
            events += 1
            if events > self.max_events:
                oscillating = True
                break
            new = self._desired(gate)
            if new != self.gate_out.get(gate, 0):
                self.gate_out[gate] = new
                flips[gate] = flips.get(gate, 0) + 1
                self._invalidate_gate(gate)
                if flips[gate] > self.flip_limit:
                    oscillating = True
                    continue
                self._refresh_compiled()
                for consumer in self._pending:
                    if consumer not in queued and consumer not in self.compiled_gates:
                        queued.add(consumer)
                        queue.append(consumer)
                self._pending = []
                for consumer in self.consumers.get(gate, []):
                    if consumer not in queued and consumer not in self.compiled_gates:
                        queued.add(consumer)
                        queue.append(consumer)
        self._settled = True
        self.last = SettleInfo(events, oscillating, len(self.compiled))
        return self.last

    def tick(self) -> SettleInfo:
        """Advance clocks by one tick and settle."""
        self.ensure()
        changed: list[tuple] = []
        for pos, comp in self.components.items():
            if comp.kind != CLOCK:
                continue
            comp.tick_acc += 1
            if comp.tick_acc >= comp.period:
                comp.tick_acc = 0
                comp.state = 0 if comp.state else 1
                changed.append(pos)
        if not changed and self._settled:
            return self.last
        self.net_cache.clear()
        self._settled = False
        seeds: list[tuple] = []
        for pos in changed:
            seeds.extend(self.source_consumers.get(pos, []))
        if changed and not seeds and not self.compiled:
            # Clocks flipped but nothing reads them.
            self._settled = True
            self.last = SettleInfo(0, False, len(self.compiled))
            return self.last
        return self.settle(None if not changed else seeds)

    # --- compilation -----------------------------------------------------

    def _cyclic_gates(self) -> set[tuple]:
        color = {g: 0 for g in self.gate_out}
        cyclic: set[tuple] = set()

        def dfs(gate: tuple) -> None:
            color[gate] = 1
            for pred in self._pred_gates(gate):
                if pred not in color:
                    continue
                if color[pred] == 1:
                    cyclic.add(pred)
                    cyclic.add(gate)
                elif color[pred] == 0:
                    dfs(pred)
            color[gate] = 2

        for gate in self.gate_out:
            if color[gate] == 0:
                dfs(gate)
        changed = True
        gates = list(self.gate_out)
        while changed:
            changed = False
            for gate in gates:
                if gate in cyclic:
                    continue
                for pred in self._pred_gates(gate):
                    if pred in cyclic:
                        cyclic.add(gate)
                        changed = True
                        break
        return cyclic

    def _external_inputs(self, group: set[tuple]) -> list[tuple] | None:
        sigs: list[tuple] = []
        seen: set[tuple] = set()
        for gate in group:
            for sig in self.gate_inputs[gate]:
                kind, ident = sig
                if kind == "const":
                    continue
                if kind == "gate" and ident in group:
                    continue
                if kind == "wire":
                    drivers = self.net_drivers.get(ident, [])
                    internal = [d for d in drivers if d[0] == "gate" and d[1] in group]
                    external = [d for d in drivers if not (d[0] == "gate" and d[1] in group)]
                    if internal and external:
                        return None
                    if internal and not external:
                        continue
                if sig not in seen:
                    seen.add(sig)
                    sigs.append(sig)
        return sigs

    def _topo(self, group: set[tuple]) -> list[tuple] | None:
        indeg = {g: 0 for g in group}
        succs: dict[tuple, list[tuple]] = {g: [] for g in group}
        for gate in group:
            for pred in self._pred_gates(gate):
                if pred in group:
                    indeg[gate] += 1
                    succs[pred].append(gate)
        queue = deque(g for g in group if indeg[g] == 0)
        order: list[tuple] = []
        while queue:
            gate = queue.popleft()
            order.append(gate)
            for succ in succs[gate]:
                indeg[succ] -= 1
                if indeg[succ] == 0:
                    queue.append(succ)
        if len(order) != len(group):
            return None
        return order

    def _eval_signal(self, sig: tuple, stim: dict, local: dict, group: set[tuple]) -> int:
        kind, ident = sig
        if kind == "const":
            return 0
        if kind == "gate" and ident in group:
            return local.get(ident, 0)
        if kind == "wire":
            drivers = self.net_drivers.get(ident, [])
            internal = [d for d in drivers if d[0] == "gate" and d[1] in group]
            external = [d for d in drivers if not (d[0] == "gate" and d[1] in group)]
            if internal and not external:
                for _kind, gid in internal:
                    if local.get(gid, 0):
                        return 1
                return 0
            return stim.get(sig, 0)
        return stim.get(sig, 0)

    def _eval_group(self, order: list[tuple], group: set[tuple], stim: dict) -> dict | None:
        local: dict[tuple, int] = {g: 0 for g in order}
        guard = 0
        limit = len(order) + 2
        while guard < limit:
            guard += 1
            changed = False
            for gate in order:
                vals = [self._eval_signal(sig, stim, local, group) for sig in self.gate_inputs[gate]]
                new = apply_gate(self.components[gate].kind, vals)
                if local[gate] != new:
                    local[gate] = new
                    changed = True
            if not changed:
                break
        else:
            return None
        behavioral: dict[tuple, int] = {}
        for gate in order:
            vals = [self._eval_signal(sig, stim, behavioral, group) for sig in self.gate_inputs[gate]]
            behavioral[gate] = apply_gate(self.components[gate].kind, vals)
        if behavioral != local:
            return None
        return local

    def _try_compile(self, group: set[tuple]) -> CompiledUnit | None:
        ext = self._external_inputs(group)
        if ext is None or len(ext) > 8:
            return None
        order = self._topo(group)
        if order is None:
            return None
        truth: dict[int, int] = {}
        n = len(ext)
        mask = 0
        limit = 1 << n
        while mask < limit:
            stim = {ext[i]: (mask >> i) & 1 for i in range(n)}
            local = self._eval_group(order, set(group), stim)
            if local is None:
                return None
            bits = 0
            i = 0
            while i < len(order):
                if local[order[i]]:
                    bits |= 1 << i
                i += 1
            truth[mask] = bits
            mask += 1
        return CompiledUnit(inputs=list(ext), outputs=list(order), truth=truth, verified=True)

    def _grow(self, seed: tuple, pool: set[tuple]) -> set[tuple] | None:
        group = {seed}
        ext = self._external_inputs(group)
        if ext is None or len(ext) > 8:
            return None
        if self._topo(group) is None:
            return None
        changed = True
        while changed:
            changed = False
            for candidate in list(pool):
                if candidate in group:
                    continue
                linked = False
                for pred in self._pred_gates(candidate):
                    if pred in group:
                        linked = True
                        break
                if not linked:
                    for member in group:
                        if candidate in self._pred_gates(member):
                            linked = True
                            break
                if not linked:
                    continue
                trial = group | {candidate}
                trial_ext = self._external_inputs(trial)
                if trial_ext is None or len(trial_ext) > 8:
                    continue
                if self._topo(trial) is None:
                    continue
                group = trial
                changed = True
        if len(group) < 3:
            return None
        return group

    def adapt(self, budget: int | None = None, force: bool = False) -> int:
        """Compile clusters if the live circuit is over budget.

        Returns the number of compiled units installed this call.
        ``force`` compiles even under the budget (tests use this).
        """
        self.ensure()
        if budget is None:
            budget = self.budget
        if not force and len([g for g in self.live_gates if g not in self.compiled_gates]) <= budget:
            return 0
        cyclic = self._cyclic_gates()
        pool = {g for g in self.gate_out if g not in self.compiled_gates and g not in cyclic}
        installed = 0
        guard = 0
        while pool and guard < 64:
            guard += 1
            best: set[tuple] | None = None
            for seed in list(pool):
                grown = self._grow(seed, pool)
                if grown is None:
                    continue
                if best is None or len(grown) > len(best):
                    best = grown
            if best is None:
                break
            unit = self._try_compile(best)
            if unit is None:
                # Drop one gate so a failing cluster cannot loop forever.
                pool.discard(next(iter(best)))
                continue
            self.compiled.append(unit)
            for gate in unit.outputs:
                self.compiled_gates.add(gate)
                pool.discard(gate)
            installed += 1
        self.live_gates = [g for g in self.gate_out if g not in self.compiled_gates]
        self.net_cache.clear()
        self._settled = False
        self.settle()
        return installed

    def _refresh_compiled(self) -> None:
        if not self.compiled:
            return
        guard = 0
        while guard < 8:
            guard += 1
            any_change = False
            for unit in self.compiled:
                if self._apply_unit(unit):
                    any_change = True
            if not any_change:
                break

    def _apply_unit(self, unit: CompiledUnit) -> bool:
        mask = 0
        i = 0
        while i < len(unit.inputs):
            if self.signal_level(unit.inputs[i]):
                mask |= 1 << i
            i += 1
        bits = unit.truth.get(mask, 0)
        changed = False
        i = 0
        while i < len(unit.outputs):
            gate = unit.outputs[i]
            bit = (bits >> i) & 1
            if self.gate_out.get(gate, 0) != bit:
                self.gate_out[gate] = bit
                self._invalidate_gate(gate)
                changed = True
                for consumer in self.consumers.get(gate, []):
                    if consumer not in self.compiled_gates:
                        self._pending.append(consumer)
            i += 1
        return changed


def grid_neighbor(pos: tuple, direction: int) -> tuple:
    """Unbounded integer grid used by unit tests and the adder router."""
    face, u, v, d = pos
    if direction == 0:
        return (face, u + 1, v, d)
    if direction == 1:
        return (face, u - 1, v, d)
    if direction == 2:
        return (face, u, v + 1, d)
    if direction == 3:
        return (face, u, v - 1, d)
    if direction == 4:
        return (face, u, v, d + 1)
    return (face, u, v, d - 1)
