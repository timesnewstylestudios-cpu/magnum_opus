"""Readings grounded in published scales. No renderer.

The electron-microscope text is the crystal model of the voxel, not a
picture. A 1 m block is not a lattice you are flying through. Silicon's
cube edge is 543 pm. A dopant at 10^16 cm^-3 is tens of nanometres from
the next one. The multimeter reads the solver. The oscilloscope stores
samples the caller hands it. The spectrometer only speaks for materials
that have a line in this table.
"""

from __future__ import annotations

from magnum_opus.materials import (
    ALUMINUM,
    COPPER,
    GOLD,
    IRON,
    N_SILICON,
    P_SILICON,
    SILICON,
    WATER,
)

# Conventional cubic cells, room temperature, in metres.
# Silicon: diamond cubic, CODATA/crystallography value 543.102 pm is the
# usual 5.431 Å figure. Copper, gold, aluminium: fcc. Alpha-iron: bcc.
_A_SI = 543.102e-12
_A_CU = 361.49e-12
_A_AU = 407.82e-12
_A_AL = 404.95e-12
_A_FE = 286.65e-12

# Assumed wafer doping for the n-type and p-type blocks. Not a measurement
# of the voxel. 10^16 cm^-3 is a lightly doped wafer.
DOPING_PER_M3 = 1.0e22


def _nearest_fcc(a: float) -> float:
    return a / (2.0 ** 0.5)


def _nearest_bcc(a: float) -> float:
    return a * (3.0 ** 0.5) / 2.0


def _nearest_diamond(a: float) -> float:
    return a * (3.0 ** 0.5) / 4.0


def dopant_spacing_m(per_m3: float = DOPING_PER_M3) -> float:
    """Mean spacing n^(-1/3)."""
    if per_m3 <= 0.0:
        return 0.0
    return per_m3 ** (-1.0 / 3.0)


def microscope(mat_id: int) -> str:
    """Crystal and doping scales for one material. Empty string if we have no cell."""
    if mat_id in (SILICON, N_SILICON, P_SILICON):
        nn = _nearest_diamond(_A_SI)
        text = (
            f"Si diamond cubic, a = {_A_SI * 1e12:.1f} pm, "
            f"nearest neighbour {nn * 1e12:.1f} pm."
        )
        if mat_id == N_SILICON:
            gap = dopant_spacing_m()
            text += (
                f" Phosphorus donors at {DOPING_PER_M3:.0e} /m³ "
                f"(10^16 /cm³), mean spacing {gap * 1e9:.1f} nm."
            )
        elif mat_id == P_SILICON:
            gap = dopant_spacing_m()
            text += (
                f" Boron acceptors at {DOPING_PER_M3:.0e} /m³ "
                f"(10^16 /cm³), mean spacing {gap * 1e9:.1f} nm."
            )
        return text + " The voxel is 1 m. This is the model, not a micrograph."
    if mat_id == COPPER:
        return (
            f"Cu fcc, a = {_A_CU * 1e12:.1f} pm, "
            f"nearest neighbour {_nearest_fcc(_A_CU) * 1e12:.1f} pm."
        )
    if mat_id == GOLD:
        return (
            f"Au fcc, a = {_A_AU * 1e12:.1f} pm, "
            f"nearest neighbour {_nearest_fcc(_A_AU) * 1e12:.1f} pm."
        )
    if mat_id == ALUMINUM:
        return (
            f"Al fcc, a = {_A_AL * 1e12:.1f} pm, "
            f"nearest neighbour {_nearest_fcc(_A_AL) * 1e12:.1f} pm."
        )
    if mat_id == IRON:
        return (
            f"alpha-Fe bcc, a = {_A_FE * 1e12:.1f} pm, "
            f"nearest neighbour {_nearest_bcc(_A_FE) * 1e12:.1f} pm."
        )
    if mat_id == WATER:
        return "Liquid water has no unit cell here. The first O-O peak in the liquid is about 280 pm."
    return "No crystal model for this block."


def multimeter(world, pos: tuple) -> str:
    """Solver voltage and current, plus the marked ohms of a resistor."""
    volts = world.analog.voltage.get(pos)
    amps = world.analog.current.get(pos)
    marked = world.device_data.get(pos, {}).get("ohms")
    parts = []
    if volts is None and amps is None and marked is None:
        return "multimeter: no solver sample at this cell"
    if volts is not None:
        parts.append(f"{volts:.3f} V")
    if amps is not None:
        parts.append(f"{amps:.4f} A")
    if marked is not None:
        parts.append(f"marked {float(marked):.4g} ohm")
    elif volts is not None and amps is not None and abs(amps) > 1.0e-9:
        parts.append(f"V/I {abs(volts / amps):.4g} ohm")
    return "multimeter  " + "   ".join(parts)


class Scope:
    """A short voltage trace. The caller supplies each sample."""

    def __init__(self, capacity: int = 32) -> None:
        self.capacity = capacity
        self.samples: list[tuple[float, float]] = []

    def sample(self, time_s: float, volts: float) -> None:
        self.samples.append((float(time_s), float(volts)))
        extra = len(self.samples) - self.capacity
        if extra > 0:
            self.samples = self.samples[extra:]

    def text(self) -> str:
        if not self.samples:
            return "scope: no samples"
        last = self.samples[-1]
        first = self.samples[0]
        return (
            f"scope  n={len(self.samples)}  "
            f"t {first[0]:.3f}->{last[0]:.3f} s  "
            f"V {first[1]:.3f}->{last[1]:.3f}"
        )


# Lines we are willing to state. Each is a real edge, not a painted spectrum.
_LINES = {
    COPPER: "Cu interband edge near 2.1 eV (about 590 nm): it absorbs blue and green and reflects red.",
    GOLD: "Au interband edge near 2.3 eV (about 540 nm): it absorbs blue and reflects yellow.",
    SILICON: "Si band gap 1.12 eV, wavelength about 1107 nm. Opaque through the visible, transparent in the near infrared past that.",
    N_SILICON: "Same Si gap, 1.12 eV (about 1107 nm). Donors do not move that edge at this doping.",
    P_SILICON: "Same Si gap, 1.12 eV (about 1107 nm). Acceptors do not move that edge at this doping.",
    WATER: "Liquid water is most transparent in the blue-green and absorbs strongly in the red and infrared.",
}


def spectrometer(mat_id: int) -> str:
    line = _LINES.get(mat_id)
    if line is None:
        return "spectrometer: no line in the table for this block"
    return "spectrometer  " + line
