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

## What is not a gate network yet

Decode is still the Python `step`. `ram256` is a byte array with a chip-shaped
clock, not 256 registers of gates. A control unit, an instruction register,
and a gate-level memory are the remaining build. The terminal's chip backend
is the machine those parts will replace one block at a time; the ALU, the
accumulator, and the PC are already the chips.
