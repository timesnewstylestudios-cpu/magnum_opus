# Magnum Opus

A desktop voxel game about reverse engineering the universe. You start with
rock, metal, and sand on a small round world, and the long aim is to build,
from those materials, the devices that explain them: wires, gates, a computer,
and eventually a model you can check against a textbook.

![Title screen](docs/screenshots/title.png)

![Settings](docs/screenshots/settings.png)

Launching the game opens a title screen: new world (creative or survival, and a seed), load, settings, or quit. Settings are written to the user config directory (`%APPDATA%\MagnumOpus\settings.json` on Windows, `$XDG_CONFIG_HOME/magnum-opus/settings.json` elsewhere). Render distance scales the LOD ring, the full-mesh ring, and the loader disk together. The default, 96 m, is the previous LOD radius, with full meshes at 12 m and the loader disk at 56 m. `--save` still loads that file directly. `--screenshot-dir` still renders the views and exits.

This repository is a playable slice. You can fly a cube-sphere planet, place
and break real-property blocks, wire boolean and analog circuits (including a
4-bit adder), package that adder into a chip, smelt ore in survival, and save
the world to a portable file. Distant terrain draws from a cached summary
before the full chunks arrive.

![The globe](docs/screenshots/globe.png)

![Standing on the surface](docs/screenshots/surface.png)

![A stamped adder, wires crossing the shell](docs/screenshots/adder.png)

![Chip CPU street. The bright lamp is a bit of the accumulator](docs/screenshots/cpu-board.png)

![Resistor, capacitor, and the lamp the relaxation clock drives](docs/screenshots/rc-clock.png)

![The limb, drawn from chunk summaries](docs/screenshots/horizon.png)

![A workbench, a furnace, and a chip](docs/screenshots/workbench.png)

![Survival, with real item counts](docs/screenshots/survival.png)

The license is [CC0-1.0](LICENSE). Contributions are dedicated to the public
domain under the same license. Textures are generated in code. Nothing here
is taken from Minecraft. The capability guide, including what Python each
subsystem needs, is [CONTRIBUTING.md](CONTRIBUTING.md).

## Install and run

Python 3.12 or newer. That is the version GitHub Actions runs. Windows,
Linux, and macOS. A desktop OpenGL window is required to play; the tests
are headless.

```bash
python3.12 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m magnum_opus
```

Useful flags:

```bash
python -m magnum_opus --seed 1337
python -m magnum_opus --flat                 # wrapping flat fallback
python -m magnum_opus --time-scale 60        # 1 game minute per real second
python -m magnum_opus --save saves/world.mop
python -m magnum_opus --survival
```

`--time-scale 1` (the default) is a real mean solar day: 86400 seconds, with
seasons from a 23.44° axial tilt. The model is always in SI seconds. `-` and
`=` multiply the scale so you can watch a sunset without waiting twelve hours.
x1 is clamped as the floor of the in-game control; pass `--time-scale` below 1
only from the command line if you want the clock slower than real time.

### Optional acceleration

Hot loops (noise, terrain, meshing, the circuit solver) are typed, straight-line
Python. Cython can compile those same files. The game does not need it.

A fresh Python 3.12 virtual environment does not include setuptools. Install
the optional extra, then build. On Windows the supported compiler is the
Microsoft C++ Build Tools workload "Desktop development with C++", with no
`--compiler` flag. WSL2 (a Linux `.so` only) and MinGW-w64 UCRT
(`--compiler=mingw32`, unsupported) are in the Cython doc.

```bash
python -m pip install ".[cython]"
python setup_cython.py build_ext --inplace
```

Windows, from PowerShell or cmd, after activating the venv:

```bat
python -m pip install ".[cython]"
python setup_cython.py build_ext --inplace
```

See [docs/cython.md](docs/cython.md).

## Controls

| Input | Action |
| --- | --- |
| Mouse | Look. The player's up axis is the local outward normal. |
| W A S D | Move. In flight, W follows your look. |
| Space / Shift | Radial out / radial in while flying |
| Left mouse | Break. In survival, hold until the hardness timer finishes |
| Right mouse | Place, or toggle a switch you are looking at |
| 1–9, wheel | Hotbar slot |
| Tab | Next creative page (terrain, ores, devices, gates) |
| R | Flip a gate's side input |
| F | Toggle fly / walk |
| E | Terminal, workbench, furnace, or the material notes, depending on what you look at |
| G | Toggle survival and creative |
| H | Show or hide the control reminder |
| F5 / F9 | Save / load `saves/world.mop` |
| F8 | Stamp a reference 4-bit adder |
| F12 | Stamp the chip CPU as blocks, with eight lamps for the accumulator |
| - / = | Slower / faster time |
| [ / ] | While looking at a resistor or a capacitor, scale ohms or farads by ten |
| Escape | Pause. Settings, save, or return to the title. Esc again resumes. Inside a terminal, Esc still closes the terminal |

