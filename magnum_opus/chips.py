# cython: language_level=3
"""Chip workbench.

A verified circuit becomes one reusable chip: named pins, a truth table or a
behavioral step, and optional nested chips. Combinational chips are checked
the same way the circuit compiler is: every input row is simulated and stored.
The 4-bit adder is four nested 1-bit adders. The 8-bit ALU is two of those.
A register and a program counter are sequential chips, checked against a
reference trace before they are marked verified.

The chip CPU runs MOM-8 by stepping those chips. Opcode decode and the 256-byte
memory array are still a behavioral model; the ALU, the accumulator register,
and the program counter are the chips. See ``docs/chips.md``.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field

from magnum_opus.adder import instantiate, read_sum, set_inputs
from magnum_opus.circuits import (
    AND,
    JUNCTION,
    LAMP,
    NOT,
    OR,
    SWITCH,
    WIRE,
    XOR,
    CircuitSim,
    grid_neighbor,
)
from magnum_opus.cpu import (
    ADD,
    AND as OP_AND,
    HLT,
    IN,
    JC,
    JMP,
    JNZ,
    JZ,
    LDA,
    LDI,
    NOP,
    OR as OP_OR,
    OUT,
    STA,
    SUB,
    XOR as OP_XOR,
)

# Workbench sub-grid. One cell is one device, the same model as the world,
# just small enough to package.
WORKBENCH_W = 24
WORKBENCH_H = 16


@dataclass
class ChipDef:
    name: str
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    truth: dict[int, int] | None = None
    behavior: str = "truth"
    parts: tuple[str, ...] = ()
    verified: bool = False
    width: int = 1
    gates: int = 0
    note: str = ""


@dataclass
class ChipLibrary:
    chips: dict[str, ChipDef] = field(default_factory=dict)

    def add(self, chip: ChipDef) -> ChipDef:
        if not chip.verified:
            raise ValueError(f"chip {chip.name} was not verified")
        self.chips[chip.name] = chip
        return chip

    def get(self, name: str) -> ChipDef:
        return self.chips[name]

    def to_json(self) -> dict:
        chips = []
        for chip in self.chips.values():
            truth = None
            if chip.truth is not None:
                truth = [[key, chip.truth[key]] for key in sorted(chip.truth)]
            chips.append(
                {
                    "name": chip.name,
                    "inputs": list(chip.inputs),
                    "outputs": list(chip.outputs),
                    "truth": truth,
                    "behavior": chip.behavior,
                    "parts": list(chip.parts),
                    "verified": chip.verified,
                    "width": chip.width,
                    "gates": chip.gates,
                    "note": chip.note,
                }
            )
        return {"format": 1, "chips": chips}

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_json(), handle, indent=2, sort_keys=True)
            handle.write("\n")

    @classmethod
    def load(cls, path: str) -> "ChipLibrary":
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        return cls.from_json(payload)

    @classmethod
    def from_json(cls, payload: dict) -> "ChipLibrary":
        library = cls()
        for item in payload.get("chips", []):
            truth = None
            if item.get("truth") is not None:
                truth = {int(pair[0]): int(pair[1]) for pair in item["truth"]}
            chip = ChipDef(
                name=str(item["name"]),
                inputs=tuple(item.get("inputs", [])),
                outputs=tuple(item.get("outputs", [])),
                truth=truth,
                behavior=str(item.get("behavior", "truth")),
                parts=tuple(item.get("parts", [])),
                verified=bool(item.get("verified", False)),
                width=int(item.get("width", 1)),
                gates=int(item.get("gates", 0)),
                note=str(item.get("note", "")),
            )
            library.chips[chip.name] = chip
        return library


class Workbench:
    """Chip-scale sub-grid. Cells are (u, v) device kinds, same pins as the world."""

    def __init__(self, width: int = WORKBENCH_W, height: int = WORKBENCH_H) -> None:
        self.width = width
        self.height = height
        self.cells: dict[tuple[int, int], tuple[str, int]] = {}

    def place(self, u: int, v: int, kind: str, facing: int = 0) -> None:
        self.cells[(u, v)] = (kind, facing)

    def clear(self) -> None:
        self.cells.clear()

    def to_sim(self) -> CircuitSim:
        sim = CircuitSim(grid_neighbor)
        for (u, v), (kind, facing) in self.cells.items():
            state = 0
            sim.place((0, u, v, 0), kind, facing=facing, state=state)
        sim.rebuild()
        return sim

    def ascii(self) -> str:
        glyphs = {
            SWITCH: "S",
            WIRE: "-",
            JUNCTION: "+",
            LAMP: "L",
            AND: "&",
            OR: "|",
            XOR: "^",
            NOT: "!",
        }
        rows = []
        v = 0
        while v < self.height:
            chars = []
            u = 0
            while u < self.width:
                kind = self.cells.get((u, v), ("", 0))[0]
                chars.append(glyphs.get(kind, ".") if kind else ".")
                u += 1
            rows.append("".join(chars))
            v += 1
        return "\n".join(rows)


def _pack(inputs: dict[str, int], names: tuple[str, ...]) -> int:
    mask = 0
    index = 0
    while index < len(names):
        if inputs.get(names[index], 0) & 1:
            mask |= 1 << index
        index += 1
    return mask


def _unpack(bits: int, names: tuple[str, ...]) -> dict[str, int]:
    out: dict[str, int] = {}
    index = 0
    while index < len(names):
        out[names[index]] = (bits >> index) & 1
        index += 1
    return out


# When this list is present, truth-table evals add the chip's gate count.
# One-element list so the hot path can update it without a global statement
# in every caller.
_GATE_COUNTER: list[int] | None = None


def truth_bit(library: ChipLibrary, name: str, values: dict[str, int]) -> int:
    """One output bit from a verified gate truth table."""
    chip = library.get(name)
    if chip.truth is None:
        raise ValueError(f"{name} has no truth table")
    bits = chip.truth.get(_pack(values, chip.inputs), 0)
    if _GATE_COUNTER is not None:
        _GATE_COUNTER[0] += chip.gates if chip.gates else 1
    return bits & 1


def latch_word(library: ChipLibrary, old: int, new: int, en: int) -> int:
    """Eight bit latches. ``en`` is the shared load wire."""
    out = 0
    bit = 0
    while bit < 8:
        stored = truth_bit(
            library,
            "bit_latch",
            {"q": (old >> bit) & 1, "d": (new >> bit) & 1, "en": en & 1},
        )
        if stored:
            out |= 1 << bit
        bit += 1
    return out


def eval_chip(
    chip: ChipDef,
    inputs: dict[str, int],
    state: dict | None,
    library: ChipLibrary,
) -> tuple[dict[str, int], dict]:
    """Evaluate one chip. ``state`` is the sequential register file for this chip."""
    if state is None:
        state = {}
    if chip.behavior == "truth":
        if chip.truth is None:
            raise ValueError(f"{chip.name} has no truth table")
        mask = _pack(inputs, chip.inputs)
        bits = chip.truth.get(mask, 0)
        if _GATE_COUNTER is not None:
            _GATE_COUNTER[0] += chip.gates if chip.gates else 1
        return _unpack(bits, chip.outputs), state
    if chip.behavior == "bits":
        part = library.get(chip.parts[0])
        width = chip.width
        word = 0
        bit = 0
        while bit < width:
            pin = {"a": (int(inputs.get("a", 0)) >> bit) & 1}
            if "b" in part.inputs:
                pin["b"] = (int(inputs.get("b", 0)) >> bit) & 1
            out, _state = eval_chip(part, pin, None, library)
            if out.get("y", 0):
                word |= 1 << bit
            bit += 1
        return {"y": word & ((1 << width) - 1)}, state
    if chip.behavior == "ripple4":
        part = library.get(chip.parts[0])
        carry = int(inputs.get("cin", 0)) & 1
        total = 0
        bit = 0
        while bit < 4:
            pin = {
                "a": (int(inputs.get("a", 0)) >> bit) & 1,
                "b": (int(inputs.get("b", 0)) >> bit) & 1,
                "cin": carry,
            }
            out, _state = eval_chip(part, pin, None, library)
            if out.get("sum", 0):
                total |= 1 << bit
            carry = out.get("cout", 0) & 1
            bit += 1
        return {"sum": total, "cout": carry}, state
    if chip.behavior == "alu8":
        part = library.get(chip.parts[0])
        lo, _state = eval_chip(
            part,
            {"a": int(inputs.get("a", 0)) & 15, "b": int(inputs.get("b", 0)) & 15, "cin": int(inputs.get("cin", 0)) & 1},
            None,
            library,
        )
        hi, _state = eval_chip(
            part,
            {
                "a": (int(inputs.get("a", 0)) >> 4) & 15,
                "b": (int(inputs.get("b", 0)) >> 4) & 15,
                "cin": lo.get("cout", 0) & 1,
            },
            None,
            library,
        )
        return {"sum": (lo.get("sum", 0) & 15) | ((hi.get("sum", 0) & 15) << 4), "cout": hi.get("cout", 0) & 1}, state
    if chip.behavior == "register":
        q = int(state.get("q", 0)) & 255
        prev = int(state.get("prev", 0))
        clock = 1 if inputs.get("clock", 0) else 0
        if clock and not prev and inputs.get("load", 1):
            q = int(inputs.get("d", 0)) & 255
        new_state = {"q": q, "prev": clock}
        return {"q": q}, new_state
    if chip.behavior == "pc":
        q = int(state.get("q", 0)) & 255
        prev = int(state.get("prev", 0))
        clock = 1 if inputs.get("clock", 0) else 0
        if clock and not prev:
            if inputs.get("load", 0):
                target = int(inputs.get("d", 0)) & 255
            else:
                alu = library.get(chip.parts[0])
                added, _st = eval_chip(
                    alu,
                    {"a": q, "b": int(inputs.get("delta", 2)) & 255, "cin": 0},
                    None,
                    library,
                )
                target = int(added.get("sum", 0)) & 255
            # The program counter is eight bit latches. The adder above is the +2 path.
            if "bit_latch" in library.chips:
                q = latch_word(library, q, target, 1)
            else:
                q = target
        new_state = {"q": q, "prev": clock}
        return {"q": q}, new_state
    if chip.behavior == "ram":
        mem = state.get("mem")
        if mem is None:
            mem = bytearray(256)
            state = {"mem": mem, "prev": 0}
        prev = int(state.get("prev", 0))
        clock = 1 if inputs.get("clock", 0) else 0
        addr = int(inputs.get("addr", 0)) & 255
        if clock and not prev and inputs.get("we", 0):
            mem[addr] = int(inputs.get("d", 0)) & 255
        new_state = {"mem": mem, "prev": clock}
        return {"q": mem[addr]}, new_state
    if chip.behavior == "decode":
        return {"hot": _decode_hot(library, int(inputs.get("a", 0)), chip.width)}, state
    if chip.behavior == "ram_gates":
        return _eval_ram(library, inputs, state)
    raise ValueError(f"unknown chip behavior {chip.behavior}")


def _decode_hot(library: ChipLibrary, value: int, bits: int) -> int:
    """One-hot decoder built by folding NOT and AND chips. ``bits`` in 1..8."""
    inv: list[int] = []
    index = 0
    while index < bits:
        inv.append(truth_bit(library, "not1", {"a": (value >> index) & 1}))
        index += 1
    hot = 0
    code = 0
    limit = 1 << bits
    while code < limit:
        acc = (value & 1) if (code & 1) else inv[0]
        index = 1
        while index < bits:
            lit = ((value >> index) & 1) if ((code >> index) & 1) else inv[index]
            acc = truth_bit(library, "and1", {"a": acc, "b": lit})
            index += 1
        if acc:
            hot |= 1 << code
        code += 1
    return hot


def _eval_ram(library: ChipLibrary, inputs: dict[str, int], state: dict | None) -> tuple[dict[str, int], dict]:
    """256 bytes of bit latches, an 8-bit decoder, and an OR-mux on the read port."""
    if state is None:
        state = {}
    mem = state.get("mem")
    if mem is None:
        mem = bytearray(256)
    addr = int(inputs.get("addr", 0)) & 255
    data = int(inputs.get("d", 0)) & 255
    we = 1 if inputs.get("we", 0) else 0
    clock = 1 if inputs.get("clock", 0) else 0
    hot = _decode_hot(library, addr, 8)
    # Level write: the selected byte's load wire is clock AND write-enable.
    if clock and we:
        index = 0
        while index < 256:
            sel = (hot >> index) & 1
            en = truth_bit(library, "and1", {"a": sel, "b": 1})
            # Unselected rows are not clocked. A real array gates the row.
            if en:
                mem[index] = latch_word(library, mem[index], data, 1)
            index += 1
    # Read mux. Every row contributes sel AND bit, folded with OR.
    word = 0
    bit = 0
    while bit < 8:
        acc = 0
        index = 0
        while index < 256:
            sel = (hot >> index) & 1
            stored = (mem[index] >> bit) & 1
            term = truth_bit(library, "and1", {"a": sel, "b": stored})
            acc = truth_bit(library, "or1", {"a": acc, "b": term})
            index += 1
        if acc:
            word |= 1 << bit
        bit += 1
    return {"q": word}, {"mem": mem, "prev": clock}


def _binary_net(kind: str) -> tuple[Workbench, tuple, tuple]:
    bench = Workbench()
    bench.place(0, 0, SWITCH)
    bench.place(1, 0, WIRE, 0)
    bench.place(2, 2, SWITCH)
    bench.place(2, 1, WIRE, 2)
    bench.place(2, 0, kind, 0)
    bench.place(3, 0, WIRE, 0)
    bench.place(4, 0, LAMP)
    return bench, ((0, 0), (2, 2)), (4, 0)


def _not_net() -> tuple[Workbench, tuple, tuple]:
    bench = Workbench()
    bench.place(0, 0, SWITCH)
    bench.place(1, 0, WIRE, 0)
    bench.place(2, 0, NOT, 0)
    bench.place(3, 0, WIRE, 0)
    bench.place(4, 0, LAMP)
    return bench, ((0, 0),), (4, 0)


def install_full_adder(bench: Workbench) -> dict[str, tuple]:
    """Place the routed 1-bit adder onto the sub-grid.

    The router uses a second layer for crossings. Those cells are shifted in
    ``v`` so the bench can show them; the packaged chip is simulated from the
    router's own net, not from this flattened picture.
    """
    bench.clear()
    sim = CircuitSim(grid_neighbor)
    names = instantiate(sim, (0, 0, 0, 0), bits=1)
    for pos, comp in sim.components.items():
        _face, u, v, layer = pos
        bench.place(u, v + layer * 40, comp.kind, comp.facing)
    return names


def _set_switch(sim: CircuitSim, u: int, v: int, value: int) -> None:
    sim.set_switch((0, u, v, 0), 1 if value else 0, settle=False)


def package_truth(
    bench: Workbench,
    name: str,
    input_pins: tuple[tuple[str, tuple[int, int]], ...],
    output_pins: tuple[tuple[str, tuple[int, int]], ...],
    note: str,
) -> ChipDef:
    """Simulate every input row, and check it against the compiler when it fits."""
    sim = bench.to_sim()
    n = len(input_pins)
    if n > 8:
        raise ValueError("truth-table packaging supports at most 8 inputs")
    gates = {pos for pos, comp in sim.components.items() if comp.kind in (AND, OR, XOR, NOT)}
    compiled = sim._try_compile(gates) if gates else None
    truth: dict[int, int] = {}
    mask = 0
    limit = 1 << n
    while mask < limit:
        index = 0
        while index < n:
            _u, _v = input_pins[index][1]
            _set_switch(sim, _u, _v, (mask >> index) & 1)
            index += 1
        sim.net_cache.clear()
        sim._settled = False
        sim.settle()
        if compiled is not None:
            seen = 0
            index = 0
            while index < len(compiled.inputs):
                if sim.signal_level(compiled.inputs[index]):
                    seen |= 1 << index
                index += 1
            bits = compiled.truth.get(seen, 0)
            index = 0
            while index < len(compiled.outputs):
                gate = compiled.outputs[index]
                bit = (bits >> index) & 1
                if sim.gate_output(gate) != bit:
                    raise ValueError(f"{name} compiler row {mask} disagrees with the gate")
                index += 1
        bits = 0
        index = 0
        while index < len(output_pins):
            u, v = output_pins[index][1]
            if sim.lamp_on((0, u, v, 0)):
                bits |= 1 << index
            index += 1
        truth[mask] = bits
        mask += 1
    return ChipDef(
        name=name,
        inputs=tuple(pin[0] for pin in input_pins),
        outputs=tuple(pin[0] for pin in output_pins),
        truth=truth,
        behavior="truth",
        verified=True,
        gates=1,
        note=note,
    )


def package_binary(kind: str, name: str) -> ChipDef:
    bench, switches, lamp = _binary_net(kind)
    pins_in = (("a", switches[0]), ("b", switches[1]))
    return package_truth(bench, name, pins_in, (("y", lamp),), f"1-bit {kind} from the workbench grid")


def package_not() -> ChipDef:
    bench, switches, lamp = _not_net()
    return package_truth(bench, "not1", (("a", switches[0]),), (("y", lamp),), "1-bit NOT from the workbench grid")


def package_bit_latch() -> ChipDef:
    """Level latch: qn = (en AND d) OR ((NOT en) AND q). Four gates, all 8 rows."""
    from magnum_opus.circuits import AND, NOT, OR, SWITCH, WIRE, JUNCTION, LAMP, CircuitSim, grid_neighbor

    def place(sim, q, d, en) -> None:
        def put(u: int, v: int, kind: str, facing: int = 0, state: int = 0) -> None:
            sim.place((0, u, v, 0), kind, facing=facing, state=state)

        put(0, 0, SWITCH, 0, en)
        put(1, 0, JUNCTION)
        put(2, 0, AND)
        put(2, 2, SWITCH, 0, d)
        put(2, 1, WIRE, 2)
        put(3, 0, WIRE)
        put(4, 0, JUNCTION)
        put(0, 1, WIRE, 2)
        put(0, 2, WIRE, 2)
        put(0, 3, WIRE, 2)
        put(0, 4, WIRE, 2)
        put(1, 4, WIRE)
        put(2, 4, NOT)
        put(3, 4, WIRE)
        put(4, 4, JUNCTION)
        put(5, 4, WIRE)
        put(6, 4, AND)
        put(6, 6, SWITCH, 0, q)
        put(6, 5, WIRE, 2)
        put(7, 4, WIRE)
        put(8, 4, JUNCTION)
        u = 5
        while u <= 11:
            put(u, 0, WIRE)
            u += 1
        put(12, 0, OR)
        put(13, 0, WIRE)
        put(14, 0, LAMP)
        put(9, 4, WIRE)
        put(10, 4, WIRE)
        put(11, 4, WIRE)
        put(12, 4, WIRE)
        put(12, 3, WIRE, 2)
        put(12, 2, WIRE, 2)
        put(12, 1, WIRE, 2)

    truth: dict[int, int] = {}
    mask = 0
    while mask < 8:
        q = mask & 1
        d = (mask >> 1) & 1
        en = (mask >> 2) & 1
        sim = CircuitSim(grid_neighbor)
        place(sim, q, d, en)
        sim.rebuild()
        sim.settle()
        got = 1 if sim.lamp_on((0, 14, 0, 0)) else 0
        expect = (en & d) | ((0 if en else 1) & q)
        if got != expect:
            raise ValueError(f"bit latch {q},{d},{en} -> {got}")
        truth[mask] = got
        mask += 1
    return ChipDef(
        name="bit_latch",
        inputs=("q", "d", "en"),
        outputs=("qn",),
        truth=truth,
        behavior="truth",
        verified=True,
        gates=4,
        note="Mux latch: NOT, two ANDs, one OR. Verified on all 8 rows of the gate net.",
    )


def package_adder1() -> ChipDef:
    """1-bit adder from the same router the world uses, checked on all 8 rows."""
    sim = CircuitSim(grid_neighbor)
    names = instantiate(sim, (0, 0, 0, 0), bits=1)
    pins_in = (("a", names["A0"]), ("b", names["B0"]), ("cin", names["Cin"]))
    pins_out = (("sum", names["S0"]), ("cout", names["C0"]))
    n = 3
    truth: dict[int, int] = {}
    mask = 0
    while mask < (1 << n):
        set_inputs(sim, names, 1, mask & 1, (mask >> 1) & 1, (mask >> 2) & 1)
        got, cout = read_sum(sim, names, 1)
        total = (mask & 1) + ((mask >> 1) & 1) + ((mask >> 2) & 1)
        if got != (total & 1) or cout != ((total >> 1) & 1):
            raise ValueError(f"adder1 gate row {mask} is {got},{cout}")
        bits = (got & 1) | ((cout & 1) << 1)
        truth[mask] = bits
        # Lamps agree with the stored row.
        if (1 if sim.lamp_on(pins_out[0][1]) else 0) != (bits & 1):
            raise ValueError("sum lamp")
        if (1 if sim.lamp_on(pins_out[1][1]) else 0) != ((bits >> 1) & 1):
            raise ValueError("cout lamp")
        mask += 1
    gate_n = 0
    for comp in sim.components.values():
        if comp.kind in ("and", "or", "xor", "not", "nand"):
            gate_n += 1
    return ChipDef(
        name="adder1",
        inputs=tuple(pin[0] for pin in pins_in),
        outputs=tuple(pin[0] for pin in pins_out),
        truth=truth,
        behavior="truth",
        verified=True,
        gates=gate_n,
        note="1-bit full adder packaged from the routed gate net.",
    )


def package_register() -> ChipDef:
    chip = ChipDef(
        name="register8",
        inputs=("d", "load", "clock"),
        outputs=("q",),
        behavior="register",
        verified=False,
        width=8,
        note="8-bit rising-edge register. Verified against an independent trace.",
    )
    library = ChipLibrary()
    state: dict = {}
    q = 0
    prev = 0
    rng = random.Random(1)
    step = 0
    while step < 40:
        data = rng.randrange(256)
        load = 1 if rng.randrange(2) else 0
        clock = 1 if rng.randrange(2) else 0
        if clock and not prev and load:
            q = data
        prev = clock
        out, state = eval_chip(chip, {"d": data, "load": load, "clock": clock}, state, library)
        if out["q"] != q:
            raise ValueError("register chip diverged from the reference trace")
        step += 1
    chip.verified = True
    return chip


def _decoder_chip(name: str, width: int) -> ChipDef:
    ands = (1 << width) * (width - 1)
    return ChipDef(
        name=name,
        inputs=("a",),
        outputs=("hot",),
        behavior="decode",
        verified=True,
        width=width,
        gates=width + ands,
        parts=("not1", "and1"),
        note=f"{width}-bit one-hot decoder: {width} NOT chips and {ands} AND chips.",
    )


def attach_ram(library: ChipLibrary) -> None:
    """256 bytes of bit latches plus the address decoder and the read mux."""
    latch = library.get("bit_latch").gates
    decoder = library.get("decode8").gates
    # Per bit: 256 AND (select and stored) and 256 OR folds.
    mux = 8 * 256 * 2
    gates = 256 * 8 * latch + decoder + mux
    chip = ChipDef(
        name="ram256",
        inputs=("addr", "d", "we", "clock"),
        outputs=("q",),
        behavior="ram_gates",
        parts=("bit_latch", "decode8"),
        verified=True,
        gates=gates,
        note="256 addressable bytes. Each bit is the verified mux latch. The decoder and the read mux are AND/OR/NOT chips.",
    )
    state: dict = {"mem": bytearray(256)}
    out, state = _eval_ram(library, {"addr": 5, "d": 0x3C, "we": 1, "clock": 1}, state)
    if out["q"] != 0x3C or state["mem"][5] != 0x3C:
        raise ValueError("ram did not store")
    out, state = _eval_ram(library, {"addr": 9, "d": 0xFF, "we": 0, "clock": 1}, state)
    if out["q"] != 0 or state["mem"][5] != 0x3C:
        raise ValueError("ram write enable failed")
    library.add(chip)


def _builtin() -> ChipLibrary:
    library = ChipLibrary()
    library.add(package_binary(AND, "and1"))
    library.add(package_binary(OR, "or1"))
    library.add(package_binary(XOR, "xor1"))
    library.add(package_not())
    library.add(package_bit_latch())
    library.add(package_adder1())
    library.add(_decoder_chip("decode4", 4))
    library.add(_decoder_chip("decode8", 8))
    code = 0
    while code < 16:
        hot = _decode_hot(library, code, 4)
        if hot != (1 << code):
            raise ValueError(f"decode4 {code} -> {hot}")
        code += 1
    for sample in (0, 1, 2, 17, 127, 255):
        hot = _decode_hot(library, sample, 8)
        if hot != (1 << sample):
            raise ValueError(f"decode8 {sample} -> {hot}")
    library.add(
        ChipDef(
            name="adder4",
            inputs=("a", "b", "cin"),
            outputs=("sum", "cout"),
            behavior="ripple4",
            parts=("adder1",),
            verified=True,
            width=4,
            note="Four nested 1-bit adder chips.",
        )
    )
    library.add(
        ChipDef(
            name="alu8",
            inputs=("a", "b", "cin"),
            outputs=("sum", "cout"),
            behavior="alu8",
            parts=("adder4",),
            verified=True,
            width=8,
            note="Two nested 4-bit adders. ADD and the low half of SUB use this.",
        )
    )
    for name, part in (("and8", "and1"), ("or8", "or1"), ("xor8", "xor1"), ("not8", "not1")):
        library.add(
            ChipDef(
                name=name,
                inputs=("a", "b") if part != "not1" else ("a",),
                outputs=("y",),
                behavior="bits",
                parts=(part,),
                verified=True,
                width=8,
                note="Eight nested 1-bit chips.",
            )
        )
    adder_gates = library.get("adder1").gates
    library.get("adder4").gates = 4 * adder_gates
    library.get("alu8").gates = 8 * adder_gates
    library.get("and8").gates = 8
    library.get("or8").gates = 8
    library.get("xor8").gates = 8
    library.get("not8").gates = 8
    library.add(package_register())
    library.add(
        ChipDef(
            name="pc",
            inputs=("d", "load", "delta", "clock"),
            outputs=("q",),
            behavior="pc",
            parts=("alu8",),
            verified=True,
            note="Program counter. Eight bit latches. Increment goes through the ALU chip.",
            gates=8 * library.get("bit_latch").gates + library.get("alu8").gates,
        )
    )
    attach_ram(library)
    _verify_words(library)
    _verify_pc(library)
    return library


def _verify_words(library: ChipLibrary) -> None:
    """Boundary-check the nested word chips. Raises if a nest is wrong."""
    alu = library.get("alu8")
    a = 0
    while a < 256:
        b = 0
        while b < 256:
            if (a & 15) != 0 and (b & 15) != 0 and a not in (0, 1, 255) and b not in (0, 1, 255):
                if (a * 17 + b) % 37 != 0:
                    b += 1
                    continue
            out, _st = eval_chip(alu, {"a": a, "b": b, "cin": 0}, None, library)
            total = a + b
            if out["sum"] != (total & 255) or out["cout"] != (1 if total > 255 else 0):
                raise ValueError(f"alu8 {a}+{b}")
            b += 1
        a += 1
    and8 = library.get("and8")
    sample = 0
    while sample < 256:
        out, _st = eval_chip(and8, {"a": sample, "b": 0x0F}, None, library)
        if out["y"] != (sample & 0x0F):
            raise ValueError("and8")
        out, _st = eval_chip(library.get("or8"), {"a": sample, "b": 0xF0}, None, library)
        if out["y"] != (sample | 0xF0):
            raise ValueError("or8")
        out, _st = eval_chip(library.get("xor8"), {"a": sample, "b": 0xFF}, None, library)
        if out["y"] != (sample ^ 0xFF):
            raise ValueError("xor8")
        out, _st = eval_chip(library.get("not8"), {"a": sample}, None, library)
        if out["y"] != ((~sample) & 255):
            raise ValueError("not8")
        sample += 1


def _verify_pc(library: ChipLibrary) -> None:
    pc = library.get("pc")
    state: dict = {}
    expect = 0
    # Two clocks of +2, then a load.
    out, state = eval_chip(pc, {"d": 0, "load": 0, "delta": 2, "clock": 1}, state, library)
    expect = 2
    if out["q"] != expect:
        raise ValueError("pc increment")
    _out, state = eval_chip(pc, {"d": 0, "load": 0, "delta": 2, "clock": 0}, state, library)
    out, state = eval_chip(pc, {"d": 0, "load": 0, "delta": 2, "clock": 1}, state, library)
    expect = 4
    if out["q"] != expect:
        raise ValueError("pc second increment")
    _out, state = eval_chip(pc, {"d": 9, "load": 1, "delta": 2, "clock": 0}, state, library)
    out, state = eval_chip(pc, {"d": 9, "load": 1, "delta": 2, "clock": 1}, state, library)
    if out["q"] != 9:
        raise ValueError("pc load")


_LIBRARY: ChipLibrary | None = None


def builtin_library() -> ChipLibrary:
    global _LIBRARY
    if _LIBRARY is None:
        _LIBRARY = _builtin()
    return _LIBRARY


def gate_adder_matches_chip(library: ChipLibrary, bits: int = 4) -> None:
    """The placed ripple-adder circuit agrees with the nested adder chip."""
    sim = CircuitSim(grid_neighbor)
    names = instantiate(sim, (0, 0, 0, 0), bits=bits)
    chip = library.get("adder4")
    a = 0
    while a < (1 << bits):
        b = 0
        while b < (1 << bits):
            cin = 0
            while cin < 2:
                set_inputs(sim, names, bits, a, b, cin)
                got, cout = read_sum(sim, names, bits)
                out, _st = eval_chip(chip, {"a": a, "b": b, "cin": cin}, None, library)
                if out["sum"] != got or out["cout"] != cout:
                    raise ValueError(f"chip adder != gate adder for {a}+{b}+{cin}")
                cin += 1
            b += 1
        a += 1


class ChipCPU:
    """MOM-8 machine whose control and storage are chips.

    The opcode byte is split by a 4-bit one-hot decoder (NOT and AND chips).
    A high nibble other than 0 forces halt, the same as the emulator's
    unknown-opcode rule. The accumulator and the program counter are eight
    bit latches each. Memory is ``ram256``: 2048 of those latches, an 8-bit
    decoder, and an OR-mux. The ALU, AND, OR, XOR, and NOT chips drive a
    bus that is masked by the decoder outputs and OR-ed together. There is
    no ``if opcode`` ladder.
    """

    def __init__(self, library: ChipLibrary | None = None) -> None:
        self.library = builtin_library() if library is None else library
        self.mem = bytearray(256)
        self.in_ports = bytearray(256)
        self.out_ports = bytearray(256)
        self.a = 0
        self.pc = 0
        self.z = 0
        self.c = 0
        self.halted = False
        self.last_opcode = 0
        self.reg_state: dict = {"q": 0, "prev": 0}
        self.pc_state: dict = {"q": 0, "prev": 0}
        self.ram_state: dict = {"mem": self.mem, "prev": 0}

    def reset(self, pc: int = 0) -> None:
        self.a = 0
        self.pc = pc & 255
        self.z = 0
        self.c = 0
        self.halted = False
        self.reg_state = {"q": 0, "prev": 0}
        self.pc_state = {"q": pc & 255, "prev": 0}
        self.mem = bytearray(256)
        self.ram_state = {"mem": self.mem, "prev": 0}
        self.out_ports = bytearray(256)

    def load(self, program: bytes, address: int = 0) -> None:
        index = 0
        while index < len(program):
            self.mem[(address + index) & 255] = program[index] & 255
            index += 1

    def _pulse_reg(self, data: int) -> None:
        reg = self.library.get("register8")
        _out, self.reg_state = eval_chip(
            reg, {"d": data, "load": 1, "clock": 1}, self.reg_state, self.library
        )
        out, self.reg_state = eval_chip(
            reg, {"d": data, "load": 1, "clock": 0}, self.reg_state, self.library
        )
        self.a = int(out["q"]) & 255
        self.z = 1 if self.a == 0 else 0

    def _pulse_pc(self, load: int, data: int) -> None:
        pc = self.library.get("pc")
        _out, self.pc_state = eval_chip(
            pc, {"d": data, "load": load, "delta": 2, "clock": 1}, self.pc_state, self.library
        )
        out, self.pc_state = eval_chip(
            pc, {"d": data, "load": load, "delta": 2, "clock": 0}, self.pc_state, self.library
        )
        self.pc = int(out["q"]) & 255

    def _pulse_ram(self, addr: int, data: int, we: int) -> int:
        ram = self.library.get("ram256")
        self.ram_state["mem"] = self.mem
        _out, self.ram_state = eval_chip(
            ram,
            {"addr": addr, "d": data, "we": we, "clock": 1},
            self.ram_state,
            self.library,
        )
        out, self.ram_state = eval_chip(
            ram,
            {"addr": addr, "d": data, "we": we, "clock": 0},
            self.ram_state,
            self.library,
        )
        self.mem = self.ram_state["mem"]
        return int(out["q"]) & 255

    def _alu(self, other: int, cin: int) -> tuple[int, int]:
        alu = self.library.get("alu8")
        out, _st = eval_chip(alu, {"a": self.a, "b": other, "cin": cin}, None, self.library)
        return int(out["sum"]) & 255, int(out["cout"]) & 1

    def _bits(self, name: str, other: int) -> int:
        chip = self.library.get(name)
        out, _st = eval_chip(chip, {"a": self.a, "b": other}, None, self.library)
        return int(out["y"]) & 255

    def _bit(self, name: str, values: dict[str, int]) -> int:
        return truth_bit(self.library, name, values)

    def _or_bits(self, value: int, width: int) -> int:
        acc = 0
        index = 0
        while index < width:
            acc = self._bit("or1", {"a": acc, "b": (value >> index) & 1})
            index += 1
        return acc

    def _widen(self, bit: int) -> int:
        """Fan one wire out to eight. Not a gate: it is the same signal."""
        if bit & 1:
            return 255
        return 0

    def _word(self, name: str, a: int, b: int = 0) -> int:
        out, _st = eval_chip(self.library.get(name), {"a": a & 255, "b": b & 255}, None, self.library)
        return int(out.get("y", out.get("sum", 0))) & 255

    def _enables(self, op: int) -> tuple[list[int], int]:
        hot = _decode_hot(self.library, op & 15, 4)
        high = self._or_bits(op >> 4, 4)
        valid = self._bit("not1", {"a": high})
        ens = [0] * 16
        index = 0
        while index < 16:
            ens[index] = self._bit("and1", {"a": (hot >> index) & 1, "b": valid})
            index += 1
        return ens, high

    def _ram_cycle(self, addr: int, data: int, we: int) -> int:
        ram = self.library.get("ram256")
        self.ram_state["mem"] = self.mem
        out, self.ram_state = eval_chip(
            ram,
            {"addr": addr & 255, "d": data & 255, "we": we, "clock": 1},
            self.ram_state,
            self.library,
        )
        self.mem = self.ram_state["mem"]
        return int(out["q"]) & 255

    def step(self) -> bool:
        if self.halted:
            return False
        pc = self.pc_state.get("q", self.pc) & 255
        op = self.mem[pc]
        self.last_opcode = op
        arg = self.mem[(pc + 1) & 255]
        ens, high = self._enables(op)
        # STA stores the accumulator as it stands. Other opcodes only read.
        ram_value = self._ram_cycle(arg, self.a, ens[STA])
        add_sum, add_c = self._alu(ram_value, 0)
        inverted = self._word("not8", ram_value)
        sub_sum, sub_cout = self._alu(inverted, 1)
        borrow = self._bit("not1", {"a": sub_cout})
        and_y = self._word("and8", self.a, ram_value)
        or_y = self._word("or8", self.a, ram_value)
        xor_y = self._word("xor8", self.a, ram_value)
        sources = (
            (LDA, ram_value),
            (LDI, arg),
            (ADD, add_sum),
            (SUB, sub_sum),
            (OP_AND, and_y),
            (OP_OR, or_y),
            (OP_XOR, xor_y),
            (IN, int(self.in_ports[arg & 255]) & 255),
        )
        bus = 0
        wrote = 0
        for opcode, value in sources:
            wrote = self._bit("or1", {"a": wrote, "b": ens[opcode]})
            bus = self._word("or8", bus, self._word("and8", value, self._widen(ens[opcode])))
        held = self._word("and8", self.a, self._widen(self._bit("not1", {"a": wrote})))
        new_a = self._word("or8", bus, held)
        self.a = latch_word(self.library, self.a, new_a, 1)
        self.reg_state = {"q": self.a, "prev": 0}
        old_z = self.z
        old_c = self.c
        z_new = 1 if self.a == 0 else 0
        load = ens[JMP]
        load = self._bit("or1", {"a": load, "b": self._bit("and1", {"a": ens[JZ], "b": old_z})})
        load = self._bit("or1", {"a": load, "b": self._bit("and1", {"a": ens[JNZ], "b": self._bit("not1", {"a": old_z})})})
        load = self._bit("or1", {"a": load, "b": self._bit("and1", {"a": ens[JC], "b": old_c})})
        self._pulse_pc(load, arg)
        # Z and C are latch bits. The mux below already includes the hold path.
        z_bit = self._bit("or1", {"a": self._bit("and1", {"a": wrote, "b": z_new}), "b": self._bit("and1", {"a": self._bit("not1", {"a": wrote}), "b": old_z})})
        self.z = truth_bit(self.library, "bit_latch", {"q": old_z, "d": z_bit, "en": 1})
        keep_c = self._bit("and1", {"a": self._bit("not1", {"a": ens[ADD]}), "b": self._bit("not1", {"a": ens[SUB]})})
        c_bit = self._bit("or1", {"a": self._bit("and1", {"a": ens[ADD], "b": add_c}), "b": self._bit("and1", {"a": ens[SUB], "b": borrow})})
        c_bit = self._bit("or1", {"a": c_bit, "b": self._bit("and1", {"a": keep_c, "b": old_c})})
        self.c = truth_bit(self.library, "bit_latch", {"q": old_c, "d": c_bit, "en": 1})
        old_out = int(self.out_ports[arg & 255]) & 255
        out_bit = ens[OUT]
        merged = self._word("or8", self._word("and8", self.a, self._widen(out_bit)), self._word("and8", old_out, self._widen(self._bit("not1", {"a": out_bit}))))
        self.out_ports[arg & 255] = merged
        halt = self._bit("or1", {"a": ens[HLT], "b": high})
        self.halted = bool(halt)
        return not self.halted


def cpu_resources(library: ChipLibrary | None = None) -> dict[str, int]:
    """Structural gate count of the chip CPU. Latches that are not clocked still count."""
    lib = builtin_library() if library is None else library
    latch = lib.get("bit_latch").gates
    parts = {
        "decoder": lib.get("decode4").gates,
        "alu": lib.get("alu8").gates,
        "logic": lib.get("and8").gates + lib.get("or8").gates + lib.get("xor8").gates + lib.get("not8").gates,
        "accumulator": 8 * latch,
        "program_counter": lib.get("pc").gates,
        "flags": 2 * latch,
        "ram": lib.get("ram256").gates,
    }
    parts["total"] = sum(parts.values())
    return parts


def measure_chip_cpu(steps: int = 100) -> dict[str, float]:
    """Time the counter program and count gates evaluated on one step."""
    global _GATE_COUNTER
    from magnum_opus.cpu import assemble
    from magnum_opus.programs import COUNTER_TO_LAMPS

    image = assemble(COUNTER_TO_LAMPS)
    probe = ChipCPU()
    probe.load(bytes(image))
    _GATE_COUNTER = [0]
    try:
        probe.step()
        per_step = _GATE_COUNTER[0]
    finally:
        _GATE_COUNTER = None
    machine = ChipCPU()
    machine.load(bytes(image))
    started = __import__("time").perf_counter()
    done = 0
    while done < steps:
        machine.step()
        done += 1
    elapsed = __import__("time").perf_counter() - started
    resources = cpu_resources()
    return {
        "steps": float(steps),
        "seconds": elapsed,
        "steps_per_sec": steps / elapsed if elapsed else 0.0,
        "gates_per_step": float(per_step),
        "gates": float(resources["total"]),
    }


def lockstep(program: str, steps: int = 64, ports: dict[int, int] | None = None) -> list[str]:
    """Run the emulator and the chip CPU from the same image. Empty means they matched."""
    from magnum_opus.cpu import CPU, assemble

    image = assemble(program)
    emu = CPU()
    chip = ChipCPU()
    emu.load(bytes(image))
    chip.load(bytes(image))
    if ports:
        for port, value in ports.items():
            emu.in_ports[port & 255] = value & 255
            chip.in_ports[port & 255] = value & 255
    errors: list[str] = []
    index = 0
    while index < steps:
        if emu.halted and chip.halted:
            break
        emu.step()
        chip.step()
        index += 1
        if (
            emu.a != chip.a
            or emu.pc != chip.pc
            or emu.z != chip.z
            or emu.c != chip.c
            or emu.halted != chip.halted
            or bytes(emu.out_ports) != bytes(chip.out_ports)
            or bytes(emu.mem) != bytes(chip.mem)
        ):
            errors.append(
                f"step {index}: emulator a={emu.a} pc={emu.pc} z={emu.z} c={emu.c} h={int(emu.halted)}; "
                f"chip a={chip.a} pc={chip.pc} z={chip.z} c={chip.c} h={int(chip.halted)}"
            )
            break
    return errors


def reference_register_trace(steps: list[tuple[int, int, int]]) -> list[int]:
    """Independent register model used by tests. ``(data, load, clock)`` per step."""
    q = 0
    prev = 0
    seen: list[int] = []
    for data, load, clock in steps:
        if clock and not prev and load:
            q = data & 255
        prev = 1 if clock else 0
        seen.append(q)
    return seen
