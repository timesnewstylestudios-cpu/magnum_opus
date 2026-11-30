"""Creative inventory, plus the survival counters it will later enforce.

Creative mode ignores counts. Survival (not the playable milestone) would
decrement on place and increment on break. Breaking currently returns the
same material: ores are not smelted yet.
"""

from __future__ import annotations

from magnum_opus.materials import AIR


class Inventory:
    def __init__(self, creative: bool = True) -> None:
        self.creative = creative
        self.counts: dict[int, int] = {}

    def count(self, mat: int) -> int:
        if self.creative:
            return 10**9
        return self.counts.get(mat, 0)

    def can_place(self, mat: int) -> bool:
        if mat == AIR:
            return False
        if self.creative:
            return True
        return self.counts.get(mat, 0) > 0

    def consume(self, mat: int) -> None:
        if self.creative or mat == AIR:
            return
        have = self.counts.get(mat, 0)
        if have <= 0:
            raise RuntimeError("survival place without stock")
        if have == 1:
            del self.counts[mat]
        else:
            self.counts[mat] = have - 1

    def give(self, mat: int, amount: int = 1) -> None:
        if self.creative or mat == AIR or amount <= 0:
            return
        self.counts[mat] = self.counts.get(mat, 0) + amount
