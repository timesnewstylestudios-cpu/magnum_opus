"""A bit latch made of gate blocks the world circuit actually evaluates.

Four gates: qn = (en AND d) OR ((NOT en) AND q). The same equation is what
the chip's bit latch was checked against. Cutting the wire between the
enabled AND and the OR changes the lamp, because the lamp is that net and
not a copy of the equation. This is one bit, not the 14,088-gate RAM.
"""

from __future__ import annotations

from magnum_opus.materials import GATE_AND, GATE_NOT, GATE_OR, JUNCTION, LAMP, SWITCH, WIRE
from magnum_opus.world import pack_aux, unpack_aux

_KIND = {
    "switch": SWITCH,
    "wire": WIRE,
    "junction": JUNCTION,
    "and": GATE_AND,
    "not": GATE_NOT,
    "or": GATE_OR,
    "lamp": LAMP,
}


def _at(world, origin: tuple, u: int, v: int) -> tuple:
    pos = origin
    count = 0
    while count < u:
        nxt = world.step(pos, 0)
        if nxt is None:
            raise RuntimeError("latch ran off the face")
        pos = nxt
        count += 1
    count = 0
    while count < v:
        nxt = world.step(pos, 2)
        if nxt is None:
            raise RuntimeError("latch ran off the face")
        pos = nxt
        count += 1
    return pos


def latch_qn(q: int, d: int, en: int) -> int:
    """The latch equation the placed gates are supposed to match."""
    return (en & d) | ((0 if en else 1) & q)


def stamp_latch(world, origin: tuple, q: int = 0, d: int = 0, en: int = 0) -> dict:
    """Place the four-gate latch. Returns the named cells."""

    def put(u: int, v: int, kind: str, facing: int = 0, state: int = 0) -> tuple:
        pos = _at(world, origin, u, v)
        world.set_block(pos, _KIND[kind], facing=facing, state=state, sync=False)
        return pos

    layout = {
        "en": put(0, 0, "switch", 0, en),
        "d": put(2, 2, "switch", 0, d),
        "q": put(6, 6, "switch", 0, q),
        "lamp": put(14, 0, "lamp"),
        "and_en": put(2, 0, "and"),
        "not_en": put(2, 4, "not"),
        "and_hold": put(6, 4, "and"),
        "or": put(12, 0, "or"),
    }
    put(1, 0, "junction")
    put(2, 1, "wire", 2)
    put(3, 0, "wire")
    put(4, 0, "junction")
    put(0, 1, "wire", 2)
    put(0, 2, "wire", 2)
    put(0, 3, "wire", 2)
    put(0, 4, "wire", 2)
    put(1, 4, "wire")
    put(3, 4, "wire")
    put(4, 4, "junction")
    put(5, 4, "wire")
    put(6, 5, "wire", 2)
    put(7, 4, "wire")
    put(8, 4, "junction")
    u = 5
    while u <= 11:
        layout[f"bus{u}"] = put(u, 0, "wire")
        u += 1
    layout["out"] = put(13, 0, "wire")
    put(9, 4, "wire")
    put(10, 4, "wire")
    put(11, 4, "wire")
    put(12, 4, "wire")
    put(12, 3, "wire", 2)
    put(12, 2, "wire", 2)
    put(12, 1, "wire", 2)
    world.resync_circuit()
    return layout


def set_inputs(world, layout: dict, q: int, d: int, en: int) -> None:
    for name, bit in (("q", q), ("d", d), ("en", en)):
        pos = layout[name]
        facing, _state, roll = unpack_aux(world.aux.get(pos, 0))
        world.aux[pos] = pack_aux(facing, bit, roll)
        world.circuit.set_switch(pos, bit, settle=False)
    world.circuit.settle()


def lamp_bit(world, layout: dict) -> int:
    return 1 if world.lamp_lit(layout["lamp"]) else 0


def lockstep_latch(world, layout: dict) -> list[str]:
    """Every row of q,d,en. Empty list means the lamp matched the equation."""
    errors = []
    mask = 0
    while mask < 8:
        q = mask & 1
        d = (mask >> 1) & 1
        en = (mask >> 2) & 1
        set_inputs(world, layout, q, d, en)
        got = lamp_bit(world, layout)
        expect = latch_qn(q, d, en)
        if got != expect:
            errors.append(f"{q},{d},{en} -> lamp {got}, equation {expect}")
        mask += 1
    return errors
