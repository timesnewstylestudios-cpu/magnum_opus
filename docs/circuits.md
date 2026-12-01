# Circuits

Magnum Opus simulates **boolean** circuits. Materials still carry real
resistivity, density, and melting point for the encyclopedia and for a later
analog pass. A 1 m cube of a material has resistance `R = resistivity`
(ohms), because `R = ρ L / A` and `L = A = 1 m`. The live simulator does not
use that number yet. Wires are ideal conductors and gates are ideal logic.

## Blocks

| Block | Role |
| --- | --- |
| Wire | Conducts along one axis only (U, V, or depth). Parallel runs do not short. |
| Junction | Ties every adjacent wire. Use it for T-junctions; corners in routed circuits become junctions on their own. |
| Power cell | Drives logic 1 on every face. |
| Switch | Drives 1 or 0. Right-click toggles it. |
| Lamp | Lights if any neighbour drives 1. It does not drive anything. |
| Clock | Square wave. Flips every few simulation ticks (default half-period 4). |
| NOT | One input, opposite the output face. |
| AND, OR, XOR, NAND | Input A is behind the output face. Input B is on the side. R flips that side. |

Facing follows the way you are looking when you place the block. Wires take
the axis of that look (U, V, or in/out).

Several drivers on one net combine with **wired-OR**. A short between 0 and 1
reads as 1. A later analog solver would report that as contention instead.

Floating inputs read as 0. A NOT with a floating input therefore outputs 1.

## Event-driven core

Each gate holds its last output. When a source or a gate output changes, the
simulator queues the gates that read that signal and recomputes them. A gate
updates one propagation step after its inputs, which is enough delay for
combinational logic to settle in topological order.

Feedback (a NOT wired to itself) is bounded: a gate may flip a fixed number of
times per settle, and the whole settle stops at a hard event cap. The result
is flagged `oscillating` rather than spinning forever.

The client ticks clocks at 10 Hz. Placing, breaking, and toggling a switch
settle immediately.

## Compilation when the budget is tight

`SIM_GATE_BUDGET` (default 48) is the number of live gates the event queue is
meant to handle comfortably. `CircuitSim.adapt(budget)` also runs when a caller
forces it (tests do this).

What it does:

1. Build the gate dependency graph.
2. Leave anything on a cycle in the event queue. Latches and oscillators stay
   event-driven.
3. Grow acyclic clusters whose **external** inputs fit in 8 bits (256 rows)
   and that contain at least 3 gates.
4. For every input combination, evaluate the cluster two ways:
   - iterative relaxation (the same boolean update as the live sim)
   - one topological pass (a behavioral model)
5. Install the cluster only if every row matches. The stored artifact is a
   truth table (`CompiledUnit.verified` is true). The gates leave the live
   queue. When an external input changes, the table writes all of their
   outputs in one step.
6. If a cluster fails verification it is not installed.

A 4-bit adder is 20 gates. Under the default budget it stays event-driven.
Tests force `budget=1` and check that the compiled adder still matches
`a + b + cin` for every input.

Analog batteries, resistors, and MOSFETs are a separate solver. See
[analog.md](analog.md). A net with none of those stays on this boolean path.

## Building an adder

One full adder:

```
sum  = A XOR B XOR Cin
cout = (A AND B) OR ((A XOR B) AND Cin)
```

Four of those, with each cout wired to the next cin, are the 4-bit adder.
Press **F8** in creative mode to stamp a reference build. The router may climb
one block outward to cross other nets. A map of one bit is in
`docs/adder-layout.txt`.

```
A/B/C  switches
X      XOR
&      AND
O      OR
S      sum lamp
K      carry lamp
- |    straight wires
v      via (depth axis)
+      junction
```

Little-endian: bit 0 is the low bit, nearest the Cin switch. The stamp drives
A=7, B=7, which is 14 (binary 1110): three sum lamps on, carry lamp off.
