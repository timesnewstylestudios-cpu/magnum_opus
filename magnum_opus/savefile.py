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
CURRENT_FORMAT = 2


class SaveError(ValueError):
    """The bytes are not a readable Magnum Opus save."""


def migrate(state: dict) -> dict:
    """Bring a format-1 save up to format 2 without dropping edits.

    Format 1 is the first milestone: same JSON shape, smaller default planet.
    Format 2 adds device payloads (terminal source, resistor ohms) and records
    the streaming radii. Old coordinates stay valid because a format-1 file
    still names its own face size and inner radius.
    """
    if not isinstance(state, dict):
        raise SaveError("save payload is not an object")
    version = state.get("format")
    if version == 1:
        state = dict(state)
        state["format"] = 2
        state["migrated_from"] = 1
        state.setdefault("devices", [])
        state.setdefault("view_radius", None)
    if state.get("format") != 2:
        raise SaveError(f"unsupported save format {state.get('format')}")
    state.setdefault("devices", [])
    return state


def dumps(state: dict) -> bytes:
    state = migrate(dict(state))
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
    try:
        return migrate(state)
    except SaveError:
        raise
    except Exception as exc:
        raise SaveError("save could not be migrated") from exc
