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
    # the model between exports (Dev 12-18: one every ~3 days, a day at least): kept current by our own steps and
    # the timers, saved as `inventory.json`
    exported: float | None = None   # when its export was read
    due: float | None = None        # the next export's time
    dirty: str = ""                 # why the model may be off (a piece bought by an unnamed row, walls dragged)
    gap: float | None = None        # seconds from its export to the next (#143: grows while the model holds)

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

    def end_of(self, p: Piece) -> float | None:
        """When a running upgrade ends (ours by its own clock, the export's by its timer); None: unknown."""
        if p.ends is not None:
            return p.ends
        return self.ts + p.timer if self.ts is not None and p.timer else None

    def settle(self, now: float) -> list[str]:
        """Running upgrades whose end has passed: one level up, nothing running (what the next export would say).
        Their names."""
        out, done = [], []
        for p in self.pieces:
            end = self.end_of(p) if p.timer else None
            if end is not None and end <= now:
                out.append(Piece(p.item, p.level + 1, p.count))
                done.append(p.item.name)
            else:
                out.append(p)
        self.pieces = out
        return done

    def busy(self) -> tuple[int, int]:
        """(builders, lab) the running upgrades hold: buildings, traps and heroes take a builder, research the lab."""
        run = self.running()
        return (sum(p.count for p in run if p.item.kind in ("building", "trap", "hero")),
                sum(p.count for p in run if p.item.kind in ("unit", "spell")))

    def near(self, now: float, margin: float = 300) -> bool:
        """A running upgrade ends within `margin` of now, or its end is unknown: the HUD may say either."""
        return any((e := self.end_of(p)) is None or abs(e - now) <= margin for p in self.running())

    def added(self, item: Item, now: float, seconds: int) -> None:
        """A new piece placed now: built at level 1 after `seconds` (0: at once, traps and walls)."""
        self.pieces.append(Piece(item, 1, 1) if seconds <= 0 else
                           Piece(item, 0, 1, timer=seconds, ends=now + seconds))

    def set_end(self, piece: Piece, end: float) -> None:
        """A running upgrade's end as the game shows it (#143: the builder menu's rows)."""
        for i, p in enumerate(self.pieces):
            if p is piece:
                self.pieces[i] = Piece(p.item, p.level, p.count, p.timer, end)
                return

    def placed(self, item: Item, n: int) -> None:
        """n pieces placed at level 1 at once (new walls, #143)."""
        if n > 0:
            self.pieces.append(Piece(item, 1, n))

    def fill(self, item: Item, total: int) -> None:
        """`item`'s count set to `total` (the game has no new one left to place: the rows' estimate corrected), the
        difference at the lowest idle level."""
        extra = self.count(item.kind, item.name) - total
        if extra < 0:
            self.placed(item, -extra)
        cut: dict[int, int] = {}   # piece index → how many go
        for i, p in sorted(((i, p) for i, p in enumerate(self.pieces) if p.item is item and not p.timer),
                           key=lambda ip: ip[1].level):
            if extra <= 0:
                break
            cut[i] = min(p.count, extra)
            extra -= cut[i]
        self.pieces = [Piece(p.item, p.level, p.count - cut.get(i, 0)) if i in cut else p
                       for i, p in enumerate(self.pieces) if p.count > cut.get(i, 0)]

    def to_json(self) -> str:
        return json.dumps({"ts": self.ts, "exported": self.exported, "due": self.due, "dirty": self.dirty,
                           "gap": self.gap,
                           "pieces": [[p.item.gid, p.level, p.count, p.timer, p.ends] for p in self.pieces]})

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


END_SLACK_S, END_SLACK = 600, 0.05   # a running upgrade's end that far off (or that share of its time left) is off


def diff(model: Inventory, fresh: Inventory, now: float) -> list[str]:
    """Where the bot's model (settled to `now`) and a fresh export disagree (#143): pieces per name and level, the
    running upgrades, their ends. Empty: the model held. An end within `END_SLACK_S` of now on either side may be
    either level: such pieces are left out."""
    def tally(inv: Inventory) -> tuple[Counter, dict]:
        c: Counter = Counter()
        ends: dict = {}
        for p in inv.pieces:
            e = inv.end_of(p) if p.timer else None
            if e is not None and abs(e - now) <= END_SLACK_S:
                continue
            key = (p.item.kind, p.item.name, p.level, bool(p.timer))
            c[key] += p.count
            if e is not None:
                ends.setdefault(key, []).append(e)
        return c, ends

    (mc, me), (fc, fe) = tally(model), tally(fresh)
    out = []
    for key in sorted(set(mc) | set(fc), key=lambda k: (k[1], k[2], k[3])):
        _, name, level, run = key
        what = f"{name} {level}" + (" running" if run else "")
        if mc[key] != fc[key]:
            out.append(f"{what}: {fc[key]}, model {mc[key]}")
        elif run:
            for m, f in zip(sorted(me.get(key, [])), sorted(fe.get(key, []))):
                if abs(m - f) > max(END_SLACK_S, END_SLACK * (f - now)):
                    out.append(f"{what}: ends in {(f - now) / 3600:.1f} h, model {(m - now) / 3600:.1f} h")
    return out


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


def from_model(text: str, gd: GameData) -> Inventory | None:
    """`Inventory.to_json`'s text back; None when it doesn't parse or names an item the game data lacks (new data:
    the next export starts over)."""
    try:
        d = json.loads(text)
        inv = Inventory(ts=d["ts"], exported=d["exported"], due=d["due"], dirty=d.get("dirty", ""),
                        gap=d.get("gap"))
        for gid, level, count, timer, ends in d["pieces"]:
            inv.pieces.append(Piece(gd.items[int(gid)], int(level), int(count), timer, ends))
    except (ValueError, KeyError, TypeError):
        return None
    return inv


def load(model_file, village_file, gd: GameData) -> Inventory | None:
    """The bot's model if there is one, else the last export; None without either. Raises nothing."""
    try:
        inv = from_model(model_file.read_text(), gd)
        if inv is not None:
            return inv
    except OSError:
        pass
    try:
        return from_export(village_file.read_text(), gd)
    except (OSError, ValueError, KeyError):
        return None
