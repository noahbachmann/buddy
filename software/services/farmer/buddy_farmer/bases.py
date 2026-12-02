"""Base layouts per Town Hall (#108, #111): the bot picks and applies them, not Dev. From TH8 they are organized
upgrade layouts (Dev, 2026-12-01): walls in blocks, buildings grouped by kind, attacks don't matter.

`bases.json` (in Git: public copy links only) holds, per TH, copy links in order of preference. A link sent as an
intent opens the game's copy dialog → a home slot that isn't active (2 or 3, alternating; slot 1 was Dev's) →
Village Edit Mode. What the layout lacks lands in the inventory tray. Decorations may stay there; buildings may not:
the game's button reads "Finish later" while one is left and "Save" once all are placed (walked 2026-11-30: the
TH7 link predates the Hero Hall). So tray cards (buildings first) are dragged onto open grass until "Save" shows,
a grey button (overlap) moves the piece on to the next spot. Save → the editor → Set as active → closed.

Applied once per TH (`<data>/bases-state.json`: TH, slot, link, when), and again whenever pieces were placed since
(`new`, `wall_rows` events after it): the game puts them anywhere, the layout moves them to their spots (Dev,
2026-12-02: the layout before the walls and a new piece). Remove All / Move All are never tapped.
"""

import json
from pathlib import Path

from . import colours
from .layout import EDIT_SAVE, TRAY_FIRST, edit_ground
from .screens import Kind

LINKS = Path(__file__).with_name("bases.json")
MAX_PIECES = 8      # tray buildings placed per apply
MAX_MOVES = 4       # spots tried per piece
EDIT_RING = (0, 10_000)   # edit mode opens panned: the start view's ring doesn't apply, any footprint of grass
# grass windows tried, widest first: 120 px found gaps between buildings (12-02: the Hero Hall red on every one),
# 200 px only open grass
EDIT_WINDOWS = (200, 160, 120)
# a tray card lands up and right of the finger (12-02: +60/−30 and +50/−50 px): the finger goes this much off the spot
# so the piece's centre is on it. A held piece follows the finger 1:1 and is grabbed at its centre (off it: the map pans)
DROP_OFFSET = (55, -40)
PLACED = ("new", "wall_rows")   # events of pieces put where the game wanted: off the layout


def links(th: int, path: Path = LINKS) -> list[str]:
    return list(json.loads(path.read_text()).get(str(th), []))


