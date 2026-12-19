"""The Treasury (#105): Star Bonus and Clan War loot, kept in the Clan Castle and safe from raiders.

Walked 2026-12-03: the Clan Castle → its bar's Treasury → the window (a bar per resource, Collect) → "Collect
resources?" Okay → back on the bar. Collect moves what fits per resource and leaves the rest (gold 1,940,000 →
847,629 with 1,092,371 of room, dark 9,700 → 6,700 with 3,000, elixir full: unchanged). Nothing is lost.

When (Dev 2026-12-07: "collect it and use it for upgrades"): whenever the storages take a real share of it
(`TAKE`: ≥ 5 % of the Treasury's cap in a resource), so the upgrade round spends it. Before, it stayed in the
Treasury (safe from raiders) unless it paid a waiting step alone or was nearly full: 12-07 it held 1.86M gold while
the storages ran down to 30k and the farming stopped for gold. Collect takes every resource that fits.

Part of the round's loot (Dev 2026-12-09: "calculate resources including the treasury; upgrade walls, collect it,
keep upgrading"): the upgrade round plans with the storages plus what the last visit read (`held`), spends what the
storages hold, then comes back for the rest (`MAX_VISITS` a session, none after one that took nothing).

The amounts come from the bars (`colours.bar_fill`) × the Town Hall's cap (`GameData.treasury`): they read up
to 2.6 % high (4 bars on 3 frames, 12-03: 0.996 for 0.97, 0.768 for 0.75), never low. A visit
stores them (event `treasury`); the next visit comes when they say a step can be paid, else every `LOOK_EVERY_S`.
"""

import re

from . import colours
from .layout import TREASURY_BARS
from .screens import Kind

TAKE = 0.05              # collected when the storages take at least this share of the Treasury's cap
MARGIN = 0.97            # the bars read up to 2.6 % high: only what is surely there counts
LOOK_EVERY_S = 6 * 3600
KNOWN_S = 24 * 3600      # a visit's amounts count in the round's plan this long (the Treasury only fills between)
MAX_VISITS = 3           # a session's visits: the round's start, then after spending made room
RESOURCES = ("gold", "elixir", "dark")
PAN = 400                # a castle out of the start view: the map dragged up this far (TH9's castle sits at y ~1270)


def _castle(v) -> str | None:
    """The tap for the castle in view: with loot (`cc`) or emptied (`cc_empty`); None if neither."""
    return next((t for m, t in (("cc", "clan_castle"), ("cc_empty", "clan_castle_empty")) if m in v.hits), None)


def amounts(detail: str) -> dict[str, int]:
    """A visit's event back to amounts ("gold 847629 elixir 1940000 dark 6700 …")."""
    return {r: int(n) for r, n in re.findall(r"\b(gold|elixir|dark) (\d+)\b", detail.split(";")[0])}


def wanted(held: dict[str, int], cap: dict[str, int], room: dict[str, int]) -> list[str]:
    """The resources worth collecting now (pure; see the module doc)."""
    return [r for r in RESOURCES
            if cap.get(r, 0) > 0 and min(held.get(r, 0) * MARGIN, room.get(r, 0)) >= TAKE * cap[r]]


def drop(before: dict[str, int], after: dict[str, int], cap: dict[str, int]) -> dict[str, int]:
    """What left the Treasury by its bars (pure): only a drop of ≥ `TAKE` of the cap counts (the bars read up to
    2.6 % high, so a smaller one may be noise)."""
    return {r: before[r] - after[r] for r in RESOURCES
            if r in before and r in after and before[r] - after[r] >= TAKE * cap.get(r, 0) > 0}


