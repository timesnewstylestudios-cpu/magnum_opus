"""Shareable compressed saves.

A ``.mop`` file is the four bytes ``MOP1`` followed by a zlib stream of UTF-8
JSON. The JSON is the world state from :meth:`World.to_state`: seed, shape,
sparse edits, and the player. Terrain is not stored; it is regenerated from
the seed. Two people with the same file and the same game version rebuild the
same planet.

See ``docs/save-format.md``.
"""

from __future__ import annotations

import json
import zlib

MAGIC = b"MOP1"


class SaveError(ValueError):
    """The bytes are not a readable Magnum Opus save."""


def dumps(state: dict) -> bytes:
    if state.get("format") != 1:
        raise SaveError("state format must be 1")
    payload = json.dumps(state, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return MAGIC + zlib.compress(payload, 9)


def loads(data: bytes) -> dict:
    if not isinstance(data, (bytes, bytearray)):
        raise SaveError("save is not bytes")
    if len(data) < 4 or bytes(data[:4]) != MAGIC:
        raise SaveError("not a Magnum Opus save (missing MOP1 header)")
    try:
        payload = zlib.decompress(bytes(data[4:]))
    except zlib.error as exc:
        raise SaveError("save payload is not valid zlib") from exc
    try:
        state = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SaveError("save payload is not UTF-8 JSON") from exc
    if not isinstance(state, dict) or state.get("format") != 1:
        raise SaveError(f"unsupported save format {state.get('format') if isinstance(state, dict) else '?'}")
    return state
