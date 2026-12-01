# Save format

Files use the extension `.mop` (Magnum Opus Planet). They are meant to be
copied to another machine and opened there. Nothing in the file is a path on
your disk.

## Layout

```
offset 0, 4 bytes    ASCII "MOP1"
offset 4, the rest   zlib stream of UTF-8 JSON
```

The JSON object is sorted and compact. Current `format` is `2`. A format-1
file from the first milestone is migrated on load: edits and the old planet
size are kept, `format` becomes 2, and `migrated_from` is 1. Unknown format
numbers are rejected.

## JSON fields

| Field | Meaning |
| --- | --- |
| `format` | `2` (loader also accepts `1` and migrates it) |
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
| `devices` | Format 2. Terminal source text, cursor, port base, resistor ohms. |
| `view_radius` | Optional. Null means the client's current streaming radius. |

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
