# Roadmap

Magnum Opus is a long project whose aim is reverse engineering the universe:
start from raw materials, build the devices, and keep the models honest enough
that a real textbook still applies. This file is the working list. The first
milestone is the top section. Later sections are not promises of order.

## Done in 0.1

- [x] Creative flight on a cube-sphere globe, gravity and look tied to the local radial up
- [x] Default globe about 400 m around, chunks streamed around the player
- [x] Flat wrapping world behind `--flat`, same blocks and circuits
- [x] 1 block = 1 m on a small Earth-like shell (mantle, crust, ores by depth, biomes by latitude)
- [x] Real-length day (86400 s) and seasons from a 23.44° axial tilt, with a time-scale control
- [x] Data-driven material table (density, resistivity, melting point) for elements and common compounds
- [x] Place and break from a creative hotbar
- [x] Directional wires, junctions, power, switch, lamp, clock
- [x] NAND, AND, OR, NOT, XOR, event-driven, with a verified truth-table compiler when the gate budget is exceeded
- [x] 4-bit ripple adder you can stamp with F8, checked for every input
- [x] Compressed `.mop` saves (seed + edits)
- [x] MOM-8 ISA, assembler, and emulator
- [x] In-game terminal: edit, assemble, step, run, reset, ports wired to switches and lamps
- [x] Analog DC solver (nodal), copper versus iron, resistor, battery, switch-level MOSFET, transistor NAND
- [x] Gamepad mapping next to mouse and keyboard
- [x] Optional Cython build of the hot modules, pure Python by default
- [x] Headless pytest and GitHub Actions

## Done in 0.3

- [x] Chip workbench: sub-grid, verified truth tables, nested adder and ALU, register, PC
- [x] Chip CPU for MOM-8 checked against the emulator; decode and RAM still behavioral
- [x] Survival toggle, tool tiers, real counts, furnace path from ore to a terminal
- [x] Chunk summaries on disk, 2×/4×/8× LOD, horizon and frustum culling, skirts
- [x] Priority load queue, two workers, upload time budget, unload hysteresis

## Survival

- [x] Break drops go into a finite inventory
- [ ] Breath and injury. Column air temperature, body heat, and a 100 W energy store are in. No death state and no required meal.
- [x] Smelting and reduction: ore to metal, quartz and sand to silicon, doping to n-type and p-type
- [x] Tools whose cost is material and whose speed follows hardness
- [x] The furnace as a timed heat model: four seconds of fire per coal in the recipe

## Chip workbench

- [x] A sub-grid inside a block for devices, and a chip you can place
- [ ] A millimetre grid with oxide and metal layers as their own voxels
- [x] A switch-level MOSFET (threshold, R_on / R_off) you can place in the world
- [x] A continuous transistor curve: square-law channel resistance, plus an RC relaxation clock
- [x] Promote a verified sub-circuit into a chip (truth table or nested chips)
- [x] Opcode decode and the register file as chips, not as the Python step

## CPU and the in-game computer

- [x] Terminal block: editor, assembler, step, run, reset, register and memory view
- [x] I/O ports on the six faces (switches in, lamps out)
- [x] Low nibble of ADD checked against the gate-level ripple adder
- [x] ALU, accumulator, and program counter as chips, driving the terminal
- [ ] Clocked registers and a bus made of placed gates in the world
- [x] The rest of MOM-8 built from those chips (decode, register file, 256-byte RAM of latches)
- [ ] Memory cells placed as gate blocks in the world, not only inside the ram chip

## Analog electricity

- [ ] Use stored resistivity: a wire's resistance is ρ for a 1 m cube, scaled by length and area
- [ ] Sources become voltages. Lamps need current
- [ ] Fall back to the boolean model when the analog network is too big for the frame

## Performance

- [x] Measure the Cython build against the pure Python mesher and the DC solver (`docs/cython.md`)
- [x] Mesh full chunks only near the player; draw summaries farther out
- [x] Keep the inner core out of the mesh until a tunnel reaches it

## Planets

- [x] Larger shell: 2048² faces, 1024 m sea radius, 1 m blocks, horizon about 60 m
- [ ] Oceans you can swim in (water is translucent now; the voxel is still solid underfoot)
- [ ] A climate that stores temperature per column, not only latitude. The air temperature used by the body is computed from latitude and height; it is not stored on the column yet.

## Multiplayer

- [ ] Peer links with no central account
- [ ] The append-only edit ledger in `docs/multiplayer.md`
- [ ] No coin, token, fee, or reward

## Explicitly not on the list

- Currencies, wallets, and markets
- Forced quests or a morality meter
- Copying another game's textures or world format
