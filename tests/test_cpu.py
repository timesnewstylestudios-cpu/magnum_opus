"""MOM-8 emulator and assembler."""

from magnum_opus.cpu import CPU, assemble


def test_add_program():
    image = assemble(
        """
        ; 5 + 7 = 12
        LDI 5
        STA 0x20
        LDI 7
        ADD 0x20
        STA 0x21
        OUT 1
        HLT
        """
    )
    cpu = CPU()
    cpu.load(image)
    cpu.run()
    assert cpu.halted
    assert cpu.a == 12
    assert cpu.mem[0x21] == 12
    assert cpu.out_ports[1] == 12
    assert cpu.z == 0
    assert cpu.c == 0


def test_carry_and_wrap():
    image = assemble(
        """
        LDI 255
        STA 0x10
        LDI 1
        ADD 0x10
        HLT
        """
    )
    cpu = CPU()
    cpu.load(image)
    cpu.run()
    assert cpu.a == 0
    assert cpu.c == 1
    assert cpu.z == 1


def test_subtract_borrow():
    image = assemble(
        """
        LDI 3
        STA 0x10
        LDI 1
        SUB 0x10
        HLT
        """
    )
    cpu = CPU()
    cpu.load(image)
    cpu.run()
    assert cpu.a == (1 - 3) & 255
    assert cpu.c == 1  # borrowed


def test_logic_and_input_port():
    image = assemble(
        """
        IN 2
        STA 0x30
        LDI 0x0F
        AND 0x30
        OUT 0
        LDI 0xF0
        OR 0x30
        XOR 0x30
        HLT
        """
    )
    cpu = CPU()
    cpu.in_ports[2] = 0x3C
    cpu.load(image)
    cpu.run()
    assert cpu.out_ports[0] == (0x3C & 0x0F)
    # (0xF0 | 0x3C) XOR 0x3C = 0xFC XOR 0x3C = 0xC0
    assert cpu.a == 0xC0


def test_loop_counts_to_three():
    image = assemble(
        """
        LDI 0
        STA count
    loop:
        LDA count
        LDI 1
        STA one
        LDA count
        ADD one
        STA count
        LDI 3
        STA goal
        LDA count
        SUB goal
        JNZ loop
        LDA count
        OUT 0
        HLT
    count:
        NOP
    one:
        NOP
    goal:
        NOP
        """
    )
    # The data labels sit after the code and get overwritten by STA, which is fine.
    cpu = CPU()
    cpu.load(image)
    steps = cpu.run()
    assert cpu.halted
    assert cpu.out_ports[0] == 3
    assert steps < 1000


def test_unknown_opcode_halts():
    cpu = CPU()
    cpu.mem[0] = 0xAB
    cpu.mem[1] = 0x00
    assert cpu.step() is False
    assert cpu.halted