Inside the terminal: type assembly (lowercase is fine), F3 assemble and load, F6 step, F7 run or stop, F4 reset, F1 the counter example, F2 the two-switch adder, F10 switch between the emulator and the chip CPU, F11 lockstep. F12 stamps the chip street under your feet even while the terminal is open. After each step the eight lamps show the accumulator, low bit first, and the chips that opcode uses are drawn brighter. Gamepad Y does what E does. While a program is running, F7 steps a short slice each frame so a lamp on the output can blink.

On a workbench: F3 packages the verified adder chip, F6 the register, PC, and ALU, F7 writes `saves/chips.json`. On a furnace, E runs the next recipe you can pay for. See [docs/chips.md](docs/chips.md) and [docs/survival.md](docs/survival.md).

Creative flight is the default: infinite blocks, instant break. Walk mode uses
a 9.8 m/s² acceleration toward the planet (or downward on the flat map) and
stands you on the first solid voxel.

### Gamepad

A controller is read next to the keyboard. Axes pass through a deadzone. The
mapping is in `magnum_opus/input_map.py` and is covered by tests; this
environment had no controller attached, so the buttons were not exercised on
hardware.

| Control | Action |
| --- | --- |
| Left stick | Move |
| Right stick | Look |
| A / B | Radial out / in |
| X | Toggle fly |
| Y | Terminal if you are looking at one, otherwise the material notes |
| Left / right trigger | Place / break |
| Bumpers | Hotbar |
| D-pad up / down | Time scale |
| Start / Back | Save / load |

## Circuits, in short

Wires conduct on one axis so neighbouring runs do not short. A junction ties
them. Power is always 1, a switch is 1 or 0, a lamp lights and does not drive.
Binary gates read input A from behind and input B from the side; the output
face is the way you were looking when you placed the gate. NAND, AND, OR, NOT,
and XOR are ideal boolean devices. Nets use wired-OR.

The solver is event-driven. If the live gate count exceeds the budget (48 by
default), acyclic clusters of up to 8 inputs are checked against a one-pass
behavioral model and, only if every row matches, replaced by a truth table.
Loops stay on the event queue and are capped so they cannot spin forever.

Analog parts (battery, resistor, copper or iron traces, NMOS and PMOS) use a
DC nodal solver. A conductor block is a 1 m trace of 0.01 mm², so resistance
is ρL/A and copper really is easier to push current through than iron.
Networks of up to 40 nodes are eliminated directly; larger ones relax. Boolean
gates stay on the fast path and are chosen automatically when no analog part
is in the net. Details are in [docs/circuits.md](docs/circuits.md) and
[docs/analog.md](docs/analog.md). The probe hotbar item reads voltage, current,
and power.

F8 stamps a 4-bit ripple adder and drives A=7, B=7 (sum 14, binary 1110).
Build the same thing by hand with the port rules above; the stamp is a
reference, not a special block.

## World

Six faces of a cube, normalized onto a sphere, 2048×2048 columns each, 16
layers of 1 m. Sea level sits near a radius of 1024 m, so the long way around
is about 6.4 km and the ground horizon is about 60 m. Full meshes load inside
12 m and unload past 20 m. Farther out, a cached summary of surface height and
colour is drawn as 2×, 4×, and 8× blocks, far rings first, out to the horizon. The curvature hides the rest. Two worker threads
build meshes; each frame uploads until a 4 ms budget is spent. The queue
prefers what is near, in front of you, and along your velocity. Blocks near
face corners are a bit larger than blocks at face centres, and deeper layers
are tangentially smaller, because the columns are radial. Details are in
[docs/lod.md](docs/lod.md).

Layers, inside to outside: mantle rock (forsterite-like), crustal stone, ores,
soil or sand, then a biome surface. Latitude is measured from the +Y axis.
Coal prefers the shallow crust, gold the deep crust, bauxite the warm
shallows. High latitudes get snow and sea ice. The radius is a toy. Real
Earth is 6371 km and is not a voxel grid we can mesh; the *order* of the
layers, the climate, the day, and the tilt are the Earth-like parts. One block
is one metre.

`--flat` is the fallback if a globe is the wrong tool: one wrapping plane,
gravity downward, the same materials and circuits. V maps onto latitude so the
climate function still has poles.

## Saves

`saves/world.mop` is `MOP1` plus zlib-compressed JSON: seed, shape, clock, the
cells you changed, device payloads, the survival flag, and item counts.
Terrain is regenerated, so the file is small and shareable. Format 3 is
current. A format-1 file from the first milestone still opens: it keeps that
file's smaller planet and is marked migrated. Format 2 gains the survival
fields. The chip library is a separate `saves/chips.json`. Chunk summaries
live in `cache/lod/` and are not part of the shareable planet file.
Notes: [docs/save-format.md](docs/save-format.md).

