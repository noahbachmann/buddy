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
4. **Back to the view**: Confirm zooms in and pans to the piece; pinch and drag until the village matches its
   reference (`village_ref`) where it lies at a game start.

Walls and the lab come later (walls are at the TH's cap until TH8, the lab is maxed at TH7). New pieces (walls,
traps, the Hero Banner) are Dev's layout: never placed here. Prices: the planner reserves the game data's price; a
sale (seen: 50 % off) only leaves more.
"""

import json
import os
from dataclasses import dataclass
from pathlib import Path

from .gamedata import GameData
from .inventory import Inventory, from_export
from .layout import MARKS, NUMBERS, row_mark
from .hub import UNKNOWN
from .planner import Plan, Step, plan
from .screens import Kind, Screen, actions
from .session import HOLD, End

SCROLLS_SETTINGS = 8      # More Settings: Data Export sits ~4 strokes down
SCROLLS_BUILDERS = 5
CLIP_MAX_AGE_S = 300      # the export's own timestamp vs now
CENTRE_TOL = 24           # px off the reference that still counts as centred (full size)
MAX_STEPS = 8             # builder steps tried in one round (started or skipped)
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
        moved = False
        for _ in range(MAX_STEPS):
            have = s._hud()
            free = self._free_builders()
            if free is None or len(have) < 3:
                s.store.add_event(s.sid, "upgrade", "HUD unread: round ends", ts=s.clock())
                break
            p = plan(inv, self.cfg.gamedata, have, free, lab_free=False, th_yes=inv.th + 1 <= self.cfg.th_yes,
                     skip=frozenset(self._skip))
            self.plan = p
            if not p.builder:
                break
            step = p.builder[0]
            s.log(f"upgrades: {free} free, next {step}; waiting { {r: str(x) for r, x in p.waiting.items()} }"
                  + (f", to place {p.place}" if p.place else ""))
            moved = True
            got = self.start(step)
            if got == STARTED:
                inv.started(step.item, step.to - 1)
            elif got == STOP:
                break
        if moved:
            self.recentre()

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
        """Pinch out, then drag the village back to where it lies at a game start (Confirm panned to the piece).
        A drag only on the plain village screen: with a building selected it would move the building."""
        s = self.s
        ref = MARKS["village_ref"]
        for _ in range(5):
            v = s.look()
            if v.kind != Kind.VILLAGE:
                return
            hit = s.tpl.match("village_ref", s._frame) if s._frame is not None else None
            if hit is None or hit.score < ref.threshold:
                s.pinch(v)
                continue
            dx, dy = ref.box.x - hit.box.x, ref.box.y - hit.box.y
            if abs(dx) <= CENTRE_TOL and abs(dy) <= CENTRE_TOL:
                return
            s.drag(v, dx, dy)
        s.store.add_event(s.sid, "recentre", "village not back at its place", ts=s.clock())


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
