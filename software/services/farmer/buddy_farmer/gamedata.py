"""The game's own numbers (#105): counts, levels, costs and times per Town Hall, from its CSVs. No hand-copied table.

The CSVs come out of the APK (#102: `Sig:` header, LZMA) and stay on the host: Supercell's files, never in Git.
`<data>/gamedata/<version>/logic/*.csv`, the newest version wins. Row 1 is the header, row 2 the types; an item's
first row carries its name (and GlobalID), its further rows (one per level) leave the name empty. Empty cells
repeat the row above for the resource columns and for townhall_levels' counts (Cannon at TH 1–7: 1, 2, –, –, 3, –,
5), and mean 0 elsewhere (times, costs).

Every level here means "reaching it": `Level.cost` / `seconds` / `resource` are what upgrading *to* that level
takes, `th` / `lab` / `hall` what it needs. Buildings and traps already say so per row; troops, spells and heroes give a
row's cost for the step *from* it (the top level's row has none), so their costs move one row up.
"""

import csv
from dataclasses import dataclass, field
from pathlib import Path

# kind → (file, GlobalID prefix; heroes.csv has no GlobalID column: prefix + row order)
FILES = {"building": ("buildings", 1), "trap": ("traps", 12), "unit": ("characters", 4), "spell": ("spells", 26),
         "hero": ("heroes", 28)}
RESOURCES = {"Gold": "gold", "Elixir": "elixir", "DarkElixir": "dark"}


@dataclass(frozen=True)
class Level:
    level: int
    cost: int = 0
    resource: str = ""        # gold | elixir | dark ("" = free / not upgradable to)
    seconds: int = 0
    th: int = 0               # Town Hall level it needs (buildings, traps, heroes)
    lab: int = 0              # Laboratory level it needs (troops, spells)
    hall: int = 0             # Hero Hall level it needs (heroes; level 1: the Hall level that brings the hero)
    alt: str = ""             # the other resource it also takes (walls from level 5: gold or elixir)
    stores: tuple[int, int, int] = (0, 0, 0)   # gold, elixir, dark it holds at this level (storages, the TH)


@dataclass
class Item:
    kind: str
    name: str
    gid: int
    levels: list[Level] = field(default_factory=list)   # levels[0] is level 1
    deprecated: bool = False
    calendar: bool = False   # EnabledByCalendar: only while an event runs (Freeze, Shrink Trap): never in the menu else

    def level(self, n: int) -> Level:
        return self.levels[n - 1]

    @property
    def top(self) -> int:
        return len(self.levels)


def _int(v: str) -> int:
    try:
        return int(v)
    except ValueError:
        return 0


