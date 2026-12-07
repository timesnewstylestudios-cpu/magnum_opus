"""Voxel world: globe or wrapping flat fallback, edits, and circuits.

Storage is a deterministic column plus a sparse edit map, so saves stay
small. Chunks are only a meshing subdivision; the authoritative value is
``get``.
"""

from __future__ import annotations

import math
import threading

from magnum_opus import materials as M
from magnum_opus.analog import (
    DEFAULT_CAP_FARAD,
    AnalogField,
    advance_relaxation,
    series_resistor_ohms,
)
from magnum_opus.circuits import CircuitSim
from magnum_opus.config import (
    BLOCK_SIZE,
    CHUNK_SIZE,
    DEFAULT_MODE,
    DEFAULT_SEED,
    FACE_SIZE,
    INNER_RADIUS,
    MANTLE_TOP,
    SEA_LEVEL,
    SHELL_DEPTH,
    SIM_GATE_BUDGET,
)
from magnum_opus.coords import (
    NEG_D,
    POS_D,
    POS_U,
    cell_center_direction,
    cube_to_cell,
    step_flat,
    step_globe,
)
from magnum_opus.geom import add, length, mul, normalize, reject, sub
from magnum_opus.programs import COUNTER_TO_LAMPS
from magnum_opus.terminal import terminal_powers_lamp
from magnum_opus.terrain import generate_column


def pack_aux(facing: int, state: int = 0, roll: int = 0) -> int:
    return (facing & 7) | ((1 if state else 0) << 3) | ((1 if roll else 0) << 4)


def unpack_aux(aux: int) -> tuple[int, int, int]:
    return aux & 7, (aux >> 3) & 1, (aux >> 4) & 1


