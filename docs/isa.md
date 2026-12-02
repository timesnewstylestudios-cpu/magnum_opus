# MOM-8

The Magnum Opus Machine is the instruction set a player-built computer is
heading toward. The emulator and a small text assembler live in
`magnum_opus/cpu.py`. An in-game editor is not in this milestone.

## Programmer's model

| Item | Size |
| --- | --- |
| A | 8-bit accumulator |
| PC | 8-bit program counter |
| Z | Zero flag. Set when a load or ALU result is 0. |
| C | Carry / borrow. Set by ADD on unsigned overflow, by SUB when A < operand before the subtract. |
| Memory | 256 bytes, code and data together |
| Ports | 256 input bytes and 256 output bytes, separate from memory |

Every instruction is two bytes: opcode, then operand. PC advances by 2 unless
a jump writes it. Operand addresses and immediates are one byte.

## Opcodes

| Hex | Mnemonic | Effect |
| --- | --- | --- |
| 00 | NOP | No effect. |
| 01 | LDA addr | A = M[addr]. Updates Z. |
| 02 | STA addr | M[addr] = A. |
| 03 | LDI imm | A = imm. Updates Z. |
| 04 | ADD addr | A = A + M[addr], mod 256. Sets C on overflow, updates Z. |
| 05 | SUB addr | A = A − M[addr], mod 256. C is the borrow. Updates Z. |
| 06 | AND addr | A = A & M[addr]. Updates Z. C unchanged. |
| 07 | OR addr | A = A \| M[addr]. Updates Z. |
| 08 | XOR addr | A = A ^ M[addr]. Updates Z. |
| 09 | JMP addr | PC = addr. |
| 0A | JZ addr | PC = addr if Z. |
| 0B | JNZ addr | PC = addr if not Z. |
| 0C | JC addr | PC = addr if C. |
| 0D | OUT port | output[port] = A. |
| 0E | IN port | A = input[port]. Updates Z. |
| 0F | HLT | Stop. An unknown opcode also stops. |

## Assembler

`assemble(source)` is a two-pass assembler. `;` starts a comment. A label is a
line ending in `:`. Numbers accept Python literals (`10`, `0x10`). Labels are
legal operands. The image is 256 bytes; a program that does not fit raises.

```
LDI 5
STA 0x20
LDI 7
ADD 0x20
OUT 1
HLT
```

That leaves 12 in A and on output port 1.

## How this meets the gates

The emulator is what the terminal runs today. The low 4 bits of `ADD`, and the
carry out of that nibble, match the gate-level ripple adder for every pair of
nibbles (tested). A gate-level CPU is the same machine with the rest of the
datapath made of blocks:

1. The ALU's low nibble is the adder already in the world. A second copy, fed
   by the nibble carry, covers the high 4 bits.
2. AND, OR, and XOR gates already exist as blocks; the ALU muxes them the way
   the opcode says.
3. A register is a row of latches on the clock block. The clock block toggles;
   the latch circuit is the missing sequential piece.
4. Memory is those latches, addressed by the low 8 bits, or the emulator's
   array until the latches exist.
5. The terminal's six faces are the IN and OUT ports. They already move bytes
   between the emulator and switches and lamps.

The terminal can also run a chip CPU (F10). Its 8-bit ALU is two nested
4-bit adder chips, each of those four 1-bit adders taken from the routed
gate net. The accumulator is a verified register chip and the program
counter adds 2 through the ALU. AND, OR, XOR, and NOT are eight copies of
the 1-bit gate chips. RAM and opcode decode are still the behavioral model
in the list above. The chip machine matches the emulator on the example
programs. See `docs/chips.md`.
