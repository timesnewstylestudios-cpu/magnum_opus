"""In-game MOM-8 terminal session. No renderer imports.

The emulator is the machine the player runs. A nibble of ADD is the same
operation as the gate-level ripple adder (see ``nibble_add_matches_adder``
in the tests). A full gate-level CPU — opcode decode, registers, a bus — is
the later build; the path is documented in ``docs/isa.md``.
"""

from __future__ import annotations

from magnum_opus import materials as M
from magnum_opus.circuits import OPPOSITE
from magnum_opus.cpu import CPU, assemble
from magnum_opus.programs import COUNTER_TO_LAMPS


class TerminalSession:
    def __init__(self, source: str | None = None) -> None:
        self.source = COUNTER_TO_LAMPS if source is None else source
        self.cursor = len(self.source)
        self.cpu = CPU()
        self.chip = None
        self.backend = "emulator"
        self.message = ""
        self.running = False
        self.port_base = 0

    def machine(self):
        if self.backend == "chip" and self.chip is not None:
            return self.chip
        return self.cpu

    def use_chip(self, library=None) -> None:
        from magnum_opus.chips import ChipCPU

        if self.chip is None:
            self.chip = ChipCPU(library)
        self.chip.mem[:] = self.cpu.mem
        self.chip.in_ports[:] = self.cpu.in_ports
        self.chip.out_ports[:] = self.cpu.out_ports
        self.chip.a = self.cpu.a
        self.chip.pc = self.cpu.pc
        self.chip.z = self.cpu.z
        self.chip.c = self.cpu.c
        self.chip.halted = self.cpu.halted
        self.chip.pc_state = {"q": self.cpu.pc, "prev": 0}
        self.chip.reg_state = {"q": self.cpu.a, "prev": 0}
        self.backend = "chip"
        self.message = "chip CPU (ALU, register, PC)"

    def use_emulator(self) -> None:
        if self.chip is not None:
            self.cpu.mem[:] = self.chip.mem
            self.cpu.in_ports[:] = self.chip.in_ports
            self.cpu.out_ports[:] = self.chip.out_ports
            self.cpu.a = self.chip.a
            self.cpu.pc = self.chip.pc
            self.cpu.z = self.chip.z
            self.cpu.c = self.chip.c
            self.cpu.halted = self.chip.halted
        self.backend = "emulator"
        self.message = "emulator"

    def insert(self, text: str) -> None:
        self.source = self.source[: self.cursor] + text + self.source[self.cursor :]
        self.cursor += len(text)
        self.running = False

    def backspace(self) -> None:
        if self.cursor <= 0:
            return
        self.source = self.source[: self.cursor - 1] + self.source[self.cursor :]
        self.cursor -= 1
        self.running = False

    def move(self, delta: int) -> None:
        self.cursor = max(0, min(len(self.source), self.cursor + delta))

    def assemble_and_load(self) -> bool:
        try:
            image = assemble(self.source)
        except ValueError as exc:
            self.message = str(exc)
            self.running = False
            return False
        self.cpu.reset()
        self.cpu.load(bytes(image))
        if self.chip is not None:
            self.chip.reset()
            self.chip.load(bytes(image))
        self.message = f"loaded {sum(1 for b in image if b)} bytes of image"
        self.running = False
        return True

    def reset_cpu(self) -> None:
        self.cpu.reset()
        if self.chip is not None:
            self.chip.reset()
        self.running = False
        self.message = "reset"

    def sync_inputs(self, world, pos: tuple) -> None:
        """Switches (and analog highs) on the six faces become IN ports."""
        direction = 0
        while direction < 6:
            port = (self.port_base + direction) & 255
            value = 0
            nxt = world.step(pos, direction)
            if nxt is not None:
                mat = world.get(nxt)
                if mat == M.SWITCH:
                    value = 1 if (world.aux.get(nxt, 0) >> 3) & 1 else 0
                else:
                    bit = world.analog.bit(nxt) if hasattr(world, "analog") else None
                    if bit:
                        value = 1
            self.machine().in_ports[port] = value & 255
            direction += 1

    def sync_outputs(self, world, pos: tuple) -> None:
        """Non-zero OUT ports drive the matching face. Lamps read that mask."""
        mask = 0
        direction = 0
        while direction < 6:
            port = (self.port_base + direction) & 255
            if self.machine().out_ports[port]:
                mask |= 1 << direction
            direction += 1
        world.terminal_masks[pos] = mask

    def step_once(self, world, pos: tuple) -> bool:
        self.sync_inputs(world, pos)
        alive = self.machine().step()
        self.sync_outputs(world, pos)
        self.publish_board(world, pos)
        return alive

    def publish_board(self, world, pos: tuple) -> None:
        from magnum_opus.cpu_board import board_from_terminal, show_bus

        layout = board_from_terminal(world, pos)
        if layout is None:
            return
        machine = self.machine()
        show_bus(world, layout, machine.a, getattr(machine, "last_opcode", 0))

    def run_slice(self, world, pos: tuple, steps: int = 12) -> int:
        done = 0
        while done < steps and not self.machine().halted:
            self.step_once(world, pos)
            done += 1
        if self.machine().halted:
            self.running = False
            self.message = "halted"
        return done

    def panel_text(self) -> str:
        """Source with a cursor mark, plus registers."""
        cpu = self.machine()
        body = self.source[: self.cursor] + "▌" + self.source[self.cursor :]
        header = (
            f"A={cpu.a:3d}  PC={cpu.pc:3d}  Z={cpu.z}  C={cpu.c}"
            f"  {'HLT' if cpu.halted else ('RUN' if self.running else 'STOP')}"
            f"  {self.backend}"
        )
        ports_out = " ".join(f"{cpu.out_ports[i]}" for i in range(6))
        ports_in = " ".join(f"{cpu.in_ports[i]}" for i in range(6))
        mem = " ".join(f"{cpu.mem[0xE0 + i]:02X}" for i in range(8))
        help_line = "F3 assemble  F6 step  F7 run  F4 reset  F10 chip  F11 lockstep  F12 board  Esc close"
        note = self.message
        return "\n".join(
            [
                "MOM-8 terminal",
                header,
                f"IN  {ports_in}",
                f"OUT {ports_out}",
                f"M[E0] {mem}",
                help_line,
                note,
                body,
            ]
        )


def terminal_powers_lamp(world, lamp_pos: tuple) -> bool:
    """True when a terminal OUT reaches this lamp through wires or directly."""
    stack: list[tuple[tuple, int]] = [(lamp_pos, 0)]
    seen = {lamp_pos}
    while stack:
        pos, dist = stack.pop()
        direction = 0
        while direction < 6:
            nxt = world.step(pos, direction)
            if nxt is not None and nxt not in seen:
                mat = world.get(nxt)
                if mat == M.TERMINAL:
                    mask = world.terminal_masks.get(nxt, 0)
                    back = OPPOSITE[direction]
                    if (mask >> back) & 1:
                        return True
                elif M.circuit_kind(mat) in ("wire", "junction") and dist < 16:
                    seen.add(nxt)
                    stack.append((nxt, dist + 1))
            direction += 1
    return False
