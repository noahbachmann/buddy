"""What to upgrade next (#105): Dev's rules over the inventory and the game data. Pure: no phone.

The builders' list (Dev, 2026-12-02, #112): every free builder walks it and takes the first step it can start;
a step that isn't there or is too expensive is passed over and the builder goes on down the list (two free
builders, loot for one hero upgrade → the second takes a storage, or the next group):

1. the Laboratory (then the Town Hall, only with Dev's yes: asked on Telegram once the village is done at its TH,
   `th_waits`)
2. new walls (free and instant: placed by `upgrades`/`pieces`, `place["Wall"]`, not a step here)
3. new storages
4. new buildings (traps too)
5. heroes (up to what the TH and the Hero Hall allow; a new hero comes with the Hall's level, no step)
6. the army: Army Camps, the Spell Factory, then the Dark Spell Factory, the Squad Barracks (Dev, 2026-12-09: after
   rule 1 and new buildings, before the rest)
7. storages
8. the rest: other army buildings, defences, resource buildings, traps, then every other building of the TH

New pieces are steps (`who="new"`, `to=1`, level 1's price): each takes a builder and its loot. The steps found
for the free builders reserve their loot; the walls get the rest (Dev, 2026-12-02: find the upgrades, walls with
the excess, then start them), instant, one free builder for a moment. Walls past level 10 wait until every
building (traps aside) is built and at the TH's top (Dev, 2026-12-08: dear walls starved the cheap steps). A step
passed over (too dear, no builder left) reserves nothing: it's only what the farm loop farms for (`waiting`). The lab
researches on its own (no builder): the farming army's troops, then its spells, then the rest.

Timing (Dev, 2026-11-29, #105): long upgrades start at the day's last session, short ones while sessions follow. A
builder freed in the night idles until the morning; one freed by day is caught by the next session (#117). So before
the day's last session a step that would end after that session's start (`Timing.last`) waits for it: its loot is
reserved (the walls don't eat it), and the builder goes on down the list for a step that ends in time. At the last
session it's the other way round: the steps that end before tomorrow's first session go last. Never at the cost of
an idle builder: what's left after the walk (no other step found) starts now. Rule 1 isn't moved (Laboratory, Town
Hall, heroes: "as soon as it can"), nor the lab's research (it has one order and never idles).
"""

from dataclasses import dataclass, field

from .gamedata import GameData, Item
from .inventory import Inventory
from .loot import Need

STORAGES = ["Gold Storage", "Elixir Storage", "Dark Elixir Storage"]
PRIORITY = ["Army Camp", "Spell Factory", "Dark Spell Factory", "Squad Barracks"]   # rule 6, in this order (Dev 12-09)
ARMY = ["Barracks", "Dark Barracks", "Clan Castle"]
OTHERS = ["Air Defense", "Wizard Tower", "Hidden Tesla", "Archer Tower", "Cannon", "Air Sweeper", "Mortar",
          "Gold Mine", "Elixir Collector", "Dark Elixir Drill"]
TRAPS = ["Bomb", "Spring Trap", "Giant Bomb", "Air Bomb", "Seeking Air Mine"]
NEW = "new:"   # a new piece's name in `skip` (its upgrade rows have the bare name)
NOT_PLACED = {"Builders Hut", "BOBs Hut"}   # gems (#106) and the Builder Base (#107), not a place on the map
# #104: the farming army's troops researched first, then its spells (Dev, 2026-12-02), then the rest
FARM_TROOPS = ["Dragon"]
FARM_SPELLS = ["Rage", "Poison"]
TH_LAB_PCT = 90   # research done (`progress()`'s lab) before the next Town Hall (Dev, 2026-12-06)
ON_TIME = ("Laboratory", "Hero Hall", "Town Hall")   # rule 1 with the heroes: never moved by the timing rule
# walls past this level wait for the TH's early work (`_walls_wait`; Dev, 2026-12-08: dear walls ate the loot the cheap
# new pieces and levels needed early in a TH; 12-17: not for every building at its top, only the early work)
WALL_FREE_TOP = 10
# at the TH's top before walls go past `WALL_FREE_TOP` (Dev 12-17: the Laboratory, the Hero Hall, the army)
WALLS_AFTER = ["Laboratory", "Hero Hall"] + PRIORITY + ["Barracks", "Dark Barracks"]


