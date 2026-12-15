"""The day (#103): today's plan, and between its sessions every reason not to play.

`Day.step(now)` decides what happens now: run the planned session, or wait (and how long) because the farmer is
off, stopped, paused, held for Dev, screener is running, it's night or a break, the battery is low or hot, another
device took over (`BUDDY_FARMER_YIELD_MIN`), the game is in maintenance. One step runs at most one session.
In a break an upgrade's finish moves the next session to it or puts a drop-in before it (`dayplan.align`, #117,
#136; the ends from `finishes.json`, written by the upgrade round), and the changed plan is stored. A session that
ended because nothing was left (`done`, #136) is cut to its real end in the plan, so it isn't started again.
"""

import json
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from . import session as sess
from .config import Config
from .dayplan import Plan, align, day_seed, make_plan, parse_clock_range, parse_hours, plan_day
from .store import Store

MAINTENANCE_WAIT_S = 15 * 60
BATTERY_WAIT_S = 5 * 60
MAX_FAILS = 3      # failed sessions in a row → hold for Dev
MAX_WAIT_S = 300   # re-check at least this often (plan changes, files, Dev's commands wake it anyway)


def read_finishes(path) -> list[tuple[float, str]]:
    """`finishes.json` (the upgrade round's `[[when, name], …]`); none when missing or unreadable."""
    try:
        return sorted((float(t), str(n)) for t, n in json.loads(path.read_text()))
    except (OSError, ValueError, TypeError):
        return []


@dataclass
class DayState:
    # off|stopped|paused|hold|screener|night|break|charging|cooling|yield|maintenance|retry|playing
    state: str = "idle"
    until: float | None = None      # when the wait ends (if known)
    plan: dict = field(default_factory=dict)
    last_end: str = ""              # why the last session ended


