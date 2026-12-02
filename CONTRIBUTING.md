# Contributing to Magnum Opus

Magnum Opus is a desktop voxel game about reverse engineering a small round
world: rock and sand, then wires, gates, a chip, and a computer you can check
against a textbook. The playable slice is creative flight on a cube-sphere,
streamed terrain with distance summaries, boolean and analog circuits, a chip
workbench, a MOM-8 terminal, and a survival path from ore to that terminal.

This file is the capability guide. It says what kind of Python, and what other
knowledge, you need before you change a subsystem, what to read first, and
what the next milestone is asking for.

## License and language

The project is [CC0-1.0](LICENSE). A contribution is dedicated to the public
domain under CC0, the same as the rest of the tree. Open a pull request only
if you have the right to do that. Do not paste another game's textures, maps,
or code, and do not paste long quotations from a textbook.

Everything players and contributors read is English: interface text, comments,
docs, commit messages, and identifiers. There is no translation catalog.

## Setup

GitHub Actions runs the tests on **Python 3.12** (see
`.github/workflows/ci.yml`). Use 3.12 or newer locally so you match CI.

The tree currently disagrees with itself about the floor. `README.md` says
3.10 or newer and also mentions a 3.14 pin for uv. `pyproject.toml` says
`requires-python >= 3.14`. The tests do not use syntax that 3.12 lacks. Until
those three statements are the same, follow CI.

Windows, Linux, or macOS. Playing needs a desktop OpenGL window. The tests
do not.

```bash
python3.12 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest                   # headless, about ten seconds
python -m magnum_opus.bench        # mesh and LOD timings, no window
python -m magnum_opus              # the game
python -m magnum_opus --survival
python -m magnum_opus --flat
```

Offscreen screenshots, when a change is visible in play:

```bash
xvfb-run -a python3 -m magnum_opus --screenshot-dir docs/screenshots --seed 1337
```

Cython is optional. The game and the tests run on pure Python if you skip it.

```bash
pip install cython
python setup_cython.py build_ext --inplace
```

See [docs/cython.md](docs/cython.md).

Runtime dependencies are Ursina (which brings Panda3D) and Pillow.
`requirements-dev.txt` adds pytest. There is no NumPy, no game engine asset
pack, and no network library yet.

## How the code is written

Library modules do not import Ursina. `magnum_opus/app.py` imports it inside
`main`, after the offscreen and audio settings. Tests import the library
modules only. If a test needs a window, it is in the wrong place.

Hot loops are straight-line Python that Cython can compile: local variables,
`while` loops, lists of floats, and a `# cython: language_level=3` line at
the top of the module. That line does nothing on CPython. The pure-Python
file is the implementation when the extension is missing. Do not put a
behavior behind a Cython-only branch. `setup_cython.py` lists the modules
that get this treatment today: `noise.py`, `terrain.py`, `mesher.py`,
`circuits.py`, `analog.py`, `lod.py`.

Public functions carry type annotations. Records are dataclasses
(`materials.Material`, `chips.ChipDef`, `crafting.Recipe`). Vector math is
the handful of functions in `geom.py`, not an array library.

A few invariants break the game quietly if you ignore them:

- Material ids are append-only. `AIR` is 0. Do not renumber.
- A new `circuit` kind needs an entry in `textures._icon` and a slot on
  `PALETTE_PAGES`. A page has at most 9 slots, and every non-empty circuit
  kind must appear on a page.
- Face size on the globe is a power of two so the cube-face parameters stay
  exact. The default is 128.
- Saves are `MOP1` plus zlib JSON. Current `format` is 3. Loading a format 1
  or 2 file migrates it and keeps that file's planet size and edits. A new
  field bumps the format and updates `savefile.migrate`, with a test that
  starts from a raw older blob.
- Wires conduct on one axis. Across a cube edge, "the opposite direction
  index" is not always the way back. Drivers check the geometric neighbour.

## Tests and pull requests

Run `python -m pytest` before you push. CI runs that command and nothing
else. A docs-only change still has to leave that command green.

For a code change:

1. Branch from the latest `main`.
2. Add or extend a test that fails before the change and passes after it.
   Headless. No Ursina import.
3. If you add a save field, include a migration test.
4. If you change what the player sees, regenerate the offscreen screenshots
   and say what you could not check (this tree was developed without a
   gamepad attached).