## The machine

[docs/isa.md](docs/isa.md) specifies MOM-8, an 8-bit accumulator machine
(256 bytes of memory, separate I/O ports, ADD/AND/OR/XOR, jumps on Z and C).
Place a terminal, look at it, and press E. The six faces are ports: switches
in, lamps out. F1 loads a counter that blinks the +U lamp. F2 adds the +U and
-U switches and lights +V when the sum is not zero. The low nibble of ADD is
the same operation as the gate adder. F10 runs the same program on a chip CPU. The decoder, the latches, and the
256-byte RAM are chips built from the gate nets, and F11 checks that machine
against the emulator after every step. See [docs/isa.md](docs/isa.md) and
[docs/chips.md](docs/chips.md).

## Layout

| Path | What it is |
| --- | --- |
| `magnum_opus/materials.py` | Material table |
| `magnum_opus/coords.py`, `terrain.py`, `world.py` | Globe, climate, edits |
| `magnum_opus/mesher.py`, `textures.py` | Chunk meshes, procedural 16×16 atlas |
| `magnum_opus/circuits.py`, `adder.py` | Solver, compiler, ripple adder |
| `magnum_opus/cpu.py`, `chips.py` | MOM-8 emulator and the chip CPU |
| `magnum_opus/crafting.py` | Survival tools and furnace recipes |
| `magnum_opus/lod.py`, `stream.py` | Summaries, LOD meshes, the load queue |
| `magnum_opus/savefile.py` | `.mop` codec |
| `magnum_opus/app.py` | Ursina client. Tests do not import it |
| `magnum_opus/flight.py`, `astronomy.py` | Look/movement and the sun, both headless |
| `tests/` | pytest |

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

GitHub Actions runs the same command on Ubuntu. The suite covers the material
table, deterministic terrain and biomes, cube-face topology, flight and the
sun model, every gate, the 4-bit adder (event-driven and compiled, including a
stamp onto the globe), the ISA, and the save codec. It does not open a window.

## Performance

Pure Python, same machine, `python -m magnum_opus.bench`:

| | Chunks meshed | Triangles or meshes | Time |
| --- | --- | --- | --- |
| Standing view, previous 64 m sea (face 128) | 18 jobs, farthest 23 m | 0.22 MB | 0.13 s |
| Standing view, 1024 m sea (face 2048) | 160 jobs, farthest 79 m | 0.84 MB | 1.11 s |
| Slowest chunk in that view | | | 14 ms |

The before line is the previous globe, sea radius 64 m, whose standing view
reached 23 m. The after line is the current globe, sea radius 1024 m: the
same stand reaches 79 m, which is the horizon plus one chunk. The geometric
horizon from eye height is about 60 m, against about 15 m before. Uploads are
capped at 4 ms of frame time. A 14 ms chunk is the worst build, on a worker,
not on the upload. The 4-bit adder's 512 cases are still about 15 ms.

## Limits of this milestone

- Survival has mining, tool tiers, real counts, and a furnace path from ore to a terminal. There is no hunger, breath, or heat.
- Analog electricity is DC and switch-level. A MOSFET is on or off at a 1 V threshold, not a continuous curve. Wires that never touch a battery, resistor, or transistor stay boolean.
- The planet is a teaching model of Earth's structure at a walkable radius, not a 6371 km body. From the ground the geometric horizon is about 15 m, so the coarse LOD rings are a thin band until you gain altitude.
- Water is an opaque voxel you can stand on and replace.
- Trees are one wood block and one leaf block.
- The chip CPU's ALU, accumulator, and program counter are chips. Decode and the RAM are not a gate network yet, and a placed chip does not itself tick a program; the terminal does.
- LOD skirts hide most cracks between rings. A full chunk and a coarse neighbour can still show a step where the grid sizes differ.
- Cython is optional and was not required to produce the numbers above.
- Gamepad code is in the client; no controller was attached during development here.
- F8's adder is a long strip and crosses a face edge. The stamp searches for an origin where those cells do not land on top of each other. A very small flat map can refuse the stamp; place the gates yourself, or use the globe.

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) is the skill guide: setup on the Python
3.12 CI uses, the pure-Python rule for hot loops, a capability matrix for
each subsystem, near-term tasks, and the next milestone (a gate-and-chip
computer you can build in survival, on a larger planet, with a measured
optional Cython pass). English only.

## Later

[ROADMAP/To-do.md](ROADMAP/To-do.md) is the working list: hunger and heat, a
gate-level control unit and memory, a continuous transistor curve, and
peer-to-peer sync.

Multiplayer, when it exists, is a shared log of block edits. No coin, no
token, no fee. The sketch is [docs/multiplayer.md](docs/multiplayer.md).

The point of the project stays the same either way: take the world apart
until the model predicts the world, and do not put a sermon or a score in
the way.