@dataclass(frozen=True)
class Timing:
    """Where this session sits in the day (`upgrades` from the stored day plan)."""
    now: float
    last: float | None   # the day's last session's start; None: this session is the last
    wake: float          # about when tomorrow's first session starts
    pace: float = 1.0    # the game's time ÷ the data's (`pace.Pace`, the builders')

    def fixed(self, s: "Step") -> bool:
        return s.item.kind == "hero" or s.item.name in ON_TIME

    def waits(self, s: "Step") -> bool:
        """Before the last session: a step that would end after it starts, so its builder's next one would wait for
        the night anyway."""
        return self.last is not None and not self.fixed(s) and self.now + s.seconds * self.pace > self.last

    def after(self, s: "Step") -> bool:
        """At the last session: a step that ends in the night (before tomorrow's first session)."""
        return self.last is None and not self.fixed(s) and self.now + s.seconds * self.pace < self.wake


@dataclass(frozen=True)
class Step:
    who: str            # builder | lab | new (a piece to buy: `to` 1)
    item: Item
    to: int             # the level it reaches (1 = build a new piece)
    cost: int
    resource: str
    seconds: int        # the data's: the game's pace scales it
    rule: int
    alone: bool = False   # every piece of the name at this level, none running: any window of the name is this step's

    def __str__(self) -> str:
        return f"{self.item.name} → {self.to} ({self.cost:,} {self.resource}, {self.seconds / 3600:.1f} h, rule {self.rule})"


@dataclass
class Plan:
    builder: list[Step] = field(default_factory=list)     # start now, one per free builder, in order
    lab: Step | None = None
    walls: list[Step] = field(default_factory=list)       # one per wall piece, after the builder steps
    waiting: dict[str, Step] = field(default_factory=dict)   # resource → the next step that lacks it
    later: list[Step] = field(default_factory=list)       # long steps kept for the day's last session (loot reserved)
    th_question: Step | None = None                        # the next Town Hall: ask Dev first
    th_waits: list[str] = field(default_factory=list)      # what the next Town Hall waits for (`th_waits`)
    walls_wait: list[str] = field(default_factory=list)    # what walls past `WALL_FREE_TOP` wait for (`_behind`)
    place: dict[str, int] = field(default_factory=dict)    # name → new pieces the TH allows
    need: Need = field(default_factory=Need)

    def short(self, have: dict[str, int]) -> dict[str, int]:
        """How much of each resource the waiting steps still lack."""
        return {r: s.cost - have.get(r, 0) for r, s in self.waiting.items() if s.cost > have.get(r, 0)}


def _steps(inv: Inventory, gd: GameData, kind: str, name: str, rule: int, who: str = "builder") -> list[Step]:
    """Every piece's next level below the TH's cap (research: the lab built now), lowest first; missing pieces
    built first."""
    try:
        item = gd.get(kind, name)
    except KeyError:
        return []
    th = inv.th
    top = gd.max_level(item, th)
    have = inv.levels(kind, name)
    busy = {p.level for p in inv.running() if p.item is item}
    out = []
    if kind == "hero":
        # a hero comes free with its Hero Hall level (12-03: the Queen with Hall 2), no step; each level up needs
        # the Hall's level too (Queen 11: Hall 3), which the TH alone doesn't say
        hall = max(inv.levels("building", "Hero Hall"), default=0)
        top = max([lv.level for lv in item.levels[:top] if lv.hall <= hall], default=0)
    elif kind in ("unit", "spell"):
        # research: the lab built now, not the TH's top lab (12-07: Poison 2 at lab 6 read as behind, 3 needs 7)
        lab = max(inv.levels("building", "Laboratory"), default=0)
        top = max([1] + [lv.level for lv in item.levels[1:top] if lv.lab <= lab])
    alone = len(have) == 1 and not busy
    for lvl in sorted(have):
        if lvl < top and lvl not in busy:
            out += [_step(who, item, lvl + 1, rule, alone)] * (have[lvl] if kind in ("building", "trap") else 1)
    return out


def _unlisted(inv: Inventory, gd: GameData) -> list[tuple[str, str]]:
    """Buildings and traps of the village in none of the lists (12-09: the Bomb Tower, Blacksmith and Skeleton Trap
    were never upgraded): the end of rule 8, by name."""
    listed = set(PRIORITY + STORAGES + ARMY + OTHERS + TRAPS) | set(ON_TIME) | NOT_PLACED | {"Wall"}
    return sorted({(it.kind, it.name) for it in gd.items.values()
                   if it.kind in ("building", "trap") and it.name not in listed and not it.deprecated
                   and not it.calendar and inv.count(it.kind, it.name)})