class Treasury:
    def __init__(self, session, caps):
        """`caps`: the Town Hall's Treasury caps (`GameData.treasury(th)`)."""
        self.s, self.caps = session, caps
        self.visits = 0
        self._dry = False      # a visit took nothing: none again this session
        self.lost = False      # the castle or its window wasn't reached: its loot isn't planned with
        self.gained: dict[str, int] = {}   # the last visit's collect, by the HUD

    def _last(self, within: float) -> dict[str, int] | None:
        """The newest visit's amounts within `within` s (a castle not found reads nothing); None: none."""
        s = self.s
        for _, _, detail in reversed(s.store.events(s.clock() - within, "treasury")):
            if got := amounts(detail):
                return got
        return None

    def held(self) -> dict[str, int]:
        """What surely sits in the Treasury by the last visit (`MARGIN`): the round's plan counts it."""
        got = self._last(KNOWN_S) or {}
        return {r: int(got.get(r, 0) * MARGIN) for r in RESOURCES}

    def due(self, room: dict[str, int]) -> bool:
        s = self.s
        if self.visits >= MAX_VISITS or self._dry or not any(v > 0 for v in room.values()):
            return False
        if not s.store.events(s.clock() - LOOK_EVERY_S, "treasury"):
            return True
        last = self._last(LOOK_EVERY_S)
        return last is not None and bool(wanted(last, self.caps, room))

    def run(self, room: dict[str, int]) -> bool:
        """One visit; True if the screen changed (the caller reads the HUD again). A castle out of the start view
        is looked for once with the map panned up (`PAN`), and the map panned back after."""
        s = self.s
        self.visits += 1
        self.gained = {}
        v = s.look()
        tap, panned = _castle(v), False
        if v.kind == Kind.VILLAGE and tap is None:
            panned = self._pan(v, -PAN)
            v = s.look()
            tap = _castle(v)
        if v.kind != Kind.VILLAGE or tap is None:
            self._dry = self.lost = True
            s._save_frame("treasury")   # a castle that looks different (`cc_empty` after a collect): cut from it
            s.store.add_event(s.sid, "treasury", f"no Clan Castle in view ({v.kind.value})", ts=s.clock())
        else:
            self._visit(v, tap, room)
        if panned:
            self._pan(s.look(), PAN)
        return panned or tap is not None

    def _pan(self, v, dy: int) -> bool:
        if self.s.pan_by(v, dy):
            return True
        if v.kind == Kind.VILLAGE:
            self.s.store.add_event(self.s.sid, "treasury", "no grass to pan from", ts=self.s.clock())
        return False

    def _visit(self, v, tap: str, room: dict[str, int]) -> None:
        s = self.s
        s.sleep(s.human.delay("tap"))
        s.tap(v, tap)
        bar = s.look()
        if bar.kind != Kind.CC_BAR:
            self._dry = self.lost = True
            s.store.add_event(s.sid, "treasury", f"the castle opened {bar.kind.value}", ts=s.clock())
            s.back(bar)
            return
        hud = s._hud()   # here: the window dims the HUD (12-19: every collect read "no gain")
        held = self._open(bar)
        if held is None:
            self._dry = self.lost = True
            return
        take, note = wanted(held, self.caps, room), ""
        if take:
            gain = self.gained = self._collect(hud)
            bar = s.look()
            if bar.kind == Kind.CC_BAR and (after := self._open(bar)) is not None:
                if not gain:   # HUD unread: what left the Treasury
                    gain = self.gained = drop(held, after, self.caps)
                held = after   # what's left: the next visit's reckoning
            self._dry = not gain
            note = f"; for {', '.join(take)}: " + (" ".join(f"{k} +{n:,}" for k, n in gain.items()) or "no gain read")
        detail = " ".join(f"{r} {held[r]}" for r in RESOURCES) + note
        s.store.add_event(s.sid, "treasury", detail, ts=s.clock())
        s.log(f"treasury: {detail}")
        s.back(s.look())

    def _open(self, bar) -> dict[str, int] | None:
        """The bar's Treasury → the window's amounts; the window is left open. None: not the window (left)."""
        s = self.s
        s.sleep(s.human.delay("tap"))
        s.tap(bar, "treasury")
        w = s.look()
        if w.kind != Kind.TREASURY:
            s.store.add_event(s.sid, "treasury", f"Treasury opened {w.kind.value}", ts=s.clock())
            s.back(w)
            return None
        s.sleep(s.human.delay("read"))
        f = s._frame
        return {r: round((colours.bar_fill(f, TREASURY_BARS[r]) or 0.0) * self.caps.get(r, 0)) for r in RESOURCES}

    def _collect(self, before: dict[str, int]) -> dict[str, int]:
        """Collect → "Collect resources?" Okay → the bar again; the HUD's gain against `before` (read on the bar:
        the window and the question dim the HUD, its digits don't read there)."""
        s = self.s
        s.tap(s.look(), "collect", wait="tap")
        q = s.look()
        if q.kind != Kind.CONFIRM or "confirm_collect" not in q.hits:
            s.back(q)
            return {}
        s.sleep(s.human.delay("read"))
        s.tap(q, "collect_okay")
        s.look()
        got = s._hud()
        return {k: got[k] - before[k] for k in got if k in before and got[k] > before[k]}
