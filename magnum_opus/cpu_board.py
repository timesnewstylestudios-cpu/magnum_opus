"""A walkable row of the chip CPU, with lamps for the accumulator bus.

The blocks are the same chips the terminal evaluates (decoder, ALU, register,
program counter, RAM). Wires join them so the street is a circuit you can
walk. The lamps are not a second computer: after each chip step they show
the accumulator bits that lockstep already compared to the emulator.
"""

from __future__ import annotations

from magnum_opus.cpu import ADD, AND, HLT, IN, LDA, LDI, OR, STA, SUB, XOR
from magnum_opus.materials import CHIP, LAMP, TERMINAL, WIRE

_PARTS = (
    ("terminal", 0, TERMINAL),
    ("decode", 2, CHIP),
    ("alu", 4, CHIP),
    ("acc", 6, CHIP),
    ("pc", 8, CHIP),
    ("ram", 10, CHIP),
)
_CHIP_NAMES = {
    "decode": "decode4",
    "alu": "alu8",
    "acc": "register8",
    "pc": "pc",
    "ram": "ram256",
}


def _walk(world, origin: tuple, steps_u: int, steps_v: int) -> tuple:
    pos = origin
    count = 0
    while count < steps_u:
        nxt = world.step(pos, 0)
        if nxt is None:
            raise RuntimeError("CPU board ran off the face")
        pos = nxt
        count += 1
    count = 0
    while count < steps_v:
        nxt = world.step(pos, 2)
        if nxt is None:
            raise RuntimeError("CPU board ran off the face")
        pos = nxt
        count += 1
    return pos


def stamp_cpu_board(world, origin: tuple) -> dict:
    """Place the chip row and eight bus lamps. Returns name -> position."""
    layout: dict = {}
    for name, along, material in _PARTS:
        pos = _walk(world, origin, along, 0)
        world.set_block(pos, material)
        if name in _CHIP_NAMES:
            world.device_data[pos] = {"chip": _CHIP_NAMES[name]}
        layout[name] = list(pos)
    wire = 1
    while wire < 10:
        pos = _walk(world, origin, wire, 0)
        world.set_block(pos, WIRE)
        layout[f"wire{wire}"] = list(pos)
        wire += 2
    lamps = []
    bit = 0
    while bit < 8:
        pos = _walk(world, origin, bit, 2)
        world.set_block(pos, LAMP)
        lamps.append(list(pos))
        bit += 1
    layout["lamps"] = lamps
    terminal = tuple(layout["terminal"])
    world.device_data[terminal] = {"cpu_board": layout}
    return layout


def units_for(opcode: int) -> tuple[str, ...]:
    """Which street chips the opcode actually uses."""
    code = opcode & 0xF
    if code == HLT or opcode > 0xF:
        return ("decode",)
    names = ["decode", "pc"]
    if code in (LDA, STA):
        names.append("ram")
    if code in (ADD, SUB, AND, OR, XOR):
        names.append("alu")
        names.append("ram")
    if code in (LDA, LDI, ADD, SUB, AND, OR, XOR, IN):
        names.append("acc")
    return tuple(names)


def show_bus(world, layout: dict, accumulator: int, opcode: int) -> None:
    """Light bus lamps from the accumulator. Bit 0 is the first lamp."""
    world.cpu_lamps = {}
    lamps = layout.get("lamps", [])
    bit = 0
    while bit < len(lamps):
        pos = tuple(lamps[bit])
        world.cpu_lamps[pos] = bool((accumulator >> bit) & 1)
        world._mark_dirty(pos)
        bit += 1
    hot = set(units_for(opcode))
    for name in ("decode", "alu", "acc", "pc", "ram"):
        pos = tuple(layout[name])
        data = world.device_data.get(pos, {})
        data = dict(data)
        data["hot"] = name in hot
        world.device_data[pos] = data
        world._mark_dirty(pos)


def board_from_terminal(world, pos: tuple) -> dict | None:
    data = world.device_data.get(pos) or {}
    layout = data.get("cpu_board")
    if not isinstance(layout, dict) or "lamps" not in layout:
        return None
    return layout
