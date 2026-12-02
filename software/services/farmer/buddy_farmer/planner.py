"""What to upgrade next (#105): Dev's rules (2026-11-29) over the inventory and the game data. Pure: no phone.

1. Troops, spells and heroes first: the lab never idles (the farming army's troops first), every hero upgrades as
   soon as it can; then the buildings that unlock or raise them (Laboratory, Barracks, Army Camp, Spell Factory,
   Dark Barracks, Hero Hall, Clan Castle).
2. Excess into walls: what's above the cost of the next item that waits for a resource goes into walls at once
   (gold or elixir, whichever has more excess), so the storages never sit full. The farm loop farms what that
   next item lacks.
3. Town Hall with Dev's yes per TH (walls and traps don't block it). Dev, 2026-11-30 (#108): the order is now
   Laboratory → Town Hall → new pieces (bought by `upgrades`, not planned here) → heroes and the rest of rule 1.
4. Then storages, defences, resource buildings.
5. Traps; walls beyond the excess.

Each free builder takes the first affordable step in that order. The first step per resource that doesn't start
(too dear, or no builder left) *reserves* its cost: nothing below it spends that resource, walls get only what's
above it. Walls are instant (a builder for a moment, `WORKER_FOR_ZERO_BUILD_TIME`): done first, needing just one
free builder. Hero upgrades take a builder ⚠️ (check in game). A hero the TH allows but the village lacks gets an
unlock step (⚠️ its price in game: the data prices level 1 at 0). New pieces (walls, traps, buildings the TH
allows more of) need a place on the map: Dev's layout, listed in `place`, never planned.
"""

from dataclasses import dataclass, field

from .gamedata import GameData, Item
from .inventory import Inventory
from .loot import Need

RULE1 = ["Laboratory", "Barracks", "Army Camp", "Spell Factory", "Dark Barracks", "Hero Hall", "Clan Castle"]
RULE4 = ["Gold Storage", "Elixir Storage", "Dark Elixir Storage", "Air Defense", "Wizard Tower", "Hidden Tesla",
         "Archer Tower", "Cannon", "Air Sweeper", "Mortar", "Gold Mine", "Elixir Collector", "Dark Elixir Drill"]
TRAPS = ["Bomb", "Spring Trap", "Giant Bomb", "Air Bomb", "Seeking Air Mine"]
NOT_PLACED = {"Builders Hut", "BOBs Hut"}   # gems (#106) and the Builder Base (#107), not a place on the map
# #104: the farming army's troops researched first, then its spells (Dev, 2026-12-02), then the rest
FARM_TROOPS = ["Dragon"]
FARM_SPELLS = ["Rage", "Poison"]


@dataclass(frozen=True)
class Step:
    who: str            # builder | lab
    item: Item
    to: int             # the level it reaches (1 = build a new piece)
    cost: int
    resource: str
    seconds: int
    rule: int

    def __str__(self) -> str:
        return f"{self.item.name} → {self.to} ({self.cost:,} {self.resource}, {self.seconds / 3600:.1f} h, rule {self.rule})"


@dataclass
class Plan:
    builder: list[Step] = field(default_factory=list)     # start now, one per free builder, in order
    lab: Step | None = None
    walls: list[Step] = field(default_factory=list)       # one per wall piece, after the builder steps
    waiting: dict[str, Step] = field(default_factory=dict)   # resource → the next step that lacks it
    th_question: Step | None = None                        # the next Town Hall: ask Dev first
    place: dict[str, int] = field(default_factory=dict)    # name → new pieces the TH allows: for Dev to place
    need: Need = field(default_factory=Need)

    def short(self, have: dict[str, int]) -> dict[str, int]:
        """How much of each resource the waiting steps still lack."""
        return {r: s.cost - have.get(r, 0) for r, s in self.waiting.items() if s.cost > have.get(r, 0)}


def _steps(inv: Inventory, gd: GameData, kind: str, name: str, rule: int, who: str = "builder") -> list[Step]:
    """Every piece's next level below the TH's cap, lowest first; missing pieces built first."""
    try:
        item = gd.get(kind, name)
    except KeyError:
        return []
    th = inv.th
    top = gd.max_level(item, th)
    have = inv.levels(kind, name)
    busy = {p.level for p in inv.running() if p.item is item}
    out = []
    if kind == "hero" and not have and top >= 1:
        return [_step(who, item, 1, rule)]   # unlock (Hero Hall)
    for lvl in sorted(have):
        if lvl < top and lvl not in busy:
            out += [_step(who, item, lvl + 1, rule)] * (have[lvl] if kind in ("building", "trap") else 1)
    return out


def _step(who: str, item: Item, to: int, rule: int) -> Step:
    lv = item.level(to)
    return Step(who, item, to, lv.cost, lv.resource, lv.seconds, rule)


