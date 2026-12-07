"""Data-driven materials.

Numbers are representative handbook values for the named substance at room
temperature unless the blurb says otherwise. Mixtures (dirt, stone, ores)
do not have a single melting point or resistivity; the stored figure is a
typical order of magnitude, not a specification. Devices use the digital
circuit model documented in ``docs/circuits.md``; resistivity is recorded
for the encyclopedia and for a later analog pass (a 1 m cube has
``R = resistivity`` ohms).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Material:
    id: int
    key: str
    name: str
    category: str
    formula: str
    density_kg_m3: float
    resistivity_ohm_m: float
    melting_point_k: float | None
    hardness_mohs: float | None
    solid: bool
    opaque: bool
    replaceable: bool
    circuit: str
    rgb: tuple[int, int, int]
    blurb: str

    @property
    def cube_resistance_ohm(self) -> float:
        """Resistance of a 1 m cube contacted on opposite faces. R = ρ L / A = ρ."""
        return self.resistivity_ohm_m


def _m(**kwargs: object) -> Material:
    return Material(**kwargs)  # type: ignore[arg-type]


AIR = 0
MANTLE = 1
STONE = 2
DIRT = 3
GRASS = 4
SAND = 5
SNOW = 6
ICE = 7
WATER = 8
WOOD = 9
LEAVES = 10
COAL = 11
IRON_ORE = 12
COPPER_ORE = 13
GOLD_ORE = 14
BAUXITE = 15
QUARTZ = 16
IRON = 17
COPPER = 18
ALUMINUM = 19
SILICON = 20
GOLD = 21
GLASS = 22
WIRE = 23
JUNCTION = 24
POWER = 25
SWITCH = 26
LAMP = 27
CLOCK = 28
GATE_NAND = 29
GATE_AND = 30
GATE_OR = 31
GATE_NOT = 32
GATE_XOR = 33
TERMINAL = 34
BATTERY = 35
RESISTOR = 36
NMOS = 37
PMOS = 38
PROBE = 39
FURNACE = 40
WORKBENCH = 41
CHIP = 42
PHOSPHORUS = 43
BORON = 44
N_SILICON = 45
P_SILICON = 46
WOOD_PICK = 47
STONE_PICK = 48
COPPER_PICK = 49
IRON_PICK = 50
CAPACITOR = 51
WHEAT = 52
ELECTRON_MICROSCOPE = 53
MULTIMETER = 54
OSCILLOSCOPE = 55
SPECTROMETER = 56

MATERIALS: dict[int, Material] = {}


def _add(mat: Material) -> None:
    if mat.id in MATERIALS:
        raise RuntimeError(f"duplicate material id {mat.id}")
    MATERIALS[mat.id] = mat


_add(_m(
    id=AIR, key="air", name="Air", category="gas", formula="N2/O2 mix",
    density_kg_m3=1.2, resistivity_ohm_m=1e16, melting_point_k=None, hardness_mohs=None,
    solid=False, opaque=False, replaceable=True, circuit="", rgb=(0, 0, 0),
    blurb="A nitrogen-oxygen mixture. In this model it is an empty voxel: no structure, no circuit.",
))
_add(_m(
    id=MANTLE, key="mantle", name="Mantle rock", category="mineral", formula="Mg2SiO4 (forsterite-like)",
    density_kg_m3=3300, resistivity_ohm_m=1e4, melting_point_k=2163, hardness_mohs=7.0,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(92, 48, 40),
    blurb="The inner shell stands in for Earth's mantle: dense magnesium silicate. Real mantle is hot and slowly flowing; here it is a solid voxel layer under the crust.",
))
_add(_m(
    id=STONE, key="stone", name="Crustal stone", category="mineral", formula="granitic mix",
    density_kg_m3=2700, resistivity_ohm_m=4.5e6, melting_point_k=1480, hardness_mohs=6.5,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(128, 128, 128),
    blurb="A stand-in for continental crust. Granitic rock is a mixture of feldspar, quartz, and mica, so its resistivity varies by orders of magnitude with water and cracks.",
))
_add(_m(
    id=DIRT, key="dirt", name="Soil", category="mixture", formula="mineral soil",
    density_kg_m3=1400, resistivity_ohm_m=1e2, melting_point_k=None, hardness_mohs=1.5,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(110, 78, 48),
    blurb="Loose mineral soil. Resistivity depends strongly on moisture; the stored value is a moist-soil order of magnitude, not a constant.",
))
_add(_m(
    id=GRASS, key="grass", name="Grass", category="organic", formula="cellulose-rich turf",
    density_kg_m3=900, resistivity_ohm_m=1e5, melting_point_k=None, hardness_mohs=0.5,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(70, 140, 55),
    blurb="A thin living mat over soil. It marks temperate and tropical land in this climate model.",
))
_add(_m(
    id=SAND, key="sand", name="Sand", category="mineral", formula="SiO2 grains",
    density_kg_m3=1600, resistivity_ohm_m=1e8, melting_point_k=1986, hardness_mohs=7.0,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(214, 196, 140),
    blurb="Quartz-rich grains. Beaches and the sea floor use sand. Dry sand is a poor conductor.",
))
_add(_m(
    id=SNOW, key="snow", name="Snow", category="mineral", formula="H2O ice crystals",
    density_kg_m3=300, resistivity_ohm_m=1e8, melting_point_k=273.15, hardness_mohs=0.3,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(236, 242, 248),
    blurb="Fresh snow is mostly air trapped in ice. It appears where latitude is high enough that the climate model stays below freezing.",
))
_add(_m(
    id=ICE, key="ice", name="Ice", category="mineral", formula="H2O",
    density_kg_m3=917, resistivity_ohm_m=1e7, melting_point_k=273.15, hardness_mohs=1.5,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(170, 210, 230),
    blurb="Water ice Ih. It is less dense than liquid water, which is why ice floats. The melting point here is the familiar 0 °C at one atmosphere.",
))
_add(_m(
    id=WATER, key="water", name="Water", category="liquid", formula="H2O",
    density_kg_m3=997, resistivity_ohm_m=1.8e5, melting_point_k=273.15, hardness_mohs=None,
    solid=True, opaque=False, replaceable=True, circuit="", rgb=(48, 110, 190),
    blurb="Liquid water at the sea-level shell. The resistivity is for very pure water; dissolved ions make real seawater conduct far better. The voxel is translucent: you can see the blocks through it, and you can still stand on it.",
))
_add(_m(
    id=WOOD, key="wood", name="Wood", category="organic", formula="cellulose/lignin",
    density_kg_m3=600, resistivity_ohm_m=1e10, melting_point_k=None, hardness_mohs=2.0,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(120, 82, 46),
    blurb="Dry wood is an insulator. It does not melt; it chars. Shrubs in this milestone are single wood voxels, not a forestry model.",
))
_add(_m(
    id=LEAVES, key="leaves", name="Leaves", category="organic", formula="cellulose, water, chlorophyll",
    density_kg_m3=400, resistivity_ohm_m=1e6, melting_point_k=None, hardness_mohs=0.2,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(50, 120, 48),
    blurb="Foliage. Chlorophyll reflects green wavelengths, which is why the tile is green. No botany quest is attached.",
))
_add(_m(
    id=COAL, key="coal", name="Coal", category="mineral", formula="carbon-rich rock",
    density_kg_m3=1400, resistivity_ohm_m=1e3, melting_point_k=None, hardness_mohs=2.5,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(40, 40, 42),
    blurb="A sedimentary, carbon-rich rock. It is not a pure element. It is placed in the shallow crust, where real coal beds form.",
))
_add(_m(
    id=IRON_ORE, key="iron_ore", name="Iron ore", category="mineral", formula="Fe2O3 in stone (hematite-like)",
    density_kg_m3=5000, resistivity_ohm_m=1e2, melting_point_k=1838, hardness_mohs=6.0,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(150, 90, 80),
    blurb="Hematite-like iron oxide in crustal stone. Mid-crust, fairly common. Smelting it is a survival-roadmap step, not implemented yet.",
))
_add(_m(
    id=COPPER_ORE, key="copper_ore", name="Copper ore", category="mineral", formula="CuFeS2-like in stone",
    density_kg_m3=4200, resistivity_ohm_m=1e1, melting_point_k=1358, hardness_mohs=3.5,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(70, 140, 120),
    blurb="A chalcopyrite-like copper sulfide scatter in the middle crust. Refined copper is the usual conductor for wires.",
))
_add(_m(
    id=GOLD_ORE, key="gold_ore", name="Gold ore", category="mineral", formula="Au in quartz/stone",
    density_kg_m3=6000, resistivity_ohm_m=1e6, melting_point_k=1337, hardness_mohs=3.0,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(170, 150, 70),
    blurb="Native gold is rare and deep in this model. Gold is an excellent conductor and does not oxidize easily.",
))
_add(_m(
    id=BAUXITE, key="bauxite", name="Bauxite", category="mineral", formula="Al(OH)3 / AlO(OH) mix",
    density_kg_m3=2500, resistivity_ohm_m=1e6, melting_point_k=None, hardness_mohs=2.0,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(170, 90, 70),
    blurb="The main aluminum ore, a weathering product. The climate model allows it in warm, shallow ground.",
))
_add(_m(
    id=QUARTZ, key="quartz", name="Quartz", category="mineral", formula="SiO2",
    density_kg_m3=2650, resistivity_ohm_m=1e14, melting_point_k=1943, hardness_mohs=7.0,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(230, 220, 230),
    blurb="Crystalline silica. An excellent insulator and the usual source of silicon for electronics after reduction and purification.",
))
_add(_m(
    id=IRON, key="iron", name="Iron", category="metal", formula="Fe",
    density_kg_m3=7874, resistivity_ohm_m=9.7e-8, melting_point_k=1811, hardness_mohs=4.5,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(196, 198, 200),
    blurb="Elemental iron. Ferromagnetic, moderately conductive. Resistivity is about 9.7×10⁻⁸ Ω·m near 20 °C.",
))
_add(_m(
    id=COPPER, key="copper", name="Copper", category="metal", formula="Cu",
    density_kg_m3=8960, resistivity_ohm_m=1.68e-8, melting_point_k=1358, hardness_mohs=3.0,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(184, 115, 51),
    blurb="Elemental copper. The usual electrical conductor: resistivity about 1.68×10⁻⁸ Ω·m near 20 °C.",
))
_add(_m(
    id=ALUMINUM, key="aluminum", name="Aluminum", category="metal", formula="Al",
    density_kg_m3=2700, resistivity_ohm_m=2.65e-8, melting_point_k=933, hardness_mohs=2.75,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(210, 214, 216),
    blurb="Elemental aluminum. Light, and a good conductor. A tough oxide skin forms in air.",
))
_add(_m(
    id=SILICON, key="silicon", name="Silicon", category="metalloid", formula="Si",
    density_kg_m3=2329, resistivity_ohm_m=2.3e3, melting_point_k=1687, hardness_mohs=6.5,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(80, 84, 96),
    blurb="Elemental silicon. Intrinsic resistivity is thousands of ohm-metres; doping swings it by many orders of magnitude, which is why transistors exist. The value stored here is intrinsic material near room temperature.",
))
_add(_m(
    id=GOLD, key="gold", name="Gold", category="metal", formula="Au",
    density_kg_m3=19300, resistivity_ohm_m=2.44e-8, melting_point_k=1337, hardness_mohs=2.5,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(212, 175, 55),
    blurb="Elemental gold. Dense, soft, and an excellent conductor that resists corrosion.",
))
_add(_m(
    id=GLASS, key="glass", name="Fused silica", category="mineral", formula="SiO2 (amorphous)",
    density_kg_m3=2200, resistivity_ohm_m=1e12, melting_point_k=1983, hardness_mohs=5.5,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(180, 210, 220),
    blurb="Amorphous silicon dioxide. A strong insulator. The tile is opaque in this milestone so the mesher does not need sorted transparency.",
))
_add(_m(
    id=WIRE, key="wire", name="Wire", category="device", formula="Cu",
    density_kg_m3=8960, resistivity_ohm_m=1.68e-8, melting_point_k=1358, hardness_mohs=3.0,
    solid=True, opaque=True, replaceable=False, circuit="wire", rgb=(160, 90, 40),
    blurb="A directional copper conductor. It joins only along its axis, so parallel runs do not short. The digital model treats it as an ideal wire; the copper resistivity is what a later analog solver would use.",
))
_add(_m(
    id=JUNCTION, key="junction", name="Junction", category="device", formula="Cu",
    density_kg_m3=8960, resistivity_ohm_m=1.68e-8, melting_point_k=1358, hardness_mohs=3.0,
    solid=True, opaque=True, replaceable=False, circuit="junction", rgb=(200, 140, 60),
    blurb="A copper node that ties every adjacent wire together. Use it for T-junctions and corners when a straight wire will not turn.",
))
_add(_m(
    id=POWER, key="power", name="Power cell", category="device", formula="electrochemical cell",
    density_kg_m3=2500, resistivity_ohm_m=1e-2, melting_point_k=None, hardness_mohs=2.0,
    solid=True, opaque=True, replaceable=False, circuit="power", rgb=(40, 90, 160),
    blurb="An ideal logic-1 source on every face. Real cells have a voltage and an internal resistance; this milestone drives boolean levels only.",
))
_add(_m(
    id=SWITCH, key="switch", name="Switch", category="device", formula="metal contacts",
    density_kg_m3=4000, resistivity_ohm_m=1e-3, melting_point_k=None, hardness_mohs=3.0,
    solid=True, opaque=True, replaceable=False, circuit="switch", rgb=(180, 180, 60),
    blurb="A manual source. Right-click toggles it. Closed, it drives logic 1 onto adjacent conductors; open, it drives 0.",
))
_add(_m(
    id=LAMP, key="lamp", name="Lamp", category="device", formula="W filament in glass (indicator)",
    density_kg_m3=3000, resistivity_ohm_m=5.6e-8, melting_point_k=3695, hardness_mohs=4.0,
    solid=True, opaque=True, replaceable=False, circuit="lamp", rgb=(230, 220, 140),
    blurb="An indicator. It lights when any neighbour drives logic 1. It does not drive its neighbours. The melting point is tungsten's, a common filament metal.",
))
_add(_m(
    id=CLOCK, key="clock", name="Clock", category="device", formula="oscillator",
    density_kg_m3=2500, resistivity_ohm_m=1e3, melting_point_k=None, hardness_mohs=3.0,
    solid=True, opaque=True, replaceable=False, circuit="clock", rgb=(80, 180, 190),
    blurb="A square-wave source. It flips every few simulation ticks. Sequential machines need a clock; the combinational adder does not.",
))
_add(_m(
    id=GATE_NAND, key="nand", name="NAND gate", category="device", formula="logic",
    density_kg_m3=2300, resistivity_ohm_m=2.3e3, melting_point_k=1687, hardness_mohs=6.0,
    solid=True, opaque=True, replaceable=False, circuit="nand", rgb=(90, 70, 160),
    blurb="Output is the negation of (A AND B). NAND is functionally complete: every other boolean gate can be built from it. The block is an ideal gate, not a transistor schematic.",
))
_add(_m(
    id=GATE_AND, key="and", name="AND gate", category="device", formula="logic",
    density_kg_m3=2300, resistivity_ohm_m=2.3e3, melting_point_k=1687, hardness_mohs=6.0,
    solid=True, opaque=True, replaceable=False, circuit="and", rgb=(50, 90, 170),
    blurb="Output is 1 only when both inputs are 1. Input A is behind the output face; input B is on the side selected by roll.",
))
_add(_m(
    id=GATE_OR, key="or", name="OR gate", category="device", formula="logic",
    density_kg_m3=2300, resistivity_ohm_m=2.3e3, melting_point_k=1687, hardness_mohs=6.0,
    solid=True, opaque=True, replaceable=False, circuit="or", rgb=(170, 90, 40),
    blurb="Output is 1 when either input is 1. Same port layout as the other binary gates.",
))
_add(_m(
    id=GATE_NOT, key="not", name="NOT gate", category="device", formula="logic",
    density_kg_m3=2300, resistivity_ohm_m=2.3e3, melting_point_k=1687, hardness_mohs=6.0,
    solid=True, opaque=True, replaceable=False, circuit="not", rgb=(160, 50, 70),
    blurb="Output is the opposite of the single input, which sits on the face opposite the output.",
))
_add(_m(
    id=GATE_XOR, key="xor", name="XOR gate", category="device", formula="logic",
    density_kg_m3=2300, resistivity_ohm_m=2.3e3, melting_point_k=1687, hardness_mohs=6.0,
    solid=True, opaque=True, replaceable=False, circuit="xor", rgb=(40, 130, 90),
    blurb="Output is 1 when the inputs differ. Two XORs and a carry chain are the usual ripple adder.",
))
_add(_m(
    id=TERMINAL, key="terminal", name="Terminal", category="device", formula="MOM-8",
    density_kg_m3=1200, resistivity_ohm_m=1e6, melting_point_k=None, hardness_mohs=2.0,
    solid=True, opaque=True, replaceable=False, circuit="terminal", rgb=(40, 60, 50),
    blurb="A screen for the MOM-8 machine. Look at it and press E (or gamepad Y) to write assembly, assemble, step, and run. The six faces are I/O ports: a switch on a face is an input, a lamp on a face shows that output.",
))
_add(_m(
    id=BATTERY, key="battery", name="Battery", category="device", formula="alkaline cell",
    density_kg_m3=2500, resistivity_ohm_m=0.5, melting_point_k=None, hardness_mohs=2.0,
    solid=True, opaque=True, replaceable=False, circuit="battery", rgb=(30, 90, 40),
    blurb="A 1.5 V cell with about 0.5 ohm internal resistance. The output face is positive and the opposite face is negative. This is an analog source; the digital power block is still the logic-1 source.",
))
_add(_m(
    id=RESISTOR, key="resistor", name="Resistor", category="device", formula="carbon film",
    density_kg_m3=2000, resistivity_ohm_m=1000.0, melting_point_k=None, hardness_mohs=2.0,
    solid=True, opaque=True, replaceable=False, circuit="resistor", rgb=(180, 140, 70),
    blurb="A two-terminal resistor along the facing axis. Default 1000 ohm. [ and ] while looking at it divide or multiply that value by ten. Power is I²R.",
))
_add(_m(
    id=NMOS, key="nmos", name="NMOS", category="device", formula="Si MOSFET",
    density_kg_m3=2329, resistivity_ohm_m=2.3e3, melting_point_k=1687, hardness_mohs=6.5,
    solid=True, opaque=True, replaceable=False, circuit="nmos", rgb=(70, 90, 140),
    blurb="Enhancement NMOS, switch-level. Drain is the facing side, source is opposite, gate is the side chosen by roll. The channel is about 50 ohm when Vgs exceeds 1 V, and essentially open otherwise.",
))
_add(_m(
    id=PMOS, key="pmos", name="PMOS", category="device", formula="Si MOSFET",
    density_kg_m3=2329, resistivity_ohm_m=2.3e3, melting_point_k=1687, hardness_mohs=6.5,
    solid=True, opaque=True, replaceable=False, circuit="pmos", rgb=(140, 70, 110),
    blurb="Enhancement PMOS. Same pin order as the NMOS. The channel conducts when the source is about 1 V above the gate.",
))
_add(_m(
    id=PROBE, key="probe", name="Probe", category="tool", formula="meter",
    density_kg_m3=500, resistivity_ohm_m=1e12, melting_point_k=None, hardness_mohs=None,
    solid=False, opaque=False, replaceable=True, circuit="", rgb=(220, 220, 80),
    blurb="A readout, not a block. With the probe selected, the block you look at shows voltage, current, and power if it is in an analog network, or its logic level if it is digital.",
))
_add(_m(
    id=FURNACE, key="furnace", name="Furnace", category="device", formula="stone firebox",
    density_kg_m3=2400, resistivity_ohm_m=1e6, melting_point_k=None, hardness_mohs=3.0,
    solid=True, opaque=True, replaceable=False, circuit="furnace", rgb=(90, 70, 60),
    blurb="A coal fire. Ore and carbon go in; metal or silicon comes out. See the crafting list for the reactions.",
))
_add(_m(
    id=WORKBENCH, key="workbench", name="Chip workbench", category="device", formula="bench",
    density_kg_m3=700, resistivity_ohm_m=1e8, melting_point_k=None, hardness_mohs=2.0,
    solid=True, opaque=True, replaceable=False, circuit="workbench", rgb=(120, 90, 50),
    blurb="A sub-grid where a verified circuit is packaged into one chip with named pins. Look at it and press E.",
))
_add(_m(
    id=CHIP, key="chip", name="Chip", category="device", formula="Si die",
    density_kg_m3=2329, resistivity_ohm_m=2.3e3, melting_point_k=1687, hardness_mohs=6.5,
    solid=True, opaque=True, replaceable=False, circuit="chip", rgb=(40, 140, 90),
    blurb="A packaged circuit: pins on the outside, a verified truth table or a nested chip inside.",
))
_add(_m(
    id=PHOSPHORUS, key="phosphorus", name="Phosphorus", category="element", formula="P",
    density_kg_m3=1820, resistivity_ohm_m=1e9, melting_point_k=317, hardness_mohs=0.5,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(180, 50, 40),
    blurb="A donor dopant. A few atoms in a silicon lattice add electrons, which makes n-type silicon. Found as a rare trace in the crust.",
))
_add(_m(
    id=BORON, key="boron", name="Boron", category="element", formula="B",
    density_kg_m3=2340, resistivity_ohm_m=1e6, melting_point_k=2349, hardness_mohs=9.3,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(140, 150, 160),
    blurb="An acceptor dopant. It leaves holes in silicon, which makes p-type. Harder than the stone around it; the pick still mines the host block.",
))
_add(_m(
    id=N_SILICON, key="n_silicon", name="N-type silicon", category="material", formula="Si:P",
    density_kg_m3=2329, resistivity_ohm_m=1e-2, melting_point_k=1687, hardness_mohs=6.5,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(180, 190, 210),
    blurb="Silicon doped with phosphorus. Electrons are the majority carrier.",
))
_add(_m(
    id=P_SILICON, key="p_silicon", name="P-type silicon", category="material", formula="Si:B",
    density_kg_m3=2329, resistivity_ohm_m=1e-2, melting_point_k=1687, hardness_mohs=6.5,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(210, 180, 170),
    blurb="Silicon doped with boron. Holes are the majority carrier.",
))
_add(_m(
    id=WOOD_PICK, key="wood_pick", name="Wood pick", category="tool", formula="wood",
    density_kg_m3=600, resistivity_ohm_m=1e10, melting_point_k=None, hardness_mohs=2.0,
    solid=False, opaque=False, replaceable=True, circuit="", rgb=(140, 100, 50),
    blurb="A wooden pick. Full speed on dirt, coal, and the softer ores. Stone and iron ore take much longer.",
))
_add(_m(
    id=STONE_PICK, key="stone_pick", name="Stone pick", category="tool", formula="stone, wood",
    density_kg_m3=2500, resistivity_ohm_m=1e6, melting_point_k=None, hardness_mohs=6.0,
    solid=False, opaque=False, replaceable=True, circuit="", rgb=(130, 130, 120),
    blurb="Mines stone and iron ore at full speed.",
))
_add(_m(
    id=COPPER_PICK, key="copper_pick", name="Copper pick", category="tool", formula="Cu",
    density_kg_m3=8960, resistivity_ohm_m=1.68e-8, melting_point_k=1358, hardness_mohs=3.0,
    solid=False, opaque=False, replaceable=True, circuit="", rgb=(180, 110, 70),
    blurb="A copper pick. Faster than stone, same rocks.",
))
_add(_m(
    id=IRON_PICK, key="iron_pick", name="Iron pick", category="tool", formula="Fe",
    density_kg_m3=7874, resistivity_ohm_m=9.7e-8, melting_point_k=1811, hardness_mohs=4.5,
    solid=False, opaque=False, replaceable=True, circuit="", rgb=(190, 190, 200),
    blurb="Mines quartz. That is the pick you want before reducing silica to silicon.",
))
_add(_m(
    id=CAPACITOR, key="capacitor", name="Capacitor", category="device", formula="Al / PET / Al",
    density_kg_m3=2700, resistivity_ohm_m=1e14, melting_point_k=523, hardness_mohs=2.5,
    solid=True, opaque=True, replaceable=False, circuit="capacitor", rgb=(70, 90, 140),
    blurb=(
        "A lumped 330 µF part between the facing faces. It is open at DC. "
        "A 1 m cube of vacuum would be about 8.85 pF; this block is the marked value, "
        "like the resistor's marked ohms. With a resistor on its axis it relaxes "
        "between 1 V and 4 V on a 5 V rail and clocks whatever wire it touches."
    ),
))
_add(_m(
    id=WHEAT, key="wheat", name="Wheat", category="organic", formula="starch",
    density_kg_m3=800, resistivity_ohm_m=1e6, melting_point_k=None, hardness_mohs=0.5,
    solid=True, opaque=True, replaceable=False, circuit="", rgb=(196, 168, 64),
    blurb=(
        "A few leaves in the block, 0.05 m², not a cubic metre of grain. "
        "In full sun, on dirt, with water on a face, it stores about 1 W. "
        "Ripe is 20 g, 304.6 kJ. E eats it. Nothing makes you eat."
    ),
))
_add(_m(
    id=ELECTRON_MICROSCOPE, key="microscope", name="Electron microscope", category="tool", formula="instrument",
    density_kg_m3=2000, resistivity_ohm_m=1e6, melting_point_k=None, hardness_mohs=None,
    solid=False, opaque=False, replaceable=True, circuit="", rgb=(180, 190, 210),
    blurb="Reports the crystal cell of the block you are looking at, in picometres. It does not place a voxel.",
))
_add(_m(
    id=MULTIMETER, key="multimeter", name="Multimeter", category="tool", formula="instrument",
    density_kg_m3=2000, resistivity_ohm_m=1e6, melting_point_k=None, hardness_mohs=None,
    solid=False, opaque=False, replaceable=True, circuit="", rgb=(40, 40, 40),
    blurb="Volts and amperes from the solver, and the marked ohms of a resistor.",
))
_add(_m(
    id=OSCILLOSCOPE, key="oscilloscope", name="Oscilloscope", category="tool", formula="instrument",
    density_kg_m3=2000, resistivity_ohm_m=1e6, melting_point_k=None, hardness_mohs=None,
    solid=False, opaque=False, replaceable=True, circuit="", rgb=(20, 80, 40),
    blurb="A short trace of the solver voltage at the block you are looking at.",
))
_add(_m(
    id=SPECTROMETER, key="spectrometer", name="Spectrometer", category="tool", formula="instrument",
    density_kg_m3=2000, resistivity_ohm_m=1e6, melting_point_k=None, hardness_mohs=None,
    solid=False, opaque=False, replaceable=True, circuit="", rgb=(80, 40, 120),
    blurb="One published edge for the block, where this table has one. Not a full spectrum.",
))


BY_KEY = {mat.key: mat for mat in MATERIALS.values()}

CIRCUIT_MATERIALS = {mat.id: mat.circuit for mat in MATERIALS.values() if mat.circuit}

# Creative hotbar, 9 columns. The last page is short.
PALETTE_PAGES: list[list[int]] = [
    [GRASS, DIRT, SAND, SNOW, ICE, STONE, MANTLE, WOOD, LEAVES],
    [COAL, IRON_ORE, COPPER_ORE, GOLD_ORE, BAUXITE, QUARTZ, IRON, COPPER, GOLD],
    [ALUMINUM, SILICON, GLASS, WIRE, JUNCTION, POWER, SWITCH, LAMP, CLOCK],
    [GATE_NAND, GATE_AND, GATE_OR, GATE_NOT, GATE_XOR, TERMINAL, BATTERY, RESISTOR, NMOS],
    [PMOS, PROBE, FURNACE, WORKBENCH, CHIP, PHOSPHORUS, BORON, N_SILICON, P_SILICON],
    [WOOD_PICK, STONE_PICK, COPPER_PICK, IRON_PICK, CAPACITOR, WHEAT],
    [ELECTRON_MICROSCOPE, MULTIMETER, OSCILLOSCOPE, SPECTROMETER],
]


def get_material(mat_id: int) -> Material:
    return MATERIALS[mat_id]


def is_solid(mat_id: int) -> bool:
    return MATERIALS[mat_id].solid


def is_opaque(mat_id: int) -> bool:
    return MATERIALS[mat_id].opaque


def is_replaceable(mat_id: int) -> bool:
    return MATERIALS[mat_id].replaceable


def circuit_kind(mat_id: int) -> str:
    return MATERIALS[mat_id].circuit
