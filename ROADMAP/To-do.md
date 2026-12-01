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

## Survival

- [ ] Break drops go into a finite inventory (the counter scaffold exists)
- [ ] Food, breath, heat, and injury as plain physical models, not a quest line
- [ ] Smelting and reduction: ore to metal, quartz toward silicon, using the melting points already on the materials
- [ ] Tools whose cost is energy and material, not an XP track

## Chip workbench

- [ ] A sub-grid inside a block, 1 mm or finer, for traces and devices
- [ ] Doped silicon, oxide, metal layers as separate voxels on that grid
- [x] A switch-level MOSFET (threshold, R_on / R_off) you can place in the world
- [ ] A continuous transistor curve instead of the on/off model
- [ ] Promote a verified sub-circuit from the workbench into a single world block (the compiler above is the voxel-scale version of this)

## CPU and the in-game computer

- [x] Terminal block: editor, assembler, step, run, reset, register and memory view
- [x] I/O ports on the six faces (switches in, lamps out)
- [x] Low nibble of ADD checked against the gate-level ripple adder
- [ ] Clocked registers and a bus made of the existing gates
- [ ] The rest of MOM-8 built from those gates (decode, register file, full 8-bit ALU)
- [ ] Memory cells in the world, not only inside the emulator

## Analog electricity

- [ ] Use stored resistivity: a wire's resistance is ρ for a 1 m cube, scaled by length and area
- [ ] Sources become voltages. Lamps need current
- [ ] Fall back to the boolean model when the analog network is too big for the frame

## Performance

- [ ] Measure the Cython build against the pure Python mesher and terrain generator
- [ ] Mesh only chunks near the player once the planet grows
- [ ] Keep the inner core out of the mesh until a tunnel reaches it

## Planets

- [ ] Larger shells without giving up the 1 m block
- [ ] Oceans that are not a solid voxel
- [ ] A climate that stores temperature per column, not only latitude

## Multiplayer

- [ ] Peer links with no central account
- [ ] The append-only edit ledger in `docs/multiplayer.md`
- [ ] No coin, token, fee, or reward

## Explicitly not on the list

- Currencies, wallets, and markets
- Forced quests or a morality meter
- Copying another game's textures or world format
