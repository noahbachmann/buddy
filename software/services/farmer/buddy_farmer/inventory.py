"""What the village has (#105): the game's Data Export (Settings → More Settings → Data Export → Copy) read against
the game data.

The export is JSON: `buildings`, `traps`, `units`, `spells`, `heroes` as `{data: GlobalID, lvl, cnt?, timer?}`
(the `*2` keys are the Builder Base: ignored). `cnt` groups identical pieces (walls: one entry per level); `timer`
is the seconds left on a running upgrade (⚠️ not seen yet: the 2026-11-29 export had none running). It holds the
player tag: never in Git, never in a log.
"""

import json
from collections import Counter
from dataclasses import dataclass, field

from .gamedata import GameData, Item

KINDS = {"buildings": "building", "traps": "trap", "units": "unit", "spells": "spell", "heroes": "hero"}


@dataclass(frozen=True)
class Piece:
    item: Item
    level: int
    count: int = 1
    timer: int | None = None     # seconds left on its running upgrade (at the export's `ts`)
    ends: float | None = None    # when a running upgrade we started ends (unix; a sale's from its window)


@dataclass
class Inventory:
    pieces: list[Piece] = field(default_factory=list)
    unknown: list[int] = field(default_factory=list)   # GlobalIDs the game data doesn't know (a newer game?)
    ts: float | None = None

    @property
    def th(self) -> int:
        return max((p.level for p in self.pieces if p.item.kind == "building" and p.item.name == "Town Hall"),
                   default=0)

    def levels(self, kind: str, name: str) -> Counter:
        """level → how many pieces at it."""
        c: Counter = Counter()
        for p in self.pieces:
            if p.item.kind == kind and p.item.name == name:
                c[p.level] += p.count
        return c

    def count(self, kind: str, name: str) -> int:
        return sum(self.levels(kind, name).values())

    def caps(self) -> dict[str, int]:
        """What the storages and the Town Hall hold together (game data's MaxStored*), by resource."""
        out = dict.fromkeys(("gold", "elixir", "dark"), 0)
        for p in self.pieces:
            if p.item.kind == "building" and 1 <= p.level <= p.item.top:
                for r, n in zip(out, p.item.level(p.level).stores):
                    out[r] += n * p.count
        return out

    def running(self) -> list[Piece]:
        return [p for p in self.pieces if p.timer]

    def finishes(self) -> list[tuple[float, str]]:
        """(when, name) of every running upgrade and research, soonest first (#117: sessions move to them)."""
        out = [(p.ends if p.ends is not None else (self.ts or 0) + (p.timer or 0), p.item.name)
               for p in self.running() if p.ends is not None or self.ts]
        return sorted(out)

    def raised(self, item: Item, level: int, n: int) -> None:
        """n pieces at `level` went one up at once (walls: instant)."""
        out, left = [], n
        for p in self.pieces:
            if p.item is item and p.level == level and left > 0 and not p.timer:
                k = min(p.count, left)
                left -= k
                if p.count > k:
                    out.append(Piece(item, level, p.count - k))
                out.append(Piece(item, level + 1, k))
            else:
                out.append(p)
        self.pieces = out

    def finished(self, piece: Piece) -> None:
        """A running upgrade finished now (a book, #106): the piece one level up, nothing running."""
        for i, p in enumerate(self.pieces):
            if p is piece:
                self.pieces[i] = Piece(p.item, p.level + 1, p.count)
                return

    def started(self, item: Item, level: int, now: float | None = None, seconds: int | None = None) -> None:
        """One piece at `level` started its upgrade at `now` (seen in game, before the next export shows it), for
        `seconds` (the window's at a sale) or the data's."""
        for i, p in enumerate(self.pieces):
            if p.item is item and p.level == level and not p.timer:
                rest = [Piece(item, level, p.count - 1)] if p.count > 1 else []
                secs = seconds or item.level(level + 1).seconds or 1
                self.pieces[i:i + 1] = rest + [Piece(item, level, 1, timer=secs,
                                                     ends=now + secs if now is not None else None)]
                return


def from_export(data: dict | str, gd: GameData) -> Inventory:
    d = json.loads(data) if isinstance(data, str) else data
    inv = Inventory(ts=d.get("timestamp"))
    for key, kind in KINDS.items():
        for e in d.get(key) or []:
            item = gd.items.get(int(e["data"]))
            if item is None or item.kind != kind:
                inv.unknown.append(int(e["data"]))
                continue
            timer = e.get("timer")
            inv.pieces.append(Piece(item, int(e.get("lvl", 0)), int(e.get("cnt", 1)),
                                    int(timer) if timer is not None else None))
    return inv
