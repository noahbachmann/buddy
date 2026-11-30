"""Spending the loot (#105): the village read from the game, the planner's steps started in the builder menu.

A round (at session start, then while a builder is free, at most every `every_s`):

1. **Inventory**: profile (the Town Hall icon) → Settings → More Settings → scroll to Data Export → Copy; the
   clipboard read over adb. Its `timestamp` must be now (a stale clip is someone else's copy). Saved to
   `village.json` (host only: it holds the player tag).
2. **Plan** (`planner.plan`) with the HUD's loot and free builders; the Town Hall only up to Dev's yes (`th_yes`).
   The first step is tried, then the plan is made again (loot, builders and the started piece changed).
3. **Builder steps**: the builder menu → the item's row (scrolled to, by its name's template) → the upgrade window
   → the resource Confirm, only when the window's coin is the step's resource. Started = the HUD's free builders
   dropped by one. A row that opens something else (Upgrade Locked) is closed and left out of this session's plans.
4. **Back to the view**: opening a row zooms in and pans to the piece, and a pinch from there ends further out
   than the game's start view: the game is closed and opened again (its start view is the session's view).

Walls and the lab come later (walls are at the TH's cap until TH8, the lab is maxed at TH7). New pieces (walls,
traps, the Hero Banner) are Dev's layout: never placed here. Prices: the planner reserves the game data's price; a
sale (seen: 50 % off) only leaves more.
"""

import json
import math
import os

import cv2
from dataclasses import dataclass
from pathlib import Path

from .gamedata import GameData
from .inventory import Inventory, from_export
from .layout import BASE_CENTRE, GHOST_BELOW, MARKS, NEW_NAME_DY, NUMBERS, on_playfield, row_mark
from .hub import UNKNOWN
from .planner import Plan, Step, plan
from .screens import Kind, Screen, actions
from .session import HOLD, End

SCROLLS_SETTINGS = 8      # More Settings: Data Export sits ~4 strokes down
SCROLLS_BUILDERS = 5
CLIP_MAX_AGE_S = 300      # the export's own timestamp vs now
MAX_STEPS = 8             # builder steps tried in one round (started or skipped)
MAX_WALL_LEVELS = 8       # wall levels raised per round
MAX_NEW = 60              # new pieces placed in one round (50 walls at TH7 → 8)
FIRST = ("Laboratory", "Town Hall")   # before new pieces (Dev, #108)
STARTED, SKIPPED, STOP = "started", "skipped", "stop"


@dataclass
class UpgradeConfig:
    gamedata: GameData
    village_file: Path
    th_yes: int = 0           # the highest Town Hall Dev said yes to
    every_s: float = 900      # a round at most this often


