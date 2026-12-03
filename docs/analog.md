# Analog DC

Boolean gates are still the fast path. A battery, resistor, MOSFET, or a
copper/iron/aluminum/gold block pulls the wires it touches into the analog
solver. The world picks:

| What is in the net | Solver |
| --- | --- |
| Only gates, switches, lamps, power, clock, wires | Event-driven boolean. Compiled to a truth table when the gate count exceeds the budget. |
| Analog parts, 40 nodes or fewer | Nodal analysis, Gaussian elimination |
| Analog parts, more than 40 nodes | The same circuit, Gauss-Seidel |

A boolean gate whose output face lands on an analog node drives that node to
0 V or 5 V through 100 ohm. A gate input that reads an analog node treats
2.5 V as logic 1.

## The trace

Handbook resistivity is in ohm-metres. A full 1 m² face of copper is a tiny
fraction of an ohm, which would make every resistor irrelevant. Each conductor
block is therefore a **1 m trace of cross-section 10⁻⁸ m²** (0.01 mm²):

```
R = ρ / 1e-8
```

Copper is about 1.68 ohm per block. Iron is about 9.7 ohm. The ratio is the
real one. Gold is lower than copper. The probe (select it, look at a block)
shows voltage, current, and power.

## Parts

| Block | Model |
| --- | --- |
| Battery | 1.5 V, 0.5 ohm internal. Facing side is positive, the opposite side is negative. |
| Resistor | Explicit ohms along the facing axis. Default 1000. `[` and `]` scale it by ten. Power is I²R. |
| Lamp | 220 ohm. Lights when it dissipates more than 0.02 W. |
| NMOS | Drain = facing, source = opposite, gate = the side roll selects. The channel is off (10 MΩ) when Vgs is below 1 V. Above threshold, Id follows a square law, so R = 50 Ω * (4 V / overdrive)^2. At 4 V of overdrive the channel is 50 Ω, the old switch-level on-resistance. |
| PMOS | Same pins and the same square law, with drive measured as Vsg. |

A resistor-transistor NAND is two NMOS in series from the output to ground,
with a pull-up resistor to the positive rail. The output is low only when
both gates are high. That network is in the tests. With the square-law
channel, 5 V on a gate is 4 V of overdrive and the channel is the old 50 ohm,
so the NAND thresholds are unchanged.

## RC clock

`step_rc` is the exact series-RC step. `run_rc_clock` charges a capacitor
toward 5 V and discharges it toward 0 V, flipping at 4 V and 1 V. Each steady
half period is `RC ln 4`. The first charge, from 0 V up to 4 V, is `RC ln 5`.
The DC solver is not involved: a capacitor is an open circuit at DC, and the
oscillation is this transient loop.

The capacitor block is that part. Its marked value defaults to 330 µF, a
common electrolytic, not the capacitance of the voxel. A parallel-plate
1 m cube of vacuum is ε₀ A / d ≈ 8.85 pF, which would finish inside one
simulation tick; the block stores the marked farads the way a resistor block
stores marked ohms. `[` and `]` scale the farads by ten.

Place a resistor on the capacitor's facing axis. The resistor's ohms and the
capacitor's farads are R and C. The supply in the relaxation model is the
same 5 V rail as the MOSFET model. While the capacitor is charging, the
block drives the wires it touches the way a clock source does, and a lamp on
that wire lights. The old clock block is unchanged: it still flips on its
own period and does not read this voltage.

With the defaults, 1 kΩ and 330 µF, the steady half period is about 0.457 s.
The sim ticks at 10 Hz. If you turn the capacitor down to 1 µF, the half
period is about 1.39 ms and one tick contains many rising edges. An open
terminal wired to that clock steps once per rising edge, and at most four
steps per tick, so a fast part does not spend the frame inside the chip net.
