"""Spending the loot (#105, #108): the round's order. The flows live in their own modules.

A round (at session start, then while a builder is free, at most every `every_s`; the obstacles went before it,
`village.clean()`):

1. **Inventory**: the bot's model of the village (`inventory.json`), kept current by our own steps and the running
   upgrades' ends; the game's Data Export (`export`) only every ~3 days (Dev 12-18: a player opening Settings to copy
   it every session looks like a tool), earlier only when the model is off and the last one is ≥ a day old: the HUD's
   builders or lab say other than its running upgrades, or a piece went down it can't name.
2. **Layout** (`bases`): the TH's, once per TH and again after pieces were placed since; before any spending (Dev,
   2026-12-02: obstacles, layout, walls, then a new piece).
3. **Treasury** (`treasury`): read (and collected while the storages take a real share) when due. Then the
   **books** (`books`, once a session): each on the running upgrade it pays most on; a finished one frees a builder.
4. **Plan** (`planner.plan`) with the HUD's loot plus the Treasury's (Dev 2026-12-09) and the free builders; the Town Hall only up to Dev's yes (`th_yes`).
   The lab's step goes first (`lab.start`, while the HUD's lab counter reads 1/1: research competes with builders
   for elixir). Then the builders' list (Dev, #112): Laboratory, new walls, new storages, new buildings, heroes,
   storages, the rest; per free builder the first step it can pay, its loot reserved (too dear or not there → the
   next).
5. **Walls** (`walls.raise_level`): what the found steps leave, a level at a time (instant, but one builder must
   be free: before the steps take them).
6. **Steps**, in the list's order, the plan made again after each (loot, builders, the started piece): a
   Laboratory/TH step, the new walls, then the rest. A new piece (`pieces.buy` by its name) that didn't place is
   skipped for the session.
7. **The Treasury again** (Dev 2026-12-09: "upgrade walls, collect the treasury, keep upgrading"): only the storages
   pay, so walls take at most what they hold and a step they can't pay alone waits (`_short`); once spending made
   room, the Treasury is collected and the round goes on from 4. (`MAX_PASSES`, while a visit brings loot in).
8. **Back to the view**: opening a builder row zooms in and pans to the piece, and a pinch from there ends further
   out than the game's start view: the game is closed and opened again (its start view is the session's view).

Prices: the planner reserves the game data's price; a sale (seen: 50 % off) only leaves more.

Timing (#105): the planner gets where this session sits in the day (`timing`, from the stored day plan): long
steps wait for the day's last session, which starts them first.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from . import books, builder, export, lab, pieces, walls
from .dayplan import Plan as DayPlan
from .dayplan import plan_day
from .gamedata import GameData
from .inventory import END_SLACK, END_SLACK_S, Inventory, diff, from_model
from .pace import Pace
from .planner import NEW, Plan, Timing, plan
from .questions import Question
from .treasury import Treasury

MAX_STEPS = 8             # builder steps tried in one round (started or skipped)
MAX_RESEARCH = 3          # lab steps tried in one round (one starts; skipped ones make way for the next; a row
                          # without a template costs no tap and never counts: 12-16 → 12-17 three of them idled the lab)
MAX_WALL_LEVELS = 8       # wall levels raised per round
MAX_PASSES = 3            # spend, collect the Treasury, spend again (Dev 2026-12-09)
MAX_NEW = 60              # new walls placed in one round (50 at TH7 → 8)
EXPORT_EVERY_S = 3 * 86400   # the Data Export at most this often while the model holds (Dev 12-18), ±10 %
EXPORT_MAX_S = 7 * 86400     # … and up to this once exports keep finding the model right (#143: ×1.5 each)
EXPORT_GROW = 1.5
EXPORT_MIN_S = 86400         # never more often than this, the model off or not
DIFF_SHOWN = 8               # differences named in a `model_diff` event
FIRST = ("Laboratory", "Hero Hall", "Town Hall")   # before the new walls (Dev, #108, #112)
DAY_S = 24 * 3600


def timing(plan_file: Path | None, now: float, pace: float = 1.0) -> Timing | None:
    """Where `now` sits in today's stored day plan: the last session's start (None: this one is the last) and
    tomorrow's about (today's wake + a day: tomorrow's plan is drawn in the morning). No plan: None."""
    if plan_file is None:
        return None
    try:
        d = json.loads(plan_file.read_text()).get(plan_day(now).isoformat())
        p = DayPlan.from_json(d) if d else None
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None
    if p is None:
        return None
    later = [s.start for s in p.sessions if s.start > now]
    return Timing(now, max(later) if later else None, p.wake + DAY_S, pace)