class Upgrades:
    def __init__(self, session, cfg: UpgradeConfig):
        self.s, self.cfg = session, cfg
        self._next = 0.0
        self._skip: set[str] = set()   # items whose row opened something else (locked): not again this session
        self.plan: Plan | None = None
        self.layout_due = False
        self.bases = None             # `bases.Bases` (#108)
        self._no_new = False       # new pieces stand where the game put them: the TH's layout moves them

    def due(self, builders: tuple[int, int] | None) -> bool:
        """The first round of a session always (the inventory is read), later ones while a builder is free."""
        if self.s.clock() < self._next:
            return False
        return self.plan is None or (builders is not None and builders[0] > 0)

    def run(self) -> None:
        """Plan, start the first step, plan again (loot, builders and the started piece changed), until nothing
        starts. An item the game refuses (locked) is left out of the next plan."""
        s = self.s
        self._next = s.clock() + self.cfg.every_s
        inv = self.inventory()
        if inv is None:
            return
        moved = bought = False
        p = None
        for _ in range(MAX_STEPS):
            have = s._hud()
            free = self._free_builders()
            if free is None or len(have) < 3:
                s.store.add_event(s.sid, "upgrade", "HUD unread: round ends", ts=s.clock())
                break
            p = plan(inv, self.cfg.gamedata, have, free, lab_free=False, th_yes=inv.th + 1 <= self.cfg.th_yes,
                     skip=frozenset(self._skip))
            self.plan = p
            step = p.builder[0] if p.builder else None
            if not bought and p.place and not self._no_new and (step is None or step.item.name not in FIRST):
                bought = True   # new pieces come right after the Laboratory and the Town Hall (Dev, #108)
                moved = self.buy_new() > 0 or moved
                continue
            if step is None:
                break
            s.log(f"upgrades: {free} free, next {step}; waiting { {r: str(x) for r, x in p.waiting.items()} }"
                  + (f", to place {p.place}" if p.place else ""))
            moved = True
            got = self.start(step)
            if got == STARTED:
                inv.started(step.item, step.to - 1)
            elif got == STOP:
                break
        # rule 2: the excess into walls, a level at a time (instant: one free builder is enough)
        for _ in range(MAX_WALL_LEVELS):
            have, free = s._hud(), self._free_builders()
            if free is None or free < 1 or len(have) < 3:
                break
            p = plan(inv, self.cfg.gamedata, have, free, lab_free=False, th_yes=inv.th + 1 <= self.cfg.th_yes,
                     skip=frozenset(self._skip))
            if not p.walls:
                break
            to = p.walls[0].to
            n = sum(1 for w in p.walls if w.to == to)
            got = self.walls(to - 1, n)
            if not got:
                break
            moved = True
            inv.raised(p.walls[0].item, to - 1, got)
        if self.bases is not None and self.bases.due(inv.th):   # the TH's layout, once per TH (#108)
            if moved:
                self.recentre()
                moved = False
            self.bases.apply(inv.th)
        if moved:
            self.recentre()

    # --- walls ---

    def walls(self, level: int, n: int) -> int:
        """n walls at `level` one up at once: the builder menu's wall row selects one (the lowest level), Upgrade
        More, +10/+1 until n are selected, Upgrade, "Upgrade Walls" → Okay. Returns how many went up (0: none)."""
        s = self.s
        v = s.look()
        if v.kind != Kind.VILLAGE or n < 1:
            return 0
        s.tap(v, "builders")
        m = s.look()
        if m.kind != Kind.BUILDER_MENU:
            self._back(m)
            return 0
        for _ in range(SCROLLS_BUILDERS):
            if self._wall_row(m) is not None:
                break
            s.scroll(m)
            m = s.look()
        if self._wall_row(m) is None:
            self._back(m)
            return 0
        s.tap(m, "row_wall", spend=True)
        b = s.look()
        if b.kind != Kind.WALL_BAR:
            s._save_frame("walls")
            self._back(b)
            return 0
        s.tap(b, "more")
        w = s.look()
        if w.kind != Kind.WALL_MULTI:
            s._save_frame("walls")
            self._back(w)
            return 0
        for action, k in (("add10", (n - 1) // 10), ("add1", (n - 1) % 10)):   # one is selected already
            for _ in range(k):
                s.tap(w, action, wait="tap")
        w = s.look()
        if w.kind != Kind.WALL_MULTI:
            self._back(w)
            return 0
        s.sleep(s.human.delay("read"))
        s.tap(w, "upgrade", spend=True)
        c = s.look()
        if c.kind != Kind.WALL_CONFIRM:   # not enough loot asks for gems, or anything else: never answered
            s._save_frame("walls")
            s._hold(UNKNOWN, f"after the walls' Upgrade: {c.kind.value}")
            raise End(HOLD, "walls")
        s.tap(c, "okay", spend=True)
        after = s.look()
        s.store.add_event(s.sid, "walls", f"{n} from level {level} to {level + 1}", ts=s.clock())
        s.log(f"walls: {n} from level {level} to {level + 1}")
        self._back(after)
        return n

    def _wall_row(self, m: Screen):
        """The "Wall x N" upgrade row, not the "Wall x N / New" one (new walls to place)."""
        h = m.hits.get("row_wall")
        if h is None:
            return None
        news = self.s.tpl.find_all("row_new", self.s._frame) if self.s._frame is not None else []
        if any(abs(n.box.center[1] - NEW_NAME_DY - h.box.center[1]) < 20 for n in news):
            return None
        return h

    # --- new pieces ---

    def buy_new(self, limit: int = MAX_NEW) -> int:
        """New pieces the Town Hall allows, from the builder menu's "New" rows (never the Builder's Hut: gems):
        the game puts a ghost on a free spot, ✓ when it's green. Where they stand is the layout's job later."""
        s = self.s
        n = 0
        while n < limit:
            v = s.look()
            if v.kind != Kind.VILLAGE:
                break
            s.tap(v, "builders")
            m = s.look()
            if m.kind != Kind.BUILDER_MENU:
                self._back(m)
                break
            at = None
            for _ in range(SCROLLS_BUILDERS):
                at = self._new_row(m)
                if at is not None:
                    break
                s.scroll(m)
                m = s.look()
            if at is None:
                self._no_new = True   # none to buy (the planner counts event traps the shop doesn't sell)
                self._back(m)
                break
            s.tap(m, "new", at=at, spend=True)
            g = s.look()
            if g.kind != Kind.PLACE:
                s._save_frame("new")
                s.store.add_event(s.sid, "new_skip", f"the row opened {g.kind.value}", ts=s.clock())
                self._back(g)
                break
            g = self._free_spot(g)
            if "place_ok" not in g.hits or not _green(s._frame, g.hits["place_ok"].box):
                # no free spot even after dragging (grey ✓, 0.76 on the green template)
                s.tap(g, "cancel")
                s.store.add_event(s.sid, "new_skip", "no free spot", ts=s.clock())
                self._back(s.look())
                break
            s.sleep(s.human.delay("tap"))
            s.tap(g, "ok", spend=True)
            after = s.look()
            if after.kind not in (Kind.VILLAGE, Kind.BUILDING):
                s._save_frame("new")
                s._hold(UNKNOWN, f"after placing a new piece: {after.kind.value}")
                raise End(HOLD, "new piece")
            n += 1
            self._back(after)
        if n:
            s.store.add_event(s.sid, "new", f"{n} new pieces placed", ts=s.clock())
            s.log(f"new pieces: {n} placed")
            self.layout_due = True
        return n

    def _free_spot(self, g: Screen, tries: int = 4) -> Screen:
        """A ghost on a blocked spot (grey ✓) dragged to open grass near the base until its ✓ turns green."""
        s = self.s
        tried: list[tuple[int, int]] = []
        for _ in range(tries):
            if g.kind != Kind.PLACE or "place_cancel" not in g.hits:
                return g
            if "place_ok" in g.hits and _green(s._frame, g.hits["place_ok"].box):
                return g
            spots = [p for p in grass_spots(s._frame) if all(abs(p[0] - a) + abs(p[1] - b) > 120 for a, b in tried)]
            if not spots:
                return g
            to = spots[0]
            tried.append(to)
            c = g.hits["place_cancel"].box
            s.move_ghost(g, (c.x + GHOST_BELOW[0], c.y + GHOST_BELOW[1]), to)
            g = s.look()
        return g

    def _new_row(self, m: Screen) -> tuple[int, int] | None:
        """The first "New" row that isn't the Builder's Hut's, from the frame `m` was read from."""
        s = self.s
        hut = m.hits.get("new_builders_hut")
        for h in sorted(s.tpl.find_all("row_new", s._frame), key=lambda h: h.box.y):
            c = h.box.center
            if hut is not None and abs(hut.box.center[1] + NEW_NAME_DY - c[1]) < 20:
                continue
            return c
        return None

    # --- the inventory ---

    def inventory(self) -> Inventory | None:
        s = self.s
        text = self.export()
        if not text:
            return None
        try:
            data = json.loads(text)
            ts = float(data["timestamp"])
        except (ValueError, KeyError, TypeError):
            s.store.add_event(s.sid, "export", "clipboard isn't the export", ts=s.clock())
            return None
        if abs(s.clock() - ts) > CLIP_MAX_AGE_S:
            s.store.add_event(s.sid, "export", f"stale: {s.clock() - ts:.0f} s old", ts=s.clock())
            return None
        _save_private(self.cfg.village_file, text)
        inv = from_export(data, self.cfg.gamedata)
        if inv.unknown:
            s.store.add_event(s.sid, "export", f"{len(inv.unknown)} unknown ids (newer game?)", ts=s.clock())
        s.store.add_event(s.sid, "export", f"TH{inv.th}, {len(inv.running())} running", ts=s.clock())
        return inv

    def export(self) -> str:
        """Profile → Settings → More Settings → Data Export's Copy → the clipboard; back to the village."""
        s = self.s
        v = s.look()
        if v.kind != Kind.VILLAGE:
            return ""
        s.tap(v, "profile")
        w = s.look()
        for kind, action in ((Kind.PROFILE, "settings"), (Kind.SETTINGS, "more")):
            if w.kind == kind:   # the window may open on the tab it was left on
                s.tap(w, action)
                w = s.look()
        text = ""
        if w.kind == Kind.MORE_SETTINGS:
            for _ in range(SCROLLS_SETTINGS):
                if "export_row" in w.hits:
                    break
                s.scroll(w)
                w = s.look()
            if "export_row" in w.hits:
                s.tap(w, "copy")
                text = s.phone.clipboard()
        self._back(w)
        if not text:
            s.store.add_event(s.sid, "export", f"no export (ended on {w.kind.value})", ts=s.clock())
        return text

    # --- the builder menu ---

    def start(self, step: Step) -> str:
        """One step through the builder menu: STARTED, SKIPPED (the item is left out of this session's plans) or
        STOP (the screen or the builders aren't what the round needs)."""
        s = self.s
        v = s.look()
        free = self._free_builders()
        if v.kind != Kind.VILLAGE or free is None or free < 1:
            return STOP
        s.tap(v, "builders")
        m = s.look()
        if m.kind != Kind.BUILDER_MENU:
            self._back(m)
            return STOP
        row = row_mark(step.item.name)
        if row not in MARKS or row not in s.tpl.known():
            return self._skipped(step, m, "no row template")
        for _ in range(SCROLLS_BUILDERS):
            if row in m.hits:
                break
            s.scroll(m)
            m = s.look()
        if row not in m.hits:
            return self._skipped(step, m, "row not found")
        s.tap(m, row, spend=True)
        w = s.look()
        if w.kind != Kind.UPGRADE:   # Upgrade Locked (TH8 before its walls), or a hero's own window
            s._save_frame("upgrade")
            return self._skipped(step, w, f"opened {w.kind.value}")
        coin = f"coin_{step.resource}"
        if coin not in w.hits:
            return self._skipped(step, w, f"no {step.resource} price")
        s.sleep(s.human.delay("read"))
        s.tap(w, "confirm", spend=True)
        after = s.look()
        if after.kind == Kind.TH_WARNING and step.item.name == "Town Hall":
            # "Before you upgrade...": the game recommends heroes first; Dev said yes to this TH (th_yes)
            s.sleep(s.human.delay("read"))
            s.tap(after, "continue", spend=True)
            after = s.look()
        if after.kind not in (Kind.BUILDER_MENU, Kind.VILLAGE):
            # not enough loot asks for gems, or anything else: never answered here
            s._save_frame("confirm")
            s._hold(UNKNOWN, f"after Confirm on {step.item.name}: {after.kind.value}")
            raise End(HOLD, "upgrade")
        self._back(after)
        now_free = self._free_builders()
        ok = now_free is not None and now_free < free
        s.store.add_event(s.sid, "upgrade" if ok else "upgrade_unsure",
                          f"{step.item.name} → {step.to}, {step.cost:,} {step.resource} (data price)", ts=s.clock())
        s.log(f"upgrade {'started' if ok else 'unconfirmed'}: {step}")
        return STARTED if ok else STOP

    def _skipped(self, step: Step, screen: Screen, why: str) -> str:
        s = self.s
        self._skip.add(step.item.name)
        s.store.add_event(s.sid, "upgrade_skip", f"{step.item.name}: {why}", ts=s.clock())
        self._back(screen)
        return SKIPPED

    def _back(self, screen: Screen) -> None:
        """Closes menus and windows back to the village (a few steps at most)."""
        s = self.s
        for _ in range(4):
            if screen.kind == Kind.VILLAGE:
                return
            act = "grass" if screen.kind == Kind.BUILDING else "close"
            if act not in actions(screen):
                return   # the session's step deals with it
            s.sleep(s.human.delay("tap"))
            s.tap(screen, act)
            screen = s.look()

    def _free_builders(self) -> int | None:
        s = self.s
        a = s.reader.read_ratio(s.phone.frame(), NUMBERS["builders"])
        s.sleep(0.3)
        b = s.reader.read_ratio(s.phone.frame(), NUMBERS["builders"])
        return a[0] if a is not None and a == b else None

    # --- the view ---

    def recentre(self) -> None:
        """Opening a row zoomed in and panned to the piece: the game is reopened, its start view comes back."""
        self.s.reopen()


def grass_spots(frame, step: int = 40, win: int = 44, ring: tuple[int, int] = (420, 900)) -> list[tuple[int, int]]:
    """Plain grass on the playfield (full px), a ring around the base, nearest first: where a ghost may go."""
    k = frame.shape[1] / 2280
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    g = (hsv[..., 0] > 30) & (hsv[..., 0] < 50) & (hsv[..., 1] > 90) & (hsv[..., 2] > 140)
    out = []
    for y in range(40, 1040, step):
        for x in range(280, 2020, step):
            d = math.hypot(x - BASE_CENTRE[0], (y - BASE_CENTRE[1]) * 1.6)   # the map's diamond is flat
            if not (ring[0] <= d <= ring[1]) or not on_playfield(x, y):
                continue
            x0, y0, w = int((x - win / 2) * k), int((y - win / 2) * k), max(1, int(win * k))
            cell = g[max(0, y0):y0 + w, max(0, x0):x0 + w]
            if cell.size and cell.mean() > 0.97:
                out.append((d, x, y))
    return [(x, y) for _, x, y in sorted(out)]


def _green(frame, box) -> bool:
    """The ✓ is the green one (a blocked spot's ✓ is grey with the same shape)."""
    if frame is None:
        return False
    hsv = cv2.cvtColor(box.crop(frame), cv2.COLOR_BGR2HSV)
    return float(((hsv[..., 0] > 35) & (hsv[..., 0] < 85) & (hsv[..., 1] > 100)).mean()) > 0.3


def _save_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def load_gamedata(root: Path) -> GameData | None:
    try:
        return GameData.newest(root)
    except (FileNotFoundError, OSError):
        return None
