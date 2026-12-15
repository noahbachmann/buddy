"""The farming army (#104, #140): what My Army's space holds, worked out from its own counters.

Dev 12-15: a camp or spell factory upgrade must show in the army and the attack by itself. My Army reads
"200/220" (troops) and "9/9" (spells): the caps are the village's as it is now, whatever finished since the export.
Dragons fill the troops (20 each: a rest under 20 stays empty), Rages the spells but one, the Poison the rest
(TH8: 7 = 3 Rage + 1 Poison; Spell Factory 4: 9 = 4 + 1).
"""

from dataclasses import dataclass

DRAGON, RAGE, POISON = 20, 2, 1   # housing space (characters.csv / spells.csv)


@dataclass(frozen=True)
class Army:
    dragons: int
    rages: int
    poisons: int

    def __str__(self) -> str:
        return f"{self.dragons} Dragons, {self.rages} Rage, {self.poisons} Poison"


DEFAULT = Army(10, 3, 1)   # TH8's camps and factories: the attack's plan when My Army's counters didn't read


def farming(troop_cap: int, spell_cap: int) -> Army:
    """The army for these caps."""
    rages = max(0, (spell_cap - POISON) // RAGE)
    return Army(troop_cap // DRAGON, rages, max(0, spell_cap - rages * RAGE) // POISON)


def full(troops: tuple[int, int], spells: tuple[int, int]) -> bool:
    """Nothing more fits: no Dragon in the troops' room, no spell in the spells'."""
    return troops[1] - troops[0] < DRAGON and spells[0] >= spells[1]