5. Open a pull request against `main`. Describe what works, what you measured
   if you touched meshing or the solvers, and what you left unfinished.
6. Keep the default path free of new required packages. An optional tool
   such as Cython stays optional.

`python -m magnum_opus.bench` is the number to quote when a change is about
loading or meshing. The current lines are in the README.

## Capability matrix

Levels mean the Python you need on top of the domain, not a job title.

- **Beginner.** Functions, lists, dicts, `pytest`, and reading one module without changing its neighbours.
- **Intermediate.** Classes, dataclasses, type hints, files and bytes, and a formula you can test against a known number.
- **Advanced.** A cross-module change, or math and concurrency where a wrong step is silent: singular matrices, cube-edge topology, threads that must not touch the renderer.

The project does not use NumPy. Where a subsystem needs linear algebra, it is
lists of floats and a solver written in the module.

| Subsystem | Python level | Concepts you will actually use | Read first |
| --- | --- | --- | --- |
| World generation and the cube-sphere | Advanced | Unit vectors, face frames, `acos` for latitude, deterministic hashes, value noise / fbm. No NumPy. Face size must stay a power of two. | `geom.py`, `coords.py`, `noise.py`, `terrain.py`, `world.py`, `tests/test_coords.py`, `tests/test_terrain.py` |
| Meshing, LOD, chunk streaming | Advanced | Indexed triangles as flat lists, greedy meshing on a heightfield (not on the globe's full-resolution quads; those are not coplanar), horizon angle `acos(R / (R + h))`, frustum test, skirts. `heapq`, `threading.Thread` / `Lock` / `Condition`. Workers build arrays. Only the client uploads them. | `mesher.py`, `lod.py`, `stream.py`, `docs/lod.md`, `tests/test_lod.py`, `bench.py` |
| Ursina / Panda3D, input, gamepad | Intermediate | The engine is imported in one function. Entities, a GLSL 140 shader, mouse look on a moving up-axis. Gamepad axes go through a deadzone in pure Python; the client polls Panda devices. No controller was attached when this was written. | `app.py` (`main`, then the client), `flight.py`, `input_map.py`, `astronomy.py` |
| Digital circuits and truth-table compilation | Advanced | Event queue, wired-OR, gate ports (output face, input behind, side input from roll). Graph reachability for nets. Acyclic clusters of at most 8 inputs, checked against one topological pass, then stored as a mask-to-bits table. | `circuits.py`, `adder.py`, `docs/circuits.md`, `tests/test_circuits.py`, `tests/test_adder.py` |
| Analog DC and transistors | Advanced | Ohm's law, `R = ρ L / A` with the trace area in `config.py` (not a 1 m cube). Nodal analysis: Norton equivalents, Gaussian elimination up to 40 nodes, Gauss-Seidel above that. Switch-level MOSFET: `R_on` / `R_off` around the linear solve, threshold 1 V. Boolean gates stay off this path when no analog part is present. | `analog.py`, `docs/analog.md`, `tests/test_analog.py`, the resistivity fields in `materials.py` |
| Chips, workbench, chip CPU | Advanced | Dataclasses, nesting (a chip's eval calls smaller chips), exhaustive truth tables versus a behavioral step checked against a second trace. The chip CPU's ALU, accumulator, and PC are chips. Decode and the 256-byte RAM are still ordinary Python. | `chips.py`, `docs/chips.md`, `terminal.py`, `tests/test_chips.py` |
| MOM-8 ISA, assembler, emulator | Intermediate | Byte arrays, two-byte instructions, flags Z and C, a two-pass assembler (labels, `;` comments, `int(text, 0)`). Comparing two machines step by step. | `cpu.py`, `programs.py`, `docs/isa.md`, `tests/test_cpu.py`, `tests/test_terminal.py` |
| Survival, materials, chemistry | Intermediate for recipes and tools. Beginner for a new blurb or a hardness note. | Dataclasses, integer counts, hardness / tool speed. Real reactions in miniature: carbon reduces an oxide, `SiO2 + 2C → Si + 2CO`, phosphorus donors, boron acceptors. Not a process simulator. | `materials.py`, `crafting.py`, `inventory.py`, `docs/survival.md`, `tests/test_survival.py`, `tests/test_materials.py` |
| Saves and format migration | Intermediate | `zlib`, JSON, a 4-byte magic header, versioned `migrate()`. Old files must keep their planet and their edits. Tests build a raw older blob rather than trusting `dumps`. | `savefile.py`, `world.py` (`to_state`, `apply_state`), `docs/save-format.md`, `tests/test_save_world.py` |
| Cython optimization | Advanced | The same source must stay valid Python. Typed locals, no Python objects in the inner loop you care about, `cythonize` in `setup_cython.py`. Measure with `python -m magnum_opus.bench` before and after. Do not require the extension. Memoryviews are appropriate only if the pure-Python fallback still runs the tests. | `docs/cython.md`, `setup_cython.py`, one hot module such as `mesher.py` or `lod.py` |
| Future peer-to-peer edit ledger | Advanced, and not started | Hashes that chain records, a local signing key, append-only history, conflict by chain order. No coin, balance, mint, or fee. Terrain is regenerated from the seed and the edits are replayed, same as a `.mop` load. Sockets or a hole-punch come after the record format. | `docs/multiplayer.md`, then `savefile.py`. There is no network module. |

## Next step

These are the open items on [ROADMAP/To-do.md](ROADMAP/To-do.md) that a single
pull request can finish. Difficulty is how much of the tree moves, not a
schedule. "Good first issue" means the change is bounded, the test is
obvious, and you do not have to redesign a solver.

| Task | Difficulty | Python and other knowledge | Good first issue | Start in |
| --- | --- | --- | --- | --- |
| Make the Python version statements agree (README, `pyproject.toml`, CI on 3.12) and say which interpreter a new contributor should install | Small | Beginner. Packaging metadata, no game logic | Yes | `README.md`, `pyproject.toml`, `.github/workflows/ci.yml` |
| Review material blurbs against a handbook value (density, resistivity, melting point, hardness) and correct the ones that are wrong, with the source named in the blurb | Small | Beginner Python. Comfort reading a table of physical constants | Yes | `materials.py`, `tests/test_materials.py` |
| Timed furnace. Heat a recipe over seconds of coal burn instead of finishing it on one keypress. Survival still spends the same inputs | Medium | Intermediate. A small state machine in `device_data`, a headless test that steps time. No new chemistry | Yes | `crafting.py`, `app.py` (the E key on a furnace), `world.py` device payloads |
| Gamepad on real hardware. The mapping is tested as numbers. Walk, look, place, break, and the terminal key need a pass with a controller attached, then a note of what failed | Medium | Intermediate. Panda device polling, deadzones. You need the controller | Yes, if you have the hardware | `input_map.py`, `app.py` |
| Store a temperature on each column, from latitude and the existing day and tilt, and show it. Do not yet melt blocks | Medium | Intermediate. The astronomy model is already headless. Keep terrain generation deterministic | No. It touches every column | `astronomy.py`, `terrain.py`, `tests/test_terrain.py` |
| A larger shell that is still 1 m blocks at the face centre. Summaries have to appear before the full mesh, and old saves keep their old radius | Large | Advanced. Cube-sphere, streaming budgets, save migration | No | `config.py`, `coords.py`, `stream.py`, `lod.py`, `savefile.py` |
| Gate-level decode and a memory built as chips, so the terminal's chip CPU is not a Python `step` plus a byte array. Same programs, same results as the emulator | Large | Advanced Python and digital logic. Truth tables, nesting, sequential chips | No | `chips.py`, `cpu.py`, `docs/isa.md`, `docs/chips.md` |
| A continuous MOSFET curve in place of the on/off channel, still falling back to the boolean solver when the net has no analog parts | Large | Advanced. The nodal solver, plus a simple device equation you can check against a DC operating point | No | `analog.py`, `docs/analog.md`, `tests/test_analog.py` |
| Water you can see through, instead of an opaque cube | Large | Advanced. The mesher and the GLSL shader. Sorting or a second pass. Easy to break the depth of the rest of the shell | No | `mesher.py`, the shader in `app.py`, `materials.py` (`WATER`) |
| Measure a Cython build of the hot modules against pure Python with `python -m magnum_opus.bench`, and record the numbers. The extension stays optional | Medium | Advanced if you change the loops. Intermediate if you only build what `setup_cython.py` already lists and write the numbers down | The measurement write-up is a good first issue. Rewriting a loop is not | `setup_cython.py`, `bench.py`, `docs/cython.md` |

The roadmap's analog section still lists "use resistivity", "sources become
voltages", and "fall back to boolean". That work is already in `analog.py`
and `docs/analog.md`. The open analog task is the continuous curve above.
Do not reimplement the nodal solver.

Food, breath, and injury are on the roadmap and are not a good first issue.
They need a physical model, not a hit-point bar, and they are not part of
the next milestone below.

## Next milestone

The next milestone is a **computer you build in survival, on a larger
planet, whose CPU is chips and gates rather than the Python decode step**,
plus a **measured Cython pass that is still optional**.

Call it done when all of these are true:

1. **The machine.** A defined MOM-8 subset runs on chips for the ALU, the
   accumulator, the program counter, opcode decode, and memory. Decode is
   not the `if op ==` ladder in `ChipCPU.step`. Memory is not a bare
   `bytearray` hidden behind a chip-shaped clock. The same example programs
   that `tests/test_chips.py` already compares still match the emulator in
   `cpu.py`, including A, PC, Z, C, the output ports, and the bytes they
   write. A placed terminal can select that machine the way F10 selects the
   chip CPU today.
2. **Survival can reach it.** The existing ore → metal → silicon → dopant →
   transistor → gate → chip → terminal chain still works with real counts.
   The new chips are craftable or packageable on the workbench from those
   materials. Creative mode still places anything and spends nothing.
3. **A larger planet.** The default globe is bigger than today's roughly
   400 m circumference. One block at a face centre is still 1 m. Face size
   stays a power of two. From the air, chunk summaries draw out to the
   horizon before the full-resolution ring finishes, and
   `python -m magnum_opus.bench` shows time to that first view, the slowest
   chunk, and the mesh bytes. Format 1, 2, and 3 saves still load, on the
   planet size stored in the file.
4. **Cython, measured and optional.** `python -m magnum_opus.bench` prints a
   pure-Python column and, when the extensions from `setup_cython.py` are
   built, a second column. `python -m pytest` passes with the extensions
   absent. No new required dependency.
5. **The bar around the change.** English only. CC0. No Minecraft assets.
   Headless tests. CI green. Screenshots of the larger globe and of the
   machine if the view changed.

You do not need every skill in the matrix to help. The split that matches
the milestone:

- The machine wants advanced digital-logic work in `chips.py` and
  `circuits.py`, and intermediate ISA work to keep the emulator honest.
- The planet wants the advanced streaming and cube-sphere row.
- The Cython column wants someone who can time a loop without making the
  pure-Python path a second implementation.
- Survival recipes for the new chips are intermediate, and a handbook check
  of a new material is beginner work.

Peer-to-peer multiplayer is the milestone after this one. Do not start the
ledger inside the computer milestone. The record format in
`docs/multiplayer.md` is the constraint to respect if a save change would
make a later ledger awkward: edits stay a list, terrain stays a function of
the seed, and nothing in the file is a balance.

## Non-code contributions

| Kind | What it takes | What it does not take |
| --- | --- | --- |
| Science facts | Read the blurb you are correcting and name the handbook value you used. English. A wrong melting point is a bug, not a style note | Copying a paragraph from a textbook. Inventing a flavour system or a quest |
| Docs | The voice of the existing docs: short, specific, no marketing. Link the module and the test. Update `ROADMAP/To-do.md` when an item is actually done | A new language, a wiki that duplicates this tree |
| Textures | Pixel edits belong in `textures.py`. Tiles are 16×16, drawn in code, nearest-filtered. A new device icon is a few rectangles, not a downloaded atlas | Any texture from Minecraft or another game. A PNG dropped into the repo as the source of truth |
| Testing | `python -m pytest`, and a sentence about what you tried in the game. A gamepad pass needs the hardware and a list of buttons that did nothing. Offscreen screenshots use the command in Setup | A test that imports Ursina. A benchmark number with no command attached |
| Play notes | "The limb shows dark slabs", "the furnace spends coal and gives nothing". Say the seed and the flag (`--survival`, `--flat`) | A request for coins, accounts, or a morality meter. Those are listed as out of scope in the roadmap |

## Out of scope

The roadmap already says this. Pull requests that add a currency, a wallet, a
market, a forced quest, or a morality meter will be closed. So will a port of
another game's world format or art.
