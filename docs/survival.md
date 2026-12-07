# Survival

Creative mode is unchanged: every block is free and breaks at once. Press G,
or start with `--survival`, and counts become real.

## Mining

Break time is hardness divided by tool speed. A pick below the tier for that
hardness works at a quarter of its speed.

| Tool | Speed | Full speed up to about |
| --- | --- | --- |
| Hand | 1 | Dirt, coal, wood |
| Wood pick | 2.2 | Copper ore, gold ore |
| Stone pick | 4 | Stone and iron ore |
| Copper pick | 6 | The same rocks, faster |
| Iron pick | 8 | Quartz |

Replaceable blocks (sand, soil, snow, water) stay quick so a silica source is
not locked behind the iron pick. The iron pick is what you want for quartz.

Broken blocks return to the bar. Tools are not placed; the selected pick is
the one that swings.

## Furnace

Look at a furnace and press E. The next recipe you can afford runs. Coal is
in the recipe because it is the carbon, not a separate currency.

| Recipe | Reaction the block stands in for |
| --- | --- |
| Iron ore + coal | Carbon reduces hematite-like ore |
| Copper ore + coal | Oxide or sulfide reduced to copper |
| Sand or quartz + 2 coal | SiO2 + 2C → Si + 2CO |
| Silicon + phosphorus + coal | Donor doping, n-type |
| Silicon + boron + coal | Acceptor doping, p-type |

Phosphorus and boron are rare traces in the crust, generated with the stone.

## From sand to a computer

Craft at the same key once the materials are in the bar. The chain the tests
walk is:

1. Stone furnace, wood pick, then stone or iron tools.
2. Smelt metal. Draw copper into wire. Coal and copper make a carbon-film resistor.
3. Reduce sand or quartz to silicon. Dope it.
4. n-type plus copper is the NMOS block. p-type plus copper is the PMOS block.
5. Two NMOS and a resistor craft the NAND the analog model already uses. NOT, AND, OR, and XOR are built from those NANDs.
6. n-type, p-type, and copper craft a blank chip. The workbench writes a verified design onto the library.
7. A chip, glass, and copper craft a terminal.

Creative can still place every one of those blocks from the hotbar without
paying the recipe. Hunger is not a quest. The survival HUD shows the air
temperature of the column you are in, body temperature, and how many hours
the energy store has left.

Wheat is a few leaves in the block: 0.05 m², 2% of 1000 W/m², so 1 W in
full sun, and only while the block under it is dirt and a face touches
water. Ripe is 20 g at 15.23 kJ/g, 304.6 kJ. E eats a ripe plant and the
joules go into the store. An unripe plant is left alone. Nothing makes you
eat, and an empty store still does not stop you. Growth follows the sun
clock (`dt` times the time scale). The body still uses wall-clock seconds.

## Heat and the store

Air temperature is 300 K on the equator at sea level and 255 K at the pole,
minus 6.5 K per kilometre of height. A resting body oxidises fuel at 100 W
while the store lasts. The store starts at 2 MJ, about 5.6 hours at that
rate. Heat leaves the skin at 4 W/m²/K over 1.8 m², which balances 100 W
when the body is about 14 K warmer than the air. In 23 °C air the body stays
near 37 °C. In colder air it falls. An empty store drops the oxidation rate
to 20 W. Nothing stops you playing, and nothing asks you to eat.

