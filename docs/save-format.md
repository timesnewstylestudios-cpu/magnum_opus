# Save format

Files use the extension `.mop` (Magnum Opus Planet). They are meant to be
copied to another machine and opened there. Nothing in the file is a path on
your disk.

## Layout

```
offset 0, 4 bytes    ASCII "MOP1"
offset 4, the rest   zlib stream of UTF-8 JSON
```

The JSON object is sorted and compact. Current `format` is `3`. A format-1
file from the first milestone is migrated on load: edits and the old planet
size are kept, `format` becomes 3, and `migrated_from` is 1. A format-2 file
gains the survival fields and keeps its devices. Unknown format numbers are
rejected.

## JSON fields

| Field | Meaning |
| --- | --- |
| `format` | `3` (loader also accepts `1` and `2` and migrates them) |
| `mode` | `"globe"` or `"flat"` |
| `seed` | Terrain seed. Columns are regenerated from this, not stored. |
| `face_size`, `depth` | Grid shape. Must match the world you load into. |
| `inner_radius`, `block_size` | Metres. On a globe, block size is 1. |
| `sea_level`, `mantle_top` | Layer indices used by the generator. |
| `time_s` | Simulation clock in SI seconds (a real solar day is 86400). |
| `time_scale` | How fast that clock runs relative to the wall clock. `1` is real time. |
| `player` | Position, heading, pitch, flying flag, hotbar slot and page. |
| `edits` | List of `[face, u, v, depth, material_id]`. Only cells that differ from the generated terrain. |
| `aux` | List of `[face, u, v, depth, bits]` for devices. |
| `devices` | Terminal source text, cursor, port base, backend, resistor ohms, chip name. |
| `view_radius` | Optional. Null means the client's current streaming radius. |
| `survival` | Format 3. True when item counts are enforced. |
| `counts` | Format 3. List of `[material_id, count]`. Empty in creative. |
| `chips` | Format 3. Reserved. The chip library itself is `saves/chips.json`. |

`aux` bits:

| Bits | Meaning |
| --- | --- |
| 0–2 | Facing 0–5 (`+U`, `-U`, `+V`, `-V`, outward, inward) |
| 3 | Switch on |
| 4 | Gate roll (side input flipped) |

Material ids are the integers in `magnum_opus/materials.py`. They are part of
the format: do not renumber them.

Air in `edits` means the player removed a generated block. A cell that matches
the generator and has no device state is omitted, which is why saves stay small.

## Loading

`python -m magnum_opus --save path/to/world.mop` builds a world from the header
and applies the edits. F9 in game loads `saves/world.mop`. F5 writes that file.
A save from a globe will not load into a flat world, and a different seed or
face size is rejected rather than silently mis-aligned.

## Circuit file

`CIR1` plus zlib JSON is one circuit, not a world. Cells are offsets from
the stamp origin (`u` along +U, `v` along +V, `d` radially out). Only edits
are stored. `export_circuit` / `import_circuit` in `share.py` write and
stamp that file. There is still no socket. The bytes are what a later
edit ledger would carry.
