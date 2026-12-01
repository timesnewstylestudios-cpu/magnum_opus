# Magnum Opus

A desktop voxel game about reverse engineering the universe. You start with
rock, metal, and sand on a small round world, and the long aim is to build,
from those materials, the devices that explain them: wires, gates, a computer,
and eventually a model you can check against a textbook.

This repository is the first playable slice. You can fly a cube-sphere planet
in creative mode, place and break real-property blocks, wire boolean circuits
that actually run (including a 4-bit adder), and save the world to a portable
file.

![The globe](docs/screenshots/globe.png)

![Standing on the surface](docs/screenshots/surface.png)

![A stamped adder, wires crossing the shell](docs/screenshots/adder.png)

The license is [CC0-1.0](LICENSE). Textures are generated in code. Nothing
here is taken from Minecraft.

## Install and run

Python 3.10 or newer. Windows, Linux, and macOS. A desktop OpenGL window is
required to play; the tests are headless.

```bash
python -m venv .venv               # make sure to use python3.14 or use uv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m magnum_opus
```
Instead you can also use uv 
```bash
pip install uv
cd magnum_opus-main
uv add -r requirements.txt
python -m magnum_opus
uv python pin 3.14
uv add panda3d
```

Useful flags:

```bash
python -m magnum_opus --seed 1337
python -m magnum_opus --flat                 # wrapping flat fallback
python -m magnum_opus --time-scale 60        # 1 game minute per real second
python -m magnum_opus --save saves/world.mop
```

`--time-scale 1` (the default) is a real mean solar day: 86400 seconds, with
seasons from a 23.44° axial tilt. The model is always in SI seconds. `-` and
`=` multiply the scale so you can watch a sunset without waiting twelve hours.
x1 is clamped as the floor of the in-game control; pass `--time-scale` below 1
only from the command line if you want the clock slower than real time.

### Optional acceleration

Hot loops (noise, terrain, meshing, the circuit solver) are typed, straight-line
Python. Cython can compile those same files. The game does not need it.

```bash
pip install cython
python setup_cython.py build_ext --inplace
```

See [docs/cython.md](docs/cython.md).

## Controls

| Input | Action |
| --- | --- |
| Mouse | Look. The player's up axis is the local outward normal. |
| W A S D | Move. In flight, W follows your look. |
| Space / Shift | Radial out / radial in while flying |
| Left mouse | Break |
| Right mouse | Place, or toggle a switch you are looking at |
| 1–9, wheel | Hotbar slot |
| Tab | Next creative page (terrain, ores, devices, gates) |
| R | Flip a gate's side input |
| F | Toggle fly / walk |
| E | Open the MOM-8 terminal you are looking at, or the material notes |
| H | Show or hide the control reminder |
| F5 / F9 | Save / load `saves/world.mop` |
| F8 | Stamp a reference 4-bit adder |
| - / = | Slower / faster time |
| [ / ] | While looking at a resistor, divide or multiply its ohms by ten |
| Escape | Close the terminal, unlock the mouse, then quit |

Inside the terminal: type assembly (lowercase is fine), F3 assemble and load, F6 step, F7 run or stop, F4 reset, F1 the counter example, F2 the two-switch adder. Gamepad Y does what E does. While a program is running, F7 steps a short slice each frame so a lamp on the output can blink.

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

Six faces of a cube, normalized onto a sphere, 128×128 columns each, 16 layers
of 1 m. Sea level sits near a radius of 64 m, so the long way around is about
400 m. Only chunks inside a 56 m view are generated and meshed, on a background
thread, two uploads a frame. Walk away and the far meshes unload. The arrays
stay in a cache until it fills. Blocks near face corners are a bit larger than
blocks at face centres, and deeper layers are tangentially smaller, because
the columns are radial.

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
cells you changed, and device payloads (terminal source, resistor ohms).
Terrain is regenerated, so the file is small and shareable. Format 2 is
current. A format-1 file from the first milestone still opens: it keeps that
file's smaller planet and is marked migrated. Notes: [docs/save-format.md](docs/save-format.md).

## The machine

[docs/isa.md](docs/isa.md) specifies MOM-8, an 8-bit accumulator machine
(256 bytes of memory, separate I/O ports, ADD/AND/OR/XOR, jumps on Z and C).
Place a terminal, look at it, and press E. The six faces are ports: switches
in, lamps out. F1 loads a counter that blinks the +U lamp. F2 adds the +U and
-U switches and lights +V when the sum is not zero. The low nibble of ADD is
the same operation as the gate adder; a full CPU made of those gates is still
later. See [docs/isa.md](docs/isa.md).

## Layout

| Path | What it is |
| --- | --- |
| `magnum_opus/materials.py` | Material table |
| `magnum_opus/coords.py`, `terrain.py`, `world.py` | Globe, climate, edits |
| `magnum_opus/mesher.py`, `textures.py` | Chunk meshes, procedural 16×16 atlas |
| `magnum_opus/circuits.py`, `adder.py` | Solver, compiler, ripple adder |
| `magnum_opus/cpu.py` | MOM-8 |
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

| | Chunks meshed | Triangles | Time |
| --- | --- | --- | --- |
| Before: 32-wide globe, every chunk | 192 / 192 | 27k | 1.0 s |
| After: 128-wide globe, 56 m view | 267 / 3072 | 37k | 2.0 s |

Meshing the whole larger planet up front would be on the order of 20 s. The
view is the 2.0 s of work above, built off the main thread and uploaded two
chunks a frame (about 15 ms of upload and scene work at the measured per-chunk
cost), so the first look fills in over a couple of seconds instead of a hitch.
The 4-bit adder's 512 cases are still about 15 ms. A DC solve of a handful of
nodes is well under a millisecond.

## Limits of this milestone

- Creative mode is the game. Survival inventory counts exist and are tested; there is no hunger, crafting, or smelting yet.
- Analog electricity is DC and switch-level. A MOSFET is on or off at a 1 V threshold, not a continuous curve. Wires that never touch a battery, resistor, or transistor stay boolean.
- The planet is a teaching model of Earth's structure at a walkable radius, not a 6371 km body. The far side is not meshed until you go there.
- Water is an opaque voxel you can stand on and replace.
- Trees are one wood block and one leaf block.
- The terminal runs an emulator. Opcode decode, a register file, and a full 8-bit ALU made of placed gates are not built yet. The chip workbench (a finer grid inside a block) is not built yet. Multiplayer is still a design note.
- Cython is optional and was not required to produce the numbers above.
- Gamepad code is in the client; no controller was attached during development here.
- F8's adder is a long strip and crosses a face edge. The stamp searches for an origin where those cells do not land on top of each other. A very small flat map can refuse the stamp; place the gates yourself, or use the globe.

## Later

[ROADMAP/To-do.md](ROADMAP/To-do.md) is the working list: survival, a sub-grid
workbench, a voxel CPU that matches MOM-8, analog circuits, and peer-to-peer
sync.

Multiplayer, when it exists, is a shared log of block edits. No coin, no
token, no fee. The sketch is [docs/multiplayer.md](docs/multiplayer.md).

The point of the project stays the same either way: take the world apart
until the model predicts the world, and do not put a sermon or a score in
the way.
