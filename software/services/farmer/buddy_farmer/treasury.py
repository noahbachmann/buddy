"""The Treasury (#105): Star Bonus and Clan War loot, kept in the Clan Castle and safe from raiders.

Walked 2026-12-03: the Clan Castle → its bar's Treasury → the window (a bar per resource, Collect) → "Collect
resources?" Okay → back on the bar. Collect moves what fits per resource and leaves the rest (gold 1,940,000 →
847,629 with 1,092,371 of room, dark 9,700 → 6,700 with 3,000, elixir full: unchanged). Nothing is lost.

When (Dev's "collect it when the storages have room", narrowed): loot in the Treasury can't be raided, and storage
room is what raids fill. So it stays there unless
- it pays a waiting step now: the step lacks a resource (`Plan.short`) and the Treasury holds enough of it, with
  room for that much (a step passed over reserves nothing: anything less would only go into walls), or
- the Treasury is nearly full (`FULL`) in a resource with room for a good part of it: Star Bonus loot past the cap
  is lost.
Collect takes every resource that fits, not only the one wanted.

The amounts come from the bars (`colours.bar_fill`) × the Town Hall's cap (`GameData.treasury`): they read up
to 2.6 % high (4 bars on 3 frames, 12-03: 0.996 for 0.97, 0.768 for 0.75), never low. A visit
stores them (event `treasury`); the next visit comes when they say a step can be paid, else every `LOOK_EVERY_S`.
"""

import re

from . import colours
from .layout import TREASURY_BARS, on_playfield
from .screens import Kind

FULL = 0.9               # this full: collected while the storages take at least `FULL_ROOM` of it
FULL_ROOM = 0.25
MARGIN = 0.97            # the bars read up to 2.6 % high: a step is paid only by what is surely there
LOOK_EVERY_S = 6 * 3600
RESOURCES = ("gold", "elixir", "dark")
PAN = 400                # a castle out of the start view: the map dragged up this far (TH9's castle sits at y ~1270)


def _castle(v) -> str | None:
    """The tap for the castle in view: with loot (`cc`) or emptied (`cc_empty`); None if neither."""
    return next((t for m, t in (("cc", "clan_castle"), ("cc_empty", "clan_castle_empty")) if m in v.hits), None)


def amounts(detail: str) -> dict[str, int]:
    """A visit's event back to amounts ("gold 847629 elixir 1940000 dark 6700 …")."""
    return {r: int(n) for r, n in re.findall(r"\b(gold|elixir|dark) (\d+)\b", detail.split(";")[0])}


def wanted(held: dict[str, int], cap: dict[str, int], room: dict[str, int], short: dict[str, int]) -> list[str]:
    """The resources worth collecting now (pure; see the module doc)."""
    out = []
    for r in RESOURCES:
        have, space = held.get(r, 0), room.get(r, 0)
        if have <= 0 or space <= 0:
            continue
        pays = r in short and min(have * MARGIN, space) >= short[r]
        full = cap.get(r, 0) > 0 and have >= FULL * cap[r] and space >= FULL_ROOM * have
        if pays or full:
            out.append(r)
    return out


class Treasury:
    def __init__(self, session, caps):
        """`caps`: the Town Hall's Treasury caps (`GameData.treasury(th)`)."""
        self.s, self.caps = session, caps
        self._visited = False   # once a session

    def due(self, room: dict[str, int], short: dict[str, int]) -> bool:
        s = self.s
        if self._visited or not any(v > 0 for v in room.values()):
            return False
        last = s.store.events(s.clock() - LOOK_EVERY_S, "treasury")
        if not last:
            return True
        return bool(wanted(amounts(last[-1][2]), self.caps, room, short))

    def run(self, room: dict[str, int], short: dict[str, int]) -> bool:
        """One visit; True if the screen changed (the caller reads the HUD again). A castle out of the start view
        is looked for once with the map panned up (`PAN`), and the map panned back after."""
        s = self.s
        self._visited = True
        v = s.look()
        tap, panned = _castle(v), False
        if v.kind == Kind.VILLAGE and tap is None:
            panned = self._pan(v, -PAN)
            v = s.look()
            tap = _castle(v)
        if v.kind != Kind.VILLAGE or tap is None:
            s._save_frame("treasury")   # a castle that looks different (`cc_empty` after a collect): cut from it
            s.store.add_event(s.sid, "treasury", f"no Clan Castle in view ({v.kind.value})", ts=s.clock())
        else:
            self._visit(v, tap, room, short)
        if panned:
            self._pan(s.look(), PAN)
        return panned or tap is not None

    def _pan(self, v, dy: int) -> bool:
        """The map dragged by `dy` (full px, up < 0) from open grass the drag's end is on the playfield for; False
        if there's none or this isn't the village."""
        if v.kind != Kind.VILLAGE or self.s._frame is None:
            return False
        spots = [(x, y) for x, y in colours.grass_spots(self.s._frame, ring=(0, 10**4)) if on_playfield(x, y + dy)]
        if not spots:
            self.s.store.add_event(self.s.sid, "treasury", "no grass to pan from", ts=self.s.clock())
            return False
        x, y = spots[len(spots) // 2]
        self.s.pan(v, (x, y), (x, y + dy))
        return True

    def _visit(self, v, tap: str, room: dict[str, int], short: dict[str, int]) -> None:
        s = self.s
        s.sleep(s.human.delay("tap"))
        s.tap(v, tap)
        bar = s.look()
        if bar.kind != Kind.CC_BAR:
            s.store.add_event(s.sid, "treasury", f"the castle opened {bar.kind.value}", ts=s.clock())
            s.back(bar)
            return
        held = self._open(bar)
        if held is None:
            return
        take, note = wanted(held, self.caps, room, short), ""
        if take:
            gain = self._collect()
            note = f"; for {', '.join(take)}: " + (" ".join(f"{k} +{n:,}" for k, n in gain.items()) or "no gain read")
            bar = s.look()
            if bar.kind == Kind.CC_BAR and (after := self._open(bar)) is not None:
                held = after   # what's left: the next visit's reckoning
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

    def _collect(self) -> dict[str, int]:
        """Collect → "Collect resources?" Okay → the bar again; the HUD's gain."""
        s = self.s
        before = s._hud()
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
