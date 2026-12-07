"""One file for a world, or one file for a circuit.

The world file is the existing ``.mop`` save: seed, shape, and sparse edits.
The circuit file is ``CIR1`` plus zlib JSON of the blocks in a box, stored
relative to the box origin so another world can stamp them. No sockets and
no accounts. A later ledger can carry these bytes.
"""

from __future__ import annotations

import json
import zlib

from magnum_opus.savefile import SaveError, dumps, loads
from magnum_opus.world import unpack_aux, world_from_state

CIRCUIT_MAGIC = b"CIR1"


def export_world(world, player: dict | None = None) -> bytes:
    return dumps(world.to_state({} if player is None else player))


def import_world(data: bytes):
    state = loads(data)
    return world_from_state(state)


def _walk(world, origin: tuple, u: int, v: int, d: int) -> tuple | None:
    pos = origin
    count = 0
    while count < u:
        pos = world.step(pos, 0)
        if pos is None:
            return None
        count += 1
    count = 0
    while count < v:
        pos = world.step(pos, 2)
        if pos is None:
            return None
        count += 1
    count = 0
    while count < d:
        pos = world.step(pos, 4)
        if pos is None:
            return None
        count += 1
    return pos


def export_circuit(world, origin: tuple, du: int, dv: int, dd: int = 1) -> bytes:
    """Blocks in the box as one ``CIR1`` file, positions relative to ``origin``."""
    cells = []
    u = 0
    while u < du:
        v = 0
        while v < dv:
            depth = 0
            while depth < dd:
                pos = _walk(world, origin, u, v, depth)
                if pos is not None and pos in world.edits:
                    mat = world.edits[pos]
                    facing, state, roll = unpack_aux(world.aux.get(pos, 0))
                    item = {
                        "u": u,
                        "v": v,
                        "d": depth,
                        "mat": mat,
                        "facing": facing,
                        "state": state,
                        "roll": roll,
                    }
                    data = world.device_data.get(pos)
                    if data:
                        item["data"] = data
                    cells.append(item)
                depth += 1
            v += 1
        u += 1
    payload = json.dumps({"cells": cells}, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return CIRCUIT_MAGIC + zlib.compress(payload, 9)


def import_circuit(world, origin: tuple, data: bytes) -> int:
    """Stamp a ``CIR1`` file at ``origin``. Returns how many blocks were placed."""
    if not isinstance(data, (bytes, bytearray)) or len(data) < 4 or bytes(data[:4]) != CIRCUIT_MAGIC:
        raise SaveError("not a circuit file (missing CIR1 header)")
    try:
        payload = json.loads(zlib.decompress(bytes(data[4:])).decode("utf-8"))
    except (zlib.error, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SaveError("circuit file is not zlib JSON") from exc
    placed = 0
    for item in payload.get("cells", []):
        pos = _walk(world, origin, int(item["u"]), int(item["v"]), int(item["d"]))
        if pos is None:
            continue
        world.set_block(
            pos,
            int(item["mat"]),
            facing=int(item.get("facing", 0)),
            roll=int(item.get("roll", 0)),
            state=int(item.get("state", 0)),
            sync=False,
        )
        if "data" in item:
            world.device_data[pos] = dict(item["data"])
        placed += 1
    world.resync_circuit()
    return placed