@dataclass
class UpgradeConfig:
    gamedata: GameData
    village_file: Path
    th_yes: int = 0           # the highest Town Hall Dev said yes to (`BUDDY_FARMER_TH_YES`)
    th_question: Question | None = None   # Dev's yes on Telegram (`questions.TOWN_HALL`); None: never asked
    every_s: float = 900      # a round at most this often
    finishes_file: Path | None = None   # the running upgrades' ends, for the day plan (#117)
    plan_file: Path | None = None       # the stored day plans: the timing rule (#105); None: the list's order only
    pace_file: Path | None = None       # the game's times against the data's (`pace.Pace`); None: in memory
    model_file: Path | None = None      # the model between exports (`Inventory.to_json`); None: in memory
    gold_reserve: int = 0     # gold never spent: the searches' (scout/farm: `scout_gold_min`), so raids go on


class Upgrades:
    def __init__(self, session, cfg: UpgradeConfig, bases=None):
        self.s, self.cfg, self.bases = session, cfg, bases
        self.pace = Pace(cfg.pace_file)
        self._next = 0.0
        self._skip: set[str] = set()   # items whose row opened something else (locked): not again this session
        self._no_new = False           # no "New" row left to buy this session
        self._no_new_walls = False     # no new walls left to place this session
        self._new_later = False        # no unnamed "New" row fitted this round
        self.plan: Plan | None = None
        self.inv: Inventory | None = self._load()   # kept current by our own steps between exports
        self._drift_noted = False
        self._rows_done = False   # the builder menu's running rows looked at this session (#143)
        self._rows_off = ""       # … and their count isn't the model's
        self._raised = False
        self._have: dict[str, int] = {}     # the HUD's loot: what the storages pay now
        self._treasure: dict[str, int] = {}   # what the Treasury surely holds: planned with, collected before it pays
        self._short = False                 # a planned step the storages can't pay alone: waits for the Treasury
        self.treasury: Treasury | None = None
        self._treasury_th = 0
        self._books_done = False            # the books looked at this session (#106)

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
        self._check_rows()
        inv = self._inventory()
        if inv is None:
            return
        try:
            self._round(inv)
        finally:
            self._save()

    def _round(self, inv: Inventory) -> None:
        s = self.s
        if self.bases is not None and self.bases.due(inv.th):
            self.bases.apply(inv.th)   # the export left the village in front: the copy link needs it
        self._treasury(inv)
        moved = self._books(inv)   # a book frees a builder: before the passes plan with them
        for n in range(MAX_PASSES):
            if n:
                more, moved = self._collect(inv, moved)
                if not more:
                    break
            self._raised = False   # the excess into walls this pass: before the steps if a builder was free
            self._new_later = self._short = False
            moved = self._research(inv) or moved
            moved = self._steps(inv) or moved
            if not self._raised:
                moved = self._walls(inv) or moved
        self._ask_th()
        self._save_finishes(inv)
        if moved:   # #136: restarted only if the session goes on with work that needs the view
            s.reopen(lazy=True)

    def _books(self, inv: Inventory) -> bool:
        """Once a session: each book on the running upgrade it pays most on (`books.pick`, Dev 2026-12-10), unless
        the last look found none held. True if a menu was opened."""
        if self._books_done:
            return False
        self._books_done = True
        s, moved = self.s, False
        for u in books.pick(inv, self.cfg.gamedata, s.clock(), self.pace):
            if books.held_none(s.store, s.clock(), u.book):
                continue
            moved = True
            got = books.use(s, inv, u)
            if got == books.USED:
                inv.finished(u.piece)
            elif got == books.STOP:
                break
        return moved

    def _treasury(self, inv: Inventory) -> None:
        """The Treasury whenever the storages take a real share of it (`treasury`, Dev 12-07): spent below."""
        if self.treasury is None or self._treasury_th != inv.th:
            self.treasury, self._treasury_th = Treasury(self.s, self.cfg.gamedata.treasury(inv.th)), inv.th
        p = self._plan(inv)
        if p is None:
            return
        room = self._room(inv)
        if self.treasury.due(room):
            self.treasury.run(room)

    def _room(self, inv: Inventory) -> dict[str, int]:
        return {r: max(0, cap - self._have[r]) for r, cap in inv.caps().items() if r in self._have}

    def _collect(self, inv: Inventory, moved: bool) -> tuple[bool, bool]:
        """After a pass: the Treasury once spending made room for a real share of it (`treasury.due`). (loot came
        in: the round spends again, the view still moved). A builder row left the view zoomed in: the game is
        reopened first."""
        if self.treasury is None or not any(self._treasure.values()):
            return False, moved
        if moved:
            self.s.reopen()
        if self._plan(inv) is None or not self.treasury.due(self._room(inv)):
            return False, False
        self.treasury.run(self._room(inv))
        return bool(self.treasury.gained), False

    def _pays(self, step) -> bool:
        """The storages alone pay `step` now (the gold reserve kept); False: it waits for the Treasury."""
        if not step.resource or not step.cost:
            return True
        reserve = self.cfg.gold_reserve if step.resource == "gold" else 0
        if self._have.get(step.resource, 0) - reserve >= step.cost:
            return True
        if not self._short:
            self._short = True
            self.s.store.add_event(self.s.sid, "upgrade_wait", f"{step.item.name} → {step.to}: {step.cost:,} "
                                   f"{step.resource} with the Treasury's", ts=self.s.clock())
        return False

    def _save_finishes(self, inv: Inventory) -> None:
        """The running upgrades' ends for `day`: the next session moves to the first (#117)."""
        path = self.cfg.finishes_file
        if path is None:
            return
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps([[round(t), name] for t, name in inv.finishes()]))
        tmp.replace(path)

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
        """The model, its finished upgrades settled; the Data Export instead when it's due (`_export_why`). An
        export that fails leaves the model as it was (none yet: no round)."""
        s, inv = self.s, self.inv
        now = s.clock()
        if inv is not None:
            inv.settle(now)
        why = self._export_why(inv, now)
        if why is None:
            return inv
        got = export.read(s, self.cfg.gamedata, self.cfg.village_file, why)
        if got is None:
            return inv
        got.exported, got.gap = now, self._gap(inv, got, now)
        got.due = now + got.gap * s.human.rng.uniform(0.9, 1.1)
        self.inv, self._drift_noted = got, False
        self._save()
        return got

    def _check_rows(self) -> None:
        """Once a session, while the model has builders' upgrades running (#143): the builder menu's running rows
        against them. Another count marks the model off (`_drift`); an end off by more than the reading's unit,
        10 min and 5 % of the time left is set to the shown one (`model_fix`): rows and pieces both soonest first."""
        s, inv = self.s, self.inv
        if self._rows_done or inv is None:
            return
        now = s.clock()
        inv.settle(now)
        order = books.running(inv)
        if not order:
            return
        self._rows_done = True
        got = builder.open_row(s, lambda m: m)   # the running rows sit on top: the first view
        if got is None:
            return
        rows = builder.running_rows(s)
        if rows is None:
            s.store.add_event(s.sid, "model_rows", f"no header: ? running rows ({s._save_frame('run-rows')})",
                              ts=now)
        elif len(rows) != len(order):
            self._rows_off = f"menu {len(rows)} running, model {len(order)}"
        else:
            fixes = []
            for p, r in zip(order, rows):
                end = inv.end_of(p)
                if r.seconds is None:
                    continue
                shown = now + r.seconds + r.unit / 2   # the game shows the time cut to its last unit ⚠️ or rounded
                if end is None or abs(end - shown) > max(END_SLACK_S, END_SLACK * r.seconds, r.unit):
                    fixes.append(f"{p.item.name} {p.level}: {(shown - now) / 3600:.1f} h left, model "
                                 + ("?" if end is None else f"{(end - now) / 3600:.1f} h"))
                    inv.set_end(p, shown)
            if fixes:
                s.store.add_event(s.sid, "model_fix", "; ".join(fixes), ts=now)
                self._save()
            unread = sum(r.seconds is None for r in rows)
            if unread:
                s.store.add_event(s.sid, "model_rows", f"{unread} of {len(rows)} times unread "
                                  f"({s._save_frame('run-rows')})", ts=now)
        s.back(got[0])

    def _gap(self, model: Inventory | None, fresh: Inventory, now: float) -> float:
        """The time to the next export (#143): the model against the fresh export (a `model_diff` event); one that
        held stretches the last gap ×1.5 up to a week, any difference (or no model) goes back to 3 days."""
        if model is None or model.exported is None:
            return EXPORT_EVERY_S
        d = diff(model, fresh, now)
        last = model.gap or EXPORT_EVERY_S
        gap = min(last * EXPORT_GROW, EXPORT_MAX_S) if not d else EXPORT_EVERY_S
        more = f" (+{len(d) - DIFF_SHOWN})" if len(d) > DIFF_SHOWN else ""
        self.s.store.add_event(self.s.sid, "model_diff", ("; ".join(d[:DIFF_SHOWN]) + more if d else "held")
                               + f" after {(now - model.exported) / 86400:.1f} d; next in {gap / 86400:.1f} d",
                               ts=now)
        return gap

    def _export_why(self, inv: Inventory | None, now: float) -> str | None:
        """Why the export is read now; None: the model holds."""
        if inv is None or inv.exported is None:
            return "no model"
        if now >= (inv.due or 0):
            return f"{(now - inv.exported) / 86400:.1f} d old"
        off = inv.dirty or self._drift(inv, now)
        if not off:
            return None
        if now - inv.exported >= EXPORT_MIN_S:
            return off
        if not self._drift_noted:   # once a session: what the next day's export will fix
            self._drift_noted = True
            s = self.s
            s.store.add_event(s.sid, "model_off", f"{off}; the export from {(now - inv.exported) / 3600:.0f} h ago",
                              ts=now)
        return None

    def _drift(self, inv: Inventory, now: float) -> str:
        """The HUD's busy builders and lab against the model's running upgrades ("": they agree, or can't tell:
        unread, or an upgrade ends about now)."""
        b, lab = getattr(self.s, "_builders", None), getattr(self.s, "_lab", None)
        if self._rows_off:
            return self._rows_off
        if inv.near(now):
            return ""
        mb, ml = inv.busy()
        if b is not None and b[1] - b[0] != mb:
            return f"HUD {b[1] - b[0]} builders busy, model {mb}"
        if lab is not None and lab[1] - lab[0] != ml:
            return f"HUD lab {lab[1] - lab[0]} busy, model {ml}"
        return ""

    def _load(self) -> Inventory | None:
        path = self.cfg.model_file
        try:
            return from_model(path.read_text(), self.cfg.gamedata) if path is not None else None
        except OSError:
            return None

    def _save(self) -> None:
        path, inv = self.cfg.model_file, self.inv
        if path is None or inv is None:
            return
        export.save_private(path, inv.to_json())

    def _plan(self, inv: Inventory) -> Plan | None:
        s = self.s
        s.misread = ("", [])
        have, free = s._hud(), s.free_builders()
        if free is None or len(have) < 3:
            why, frames = s.misread   # the live pair that failed (the last looked-at frame read fine, 12-14)
            names = [s._save_frame(f"hud{i}", f) for i, f in enumerate(frames, 1)] or [s._save_frame("hud")]
            s.store.add_event(s.sid, "upgrade", f"HUD unread: round ends ({why or '?'}; {', '.join(names)})",
                              ts=s.clock())
            return None
        self._have = have
        # the Treasury's loot counts (Dev 2026-12-09) unless its castle wasn't reached this session
        t = self.treasury
        self._treasure = t.held() if t is not None and not t.lost else {}
        have = {r: v + self._treasure.get(r, 0) for r, v in have.items()}
        have = {**have, "gold": max(0, have["gold"] - self.cfg.gold_reserve)} if "gold" in have else have
        self.plan = plan(inv, self.cfg.gamedata, have, free, lab_free=s.lab_free() == 1,
                         th_yes=inv.th + 1 <= self.th_yes(),
                         skip=frozenset(self._skip), new=not (self._no_new or self._new_later),
                         timing=timing(self.cfg.plan_file, s.clock(), self.pace.of("builder")))
        self._free = free
        return self.plan

    def _research(self, inv: Inventory) -> bool:
        """The lab's step (the plan has one only while the HUD reads the lab free); True if a menu was opened."""
        moved = False
        tries = 0
        while tries < MAX_RESEARCH:
            p = self._plan(inv)
            if p is None or p.lab is None or not self._pays(p.lab):
                break
            if not lab.row_known(self.s, p.lab.item):   # skipped into `_skip`: the plan moves on
                builder.skipped(self.s, p.lab, self._skip, None, "no row template")
                continue
            tries += 1
            moved = True
            got = lab.start(self.s, p.lab, self._skip, self.pace)
            if got == builder.STARTED:
                inv.started(p.lab.item, p.lab.to - 1, self.s.clock(), self.s.window_seconds)
            if got != builder.SKIPPED:
                break
        return moved

    def _steps(self, inv: Inventory) -> bool:
        """Dev, 2026-12-02 (#112): the plan finds a step per free builder down the list (their loot reserved), the
        walls take the excess, then the steps start in the list's order: a Laboratory/TH step, the new walls, the
        rest (`pieces.buy` for a new piece, `builder.start` for an upgrade). Planned again after each (loot,
        builders, the started piece)."""
        s = self.s
        moved = False
        walled = self._no_new_walls   # new walls placed this round (or none left this session)
        for _ in range(MAX_STEPS):
            p = self._plan(inv)
            if p is None:
                break
            step = p.builder[0] if p.builder else None
            # the excess first: instant, but one builder must be free, and the steps take them
            if not self._raised and p.walls and self._free > 0:
                self._raised = True
                moved = self._walls(inv) or moved
                continue
            lab_now = step is not None and step.item.name in FIRST
            # new walls right after the Laboratory: free and the layout needs them (Dev, 2026-12-01). Instant, but
            # the ✓ still needs a free builder ("All builders are busy!", seen 12-01)
            if not walled and p.place.get("Wall") and not lab_now and self._free > 0:
                walled = True
                got = pieces.buy(s, MAX_NEW, walls=p.place["Wall"])
                self._no_new_walls = not got.left
                wall = self.cfg.gamedata.get("building", "Wall")
                inv.placed(wall, got.laid)   # the rows' lengths: an estimate (#143) …
                if not got.left:             # … made exact once the game has none left to place
                    inv.fill(wall, self.cfg.gamedata.count("Wall", inv.th))
                moved = moved or got.n > 0
                continue
            if step is None or not self._pays(step):
                break
            s.log(f"upgrades: {self._free} free, next {step}; waiting { {r: str(x) for r, x in p.waiting.items()} }"
                  + (f", to place {p.place}" if p.place else ""))
            moved = True
            if step.who == "new":
                got = pieces.buy(s, 1, name=step.item.name, budget=self._budget(p, step))
                n, left = got.n, got.left
                item = None if not n else step.item if pieces.named(s, step.item.name) else self._priced(p, got.price)
                if item is not None:
                    inv.added(item, s.clock(), round(item.level(1).seconds * self.pace.of("builder")))
                elif n:
                    inv.dirty = "a New row's piece unnamed"
                if not left:
                    self._no_new = True      # no "New" row in the menu: none planned again this session
                elif n == 0 and pieces.named(s, step.item.name):
                    self._skip.add(NEW + step.item.name)   # too dear, busy, no spot: the list goes on (#112)
                elif n == 0:
                    self._new_later = True   # unnamed: every new step meets the same rows; the next round
                continue
            got = builder.start(s, step, self._skip, self.pace)
            if got == builder.STARTED:
                inv.started(step.item, step.to - 1, self.s.clock(), s.window_seconds)
            elif got == builder.STOP:
                break
        return moved

    def _priced(self, p: Plan, price: tuple[int, str] | None):
        """The new piece an unnamed "New" row sold (#143): the one piece left to place whose level 1 costs that
        in that resource (or twice it: a sale); None when none or several fit."""
        if price is None:
            return None
        cost, res = price
        fits = {it.name: it for it in self.cfg.gamedata.items.values()
                if it.name in p.place and it.name != "Wall" and it.kind in ("building", "trap") and it.levels
                and it.level(1).resource == res and it.level(1).cost in (cost, 2 * cost)}
        if len(fits) != 1:
            return None
        item = next(iter(fits.values()))
        self.s.store.add_event(self.s.sid, "new_named", f"{item.name} by its price {cost:,} {res}", ts=self.s.clock())
        return item

    def _budget(self, p: Plan, step) -> dict[str, int]:
        """What `step` may spend: the HUD's loot less what the plan's other steps reserve (an unnamed "New" row is
        any piece: its own price, read off the row, must leave theirs)."""
        others = [x for x in p.builder if x is not step] + list(p.later) + ([p.lab] if p.lab else [])
        have = {**self._have, "gold": self._have.get("gold", 0) - self.cfg.gold_reserve}
        return {r: min(v, v + self._treasure.get(r, 0) - sum(x.cost for x in others if x.resource == r))
                for r, v in have.items()}

    def _walls(self, inv: Inventory) -> bool:
        """Rule 2: the excess into walls, a level at a time (one free builder is enough)."""
        moved = False
        for _ in range(MAX_WALL_LEVELS):
            p = self._plan(inv)
            if p is None or self._free < 1 or not p.walls:
                break
            first = p.walls[0]
            n = sum(1 for w in p.walls if w.to == first.to and w.resource == first.resource)
            # only what the storages hold: the rest after the Treasury's collect
            reserve = self.cfg.gold_reserve if first.resource == "gold" else 0
            n = min(n, (self._have.get(first.resource, 0) - reserve) // first.cost)
            if n < 1:
                break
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
