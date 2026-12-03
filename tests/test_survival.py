"""Survival break times and the ore-to-computer recipe chain."""

from magnum_opus.crafting import break_seconds, perform
from magnum_opus.crafting import BY_NAME
from magnum_opus.inventory import Inventory
from magnum_opus.materials import (
    GATE_AND,
    GATE_NOT,
    GATE_OR,
    GATE_XOR,
    CHIP,
    COAL,
    COPPER,
    COPPER_ORE,
    GATE_NAND,
    IRON,
    IRON_ORE,
    IRON_PICK,
    N_SILICON,
    NMOS,
    P_SILICON,
    PHOSPHORUS,
    BORON,
    QUARTZ,
    RESISTOR,
    SAND,
    SILICON,
    STONE,
    STONE_PICK,
    TERMINAL,
    WOOD,
    WOOD_PICK,
)


def test_furnace_burns_for_a_few_seconds_per_coal():
    from magnum_opus.crafting import finish_smelt, smelt_seconds, start_smelt, tick_smelt

    inv = Inventory(creative=False)
    inv.give(IRON_ORE, 1)
    inv.give(COAL, 1)
    device: dict = {}
    start_smelt(inv, BY_NAME["iron"], device)
    assert inv.count(IRON_ORE) == 0
    assert inv.count(IRON) == 0
    assert tick_smelt(device, 0.5) is False
    assert tick_smelt(device, smelt_seconds(BY_NAME["iron"])) is True
    finish_smelt(inv, device)
    assert inv.count(IRON) == 1
    assert device["recipe"] == ""


def test_creative_break_is_instant_and_picks_change_survival_time():
    assert break_seconds(STONE, IRON_PICK, survival=False) == 0.0
    hand = break_seconds(IRON_ORE, 0, survival=True)
    wood = break_seconds(IRON_ORE, WOOD_PICK, survival=True)
    stone = break_seconds(IRON_ORE, STONE_PICK, survival=True)
    iron = break_seconds(IRON_ORE, IRON_PICK, survival=True)
    assert hand > wood > stone
    assert stone < 2.0
    assert iron <= stone
    assert break_seconds(QUARTZ, STONE_PICK, survival=True) > break_seconds(QUARTZ, IRON_PICK, survival=True)


def test_ore_to_computer_path():
    inv = Inventory(creative=False)
    inv.give(IRON_ORE, 4)
    inv.give(COPPER_ORE, 8)
    inv.give(COAL, 40)
    inv.give(SAND, 8)
    inv.give(QUARTZ, 2)
    inv.give(PHOSPHORUS, 4)
    inv.give(BORON, 4)
    inv.give(WOOD, 8)
    inv.give(STONE, 8)
    perform(inv, BY_NAME["iron"])
    perform(inv, BY_NAME["copper"])
    assert inv.count(IRON) == 1
    assert inv.count(COAL) == 38
    perform(inv, BY_NAME["silicon-sand"])
    perform(inv, BY_NAME["silicon-sand"])
    assert inv.count(SILICON) == 2
    perform(inv, BY_NAME["n-type"])
    perform(inv, BY_NAME["p-type"])
    assert inv.count(N_SILICON) == 1 and inv.count(P_SILICON) == 1
    perform(inv, BY_NAME["nmos"])
    perform(inv, BY_NAME["copper"])
    perform(inv, BY_NAME["silicon-quartz"])
    perform(inv, BY_NAME["n-type"])
    perform(inv, BY_NAME["nmos"])
    perform(inv, BY_NAME["copper"])
    perform(inv, BY_NAME["resistor"])
    perform(inv, BY_NAME["nand"])
    assert inv.count(GATE_NAND) == 1
    assert inv.count(NMOS) == 0
    perform(inv, BY_NAME["furnace"])
    perform(inv, BY_NAME["wood-pick"])
    perform(inv, BY_NAME["workbench"])
    # Blank chip needs one more of each doped wafer and a copper.
    perform(inv, BY_NAME["copper"])
    perform(inv, BY_NAME["silicon-sand"])
    perform(inv, BY_NAME["silicon-sand"])
    perform(inv, BY_NAME["n-type"])
    perform(inv, BY_NAME["p-type"])
    perform(inv, BY_NAME["chip-blank"])
    perform(inv, BY_NAME["glass"])
    perform(inv, BY_NAME["copper"])
    perform(inv, BY_NAME["copper"])
    perform(inv, BY_NAME["terminal"])
    assert inv.count(CHIP) == 0
    assert inv.count(TERMINAL) == 1
    inv.give(GATE_AND, 4)
    inv.give(GATE_OR, 2)
    inv.give(GATE_XOR, 2)
    inv.give(GATE_NOT, 2)
    inv.give(CHIP, 1)
    perform(inv, BY_NAME["cpu"])
    assert inv.count(CHIP) == 1
    assert inv.count(GATE_AND) == 0
    assert inv.count(WOOD_PICK) == 1
    assert inv.count(RESISTOR) == 0
