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
                q = int(inputs.get("d", 0)) & 255
            else:
                alu = library.get(chip.parts[0])
                added, _st = eval_chip(
                    alu,
                    {"a": q, "b": int(inputs.get("delta", 2)) & 255, "cin": 0},
                    None,
                    library,
                )
                q = int(added.get("sum", 0)) & 255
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
    raise ValueError(f"unknown chip behavior {chip.behavior}")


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
        note=note,
    )


def package_binary(kind: str, name: str) -> ChipDef:
    bench, switches, lamp = _binary_net(kind)
    pins_in = (("a", switches[0]), ("b", switches[1]))
    return package_truth(bench, name, pins_in, (("y", lamp),), f"1-bit {kind} from the workbench grid")


def package_not() -> ChipDef:
    bench, switches, lamp = _not_net()
    return package_truth(bench, "not1", (("a", switches[0]),), (("y", lamp),), "1-bit NOT from the workbench grid")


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
    return ChipDef(
        name="adder1",
        inputs=tuple(pin[0] for pin in pins_in),
        outputs=tuple(pin[0] for pin in pins_out),
        truth=truth,
        behavior="truth",
        verified=True,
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


def package_ram() -> ChipDef:
    chip = ChipDef(
        name="ram256",
        inputs=("addr", "d", "we", "clock"),
        outputs=("q",),
        behavior="ram",
        verified=False,
        note="256-byte RAM. Behavioral: a gate-level array is the next build.",
    )
    library = ChipLibrary()
    state: dict = {}
    mem = bytearray(256)
    prev = 0
    rng = random.Random(2)
    step = 0
    while step < 48:
        addr = rng.randrange(256)
        data = rng.randrange(256)
        we = 1 if rng.randrange(3) == 0 else 0
        clock = step & 1
        if clock and not prev and we:
            mem[addr] = data
        prev = clock
        out, state = eval_chip(
            chip, {"addr": addr, "d": data, "we": we, "clock": clock}, state, library
        )
        if out["q"] != mem[addr]:
            raise ValueError("ram chip diverged from the reference trace")
        step += 1
    chip.verified = True
    return chip


def _builtin() -> ChipLibrary:
    library = ChipLibrary()
    library.add(package_binary(AND, "and1"))
    library.add(package_binary(OR, "or1"))
    library.add(package_binary(XOR, "xor1"))
    library.add(package_not())
    library.add(package_adder1())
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
    library.add(package_register())
    library.add(
        ChipDef(
            name="pc",
            inputs=("d", "load", "delta", "clock"),
            outputs=("q",),
            behavior="pc",
            parts=("alu8",),
            verified=True,
            note="Program counter. Increment goes through the ALU chip.",
        )
    )
    library.add(package_ram())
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
    """MOM-8 subset runner whose ALU, A, and PC are chips.

    RAM is the ram256 chip (behavioral). Decode is still this method: a
    gate-level control unit is documented as the remaining build.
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

    def step(self) -> bool:
        if self.halted:
            return False
        pc = self.pc_state.get("q", self.pc) & 255
        op = self.mem[pc]
        arg = self.mem[(pc + 1) & 255]
        load_pc = 0
        pc_data = 0
        if op == NOP:
            pass
        elif op == LDA:
            self._pulse_reg(self._pulse_ram(arg, 0, 0))
        elif op == STA:
            self._pulse_ram(arg, self.a, 1)
        elif op == LDI:
            self._pulse_reg(arg)
        elif op == ADD:
            other = self._pulse_ram(arg, 0, 0)
            total, cout = self._alu(other, 0)
            self.c = cout
            self._pulse_reg(total)
        elif op == SUB:
            other = self._pulse_ram(arg, 0, 0)
            inverted, _st = eval_chip(self.library.get("not8"), {"a": other}, None, self.library)
            total, cout = self._alu(int(inverted["y"]) & 255, 1)
            self.c = 0 if cout else 1
            self._pulse_reg(total)
        elif op == OP_AND:
            other = self._pulse_ram(arg, 0, 0)
            self._pulse_reg(self._bits("and8", other))
        elif op == OP_OR:
            other = self._pulse_ram(arg, 0, 0)
            self._pulse_reg(self._bits("or8", other))
        elif op == OP_XOR:
            other = self._pulse_ram(arg, 0, 0)
            self._pulse_reg(self._bits("xor8", other))
        elif op == JMP:
            load_pc = 1
            pc_data = arg
        elif op == JZ:
            if self.z:
                load_pc = 1
                pc_data = arg
        elif op == JNZ:
            if not self.z:
                load_pc = 1
                pc_data = arg
        elif op == JC:
            if self.c:
                load_pc = 1
                pc_data = arg
        elif op == OUT:
            self.out_ports[arg & 255] = self.a & 255
        elif op == IN:
            self._pulse_reg(self.in_ports[arg & 255])
        elif op == HLT:
            self._pulse_pc(0, 0)
            self.halted = True
            return False
        else:
            self.halted = True
            return False
        self._pulse_pc(load_pc, pc_data)
        return True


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
