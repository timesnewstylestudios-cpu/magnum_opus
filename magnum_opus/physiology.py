"""Body heat and the energy store. No quest, no death screen.

A resting person oxidises food at about 100 W. The store here starts at
2 MJ, which is a few hours of that burn, not a health bar. Heat leaves
through the skin by Newton's law of cooling. The heat-transfer coefficient
is 4 W/m²/K over 1.8 m², so 100 W balances a body about 14 K warmer than
the air: 37 °C in 23 °C air.

When the store is empty the oxidation rate falls to 20 W. The player is
not stopped and is not told they failed. The numbers are the model.
"""

from __future__ import annotations

BODY_MASS_KG = 70.0
# Soft tissue is mostly water. 3470 J/kg/K is a common whole-body figure.
SPECIFIC_HEAT_J_PER_KG_K = 3470.0
SKIN_AREA_M2 = 1.8
# Clothed, still air. Bare skin in wind is several times this.
HEAT_TRANSFER_W_PER_M2_K = 4.0
METABOLIC_W = 100.0
IDLE_W = 20.0
# A few hours of the 100 W rate. 2e6 J / 100 W = 20000 s ≈ 5.6 h.
STORE_J = 2.0e6
BODY_C = 37.0


class Body:
    def __init__(self, energy_j: float = STORE_J, temp_c: float = BODY_C) -> None:
        self.energy_j = float(energy_j)
        self.temp_c = float(temp_c)

    @property
    def heat_capacity_j_per_k(self) -> float:
        return BODY_MASS_KG * SPECIFIC_HEAT_J_PER_KG_K

    def metabolic_w(self) -> float:
        if self.energy_j > 0.0:
            return METABOLIC_W
        return IDLE_W

    def loss_w(self, air_c: float) -> float:
        return HEAT_TRANSFER_W_PER_M2_K * SKIN_AREA_M2 * (self.temp_c - air_c)

    def hours_left(self) -> float:
        power = self.metabolic_w()
        if power <= 0.0:
            return 0.0
        return self.energy_j / power / 3600.0

    def tick(self, dt_s: float, air_c: float) -> None:
        """Advance ``dt_s`` seconds of real body time, not the world's time scale."""
        if dt_s <= 0.0:
            return
        power = self.metabolic_w()
        spent = power * dt_s
        if spent >= self.energy_j:
            # Part of the step still had fuel. Spend that, then idle the rest.
            fed = self.energy_j / power if power > 0.0 else 0.0
            self.energy_j = 0.0
            self._heat(fed, METABOLIC_W if fed > 0.0 else IDLE_W, air_c)
            self._heat(dt_s - fed, IDLE_W, air_c)
            return
        self.energy_j -= spent
        self._heat(dt_s, power, air_c)

    def _heat(self, dt_s: float, power: float, air_c: float) -> None:
        if dt_s <= 0.0:
            return
        net = power - HEAT_TRANSFER_W_PER_M2_K * SKIN_AREA_M2 * (self.temp_c - air_c)
        self.temp_c += net * dt_s / self.heat_capacity_j_per_k