def _step(who: str, item: Item, to: int, rule: int, alone: bool = False) -> Step:
    lv = item.level(to)
    return Step(who, item, to, lv.cost, lv.resource, lv.seconds, rule, alone)


def _new(gd: GameData, item: Item, rule: int) -> Step:
    lv = item.level(1)
    return Step("new", item, 1, lv.cost, lv.resource, lv.seconds, rule)


def plan(inv: Inventory, gd: GameData, have: dict[str, int], builders_free: int, lab_free: bool = True,
         th_yes: bool = False, skip: frozenset[str] = frozenset(), new: bool = True,
         timing: Timing | None = None) -> Plan:
    """`have`: gold, elixir, dark now. `th_yes`: Dev said yes to the next Town Hall. `skip`: items the game won't
    take now (Upgrade Locked, no row; `NEW` + name: a new piece that didn't place): left out, so they hold no
    builder and no loot. `new`: the menu still has "New" rows this session. `timing`: the day's sessions (the
    timing rule); None: the list's order only."""
    p = Plan()
    avail = {r: have.get(r, 0) for r in ("gold", "elixir", "dark")}
    # the research the free lab waits for (Dev's list: the lab first, it competes with builders for elixir): neither
    # the walls nor a builder's ordinary step eat its loot (12-08: they did every round, the lab sat idle 1.5 days
    # waiting for Dragon 4's 3M); rule 1 and the heroes go on. Only while the storages can hold it
    lab_wait: Step | None = None

    def for_lab(step: Step) -> int:
        if lab_wait is None or lab_wait.resource != step.resource or step.who == "lab":
            return 0
        return 0 if step.item.kind == "hero" or step.item.name in ON_TIME else lab_wait.cost

    def take(step: Step) -> bool:
        """Takes `step` if it's affordable (its loot reserved); else it's passed over (Dev, #112): the first per
        resource is what the farm loop farms for."""
        r = step.resource
        if not r or not step.cost:
            return True   # free (an unlock the data doesn't price)
        if avail.get(r, 0) - for_lab(step) >= step.cost:
            avail[r] -= step.cost
            return True
        p.waiting.setdefault(r, step)
        return False

    # the lab (no builder) first: it competes with builders for elixir. The farming army's troops, then its spells,
    # then the rest
    farm = FARM_TROOPS + FARM_SPELLS
    lab_queue = [s for n in FARM_TROOPS for s in _steps(inv, gd, "unit", n, 1, "lab")]
    lab_queue += [s for n in FARM_SPELLS for s in _steps(inv, gd, "spell", n, 1, "lab")]
    lab_queue += [s for it in gd.items.values() if it.kind in ("unit", "spell") and it.name not in farm
                  and not it.deprecated and inv.levels(it.kind, it.name)
                  for s in _steps(inv, gd, it.kind, it.name, 1, "lab")]
    lab_queue = [s for s in lab_queue if s.item.name not in skip]   # no row yet, …: the next one researches
    # the Laboratory's own step (rule 1) keeps its loot when a builder can start it now; research and the lab's
    # upgrade run side by side (Dev 12-07)
    lab = [s for s in _steps(inv, gd, "building", "Laboratory", 1) if "Laboratory" not in skip]
    held = lab[0] if lab and builders_free > 0 and take(lab[0]) else None
    if lab_free:
        for s in lab_queue:
            if take(s):
                p.lab = s
            elif s.resource and s.cost and s.cost <= inv.caps().get(s.resource, 0):
                lab_wait = s
            break   # the lab does one research at a time: the first in order, or it waits for it
    if held and held.resource and held.cost:
        avail[held.resource] += held.cost   # taken again in the builders' loop below

    for it in gd.items.values():
        if (it.kind in ("building", "trap") and it.name != "Town Hall" and it.name not in NOT_PLACED
                and not it.deprecated and not it.calendar):   # 12-02: TH8 counted an event's two traps
            n = gd.count(it.name, inv.th) - inv.count(it.kind, it.name)
            if n > 0:
                p.place[it.name] = n

    # 1. the Laboratory and the Hero Hall, then the Town Hall with Dev's yes. The heroes (5.) come after the Hall in
    # the list, so the Hall gets builder and loot first; a hero still goes up while the Hall does (Dev 12-07)
    hall = _steps(inv, gd, "building", "Hero Hall", 1)
    heroes = [
        s for it in gd.items.values() if it.kind == "hero" and not it.deprecated
        and gd.max_level(it, inv.th) >= 1 for s in _steps(inv, gd, "hero", it.name, 5)]
    queue = lab + hall
    nxt_th = inv.th + 1
    town_hall = gd.get("building", "Town Hall")
    if nxt_th <= town_hall.top and not any(p_.item is town_hall for p_ in inv.running()):
        p.th_waits = th_waits(inv, gd)
        if not p.th_waits:   # a yes given ahead (`BUDDY_FARMER_TH_YES`) waits for it too
            th_step = _step("builder", town_hall, nxt_th, 1, alone=True)
            if th_yes:
                queue.append(th_step)
            else:
                p.th_question = th_step
    # 3., 4. new pieces (2., the walls, are placed by the flow): storages, then the rest in the list's order
    if new:
        order = {n: i for i, n in enumerate(STORAGES + PRIORITY + ARMY + OTHERS + TRAPS)}
        pieces = sorted((it for it in gd.items.values() if it.name in p.place and it.name != "Wall"
                         and it.kind in ("building", "trap")), key=lambda it: (order.get(it.name, len(order)), it.name))
        queue += [_new(gd, it, 3 if it.name in STORAGES else 4) for it in pieces for _ in range(p.place[it.name])]
    # 5. heroes, 6. Army Camps and Spell Factories, 7. storages, 8. the rest
    queue += heroes
    queue += [s for n in PRIORITY for s in _steps(inv, gd, "building", n, 6)]
    queue += [s for n in STORAGES for s in _steps(inv, gd, "building", n, 7)]
    queue += [s for n in ARMY + OTHERS for s in _steps(inv, gd, "building", n, 8)]
    queue += [s for n in TRAPS for s in _steps(inv, gd, "trap", n, 8)]
    queue += [s for kind, n in _unlisted(inv, gd) for s in _steps(inv, gd, kind, n, 8)]

    queue = [s for s in queue if (NEW + s.item.name if s.who == "new" else s.item.name) not in skip]
    free = builders_free
    night: list[Step] = []   # at the last session: the steps that end before morning, after the long ones
    for s in queue:
        if free <= 0:
            if s.resource and s.cost:
                p.waiting.setdefault(s.resource, s)   # next once a builder is free: farmed for, not reserved
        elif timing is not None and timing.waits(s):
            if len(p.later) < builders_free and take(s):   # as many as the builders free now can take tonight
                p.later.append(s)
        elif timing is not None and timing.after(s):
            night.append(s)
        elif take(s):
            p.builder.append(s)
            free -= 1
    # no builder idles for the rule: what found nothing else takes a kept long step, then a short one
    while free > 0 and p.later:
        p.builder.append(p.later.pop(0))
        free -= 1
    for s in night:
        if free <= 0:
            break
        if take(s):
            p.builder.append(s)
            free -= 1

    # walls from what the found steps leave (instant: one free builder now is enough), lowest pieces first, from the
    # resource with more left, never into the research the free lab waits for; past `WALL_FREE_TOP` only once the
    # buildings are done (Dev 12-08)
    p.walls_wait = _walls_wait(inv, gd)
    if builders_free > 0:
        def excess(r: str) -> int:
            return avail[r] - (lab_wait.cost if lab_wait is not None and lab_wait.resource == r else 0)
        for s in sorted(_steps(inv, gd, "building", "Wall", 2), key=lambda s: s.to):
            if s.to > WALL_FREE_TOP and p.walls_wait:
                break
            lv = s.item.level(s.to)
            options = [r for r in (lv.resource, lv.alt) if r and excess(r) >= s.cost]
            if not options:
                break
            r = max(options, key=excess)
            avail[r] -= s.cost
            p.walls.append(Step(s.who, s.item, s.to, s.cost, r, s.seconds, 2))

    # the farm loop farms what the waiting steps lack; with nothing waiting, what walls take
    lack = p.short(have)
    p.need = Need(gold=1.0 if "gold" in lack or not lack else 0.0, elixir=1.0 if "elixir" in lack or not lack else 0.0,
                  dark=100.0 if "dark" in lack else 0.0)
    return p