def plan(inv: Inventory, gd: GameData, have: dict[str, int], builders_free: int, lab_free: bool = True,
         th_yes: bool = False, skip: frozenset[str] = frozenset()) -> Plan:
    """`have`: gold, elixir, dark now. `th_yes`: Dev said yes to the next Town Hall. `skip`: items the game won't
    upgrade now (Upgrade Locked): left out, so they hold no builder and no loot."""
    p = Plan()
    avail = {r: have.get(r, 0) for r in ("gold", "elixir", "dark")}

    def take(step: Step) -> bool:
        """Starts `step` if it's affordable and no step above reserved its resource; else it reserves it (the
        first per resource)."""
        r = step.resource
        if not r or not step.cost:
            return True   # free (an unlock the data doesn't price)
        if r in p.waiting:
            return False
        if avail.get(r, 0) >= step.cost:
            avail[r] -= step.cost
            return True
        p.waiting[r] = step
        return False

    def reserve(step: Step) -> None:
        if step.resource and step.cost:
            p.waiting.setdefault(step.resource, step)

    # rule 1: the lab first (it competes with builders for elixir): the farming army's troops, then its spells, then
    # the rest
    farm = FARM_TROOPS + FARM_SPELLS
    lab_queue = [s for n in FARM_TROOPS for s in _steps(inv, gd, "unit", n, 1, "lab")]
    lab_queue += [s for n in FARM_SPELLS for s in _steps(inv, gd, "spell", n, 1, "lab")]
    lab_queue += [s for it in gd.items.values() if it.kind in ("unit", "spell") and it.name not in farm
                  and not it.deprecated and inv.levels(it.kind, it.name)
                  for s in _steps(inv, gd, it.kind, it.name, 1, "lab")]
    lab_queue = [s for s in lab_queue if s.item.name not in skip]   # no row yet, …: the next one researches
    if lab_free:
        for s in lab_queue:
            if take(s):
                p.lab = s
            break   # the lab does one research at a time: the first in order, or it waits for it

    # Dev, 2026-11-30 (#108): the Laboratory first, then the Town Hall, then new pieces (bought by the flow, not
    # planned here), then heroes and the rest of rule 1
    lab = _steps(inv, gd, "building", "Laboratory", 1)
    rest1 = [s for it in gd.items.values() if it.kind == "hero" and not it.deprecated
             and gd.max_level(it, inv.th) >= 1 for s in _steps(inv, gd, "hero", it.name, 1)]
    rest1 += [s for n in RULE1 if n != "Laboratory" for s in _steps(inv, gd, "building", n, 1)]
    queue = list(lab)
    nxt_th = inv.th + 1
    town_hall = gd.get("building", "Town Hall")
    if nxt_th <= town_hall.top and not any(p_.item is town_hall for p_ in inv.running()):
        th_step = _step("builder", town_hall, nxt_th, 3)
        if th_yes:
            queue.append(th_step)
        elif not lab and not rest1:
            p.th_question = th_step
    queue += rest1
    queue += [s for n in RULE4 for s in _steps(inv, gd, "building", n, 4)]
    queue += [s for n in TRAPS for s in _steps(inv, gd, "trap", n, 5)]

    queue = [s for s in queue if s.item.name not in skip]
    free = builders_free
    for s in queue:
        if free <= 0:
            reserve(s)   # it starts when a builder is free: its cost stays put
        elif take(s):
            p.builder.append(s)
            free -= 1

    # rule 2: what's above the reserves into walls (instant: one free builder now is enough), lowest pieces first,
    # from the resource with more excess
    if builders_free > 0:
        def excess(r: str) -> int:
            return avail[r] - (p.waiting[r].cost if r in p.waiting else 0)
        for s in sorted(_steps(inv, gd, "building", "Wall", 2), key=lambda s: s.to):
            lv = s.item.level(s.to)
            options = [r for r in (lv.resource, lv.alt) if r and excess(r) >= s.cost]
            if not options:
                break
            r = max(options, key=excess)
            avail[r] -= s.cost
            p.walls.append(Step(s.who, s.item, s.to, s.cost, r, s.seconds, 2))

    for it in gd.items.values():
        if it.kind in ("building", "trap") and it.name != "Town Hall" and it.name not in NOT_PLACED:
            n = gd.count(it.name, inv.th) - inv.count(it.kind, it.name)
            if n > 0:
                p.place[it.name] = n

    # the farm loop farms what the waiting steps lack; with nothing waiting, what walls take
    lack = p.short(have)
    p.need = Need(gold=1.0 if "gold" in lack or not lack else 0.0, elixir=1.0 if "elixir" in lack or not lack else 0.0,
                  dark=100.0 if "dark" in lack else 0.0)
    return p