class Bases:
    def __init__(self, session, state: Path, path: Path = LINKS):
        self.s, self.state_file, self.path = session, state, path
        self.tried: dict[int, int] = {}   # TH → links failed this session

    def state(self) -> dict:
        try:
            return json.loads(self.state_file.read_text())
        except (OSError, ValueError):
            return {}

    def due(self, th: int) -> bool:
        if th < 7 or self.tried.get(th, 0) >= len(links(th, self.path)):
            return False
        st = self.state()
        return st.get("th") != th or self.placed_since(st.get("ts", 0.0))

    def placed_since(self, ts: float) -> bool:
        """Pieces placed after the layout went active: they sit where the game put them."""
        return any(self.s.store.events(ts, k) for k in PLACED)

    def apply(self, th: int) -> bool:
        """TH's next link into the inactive slot, its buildings placed, saved and set active. True when active."""
        s = self.s
        ls, st = links(th, self.path), self.state()
        n = self.tried.get(th, 0)
        if n >= len(ls):
            return False
        self.tried[th] = n + 1
        k = st.get("link", 0) if st.get("th") == th else 0   # again: the link that went active last time first
        i = (k + n) % len(ls)
        slot = 2 if st.get("slot") == 3 else 3
        v = s.look()
        if v.kind != Kind.VILLAGE:
            return False
        s.phone.open_link(ls[i])
        s.sleep(s.human.delay("result"))
        c = s.look()
        if c.kind != Kind.LAYOUT_COPY:
            return self._event(th, i, f"no copy dialog ({c.kind.value})")
        s.tap(c, f"slot{slot}")
        e = s.look()
        if e.kind == Kind.EDIT_NOTICE:
            s.sleep(s.human.delay("read"))
            s.tap(e, "okay")
            e = s.look()
        if e.kind != Kind.EDIT_MODE:
            return self._event(th, i, f"no edit mode ({e.kind.value})")
        e = self._place_tray(e)
        if not self._button(e, "save"):
            s._save_frame(f"layout-th{th}")
            self._discard(e)
            return self._event(th, i, "buildings left in the tray: discarded")
        s.tap(e, "save", spend=True)
        ed = s.look()
        if ed.kind != Kind.EDITOR or not _green(s._frame, ed, "activate"):
            s._save_frame(f"layout-th{th}")
            self._close(ed)
            return self._event(th, i, f"saved, but no Set as active ({ed.kind.value})")
        s.sleep(s.human.delay("read"))
        s.tap(ed, "activate", spend=True)
        ed = s.look()
        self._close(ed)
        self.state_file.write_text(json.dumps({"th": th, "slot": slot, "link": i, "ts": s.clock()}))
        self.tried[th] = 0   # pieces placed later this session: due again
        self._event(th, i, f"active in slot {slot}")
        s.log(f"layout: TH{th} link {i} active in slot {slot}")
        return True

    def _place_tray(self, e):
        """Tray buildings dragged onto open grass until the button reads Save (or nothing more fits)."""
        s = self.s
        used: list[tuple[int, int]] = []
        for _ in range(MAX_PIECES):
            if e.kind != Kind.EDIT_MODE or self._button(e, "save"):
                return e
            at, frm = None, TRAY_FIRST
            for _ in range(MAX_MOVES):
                spots = self._spots(used)
                if not spots:
                    return e
                at = next((p for p in spots if edit_ground(*_finger(p, frm))), None)
                if at is None:
                    return e
                used.append(at)
                s.move_piece(e, frm, _finger(at, frm))
                e = s.look()
                if e.kind != Kind.EDIT_MODE or _green(s._frame, e, None, EDIT_SAVE):
                    break   # placed without overlap (Save or Finish later green)
                frm = at   # red footprint: the piece is still held there, on to the next spot
        return e

    def _spots(self, used: list[tuple[int, int]]) -> list[tuple[int, int]]:
        """Open grass in edit mode, away from the spots already used; the widest window that has any."""
        for win in EDIT_WINDOWS:
            spots = [p for p in colours.grass_spots(self.s._frame, win=win, ring=EDIT_RING) if edit_ground(*p)
                     and all(abs(p[0] - a) + abs(p[1] - b) > 160 for a, b in used)]
            if spots:
                return spots
        return []

    def _button(self, e, name: str) -> bool:
        return e.kind == Kind.EDIT_MODE and f"edit_{name}" in e.hits and _green(self.s._frame, e, name)

    def _discard(self, e) -> None:
        s = self.s
        if e.kind != Kind.EDIT_MODE:
            return
        s.tap(e, "cancel")
        d = s.look()
        if d.kind == Kind.EDIT_DISCARD:
            s.tap(d, "okay")
            d = s.look()
        self._close(d)

    def _close(self, d) -> None:
        if d.kind == Kind.EDITOR:
            self.s.tap(d, "close")

    def _event(self, th: int, i: int, what: str) -> bool:
        s = self.s
        s.store.add_event(s.sid, "layout", f"TH{th} link {i}: {what}", ts=s.clock())
        return False


def _finger(spot: tuple[int, int], frm: tuple[int, int]) -> tuple[int, int]:
    """Where the finger lets go for the piece to sit on `spot`: off it by the drop offset from the tray."""
    if frm != TRAY_FIRST:
        return spot
    return spot[0] - DROP_OFFSET[0], spot[1] - DROP_OFFSET[1]


def _green(frame, screen, action: str | None, box=None) -> bool:
    """The button (an action's place, or `box`) is green, not grey."""
    from .screens import Forbidden, target
    if box is None:
        try:
            box = target(screen, action, spend=True)
        except Forbidden:
            return False
    return colours.is_green(frame, box)