class World:
    def __init__(
        self,
        seed: int = DEFAULT_SEED,
        mode: str = DEFAULT_MODE,
        face_size: int = FACE_SIZE,
        depth: int = SHELL_DEPTH,
        inner_radius: float = INNER_RADIUS,
        block_size: float = BLOCK_SIZE,
        chunk_size: int = CHUNK_SIZE,
        sea_level: int = SEA_LEVEL,
        mantle_top: int = MANTLE_TOP,
        sim_budget: int = SIM_GATE_BUDGET,
    ) -> None:
        if mode not in ("globe", "flat"):
            raise ValueError("mode must be 'globe' or 'flat'")
        self.seed = int(seed)
        self.mode = mode
        self.face_size = int(face_size)
        self.depth = int(depth)
        self.inner_radius = float(inner_radius if mode == "globe" else 0.0)
        self.block_size = float(block_size)
        self.chunk_size = int(chunk_size)
        self.sea_level = int(sea_level)
        self.mantle_top = int(mantle_top)
        self.sim_budget = int(sim_budget)
        self.time_s = 0.0
        self.time_scale = 1.0
        self.survival = False
        self.item_counts: dict[int, int] = {}
        self.edits: dict[tuple, int] = {}
        self.aux: dict[tuple, int] = {}
        self.device_data: dict[tuple, dict] = {}
        self.terminal_masks: dict[tuple, int] = {}
        self.cpu_lamps: dict[tuple, bool] = {}
        self.rc_rising: dict[tuple, int] = {}
        self._columns: dict[tuple, list[int]] = {}
        self.dirty_chunks: set[tuple] = set()
        self.circuit = CircuitSim(self.step)
        self.analog = AnalogField()
        self.sim_level = "boolean"
        self.mesh_lock = threading.Lock()
        self.faces = 6 if mode == "globe" else 1

    # --- coordinates -----------------------------------------------------

    def step(self, pos: tuple, direction: int) -> tuple | None:
        if self.mode == "flat":
            return step_flat(pos, direction, self.face_size, self.depth)
        return step_globe(pos, direction, self.face_size, self.depth)

    def column(self, face: int, u: int, v: int) -> list[int]:
        key = (face, u, v)
        found = self._columns.get(key)
        if found is None:
            found = generate_column(
                self.seed,
                face,
                u,
                v,
                self.face_size,
                self.depth,
                self.sea_level,
                self.mantle_top,
                self.mode,
            )
            self._columns[key] = found
        return found

    def get(self, pos: tuple) -> int:
        face, u, v, d = pos
        if d < 0 or d >= self.depth:
            return M.AIR
        if self.mode == "flat":
            u %= self.face_size
            v %= self.face_size
            face = 0
            pos = (face, u, v, d)
        edited = self.edits.get(pos)
        if edited is not None:
            return edited
        return self.column(face, u, v)[d]

    def chunk_key(self, pos: tuple) -> tuple:
        face, u, v, d = pos
        cs = self.chunk_size
        return (face, u // cs, v // cs, d // cs)

    def iter_chunk_keys(self):
        cs = self.chunk_size
        nu = (self.face_size + cs - 1) // cs
        nv = (self.face_size + cs - 1) // cs
        nd = (self.depth + cs - 1) // cs
        face = 0
        while face < self.faces:
            cu = 0
            while cu < nu:
                cv = 0
                while cv < nv:
                    cd = 0
                    while cd < nd:
                        yield (face, cu, cv, cd)
                        cd += 1
                    cv += 1
                cu += 1
            face += 1

    def _mark_dirty(self, pos: tuple) -> None:
        self.dirty_chunks.add(self.chunk_key(pos))
        direction = 0
        while direction < 6:
            nxt = self.step(pos, direction)
            if nxt is not None:
                self.dirty_chunks.add(self.chunk_key(nxt))
            direction += 1

    def set_block(
        self,
        pos: tuple,
        mat: int,
        facing: int = 0,
        roll: int = 0,
        state: int = 0,
        sync: bool = True,
    ) -> None:
        face, u, v, d = pos
        if self.mode == "flat":
            u %= self.face_size
            v %= self.face_size
            face = 0
        pos = (face, u, v, d)
        if d < 0 or d >= self.depth:
            return
        base = self.column(face, u, v)[d]
        aux = pack_aux(facing, state, roll) if M.circuit_kind(mat) else 0
        if mat == base and aux == 0:
            self.edits.pop(pos, None)
            self.aux.pop(pos, None)
        else:
            self.edits[pos] = mat
            if aux:
                self.aux[pos] = aux
            else:
                self.aux.pop(pos, None)
            kept = (M.RESISTOR, M.TERMINAL, M.FURNACE, M.WORKBENCH, M.CHIP, M.CAPACITOR, M.WHEAT)
            if mat == M.RESISTOR and pos not in self.device_data:
                self.device_data[pos] = {"ohms": 1000.0}
            elif mat == M.CAPACITOR and pos not in self.device_data:
                self.device_data[pos] = {"farad": DEFAULT_CAP_FARAD, "volts": 0.0, "charging": 1}
            elif mat == M.WHEAT and pos not in self.device_data:
                self.device_data[pos] = {"growth_j": 0.0}
            elif mat == M.TERMINAL and "source" not in self.device_data.get(pos, {}):
                self.device_data[pos] = {"source": COUNTER_TO_LAMPS, "port_base": 0, "cursor": 0}
            elif mat == M.FURNACE and pos not in self.device_data:
                self.device_data[pos] = {"recipe": ""}
            elif mat == M.WORKBENCH and pos not in self.device_data:
                self.device_data[pos] = {"chip": ""}
            elif mat == M.CHIP and "chip" not in self.device_data.get(pos, {}):
                self.device_data[pos] = {"chip": "adder4"}
            elif mat not in kept:
                self.device_data.pop(pos, None)
        if mat == M.AIR:
            self.device_data.pop(pos, None)
            self.terminal_masks.pop(pos, None)
        self._mark_dirty(pos)
        if sync:
            self.resync_circuit()

    def toggle_switch_at(self, pos: tuple) -> bool:
        """Toggle a switch. Returns True when ``pos`` was a switch."""
        if self.get(pos) != M.SWITCH:
            return False
        facing, state, roll = unpack_aux(self.aux.get(pos, 0))
        state = 0 if state else 1
        self.aux[pos] = pack_aux(facing, state, roll)
        self.circuit.ensure()
        if pos in self.circuit.components:
            self.circuit.set_switch(pos, state, settle=True)
        else:
            self.resync_circuit()
        self._mark_dirty(pos)
        return True

    # --- circuits --------------------------------------------------------

    def resync_circuit(self) -> None:
        # Analog first so gate inputs can read voltages, then digital, then
        # analog again so gate outputs can drive the nodes they touch.
        self.analog.rebuild(self, gate_voltage_fn=None)
        self.circuit.external_level = self.analog.bit
        self.circuit.clear()
        digital = {"wire", "junction", "power", "switch", "lamp", "clock", "nand", "and", "or", "not", "xor"}
        for pos, mat in self.edits.items():
            kind = M.circuit_kind(mat)
            if kind not in digital:
                continue
            if pos in self.analog.claimed and kind in ("wire", "junction", "lamp"):
                continue
            facing, state, roll = unpack_aux(self.aux.get(pos, 0))
            self.circuit.place(pos, kind, facing=facing, roll=roll, state=state)
        for pos, mat in self.edits.items():
            if M.circuit_kind(mat) != "capacitor":
                continue
            if series_resistor_ohms(self, pos) is None:
                continue
            facing, _state, roll = unpack_aux(self.aux.get(pos, 0))
            charging = 1 if self.device_data.get(pos, {}).get("charging", 1) else 0
            # A huge period so the digital tick does not flip this source.
            # tick_rc owns the level.
            self.circuit.place(pos, "clock", facing=facing, roll=roll, state=charging, period=10**9)
        self.circuit.rebuild()
        live = len(self.circuit.live_gates)
        if live > self.sim_budget:
            self.circuit.adapt(self.sim_budget)
        else:
            self.circuit.settle()
        if self.analog.claimed:
            self.analog.rebuild(self, gate_voltage_fn=self._gate_drive)
            self.circuit.external_level = self.analog.bit
            self.circuit.settle()
        self.sim_level = self._sim_level_name()

    def _gate_drive(self, pos: tuple):
        for gate, level in self.circuit.gate_out.items():
            comp = self.circuit.components.get(gate)
            if comp is not None and self.step(gate, comp.facing) == pos:
                return 1 if level else 0
        return None

    def _sim_level_name(self) -> str:
        analog = self.analog.mode
        compiled = bool(self.circuit.compiled)
        if analog == "boolean":
            return "compiled" if compiled else "boolean"
        if compiled:
            return analog + "+compiled"
        return analog

    def adjust_resistor(self, pos: tuple, factor: float) -> float | None:
        if self.get(pos) != M.RESISTOR:
            return None
        data = self.device_data.setdefault(pos, {"ohms": 1000.0})
        ohms = float(data.get("ohms", 1000.0)) * factor
        if ohms < 1.0:
            ohms = 1.0
        if ohms > 1.0e9:
            ohms = 1.0e9
        data["ohms"] = ohms
        self.resync_circuit()
        return ohms

    def adjust_capacitor(self, pos: tuple, factor: float) -> float | None:
        if self.get(pos) != M.CAPACITOR:
            return None
        data = self.device_data.setdefault(pos, {"farad": DEFAULT_CAP_FARAD, "volts": 0.0, "charging": 1})
        farad = float(data.get("farad", DEFAULT_CAP_FARAD)) * factor
        if farad < 1.0e-12:
            farad = 1.0e-12
        if farad > 10.0:
            farad = 10.0
        data["farad"] = farad
        self.resync_circuit()
        return farad

    def tick_rc(self, dt: float) -> int:
        """Integrate every capacitor that has a series resistor. Returns rising edges."""
        self.rc_rising = {}
        total = 0
        for pos, mat in list(self.edits.items()):
            if mat != M.CAPACITOR:
                continue
            ohms = series_resistor_ohms(self, pos)
            if ohms is None:
                continue
            data = self.device_data.setdefault(pos, {"farad": DEFAULT_CAP_FARAD, "volts": 0.0, "charging": 1})
            volts, charging, edges = advance_relaxation(
                float(data.get("volts", 0.0)),
                bool(data.get("charging", 1)),
                ohms,
                float(data.get("farad", DEFAULT_CAP_FARAD)),
                dt,
            )
            data["volts"] = volts
            data["charging"] = 1 if charging else 0
            self.rc_rising[pos] = edges
            total += edges
            self.circuit.set_clock(pos, 1 if charging else 0, settle=True)
        return total

    def rc_edges_for(self, terminal_pos: tuple) -> int:
        """Rising edges of RC clocks wired to this terminal, this tick."""
        total = 0
        seen: set[tuple] = set()
        direction = 0
        while direction < 6:
            nxt = self.step(terminal_pos, direction)
            direction += 1
            if nxt is None:
                continue
            if self.get(nxt) == M.CAPACITOR and nxt not in seen:
                seen.add(nxt)
                total += self.rc_rising.get(nxt, 0)
                continue
            net = self.circuit.wire_net.get(nxt)
            if net is None:
                continue
            for kind, ident in self.circuit.net_drivers.get(net, []):
                if kind != "source" or ident in seen or self.get(ident) != M.CAPACITOR:
                    continue
                seen.add(ident)
                total += self.rc_rising.get(ident, 0)
        return total

    def lamp_lit(self, pos: tuple) -> bool:
        if self.get(pos) != M.LAMP:
            return False
        if self.cpu_lamps.get(pos):
            return True
        if self.analog.lamp_on(pos):
            return True
        if terminal_powers_lamp(self, pos):
            return True
        if pos in self.analog.claimed:
            return False
        return self.circuit.lamp_on(pos)

    # --- geometry --------------------------------------------------------

    def cell_center(self, pos: tuple) -> tuple[float, float, float]:
        face, u, v, d = pos
        if self.mode == "flat":
            bs = self.block_size
            return ((u + 0.5) * bs, (d + 0.5) * bs, (v + 0.5) * bs)
        direction = cell_center_direction(face, u, v, self.face_size)
        radius = self.inner_radius + (d + 0.5) * self.block_size
        return mul(direction, radius)

    def up_at(self, pos_xyz: tuple[float, float, float]) -> tuple[float, float, float]:
        if self.mode == "flat":
            return (0.0, 1.0, 0.0)
        return normalize(pos_xyz)

    def world_to_cell(self, point: tuple[float, float, float]) -> tuple | None:
        if self.mode == "flat":
            bs = self.block_size
            u = int(math.floor(point[0] / bs)) % self.face_size
            v = int(math.floor(point[2] / bs)) % self.face_size
            d = int(math.floor(point[1] / bs))
            if d < 0 or d >= self.depth:
                return None
            return (0, u, v, d)
        radius = length(point)
        inner = self.inner_radius
        outer = inner + self.depth * self.block_size
        if radius < inner or radius >= outer:
            return None
        d = int((radius - inner) / self.block_size)
        if d < 0:
            d = 0
        elif d >= self.depth:
            d = self.depth - 1
        face, u, v = cube_to_cell(point[0], point[1], point[2], self.face_size)
        return (face, u, v, d)

    def direction_vector(self, pos: tuple, direction: int) -> tuple[float, float, float]:
        if self.mode == "flat":
            table = ((1.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), (0.0, -1.0, 0.0))
            return table[direction]
        if direction == POS_D:
            face, u, v, _d = pos
            return cell_center_direction(face, u, v, self.face_size)
        if direction == NEG_D:
            face, u, v, _d = pos
            return mul(cell_center_direction(face, u, v, self.face_size), -1.0)
        nxt = self.step(pos, direction)
        if nxt is None:
            return (1.0, 0.0, 0.0)
        return normalize(sub(self.cell_center(nxt), self.cell_center(pos)))

    def best_facing(self, pos: tuple, forward: tuple[float, float, float]) -> int:
        best = 0
        best_dot = -1e9
        direction = 0
        while direction < 6:
            vec = self.direction_vector(pos, direction)
            dp = vec[0] * forward[0] + vec[1] * forward[1] + vec[2] * forward[2]
            if dp > best_dot:
                best_dot = dp
                best = direction
            direction += 1
        return best

    def raycast(
        self,
        origin: tuple[float, float, float],
        direction: tuple[float, float, float],
        max_dist: float = 6.0,
        step_m: float = 0.05,
    ) -> tuple[tuple, tuple | None] | None:
        mag = length(direction)
        if mag < 1e-8:
            return None
        direction = mul(direction, 1.0 / mag)
        prev = None
        t = 0.0
        while t <= max_dist:
            cell = self.world_to_cell(add(origin, mul(direction, t)))
            if cell is not None and self.get(cell) != M.AIR:
                return cell, prev
            prev = cell
            t += step_m
        return None

    def surface_depth(self, face: int, u: int, v: int) -> int:
        column = self.column(face, u, v)
        d = self.depth - 1
        while d >= 0:
            mat = self.edits.get((face, u, v, d), column[d])
            if mat != M.AIR and mat != M.WATER:
                return d
            d -= 1
        return 0

    def spawn_pose(self) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
        """Eye position and a horizon heading."""
        face = 4 if self.mode == "globe" else 0
        u = self.face_size // 2
        v = self.face_size // 2
        surf = self.surface_depth(face, u, v)
        if self.mode == "flat":
            bs = self.block_size
            eye = ((u + 0.5) * bs, (surf + 1) * bs + 1.7, (v + 0.5) * bs)
            return eye, (1.0, 0.0, 0.0)
        outward = cell_center_direction(face, u, v, self.face_size)
        radius = self.inner_radius + (surf + 1) * self.block_size + 1.7
        eye = mul(outward, radius)
        nxt = self.step((face, u, v, surf), POS_U)
        if nxt is None:
            heading = (1.0, 0.0, 0.0)
        else:
            ahead = mul(normalize(self.cell_center(nxt)), radius)
            heading = normalize(reject(sub(ahead, eye), outward))
        return eye, heading

    def support_radius(self, point: tuple[float, float, float], eye_height: float) -> float | None:
        """Radius to stand at so the feet rest on the first solid shell under ``point``.

        Flat worlds return a Y instead, via the same number (the caller checks mode).
        """
        if self.mode == "flat":
            cell = self.world_to_cell((point[0], point[1], point[2]))
            if cell is None:
                return None
            face, u, v, _d = cell
            d = self.depth - 1
            while d >= 0:
                if self.get((face, u, v, d)) != M.AIR:
                    return (d + 1) * self.block_size + eye_height
                d -= 1
            return eye_height
        direction = normalize(point)
        # March inward.
        radius = length(point)
        inner = self.inner_radius
        while radius > inner:
            cell = self.world_to_cell(mul(direction, radius))
            if cell is not None and self.get(cell) != M.AIR:
                _f, _u, _v, d = cell
                return self.inner_radius + (d + 1) * self.block_size + eye_height
            radius -= self.block_size * 0.5
        return None

    # --- save ------------------------------------------------------------

    def to_state(self, player: dict) -> dict:
        edits = []
        for pos, mat in sorted(self.edits.items()):
            edits.append([pos[0], pos[1], pos[2], pos[3], mat])
        aux = []
        for pos, value in sorted(self.aux.items()):
            aux.append([pos[0], pos[1], pos[2], pos[3], value])
        devices = []
        for pos, data in sorted(self.device_data.items()):
            item = {"pos": [pos[0], pos[1], pos[2], pos[3]]}
            for key, value in data.items():
                item[key] = value
            devices.append(item)
        counts = [[mat, count] for mat, count in sorted(self.item_counts.items())]
        return {
            "format": 3,
            "view_radius": None,
            "devices": devices,
            "survival": bool(self.survival),
            "counts": counts,
            "chips": [],
            "mode": self.mode,
            "seed": self.seed,
            "face_size": self.face_size,
            "depth": self.depth,
            "inner_radius": self.inner_radius if self.mode == "globe" else INNER_RADIUS,
            "block_size": self.block_size,
            "sea_level": self.sea_level,
            "mantle_top": self.mantle_top,
            "time_s": self.time_s,
            "time_scale": self.time_scale,
            "player": player,
            "edits": edits,
            "aux": aux,
        }

    def apply_state(self, state: dict) -> dict:
        if state.get("format") not in (1, 2, 3):
            raise ValueError(f"unsupported save format {state.get('format')}")
        self.survival = bool(state.get("survival", False))
        self.item_counts = {}
        for pair in state.get("counts", []):
            self.item_counts[int(pair[0])] = int(pair[1])
        for key in ("mode", "seed", "face_size", "depth"):
            if state.get(key) != getattr(self, key):
                raise ValueError(f"save {key}={state.get(key)} does not match this world ({getattr(self, key)})")
        self.time_s = float(state.get("time_s", 0.0))
        self.time_scale = float(state.get("time_scale", 1.0))
        self.edits = {}
        self.aux = {}
        self.dirty_chunks.clear()
        for item in state.get("edits", []):
            pos = (int(item[0]), int(item[1]), int(item[2]), int(item[3]))
            self.edits[pos] = int(item[4])
            self._mark_dirty(pos)
        for item in state.get("aux", []):
            pos = (int(item[0]), int(item[1]), int(item[2]), int(item[3]))
            self.aux[pos] = int(item[4])
        self.device_data = {}
        self.terminal_masks = {}
        for item in state.get("devices", []):
            raw = item.get("pos")
            if not raw or len(raw) != 4:
                continue
            pos = (int(raw[0]), int(raw[1]), int(raw[2]), int(raw[3]))
            self.device_data[pos] = {key: value for key, value in item.items() if key != "pos"}
        self.resync_circuit()
        return state.get("player", {})


def world_from_state(state: dict) -> tuple[World, dict]:
    from magnum_opus.savefile import migrate

    state = migrate(dict(state))
    world = World(
        seed=int(state["seed"]),
        mode=str(state["mode"]),
        face_size=int(state["face_size"]),
        depth=int(state["depth"]),
        inner_radius=float(state.get("inner_radius", INNER_RADIUS)),
        block_size=float(state.get("block_size", BLOCK_SIZE)),
        sea_level=int(state.get("sea_level", SEA_LEVEL)),
        mantle_top=int(state.get("mantle_top", MANTLE_TOP)),
    )
    player = world.apply_state(state)
    return world, player
