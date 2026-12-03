"""Survival tools, break times, and furnace recipes.

Recipes follow the real process in miniature: carbon reduces an oxide, sand
or quartz plus carbon becomes silicon, phosphorus and boron dope that silicon,
metal contacts make a transistor, and transistors plus a resistor make a gate.
Creative mode still places anything and spends nothing.
"""

from __future__ import annotations

from dataclasses import dataclass

from magnum_opus.materials import (
    ALUMINUM,
    BAUXITE,
    BORON,
    COAL,
    COPPER,
    COPPER_ORE,
    COPPER_PICK,
    FURNACE,
    GATE_AND,
    GATE_NAND,
    GATE_NOT,
    GATE_OR,
    GATE_XOR,
    GLASS,
    GOLD,
    GOLD_ORE,
    IRON,
    IRON_ORE,
    IRON_PICK,
    N_SILICON,
    NMOS,
    P_SILICON,
    PHOSPHORUS,
    PMOS,
    QUARTZ,
    RESISTOR,
    SAND,
    SILICON,
    STONE,
    STONE_PICK,
    TERMINAL,
    WIRE,
    WOOD,
    WOOD_PICK,
    WORKBENCH,
    CHIP,
    get_material,
)

# Hand is tool id 0. Higher tiers cut harder rock.
HAND = 0
TOOL_SPEED = {
    HAND: 1.0,
    WOOD_PICK: 2.2,
    STONE_PICK: 4.0,
    COPPER_PICK: 6.0,
    IRON_PICK: 8.0,
}
TOOL_TIER = {
    HAND: 0,
    WOOD_PICK: 1,
    STONE_PICK: 2,
    COPPER_PICK: 3,
    IRON_PICK: 4,
}


def required_tier(hardness: float) -> int:
    """Minimum pick that bites this hardness at full speed."""
    if hardness <= 2.2:
        return 0
    if hardness <= 4.0:
        return 1
    if hardness <= 6.5:
        return 2
    return 4


def break_seconds(mat_id: int, tool_id: int, survival: bool) -> float:
    """Seconds of contact to break one block. Creative is instant."""
    if not survival:
        return 0.0
    mat = get_material(mat_id)
    if mat.replaceable or mat.hardness_mohs is None:
        hard = 0.5
    else:
        hard = float(mat.hardness_mohs)
    speed = TOOL_SPEED.get(tool_id, 1.0)
    if TOOL_TIER.get(tool_id, 0) < required_tier(hard):
        speed *= 0.25
    return max(0.15, hard / speed)


@dataclass(frozen=True)
class Recipe:
    name: str
    kind: str
    inputs: tuple[tuple[int, int], ...]
    output: int
    count: int
    note: str


def _r(name: str, kind: str, inputs: tuple[tuple[int, int], ...], output: int, count: int, note: str) -> Recipe:
    return Recipe(name, kind, inputs, output, count, note)