class Day:
    def __init__(self, cfg: Config, store: Store, run_session: Callable[[float, bool], str],
                 battery: Callable[[], tuple[int, float]], screener_active: Callable[[], bool],
                 on_hold: Callable[[str, str], None], clock: Callable[[], float] = time.time,
                 log: Callable[[str], None] = print,
                 finishes: Callable[[], list[tuple[float, str]]] | None = None,
                 tidy: Callable[[], None] | None = None):
        self.cfg, self.store, self.run_session, self.on_hold = cfg, store, run_session, on_hold
        self.finishes = finishes
        self.tidy = tidy                # once per break or night: the game's screen off (Dev 12-09)
        self._tidied = False            # since the last session, hold or restart
        self.battery, self.screener_active, self.clock, self.log = battery, screener_active, clock, log
        self.state = DayState()
        self._plan: Plan | None = None
        self._not_before = 0.0          # yield / maintenance / retry
        self._not_before_state = ""
        self._fails = 0
        self._wait_battery = False      # after a low-battery end: until BATTERY_RESUME
        self._wait_cool = False         # after a hot end: until TEMP_RESUME_C

    # --- the plan ---

    def plan(self, now: float) -> Plan:
        day = plan_day(now)
        if self._plan is not None and self._plan.day == day.isoformat():
            return self._plan
        stored = self._load_plans()
        if day.isoformat() in stored:
            self._plan = Plan.from_json(stored[day.isoformat()])
        else:
            yesterday = stored.get((day.fromordinal(day.toordinal() - 1)).isoformat())
            self._plan = make_plan(day, day_seed(day, self._secret(), self.cfg.seed), parse_hours(self.cfg.day_h),
                                   parse_clock_range(self.cfg.sleep), self.cfg.jitter_min,
                                   Plan.from_json(yesterday) if yesterday else None)
            self._save(self._plan, stored)
            p = self._plan
            self.log(f"plan {p.day}: {p.planned_min / 60:.1f} h in {len(p.sessions)} sessions, "
                     f"{time.strftime('%H:%M', time.localtime(p.wake))}–{time.strftime('%H:%M', time.localtime(p.bed))}")
        return self._plan

    def _save(self, plan: Plan, stored: dict | None = None) -> None:
        stored = self._load_plans() if stored is None else stored
        stored[plan.day] = plan.to_json()
        for old in sorted(stored)[:-8]:
            del stored[old]
        self.cfg.data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = self.cfg.plan_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(stored))
        tmp.replace(self.cfg.plan_file)

    def _align(self, p: Plan, now: float) -> bool:
        """The next session to a builder's or the lab's finish during this break (#117); True if it moved."""
        if self.finishes is None:
            return False
        # a set seed alone, like `day_seed` (the tests' seed 7 drew differently with each run's fresh secret)
        key = str(self.cfg.seed) if self.cfg.seed else self._secret().hex()
        got = align(p, now, self.finishes(), key)
        if got is None:
            return False
        s, name, how = got
        self._save(p)
        hhmm = lambda t: time.strftime("%H:%M", time.localtime(t))   # noqa: E731
        what = f"drop-in {hhmm(s.start)}–{hhmm(s.end)}" if how == "drop-in" else \
            f"session {hhmm(s.moved or s.start)} → {hhmm(s.start)}–{hhmm(s.end)}"
        self.log(f"{what}: {name} done")
        return True

    def stored_plan(self, day: str) -> Plan | None:
        """A past day's plan as it was drawn (the last 8 days are kept)."""
        d = self._load_plans().get(day)
        return Plan.from_json(d) if d else None

    def _load_plans(self) -> dict:
        try:
            d = json.loads(self.cfg.plan_file.read_text())
        except (OSError, ValueError):
            return {}
        return d if isinstance(d, dict) else {}

    def _secret(self) -> bytes:
        """The host's own seed part: plans aren't guessable from the public repo."""
        path = self.cfg.data_dir / "plan-secret"
        try:
            return path.read_bytes()
        except OSError:
            self.cfg.data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            data = os.urandom(16)
            path.write_bytes(data)
            path.chmod(0o600)
            return data

    def plan_summary(self, now: float) -> dict:
        p = self.plan(now)
        done = sum(r.minutes for r in self.store.sessions(p.wake - 3600) if r.end)
        nxt = p.current(now) or next((s for s in p.sessions if s.start > now), None)
        return {"day": p.day, "wake": round(p.wake), "bed": round(p.bed), "planned_min": round(p.planned_min),
                "sessions": len(p.sessions), "played_min": round(done),
                "next": {"start": round(nxt.start), "end": round(nxt.end)} if nxt else None}

    # --- one step ---

    def _wait(self, state: str, until: float | None, now: float) -> float:
        self.state.state, self.state.until = state, until
        if state not in ("break", "night"):
            self._tidied = False
        elif not self._tidied:
            self._tidied = True
            if self.tidy is not None:
                try:
                    self.tidy()
                except Exception as e:   # noqa: BLE001: a phone hiccup never stops the day
                    self.log(f"tidy: {e}")
        return max(1.0, min(MAX_WAIT_S, (until - now) if until else MAX_WAIT_S))

    def step(self) -> float:
        """Runs a due session or says how long to wait (seconds)."""
        now = self.clock()
        p = self.plan(now)
        self.state.plan = self.plan_summary(now)
        mode = self.cfg.mode_now()
        if self.cfg.mode == "off":
            return self._wait("off", None, now)
        if mode != "active":
            return self._wait({"hold": "hold"}.get(mode, mode), None, now)
        if self.screener_active():
            return self._wait("screener", None, now)
        if now < self._not_before:
            return self._wait(self._not_before_state, self._not_before, now)
        if self._align(p, now):
            self.state.plan = self.plan_summary(now)
        cur = p.current(now)
        if cur is None:
            nxt = p.next_start(now)
            return self._wait("break" if nxt else "night", nxt, now)
        if self._wait_battery or self._wait_cool:
            level, temp = self.battery()
            if self._wait_battery and level >= self.cfg.battery_resume:
                self._wait_battery = False
            if self._wait_cool and temp <= self.cfg.temp_resume_c:
                self._wait_cool = False
            if self._wait_battery or self._wait_cool:
                return self._wait("charging" if self._wait_battery else "cooling", now + BATTERY_WAIT_S, now)
        else:
            level, temp = self.battery()
            if level <= self.cfg.battery_min:
                self._wait_battery = True
                return self._wait("charging", now + BATTERY_WAIT_S, now)
            if temp >= self.cfg.temp_pause_c:
                self._wait_cool = True
                return self._wait("cooling", now + BATTERY_WAIT_S, now)
        self.state.state, self.state.until = "playing", cur.end
        self._tidied = False
        reason = self.run_session(cur.end, cur.drop)
        self.state.last_end = reason
        now = self.clock()
        if reason == sess.DONE and now < cur.end:   # its rest isn't played: the plan says so, the day goes on
            cur.end = max(cur.start, now)
            self._save(p)
        if reason == sess.BATTERY:
            self._wait_battery = True
        elif reason == sess.HOT:
            self._wait_cool = True
        elif reason == sess.ANOTHER_DEVICE:
            self._not_before, self._not_before_state = now + self.cfg.yield_min * 60, "yield"
        elif reason == sess.MAINTENANCE:
            self._not_before, self._not_before_state = now + MAINTENANCE_WAIT_S, "maintenance"
        elif reason == sess.FAILED:   # the phone hiccuped (adb): again in a minute
            self._not_before, self._not_before_state = now + 60, "retry"
        # until the next step looks again (a second): what the end means
        self.state.state = {sess.BATTERY: "charging", sess.HOT: "cooling", sess.ANOTHER_DEVICE: "yield",
                            sess.MAINTENANCE: "maintenance", sess.FAILED: "retry", sess.STOPPED: "stopped",
                            sess.HOLD: "hold"}.get(reason, "break")
        self.state.until = self._not_before if self._not_before > now else None
        self._fails = self._fails + 1 if reason == sess.FAILED else 0
        if self._fails >= MAX_FAILS:
            self._fails = 0
            self.on_hold("failed", f"{MAX_FAILS} sessions in a row")
        return 1.0


