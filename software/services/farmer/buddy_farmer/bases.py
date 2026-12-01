"""Base layouts per Town Hall (#108, #111): the bot picks and applies them, not Dev. From TH8 they are organized
upgrade layouts (Dev, 2026-12-01): walls in blocks, buildings grouped by kind, attacks don't matter.

`bases.json` (in Git: public copy links only) holds, per TH, copy links in order of preference. A link sent as an
intent opens the game's copy dialog → a home slot that isn't active (2 or 3, alternating; slot 1 was Dev's) →
Village Edit Mode. What the layout lacks lands in the inventory tray. Decorations may stay there; buildings may not:
the game's button reads "Finish later" while one is left and "Save" once all are placed (walked 2026-11-30: the
TH7 link predates the Hero Hall). So tray cards (buildings first) are dragged onto open grass until "Save" shows,
a grey button (overlap) moves the piece on to the next spot. Save → the editor → Set as active → closed.

Applied once per TH (`<data>/bases-state.json`: TH, slot, link). Remove All / Move All are never tapped.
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


def links(th: int, path: Path = LINKS) -> list[str]:
    return list(json.loads(path.read_text()).get(str(th), []))


class Bases:
    def __init__(self, session, state: Path, path: Path = LINKS):
        self.s, self.state_file, self.path = session, state, path
        self.tried: dict[int, int] = {}   # TH → links tried this session

    def state(self) -> dict:
        try:
            return json.loads(self.state_file.read_text())
        except (OSError, ValueError):
            return {}

    def due(self, th: int) -> bool:
        return th >= 7 and self.state().get("th") != th and self.tried.get(th, 0) < len(links(th, self.path))

    def apply(self, th: int) -> bool:
        """TH's next link into the inactive slot, its buildings placed, saved and set active. True when active."""
        s = self.s
        ls = links(th, self.path)
        i = self.tried.get(th, 0)
        if i >= len(ls):
            return False
        self.tried[th] = i + 1
        slot = 2 if self.state().get("slot") == 3 else 3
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
                spots = [p for p in colours.grass_spots(s._frame, ring=EDIT_RING) if edit_ground(*p)
                         and all(abs(p[0] - a) + abs(p[1] - b) > 160 for a, b in used)]
                if not spots:
                    return e
                at = spots[0]
                used.append(at)
                s.move_piece(e, frm, at)
                e = s.look()
                if e.kind != Kind.EDIT_MODE or _green(s._frame, e, None, EDIT_SAVE):
                    break   # placed without overlap (Save or Finish later green)
                frm = at   # red footprint: the piece is still held there, on to the next spot
        return e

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


def _green(frame, screen, action: str | None, box=None) -> bool:
    """The button (an action's place, or `box`) is green, not grey."""
    from .screens import Forbidden, target
    if box is None:
        try:
            box = target(screen, action, spend=True)
        except Forbidden:
            return False
    return colours.is_green(frame, box)
