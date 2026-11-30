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

The 4-bit adder is the combinational piece of an ALU. A clock block is the
tick. MOM-8's ADD/AND/OR/XOR are the operations those gates implement, widened
and registered. Wiring a full CPU out of voxels is later work: the emulator is
the specification those blocks will have to match.
