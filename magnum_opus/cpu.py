"""MOM-8: the Magnum Opus Machine, an 8-bit accumulator ISA.

This is the machine a player-built computer is heading toward. The in-game
assembler screen is later; the emulator and a small text assembler are here
so the instruction set is real and tested.

Memory is 256 bytes, shared by code and data (von Neumann). Every instruction
is two bytes: opcode, then operand. Ports are a separate 256-byte input space
and 256-byte output space, the stand-in for future device wires.

See ``docs/isa.md``.
"""

from __future__ import annotations

NOP = 0x00
LDA = 0x01
STA = 0x02
LDI = 0x03
ADD = 0x04
SUB = 0x05
AND = 0x06
OR = 0x07
XOR = 0x08
JMP = 0x09
JZ = 0x0A
JNZ = 0x0B
JC = 0x0C
OUT = 0x0D
IN = 0x0E
HLT = 0x0F

OPCODES = {
    "NOP": NOP,
    "LDA": LDA,
    "STA": STA,
    "LDI": LDI,
    "ADD": ADD,
    "SUB": SUB,
    "AND": AND,
    "OR": OR,
    "XOR": XOR,
    "JMP": JMP,
    "JZ": JZ,
    "JNZ": JNZ,
    "JC": JC,
    "OUT": OUT,
    "IN": IN,
    "HLT": HLT,
}


class CPU:
    def __init__(self) -> None:
        self.mem = bytearray(256)
        self.in_ports = bytearray(256)
        self.out_ports = bytearray(256)
        self.a = 0
        self.pc = 0
        self.z = 0
        self.c = 0
        self.halted = False
        self.last_opcode = 0

    def reset(self, pc: int = 0) -> None:
        self.a = 0
        self.pc = pc & 255
        self.z = 0
        self.c = 0
        self.halted = False

    def load(self, program: bytes, address: int = 0) -> None:
        index = 0
        while index < len(program):
            self.mem[(address + index) & 255] = program[index] & 255
            index += 1

    def _flags_from_a(self) -> None:
        self.z = 1 if self.a == 0 else 0

    def step(self) -> bool:
        """Execute one instruction. Returns False when halted."""
        if self.halted:
            return False
        op = self.mem[self.pc]
        self.last_opcode = op
        arg = self.mem[(self.pc + 1) & 255]
        self.pc = (self.pc + 2) & 255
        if op == NOP:
            pass
        elif op == LDA:
            self.a = self.mem[arg]
            self._flags_from_a()
        elif op == STA:
            self.mem[arg] = self.a
        elif op == LDI:
            self.a = arg
            self._flags_from_a()
        elif op == ADD:
            total = self.a + self.mem[arg]
            self.c = 1 if total > 255 else 0
            self.a = total & 255
            self._flags_from_a()
        elif op == SUB:
            other = self.mem[arg]
            self.c = 1 if self.a < other else 0
            self.a = (self.a - other) & 255
            self._flags_from_a()
        elif op == AND:
            self.a &= self.mem[arg]
            self._flags_from_a()
        elif op == OR:
            self.a |= self.mem[arg]
            self._flags_from_a()
        elif op == XOR:
            self.a ^= self.mem[arg]
            self._flags_from_a()
        elif op == JMP:
            self.pc = arg
        elif op == JZ:
            if self.z:
                self.pc = arg
        elif op == JNZ:
            if not self.z:
                self.pc = arg
        elif op == JC:
            if self.c:
                self.pc = arg
        elif op == OUT:
            self.out_ports[arg] = self.a
        elif op == IN:
            self.a = self.in_ports[arg]
            self._flags_from_a()
        elif op == HLT:
            self.halted = True
        else:
            self.halted = True
        return not self.halted

    def run(self, max_steps: int = 10000) -> int:
        steps = 0
        while steps < max_steps and not self.halted:
            self.step()
            steps += 1
        return steps


def assemble(source: str) -> bytearray:
    """Two-pass assembler. Labels end with ':'. ``;`` starts a comment.

    Numbers are Python literals (``10``, ``0x10``). A label may be an operand.
    The image is 256 bytes; unused bytes stay 0. The program itself must fit.
    """
    lines: list[str] = []
    for raw in source.splitlines():
        text = raw.split(";", 1)[0].strip()
        if text:
            lines.append(text)
    labels: dict[str, int] = {}
    parsed: list[tuple[str, str]] = []
    pc = 0
    for line in lines:
        if line.endswith(":"):
            name = line[:-1].strip()
            if not name or name in labels:
                raise ValueError(f"bad label '{line}'")
            labels[name] = pc & 255
            continue
        parts = line.replace(",", " ").split()
        mnemonic = parts[0].upper()
        if mnemonic not in OPCODES:
            raise ValueError(f"unknown opcode '{parts[0]}'")
        operand = parts[1] if len(parts) > 1 else "0"
        if len(parts) > 2:
            raise ValueError(f"extra tokens in '{line}'")
        parsed.append((mnemonic, operand))
        pc += 2
        if pc > 256:
            raise ValueError("program does not fit in 256 bytes")
    image = bytearray(256)
    pc = 0
    for mnemonic, operand in parsed:
        if operand in labels:
            value = labels[operand]
        else:
            try:
                value = int(operand, 0)
            except ValueError as exc:
                raise ValueError(f"bad operand '{operand}'") from exc
        image[pc] = OPCODES[mnemonic]
        image[pc + 1] = value & 255
        pc += 2
    return image
