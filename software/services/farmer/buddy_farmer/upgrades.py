"""Spending the loot (#105, #108): the round's order. The flows live in their own modules.

A round (at session start, then while a builder is free, at most every `every_s`; the obstacles went before it,
`village.clean()`):

1. **Inventory** from the game (`export`): at the session's first round; later ones reuse it (kept current by our
   own steps) until a running upgrade finishes or an hour has passed.
2. **Layout** (`bases`): the TH's, once per TH and again after pieces were placed since; before any spending (Dev,
   2026-12-02: obstacles, layout, walls, then a new piece).
3. **Plan** (`planner.plan`) with the HUD's loot and free builders; the Town Hall only up to Dev's yes (`th_yes`).
   The lab's step goes first (`lab.start`, while the HUD's lab counter reads 1/1: research competes with builders
   for elixir, Dev's rule 1). Then the first builder step is tried (`builder.start`), then the plan is made again
   (loot, builders, the started piece).
   New pieces (`pieces.buy`) come right after the Laboratory and the Town Hall (Dev, #108).
4. **Walls** (`walls.raise_level`): the excess, a level at a time, before the builder steps after the Laboratory/TH
   and the new walls take the last free builder (instant, but one must be free).
5. **Back to the view**: opening a builder row zooms in and pans to the piece, and a pinch from there ends further
   out than the game's start view: the game is closed and opened again (its start view is the session's view).

Prices: the planner reserves the game data's price; a sale (seen: 50 % off) only leaves more.
"""

from dataclasses import dataclass
from pathlib import Path

from . import builder, export, lab, pieces, walls
from .gamedata import GameData
from .inventory import Inventory
from .planner import Plan, plan
from .questions import Question

MAX_STEPS = 8             # builder steps tried in one round (started or skipped)
MAX_RESEARCH = 3          # lab steps tried in one round (one starts; skipped ones make way for the next)
MAX_WALL_LEVELS = 8       # wall levels raised per round
MAX_NEW = 60              # new pieces placed in one round (50 walls at TH7 → 8)
EXPORT_MAX_AGE_S = 3600   # the export read again at least this often
FIRST = ("Laboratory", "Town Hall")   # before new pieces (Dev, #108)


@dataclass
class UpgradeConfig:
    gamedata: GameData
    village_file: Path
    th_yes: int = 0           # the highest Town Hall Dev said yes to (`BUDDY_FARMER_TH_YES`)
    th_question: Question | None = None   # Dev's yes on Telegram (`questions.TOWN_HALL`); None: never asked
    every_s: float = 900      # a round at most this often


