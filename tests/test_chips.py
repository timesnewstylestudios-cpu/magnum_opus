"""Chip workbench, nested ALU, and chip-CPU versus the emulator."""

from magnum_opus.chips import (
    ChipCPU,
    Workbench,
    builtin_library,
    cpu_resources,
    eval_chip,
    gate_adder_matches_chip,
    install_full_adder,
    lockstep,
    measure_chip_cpu,
    reference_register_trace,
)
from magnum_opus.cpu import CPU, assemble
from magnum_opus.programs import ADD_TWO_SWITCHES, COUNTER_TO_LAMPS


def test_and_chip_matches_its_truth_table():
    library = builtin_library()
    chip = library.get("and1")
    assert chip.verified and chip.truth is not None
    assert chip.truth[0] == 0
    assert chip.truth[1] == 0
    assert chip.truth[2] == 0
    assert chip.truth[3] == 1


def test_full_adder_chip_and_nested_alu():
    library = builtin_library()
    adder = library.get("adder1")
    assert adder.truth is not None
    # 1 + 1 + 1 = 1 carry 1
    assert adder.truth[(1 << 0) | (1 << 1) | (1 << 2)] == (1 | (1 << 1))
    alu = library.get("alu8")
    out, _state = eval_chip(alu, {"a": 200, "b": 100, "cin": 0}, None, library)
    assert out["sum"] == 44
    assert out["cout"] == 1
    out, _state = eval_chip(alu, {"a": 15, "b": 1, "cin": 0}, None, library)
    assert out["sum"] == 16 and out["cout"] == 0


def test_gate_adder_matches_nested_chip():
    gate_adder_matches_chip(builtin_library(), bits=4)


def test_register_trace_and_pc_uses_the_alu():
    library = builtin_library()
    steps = [(5, 1, 1), (5, 1, 0), (9, 1, 0), (9, 1, 1), (1, 0, 1)]
    expect = reference_register_trace(steps)
    chip = library.get("register8")
    state = {}
    seen = []
    for data, load, clock in steps:
        out, state = eval_chip(chip, {"d": data, "load": load, "clock": clock}, state, library)
        seen.append(out["q"])
    assert seen == expect
    assert seen[0] == 5 and seen[-1] == 9
    pc = library.get("pc")
    state = {}
    out, state = eval_chip(pc, {"d": 0, "load": 0, "delta": 2, "clock": 1}, state, library)
    assert out["q"] == 2


def test_workbench_grid_packages_and_shows_cells():
    bench = Workbench()
    pins = install_full_adder(bench)
    assert pins["S0"][1] >= 0
    picture = bench.ascii()
    assert "S" in picture and "&" in picture


def test_library_roundtrip(tmp_path):
    library = builtin_library()
    path = tmp_path / "chips.json"
    library.save(str(path))
    loaded = type(library).load(str(path))
    assert loaded.get("adder4").behavior == "ripple4"
    assert loaded.get("alu8").parts == ("adder4",)
    out, _state = eval_chip(loaded.get("alu8"), {"a": 3, "b": 4, "cin": 0}, None, loaded)
    assert out["sum"] == 7


def test_chip_cpu_matches_emulator_on_example_programs():
    image = assemble(COUNTER_TO_LAMPS)
    emu = CPU()
    chip = ChipCPU()
    emu.load(bytes(image))
    chip.load(bytes(image))
    step = 0
    while step < 24:
        emu.step()
        chip.step()
        assert chip.a == emu.a
        assert chip.pc == emu.pc
        assert chip.z == emu.z
        assert chip.c == emu.c
        assert chip.out_ports[0] == emu.out_ports[0]
        assert bytes(chip.mem) == bytes(emu.mem)
        step += 1

    image = assemble(ADD_TWO_SWITCHES)
    emu = CPU()
    chip = ChipCPU()
    emu.load(bytes(image))
    chip.load(bytes(image))
    emu.in_ports[0] = 1
    emu.in_ports[1] = 1
    chip.in_ports[0] = 1
    chip.in_ports[1] = 1
    while not emu.halted:
        emu.step()
        chip.step()
    assert chip.halted
    assert chip.a == emu.a == 2
    assert chip.out_ports[2] == emu.out_ports[2] == 2

    source = "LDI 0\nJZ skip\nLDI 1\nskip:\nOUT 0\nHLT\n"
    image = assemble(source)
    emu = CPU()
    chip = ChipCPU()
    emu.load(bytes(image))
    chip.load(bytes(image))
    while not emu.halted:
        emu.step()
        chip.step()
    assert chip.a == emu.a == 0
    assert chip.out_ports[0] == 0


def test_lockstep_decoder_and_ram_match_the_emulator():
    assert lockstep(COUNTER_TO_LAMPS, steps=40) == []
    assert lockstep(ADD_TWO_SWITCHES, steps=16, ports={0: 1, 1: 1}) == []
    subtract = "LDI 5\nSTA 0x20\nLDI 2\nSUB 0x20\nJC low\nHLT\nlow:\nOUT 1\nHLT\n"
    assert lockstep(subtract, steps=16) == []
    resources = cpu_resources()
    assert resources["ram"] > 10000
    assert resources["decoder"] == 52
    assert resources["total"] > resources["ram"]
    measured = measure_chip_cpu(steps=40)
    assert measured["steps_per_sec"] > 50
    assert measured["gates_per_step"] > 1000
    print(
        f"chip cpu gates {int(measured['gates'])} evaluated/step {int(measured['gates_per_step'])} "
        f"{measured['steps_per_sec']:.0f} steps/sec"
    )