# --- the review (#103's "done when": a day inside the hours, no holds but new screens) ---

SLACK_S = 120   # a session may end this late: the log-off runs after the planned end


@dataclass
class Review:
    day: str
    planned_min: float
    played_min: float
    sessions: int
    ends: dict[str, int]                         # reason → count
    outside: list[str]                           # the bot's sessions outside the awake window
    holds: list[str]                             # one line per hold: time, why, unknown frame
    open: int                                    # sessions without an end (a running one counts)
    manual: list[str] = field(default_factory=list)   # Dev's `--cmd session` runs: listed, never a fault

    def lines(self) -> list[str]:
        out = [f"{self.day}: {self.sessions} sessions, played {self.played_min / 60:.1f} h of "
               f"{self.planned_min / 60:.1f} h planned; ends: "
               + ", ".join(f"{k} {v}" for k, v in sorted(self.ends.items()))]
        out += [f"  outside the hours: {o}" for o in self.outside]
        out += [f"  manual: {m}" for m in self.manual]
        out += [f"  hold: {h}" for h in self.holds]
        if self.open:
            out.append(f"  {self.open} session(s) not ended")
        out.append("clean" if not (self.outside or self.holds) else
                   f"{len(self.holds)} hold(s), {len(self.outside)} outside the hours: new screens or bugs?")
        return out


def review(plan: Plan, sessions: list, events: list[tuple[float, int | None, str, str]]) -> Review:
    """One plan day's sessions against the plan. `events` = (ts, session, kind, detail) of that day."""
    hhmm = lambda t: time.strftime("%H:%M", time.localtime(t))   # noqa: E731
    mine = [s for s in sessions if plan.wake - SLACK_S <= s.start < plan.bed + 6 * 3600]
    ends: dict[str, int] = {}
    outside, holds, manual = [], [], []
    by_hand = {sid for _, sid, k, _ in events if k == "manual"}
    for s in mine:
        ends[s.reason or "open"] = ends.get(s.reason or "open", 0) + 1
        span = f"session {s.id} {hhmm(s.start)}–{hhmm(s.end) if s.end else '…'}"
        if s.id in by_hand:
            manual.append(span)
        elif s.start < plan.wake or (s.end or s.start) > plan.bed + SLACK_S:
            outside.append(span)
        if s.reason == "hold":
            why = next((d for _, sid, k, d in events if sid == s.id and k == "end"), "")
            frame = next((d.split()[0] for _, sid, k, d in events if sid == s.id and k == "unknown"), "")
            holds.append(f"session {s.id} {hhmm(s.end or s.start)} {why or 'hold'}"
                         + (f", frame unknown/{frame}.png" if frame else ""))
    played = sum(((s.end or s.start) - s.start) / 60 for s in mine)
    return Review(plan.day, plan.planned_min, played, len(mine), ends, outside, holds,
                  sum(1 for s in mine if s.end is None), manual)