class Upgrades:
    def __init__(self, session, cfg: UpgradeConfig, bases=None):
        self.s, self.cfg, self.bases = session, cfg, bases
        self._next = 0.0
        self._skip: set[str] = set()   # items whose row opened something else (locked): not again this session
        self._no_new = False           # no "New" row left to buy this session
        self._no_new_walls = False     # no new walls left to place this session
        self.plan: Plan | None = None
        self.inv: Inventory | None = None   # kept current by our own steps between exports
        self._inv_at = 0.0
        self._raised = False

    def due(self, builders: tuple[int, int] | None, lab: tuple[int, int] | None = None) -> bool:
        """The first round of a session always (the inventory is read), later ones while a builder or the lab is
        free."""
        if self.s.clock() < self._next:
            return False
        return (self.plan is None or (builders is not None and builders[0] > 0)
                or (lab is not None and lab[0] > 0))

    def run(self) -> None:
        s = self.s
        self._next = s.clock() + self.cfg.every_s
        inv = self._inventory()
        if inv is None:
            return
        if self.bases is not None and self.bases.due(inv.th):
            self.bases.apply(inv.th)   # the export left the village in front: the copy link needs it
        self._raised = False   # the excess into walls this round: before the steps if a builder was free
        moved = self._research(inv)
        moved = self._steps(inv) or moved
        if not self._raised:
            moved = self._walls(inv) or moved
        self._ask_th()
        if moved:
            s.reopen()

    def th_yes(self) -> int:
        return max(self.cfg.th_yes, self.cfg.th_question.yes() if self.cfg.th_question else 0)

    def _ask_th(self) -> None:
        """Rule 3: rule 1 is done for this TH → Dev is asked about the next one (Upgrade / Not now; a yes counts
        like `BUDDY_FARMER_TH_YES`)."""
        step, q, s = self.plan.th_question if self.plan else None, self.cfg.th_question, self.s
        if step is None or q is None or not q.may_ask(step.to, s.clock()):
            return
        q.asked(step.to, s.hub.ask_th(step.to, step.cost, step.resource, step.seconds), s.clock())
        s.store.add_event(s.sid, "th_asked", f"Town Hall {step.to}: {step.cost:,} {step.resource}", ts=s.clock())

    def _inventory(self) -> Inventory | None:
        """The export at a session's first round; later only when a running upgrade has finished since (its level
        changed) or the copy is old (Dev may have played): our own steps keep it current meanwhile."""
        s, inv = self.s, self.inv
        if inv is not None:
            gone = s.clock() - self._inv_at
            if gone < EXPORT_MAX_AGE_S and not any(p.timer is not None and p.timer <= gone for p in inv.running()):
                return inv
        inv = export.read(s, self.cfg.gamedata, self.cfg.village_file)
        if inv is not None:
            self.inv, self._inv_at = inv, s.clock()
        return inv

    def _plan(self, inv: Inventory) -> Plan | None:
        s = self.s
        have, free = s._hud(), s.free_builders()
        if free is None or len(have) < 3:
            s._save_frame("hud")   # 12-01 18:26: unread after the walls left a zoomed view; what was in front?
            s.store.add_event(s.sid, "upgrade", "HUD unread: round ends", ts=s.clock())
            return None
        self.plan = plan(inv, self.cfg.gamedata, have, free, lab_free=s.lab_free() == 1,
                         th_yes=inv.th + 1 <= self.th_yes(),
                         skip=frozenset(self._skip))
        self._free = free
        return self.plan

    def _research(self, inv: Inventory) -> bool:
        """The lab's step (the plan has one only while the HUD reads the lab free); True if a menu was opened."""
        moved = False
        for _ in range(MAX_RESEARCH):
            p = self._plan(inv)
            if p is None or p.lab is None:
                break
            moved = True
            got = lab.start(self.s, p.lab, self._skip)
            if got == builder.STARTED:
                inv.started(p.lab.item, p.lab.to - 1)
            if got != builder.SKIPPED:
                break
        return moved

    def _steps(self, inv: Inventory) -> bool:
        """Builder steps in the planner's order, new pieces after the Laboratory and the Town Hall."""
        s = self.s
        moved = bought = False
        walled = self._no_new_walls   # new walls placed this round (or none left this session)
        for _ in range(MAX_STEPS):
            p = self._plan(inv)
            if p is None:
                break
            step = p.builder[0] if p.builder else None
            # a Laboratory/TH step that didn't start this session (no row template, …) still comes first: new pieces
            # would take its builder (Dev, 2026-12-01)
            first_waits = bool(self._skip & set(FIRST)) or (step is not None and step.item.name in FIRST)
            # new walls right after the Laboratory, before anything else: free and the layout needs them (Dev,
            # 2026-12-01). Instant, but the ✓ still needs a free builder ("All builders are busy!", seen 12-01)
            lab_now = step is not None and step.item.name in FIRST
            if not walled and p.place.get("Wall") and not lab_now and self._free > 0:
                walled = True
                n, left = pieces.buy(s, MAX_NEW, walls=p.place["Wall"])
                self._no_new_walls = not left
                moved = moved or n > 0
                continue
            # walls take a free builder only for a moment: the excess goes in before a piece or a step takes the last one, else
            # full storages wait for an idle builder that rarely comes (rule 2; seen 12-01: 0/4 for hours, 5.4M gold)
            if not self._raised and not lab_now and p.walls and self._free > 0:
                self._raised = True
                moved = self._walls(inv) or moved
                continue
            if not bought and not first_waits and p.place and not self._no_new and self._free > 0:   # a piece builds
                bought = True
                n, left = pieces.buy(s, MAX_NEW)
                self._no_new = not left
                moved = moved or n > 0
                continue
            if step is None:
                break
            s.log(f"upgrades: {self._free} free, next {step}; waiting { {r: str(x) for r, x in p.waiting.items()} }"
                  + (f", to place {p.place}" if p.place else ""))
            moved = True
            got = builder.start(s, step, self._skip)
            if got == builder.STARTED:
                inv.started(step.item, step.to - 1)
            elif got == builder.STOP:
                break
        return moved

    def _walls(self, inv: Inventory) -> bool:
        """Rule 2: the excess into walls, a level at a time (one free builder is enough)."""
        moved = False
        for _ in range(MAX_WALL_LEVELS):
            p = self._plan(inv)
            if p is None or self._free < 1 or not p.walls:
                break
            first = p.walls[0]
            n = sum(1 for w in p.walls if w.to == first.to and w.resource == first.resource)
            item = first.item
            costs = {item.level(lv + 1).cost for lv in inv.levels(item.kind, item.name) if lv < len(item.levels)}
            got = walls.raise_level(self.s, first.to - 1, n, first.resource, first.cost, costs)
            if not got:
                break
            moved = True
            inv.raised(first.item, first.to - 1, got)
        return moved


def load_gamedata(root: Path) -> GameData | None:
    try:
        return GameData.newest(root)
    except (FileNotFoundError, OSError):
        return None
