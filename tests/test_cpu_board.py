"""The chip CPU as blocks you can walk, with bus lamps."""

from magnum_opus.cpu_board import stamp_cpu_board, units_for
from magnum_opus.materials import CHIP, LAMP, WIRE
from magnum_opus.terminal import TerminalSession
from magnum_opus.world import World


def test_street_places_chips_and_lamps_match_the_accumulator():
    world = World(mode="flat", face_size=64, depth=8, inner_radius=20.0)
    origin = (0, 8, 8, 4)
    layout = stamp_cpu_board(world, origin)
    assert world.get(tuple(layout["decode"])) == CHIP
    assert world.device_data[tuple(layout["ram"])]["chip"] == "ram256"
    assert world.get(tuple(layout["wire1"])) == WIRE
    assert world.get(tuple(layout["lamps"][0])) == LAMP

    session = TerminalSession()
    session.use_chip()
    session.source = "LDI 165\nHLT\n"
    assert session.assemble_and_load()
    session.step_once(world, tuple(layout["terminal"]))
    lit = [world.lamp_lit(tuple(pos)) for pos in layout["lamps"]]
    # 165 = 0b10100101, lamp 0 is the low bit.
    assert lit == [True, False, True, False, False, True, False, True]
    assert world.device_data[tuple(layout["acc"])]["hot"] is True
    assert world.device_data[tuple(layout["alu"])]["hot"] is False
    assert "alu" not in units_for(session.machine().last_opcode)