def read_rows(path: Path) -> list[list[dict[str, str]]]:
    """Items as lists of their rows (dicts by column), in file order."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    head = rows[0]
    items: list[list[dict[str, str]]] = []
    for row in rows[2:]:
        d = dict(zip(head, row))
        if d.get("Name"):
            items.append([d])
        elif items:
            items[-1].append(d)
    return items


def _seconds(d: dict[str, str]) -> int:
    return (_int(d.get("BuildTimeD", "")) * 86400 + (_int(d.get("BuildTimeH", "")) + _int(d.get("UpgradeTimeH", "")))
            * 3600 + (_int(d.get("BuildTimeM", "")) + _int(d.get("UpgradeTimeM", ""))) * 60
            + _int(d.get("BuildTimeS", "")))


CARRIED = ("BuildResource", "UpgradeResource")   # AltBuildResource is per row: walls 1–4 take gold only


def _levels(kind: str, rows: list[dict[str, str]]) -> list[Level]:
    rows = [dict(d) for d in rows]
    for prev, d in zip(rows, rows[1:]):
        for k in CARRIED:
            if not d.get(k) and prev.get(k):
                d[k] = prev[k]
    out = []
    for i, d in enumerate(rows):
        if kind in ("building", "trap"):
            res = RESOURCES.get(d.get("BuildResource", ""), "")
            out.append(Level(i + 1, _int(d.get("BuildCost", "")), res, _seconds(d), th=_int(d.get("TownHallLevel", "")),
                             alt=RESOURCES.get(d.get("AltBuildResource", ""), ""),
                             stores=tuple(_int(d.get(f"MaxStored{r}", "")) for r in RESOURCES)))
            continue
        prev = rows[i - 1] if i > 0 else None   # the step to this level is priced on the row below it
        res = RESOURCES.get(prev.get("UpgradeResource", ""), "") if prev else ""
        out.append(Level(i + 1, _int(prev.get("UpgradeCost", "")) if prev else 0, res,
                         _seconds(prev) if prev else 0, th=_int(d.get("RequiredTownHallLevel", "")),
                         lab=_int(d.get("LaboratoryLevel", "")), hall=_int(d.get("RequiredHeroTavernLevel", ""))))
    return out


class GameData:
    def __init__(self, directory: Path):
        """`directory`: the `logic/` folder of one game version."""
        self.dir = directory
        self.items: dict[int, Item] = {}
        self.by_name: dict[tuple[str, str], Item] = {}
        for kind, (name, prefix) in FILES.items():
            for i, rows in enumerate(read_rows(directory / f"{name}.csv")):
                first = rows[0]
                if first.get("VillageType") == "1":
                    continue   # Builder Base: not this bot's village
                gid = _int(first.get("GlobalID", "")) or prefix * 1_000_000 + i
                item = Item(kind, first["Name"], gid, _levels(kind, rows), first.get("Deprecated") == "TRUE",
                            first.get("EnabledByCalendar") == "TRUE")
                self.items[gid] = item
                self.by_name.setdefault((kind, item.name), item)
        self.th_counts: dict[int, dict[str, int]] = {}
        last: dict[str, int] = {}
        for rows in read_rows(directory / "townhall_levels.csv"):
            d = rows[0]
            th = _int(d["Name"])
            if th:
                last = {**last, **{k: _int(v) for k, v in d.items() if k != "Name" and v != ""}}
                self.th_counts[th] = {k: v for k, v in last.items() if v}
        self.globals: dict[str, int] = {}
        g = directory / "globals.csv"
        if g.exists():   # older test data has none
            for rows in read_rows(g):
                d = rows[0]
                if d.get("NumberValue", "") != "":
                    self.globals[d["Name"]] = _int(d["NumberValue"])

    @classmethod
    def newest(cls, root: Path) -> "GameData":
        """The newest version under `root` (`<root>/<version>/logic`), by version numbers."""
        versions = sorted((p for p in root.iterdir() if (p / "logic").is_dir()),
                          key=lambda p: tuple(_int(x) for x in p.name.split(".")))
        if not versions:
            raise FileNotFoundError(f"no game data in {root} (<version>/logic/*.csv, #102)")
        return cls(versions[-1] / "logic")

    def hut_price(self, builder: int) -> int | None:
        """Gems for the `builder`-th builder (2nd–5th: globals' WORKER_COST_*; the 6th comes from the Builder
        Base, #107); None for any other."""
        key = {2: "2ND", 3: "3RD", 4: "4TH", 5: "5TH"}.get(builder)
        return self.globals.get(f"WORKER_COST_{key}") if key else None

    def treasury(self, th: int) -> dict[str, int]:
        """The Treasury's cap per resource at this Town Hall: townhall_levels' `TreasuryWar*` (TH8 2,000,000 /
        2,000,000 / 10,000, as the window showed 2026-12-03; the plain `Treasury*` columns are empty). Clan perks
        can raise it ⚠️: then this is low."""
        row = self.th_counts.get(th, {})
        return {r: row.get(f"TreasuryWar{c}", 0) for r, c in (("gold", "Gold"), ("elixir", "Elixir"),
                                                              ("dark", "DarkElixir"))}

    def get(self, kind: str, name: str) -> Item:
        return self.by_name[(kind, name)]

    def count(self, name: str, th: int) -> int:
        """How many of a building or trap the Town Hall allows (townhall_levels)."""
        return self.th_counts.get(th, {}).get(name, 0)

    def max_level(self, item: Item, th: int) -> int:
        """The highest level reachable at this Town Hall (0: not yet). Troops and spells: by the Laboratory's
        highest level at this TH (none built yet: level 1 only); the Town Hall itself: its own level."""
        if item.kind == "building" and item.name == "Town Hall":
            return th
        if item.kind in ("unit", "spell"):   # level 1 comes with the troop; every step up is research
            lab = self.max_level(self.get("building", "Laboratory"), th) if self.count("Laboratory", th) else 0
            ok = [1] + [lv.level for lv in item.levels[1:] if 0 < lv.lab <= lab]
        else:
            ok = [lv.level for lv in item.levels if 0 < lv.th <= th]
        return max(ok, default=0)
