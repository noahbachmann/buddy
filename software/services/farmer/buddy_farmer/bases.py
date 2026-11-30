"""Base layouts per Town Hall (#108): the bot picks and applies them, not Dev.

`bases.json` (in Git: public copy links only) holds, per TH, copy links in order of preference. A link sent as an
intent opens the game's copy dialog → home slot 3 (slot 1 is the active village) → Village Edit Mode, where what
the layout lacks or obstacles block lands in the inventory tray. A clean tray means the layout fits; with cards
left the edit is discarded (Cancel → "Cancel editing?" → Okay) and noted: obstacle rounds make room, the next
link is tried next time. Remove All / Move All are never tapped; slot 3 is the only slot written.
"""

import json
from pathlib import Path

import cv2
import numpy as np

from .layout import TRAY, TRAY_BLUE
from .screens import Kind

LINKS = Path(__file__).with_name("bases.json")


def links(th: int, path: Path = LINKS) -> list[str]:
    return list(json.loads(path.read_text()).get(str(th), []))


def tray_cards(frame: np.ndarray) -> bool:
    """Edit mode's tray holds cards (pieces left unplaced): card blue covers TRAY_BLUE of it."""
    hsv = cv2.cvtColor(TRAY.crop(frame), cv2.COLOR_BGR2HSV)
    h, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    return float(((h > 95) & (h < 115) & (sat > 120) & (val > 120)).mean()) >= TRAY_BLUE


class Bases:
    def __init__(self, session, path: Path = LINKS):
        self.s, self.path = session, path
        self.tried: dict[int, int] = {}   # TH → links tried this session

    def trial(self, th: int) -> bool | None:
        """Imports TH's next link into slot 3. True: nothing left in the tray (the layout fits; still in edit mode
        for the caller to save); False: cards left, discarded; None: no link, or the game didn't show the editor."""
        s = self.s
        ls = links(th, self.path)
        i = self.tried.get(th, 0)
        if i >= len(ls):
            return None
        self.tried[th] = i + 1
        v = s.look()
        if v.kind != Kind.VILLAGE:
            return None
        s.phone.open_link(ls[i])
        s.sleep(s.human.delay("result"))
        c = s.look()
        if c.kind != Kind.LAYOUT_COPY:
            s.store.add_event(s.sid, "layout", f"TH{th} link {i}: no copy dialog ({c.kind.value})", ts=s.clock())
            return None
        s.tap(c, "slot3")
        e = s.look()
        if e.kind == Kind.EDIT_NOTICE:
            s.sleep(s.human.delay("read"))
            s.tap(e, "okay")
            e = s.look()
        if e.kind != Kind.EDIT_MODE or s._frame is None:
            s.store.add_event(s.sid, "layout", f"TH{th} link {i}: no edit mode ({e.kind.value})", ts=s.clock())
            return None
        if not tray_cards(s._frame):
            s.store.add_event(s.sid, "layout", f"TH{th} link {i}: fits", ts=s.clock())
            return True
        s._save_frame(f"tray-th{th}")
        s.store.add_event(s.sid, "layout", f"TH{th} link {i}: pieces left in the tray, discarded", ts=s.clock())
        self.discard(e)
        return False

    def discard(self, e) -> None:
        s = self.s
        s.tap(e, "cancel")
        d = s.look()
        if d.kind == Kind.EDIT_DISCARD:
            s.tap(d, "okay")
            d = s.look()
        if d.kind == Kind.EDITOR:
            s.tap(d, "close")