def th_waits(inv: Inventory, gd: GameData) -> list[str]:
    """What the next Town Hall still waits for (Dev, 2026-12-06: TH9 was asked with defences and research behind);
    empty: ready to ask. Every building at the TH's count and top level (traps and walls aside), the heroes at what
    the Hero Hall allows, the farming army's troops and spells at the top of the lab built now (the Laboratory
    itself is a building step), and `TH_LAB_PCT` of the research time done. A running upgrade counts as done (it ends on its own), except in the research share (`progress()`)."""
    out = _behind(inv, gd)
    for it in gd.items.values():
        if it.deprecated or it.calendar:
            continue
        if it.kind == "hero" and gd.max_level(it, inv.th) >= 1 and inv.levels("hero", it.name):
            if _steps(inv, gd, "hero", it.name, 0):
                out.append(it.name)
    for kind, names in (("unit", FARM_TROOPS), ("spell", FARM_SPELLS)):
        out += [n for n in names if _steps(inv, gd, kind, n, 0, "lab")]
    lab = progress(inv, gd)["lab"]
    if lab < TH_LAB_PCT:
        out.append(f"research {lab} % < {TH_LAB_PCT} %")
    return out


def _walls_wait(inv: Inventory, gd: GameData) -> list[str]:
    """What walls past `WALL_FREE_TOP` wait for (Dev 12-17): every building of the TH built, each at least at the
    last TH's top (a new piece starts at 1), the Laboratory, the Hero Hall and the army buildings (`WALLS_AFTER`) at
    this TH's top. Traps and the rest's levels above the last TH's top don't hold them; a running upgrade counts as
    done."""
    out = []
    for it in _buildings(gd, inv.th):
        missing = gd.count(it.name, inv.th) - inv.count(it.kind, it.name)
        steps = _steps(inv, gd, "building", it.name, 0)
        if it.name in WALLS_AFTER:
            ups, why = len(steps), "levels"
        else:
            base = gd.max_level(it, inv.th - 1)
            ups, why = sum(1 for s in steps if s.to <= base), f"below TH{inv.th - 1}'s top"
        parts = ([f"{missing} to build"] if missing > 0 else []) + ([f"{ups} {why}"] if ups else [])
        if parts:
            out.append(f"{it.name} ({', '.join(parts)})")
    return out


