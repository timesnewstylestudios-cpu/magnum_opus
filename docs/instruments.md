# Instruments

These are readings, not pictures. Hold the tool and look at a block. The HUD
line is the report. The tools are not voxels you build with.

## Electron microscope

Silicon is diamond cubic with a cube edge of 543.1 pm and a nearest neighbour
of 235.2 pm. Copper, gold, and aluminium are fcc. Alpha-iron is bcc. Liquid
water has no unit cell in this model; the first O-O peak is about 280 pm.
The n-type and p-type blocks use the silicon cell plus a stated doping of
10^16 cm^-3. The mean dopant spacing is n^(-1/3), about 46.4 nm. The voxel
is still 1 m. The doping is the model's assumption, not a measurement.

## Multimeter

Volts and amperes are whatever the solver last stored on that cell. A
resistor also shows its marked ohms. If there is no marked value, V/I is
shown when the current is not zero. That ratio is not a resistance unless
the cell is the only element.

## Oscilloscope

A 32-sample trace of the solver voltage while you hold the tool on a cell.
It does not reconstruct a waveform the solver did not compute.

## Spectrometer

One published edge per material, and only for the materials in the table.
Copper's interband edge is near 2.1 eV. Gold's is near 2.3 eV. Silicon's gap
is 1.12 eV, about 1107 nm. Anything else says the table has no line.