# Smelt recipes include the carbon (coal) that does the chemistry and the heating.
RECIPES: tuple[Recipe, ...] = (
    _r("iron", "smelt", ((IRON_ORE, 1), (COAL, 1)), IRON, 1,
       "Carbon reduces hematite-like ore: Fe2O3 + C → Fe. One coal is both reductant and fuel."),
    _r("copper", "smelt", ((COPPER_ORE, 1), (COAL, 1)), COPPER, 1,
       "Copper oxide or sulfide ore, reduced with carbon."),
    _r("gold", "smelt", ((GOLD_ORE, 1), (COAL, 1)), GOLD, 1,
       "Native gold in quartz, melted free of the rock."),
    _r("aluminum", "smelt", ((BAUXITE, 2), (COAL, 1)), ALUMINUM, 1,
       "A stand-in for the Hall process: bauxite to metal. Real plants use electrolysis, not a camp furnace."),
    _r("silicon-sand", "smelt", ((SAND, 1), (COAL, 2)), SILICON, 1,
       "Carbothermic reduction: SiO2 + 2C → Si + 2CO. Sand is silica."),
    _r("silicon-quartz", "smelt", ((QUARTZ, 1), (COAL, 2)), SILICON, 1,
       "Same reduction from a quartz crystal, which is also SiO2."),
    _r("glass", "smelt", ((SAND, 1), (COAL, 1)), GLASS, 1,
       "Silica melted and cooled without reducing it all the way to silicon."),
    _r("n-type", "smelt", ((SILICON, 1), (PHOSPHORUS, 1), (COAL, 1)), N_SILICON, 1,
       "Phosphorus is a donor. A trace in the silicon lattice adds electrons: n-type."),
    _r("p-type", "smelt", ((SILICON, 1), (BORON, 1), (COAL, 1)), P_SILICON, 1,
       "Boron is an acceptor. It leaves holes: p-type silicon."),
    _r("nmos", "craft", ((N_SILICON, 1), (COPPER, 1)), NMOS, 1,
       "n-type channel with a metal contact. This is the switch-level NMOS block."),
    _r("pmos", "craft", ((P_SILICON, 1), (COPPER, 1)), PMOS, 1,
       "p-type channel with a metal contact."),
    _r("resistor", "craft", ((COAL, 1), (COPPER, 1)), RESISTOR, 1,
       "Carbon film between copper leads."),
    _r("nand", "craft", ((NMOS, 2), (RESISTOR, 1)), GATE_NAND, 1,
       "Two NMOS in series and a resistive pull-up. The same circuit the analog NAND uses."),
    _r("not", "craft", ((NMOS, 1), (RESISTOR, 1)), GATE_NOT, 1,
       "One NMOS and a pull-up."),
    _r("and", "craft", ((GATE_NAND, 1), (GATE_NOT, 1)), GATE_AND, 1,
       "NAND followed by NOT."),
    _r("or", "craft", ((GATE_NAND, 3),), GATE_OR, 1,
       "OR from three NANDs."),
    _r("xor", "craft", ((GATE_NAND, 4),), GATE_XOR, 1,
       "XOR from four NANDs."),
    _r("wire", "craft", ((COPPER, 1),), WIRE, 4,
       "Copper drawn into trace blocks."),
    _r("furnace", "craft", ((STONE, 8),), FURNACE, 1, "A stone box that holds a coal fire."),
    _r("workbench", "craft", ((WOOD, 4), (IRON, 1)), WORKBENCH, 1, "A bench for packaging a verified circuit."),
    _r("wood-pick", "craft", ((WOOD, 3),), WOOD_PICK, 1, "A soft pick. Fine for dirt, coal, and copper ore."),
    _r("stone-pick", "craft", ((STONE, 3), (WOOD, 2)), STONE_PICK, 1, "Mines iron ore and stone."),
    _r("copper-pick", "craft", ((COPPER, 3), (WOOD, 2)), COPPER_PICK, 1, "A bit quicker than stone."),
    _r("iron-pick", "craft", ((IRON, 3), (WOOD, 2)), IRON_PICK, 1, "Mines quartz."),
    _r("chip-blank", "craft", ((N_SILICON, 1), (P_SILICON, 1), (COPPER, 1)), CHIP, 1,
       "A blank die. The workbench writes a verified design onto it."),
    _r("terminal", "craft", ((CHIP, 1), (GLASS, 1), (COPPER, 2)), TERMINAL, 1,
       "Glass, copper, and a chip: the computer you can type MOM-8 into."),
    _r(
        "cpu",
        "craft",
        ((GATE_AND, 4), (GATE_OR, 2), (GATE_XOR, 2), (GATE_NOT, 2), (CHIP, 1)),
        CHIP,
        1,
        "The MOM-8 die. Decoder, ALU, latches, and the 256-byte RAM are the packaged gate chips. These blocks are the gate types on that die plus the blank substrate, not one block per latch.",
    ),
)

BY_NAME = {recipe.name: recipe for recipe in RECIPES}


def smelt_seconds(recipe: Recipe) -> float:
    """Seconds of fire. Each coal in the recipe is four seconds of burn."""
    coals = 0
    for mat, count in recipe.inputs:
        if mat == COAL:
            coals += count
    if coals < 1:
        coals = 1
    return 4.0 * float(coals)


def start_smelt(inventory, recipe: Recipe, device: dict) -> None:
    """Consume the inputs and start the clock. The output arrives when time is up."""
    if device.get("recipe"):
        raise RuntimeError("furnace is already burning")
    if not can_perform(inventory, recipe):
        raise RuntimeError(f"missing inputs for {recipe.name}")
    if not getattr(inventory, "creative", False):
        for mat, count in recipe.inputs:
            left = count
            while left > 0:
                inventory.consume(mat)
                left -= 1
    device["recipe"] = recipe.name
    device["progress"] = 0.0
    device["need"] = smelt_seconds(recipe)


def tick_smelt(device: dict, dt: float) -> bool:
    """Advance the fire. True when the recipe has finished and should be collected."""
    if not device.get("recipe"):
        return False
    device["progress"] = float(device.get("progress", 0.0)) + float(dt)
    return device["progress"] >= float(device.get("need", smelt_seconds(BY_NAME[device["recipe"]])))


def finish_smelt(inventory, device: dict) -> Recipe:
    name = device.get("recipe")
    if not name:
        raise RuntimeError("furnace is empty")
    recipe = BY_NAME[name]
    inventory.give(recipe.output, recipe.count)
    device["recipe"] = ""
    device["progress"] = 0.0
    device["need"] = 0.0
    return recipe


def can_perform(inventory, recipe: Recipe) -> bool:
    if getattr(inventory, "creative", False):
        return True
    for mat, count in recipe.inputs:
        if inventory.count(mat) < count:
            return False
    return True


def perform(inventory, recipe: Recipe) -> None:
    """Apply one recipe. Creative gains the output and spends nothing."""
    if not can_perform(inventory, recipe):
        raise RuntimeError(f"missing inputs for {recipe.name}")
    if not getattr(inventory, "creative", False):
        for mat, count in recipe.inputs:
            left = count
            while left > 0:
                inventory.consume(mat)
                left -= 1
    inventory.give(recipe.output, recipe.count)


def first_possible(inventory, kind: str) -> Recipe | None:
    for recipe in RECIPES:
        if recipe.kind == kind and can_perform(inventory, recipe):
            return recipe
    return None