def _buildings(gd: GameData, th: int) -> list[Item]:
    """The TH's buildings (the Laboratory and the Hero Hall among them; not the Town Hall, walls or huts)."""
    return [it for it in gd.items.values()
            if not (it.deprecated or it.calendar or it.kind != "building" or it.name in ("Town Hall", "Wall")
                    or it.name in NOT_PLACED or gd.max_level(it, th) <= 0)]


def _behind(inv: Inventory, gd: GameData) -> list[str]:
    """Buildings not yet at the TH's count and top level (traps and walls aside; the Laboratory and the Hero Hall
    are buildings). A running upgrade counts as done: it ends on its own."""
    out = []
    for it in _buildings(gd, inv.th):
        missing = gd.count(it.name, inv.th) - inv.count(it.kind, it.name)
        ups = len(_steps(inv, gd, "building", it.name, 0))
        if missing > 0 or ups:
            out.append(f"{it.name} ({missing} to build, {ups} levels)" if missing > 0 else f"{it.name} ({ups} levels)")
    return out


def progress(inv: Inventory, gd: GameData) -> dict[str, int]:
    """How far the village is at its Town Hall, in % (#122, the panel's farmer card): `builders` = builder time
    done of what the TH allows (buildings, traps, heroes; pieces not built yet at level 0), `lab` = research time
    done (the troops and spells unlocked), `walls` = wall levels done (instant: no time to weigh). A running
    upgrade isn't done yet. 100 only when nothing is left."""
    th = inv.th
    acc = {k: [0, 0] for k in ("builders", "lab", "walls")}   # done, total

    def add(key: str, item: Item, levels: list[int], top: int) -> None:
        if key == "walls":
            weights = [1] * top
        else:   # the time to reach each level
            weights = [item.level(n).seconds for n in range(1, top + 1)]
        for lvl in levels:
            acc[key][0] += sum(weights[:min(lvl, top)])
            acc[key][1] += sum(weights)

    for it in gd.items.values():
        if it.deprecated or it.calendar:
            continue
        have = inv.levels(it.kind, it.name)
        top = gd.max_level(it, th)
        if top <= 0:
            continue
        if it.kind in ("building", "trap") and it.name != "Town Hall" and it.name not in NOT_PLACED:
            n = gd.count(it.name, th)
            levels = (sorted(have.elements(), reverse=True) + [0] * n)[:n]
            add("walls" if it.name == "Wall" else "builders", it, levels, top)
        elif it.kind == "hero":
            add("builders", it, [max(have, default=0)], top)
        elif it.kind in ("unit", "spell") and have:
            add("lab", it, [max(have)], top)
    return {"th": th, **{k: 100 if t == 0 else min(99, 100 * d // t) if d < t else 100
                         for k, (d, t) in acc.items()}}
