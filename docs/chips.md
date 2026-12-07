# Chips

A chip is a verified circuit with named pins. The workbench block holds a
sub-grid (the same devices as the world, on a smaller board). Packaging runs
every input row through the circuit simulator. When the cluster has at most
eight inputs, that table is also checked against the compiler in
`circuits.py`: each row's gate outputs must match the compiled truth table.
The chip is stored only if that check passes.

## What is packaged

| Chip | How it is built |
| --- | --- |
| `and1`, `or1`, `xor1`, `not1` | One gate on the sub-grid, all input rows, compiler check |
| `adder1` | The routed 1-bit full adder (the same router as F8), all 8 rows |
| `adder4` | Four nested `adder1` chips |
| `alu8` | Two nested `adder4` chips. Carry joins the nibbles |
| `and8`, `or8`, `xor8`, `not8` | Eight nested 1-bit chips |
| `register8` | Rising-edge behavioral register, checked against a separate trace |
| `pc` | Loads, or adds a delta through `alu8` |
| `ram256` | 256-byte behavioral memory |

`alu8` is checked for a spread of byte pairs, including the carry across the
nibble boundary. `gate_adder_matches_chip` runs the placed 4-bit ripple adder
and the nested chip on every input and requires the same sum.

Chips nest. An 8-bit add does not build a 65536-row table; it calls the
4-bit chip twice, and that chip calls the 1-bit table.

## In the game

Look at a workbench and press E.

| Key | Action |
| --- | --- |
| F3 | Package `adder4` and `alu8` into the library |
| F6 | Note that the register, PC, and ALU are in the library |
| F7 | Write `saves/chips.json` |

The library file is JSON. Loading it restores the truth tables and the
nesting. A placed chip block remembers the name `adder4` until you package
something else.

## The chip CPU

A terminal can run the emulator or the chip CPU. F10 switches. The chip CPU
executes MOM-8 by calling these chips:

- ADD and the two's-complement SUB go through `alu8` (SUB inverts with `not8` and adds 1)
- AND, OR, XOR go through the 8-bit bitwise chips
- The accumulator is `register8`
- The program counter is `pc`, so a +2 uses the ALU
- Loads and stores use `ram256`

The test `test_chip_cpu_matches_emulator_on_example_programs` steps the
counter, the two-switch add, and a JZ skip on both machines and compares A,
PC, flags, outputs, and memory.

## Decoder and RAM

`decode4` is 4 NOT chips and 48 AND chips: one AND-tree per opcode, so the
output is one-hot. A high nibble other than zero forces halt, which is the
emulator's rule for an unknown byte.

`bit_latch` is four gates on the workbench grid: `qn = (en AND d) OR ((NOT en) AND q)`.
All 8 rows were read back from that net before the truth table was stored.

`ram256` is 2048 of those latches (256 bytes), an 8-bit decoder of the same
kind, and an OR-mux on the read port. A write clocks only the selected byte.
The accumulator and the program counter are eight latches each. The PC adds 2
through `alu8`.

`ChipCPU.step` does not branch on the opcode. It evaluates every datapath
result, masks each one with its decoder wire, and ORs them onto the bus.
F11 runs that machine and the emulator from the same program and compares A,
PC, Z, C, memory, and the output ports after every step.

The structural gate count is about 14 thousand, almost all of it the RAM.
One step evaluates about 6400 of those gates (the decoder, the read mux, and
the selected byte, not every idle latch). On this machine that is about 400
steps per second. `measure_chip_cpu` prints the number you should quote.

## Placed gates

`stamp_latch` puts the four-gate mux latch into the world as real blocks.
The world circuit simulator evaluates them. All 8 rows of q, d, and enable
match `qn = (en AND d) OR ((NOT en) AND q)`. Removing the wire between the
enabled AND and the OR turns the lamp off for the row that should be on.
That is one bit. The 14,088-gate RAM is still evaluated inside the terminal,
not as voxels.

## Walkable street

F12 stamps the same chips into the world as blocks you can walk along:
decoder, ALU, register, program counter, RAM, wires between them, and eight
lamps. After each terminal step the lamps show the accumulator. Bit 0 is the
low bit. Each chip stores `hot` when that opcode uses it. The lamps follow
the machine lockstep already compares to the emulator. They are not a second
computer, and they are not 14 thousand individual gate blocks. The survival
recipe still spends one of each gate type plus a blank die.
