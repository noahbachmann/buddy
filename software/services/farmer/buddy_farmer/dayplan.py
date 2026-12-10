"""The day plan (#103, Dev 2026-11-29): when the farmer plays today, drawn each morning, stored, on the panel.

- The day's kind (#136: a player who never misses a day stands out): `rest` (~1 weekday in 7, never two in a row,
  never Saturday or Sunday: no planned sessions, only drop-ins), `light` (`LIGHT_H`) or `normal`.
- Play time: `BUDDY_FARMER_DAY_H` (3–8 h), Beta(2.5, 2.5) over the range: most days in the middle, some light,
  some heavy; at least `MIN_DAY_DIFF_H` away from yesterday's.
- Night: `BUDDY_FARMER_SLEEP` (22:00–06:00), each end shifted by `JITTER_MIN / 3 … JITTER_MIN` minutes, either way.
- The awake window holds ~11 sessions (Dev 2026-12-01: fewer, longer): 20–90 min (log-normal, median 45, scaled
  by the day's play: mostly 30–55) with breaks of 10 min – 2.5 h between, lunch and dinner gaps, sometimes an "away" gap; never more than `MAX_STREAK_MIN` of play without a break
  of at least `STREAK_BREAK_MIN`. Breaks are scaled until the day's play ends shortly before the night.

Aligned (#117, Dev 2026-12-03; drop-ins #136, Dev 2026-12-10: "always drop in shortly after upgrades finish"): a
builder or the lab that frees up during a break gets a session soon after it (`align`): the next session moved to
it when that one is close, else a short **drop-in** (`Session.drop`: upgrades and rewards, no raids; it ends once
done) put in before it, or after the day's last one. The delay after the finish is mostly `ALIGN_DELAY_MIN`,
sometimes `LATE_MIN`, and now and then a finish is skipped (the next session takes it): a person isn't on the
minute. Never closer than a short break to the session before, never into the night, the 2 h rule kept.

Pure: a date, a seed and yesterday's plan in, a `Plan` out. The day runs from `DAY_START_H` to the next one, so a
night after midnight belongs to the day before.
"""

import datetime as dt
import hashlib
import math
import random
from dataclasses import asdict, dataclass, field

DAY_START_H = 4               # a plan's day starts at 04:00 local
MIN_DAY_DIFF_H = 0.75         # never the same play time two days in a row
SESSION_MIN = (45.0, 0.4, 20.0, 90.0)  # median, σ of ln, min, max (minutes); Dev 2026-12-01: fewer, longer
BREAK_MIN = (35.0, 0.6, 10.0, 150.0)
MAX_STREAK_MIN = 120          # play without a ≥ STREAK_BREAK_MIN break (the game forces one at 4 h anyway)
STREAK_BREAK_MIN = 20
MEALS = ((12.0, 13.5), (18.0, 19.5))   # a meal gap starts somewhere in these hours …
MEAL_MIN = (30.0, 75.0)                # … and lasts this long
AWAY_MIN = (60.0, 150.0)
AWAY_P = (0.6, 0.25)          # chance of a first and a second "away" gap
LEAD_MIN = (5.0, 45.0)        # first session this long after waking
END_SLACK_MIN = (10.0, 90.0)  # the last session ends this far before the night (what the scaling aims for)
ALIGN_DELAY_MIN = (2.0, 8.0)  # a moved session or drop-in starts this long after the finish it's for …
LATE_MIN = (10.0, 40.0)       # … or, at LATE_P, this long (#136)
LATE_P = 0.25
SKIP_P = 0.1                  # a finish left to the next session anyway (#136)
ALIGN_GAIN_MIN = 5.0          # a move must gain at least this much
MOVE_WITHIN_MIN = 45.0        # the next session starts this soon after the drop-in would: moved instead
DROP_MIN = (12.0, 0.4, 6.0, 25.0)   # a drop-in's planned length (it ends once done)
REST_P = 0.15                 # a weekday's chance to be a rest day (not after one)
LIGHT_P = 0.25                # a day's chance to be light
LIGHT_H = (1.0, 3.0)          # a light day's play hours


def parse_hours(text: str) -> tuple[float, float]:
    """"6-14" → (6.0, 14.0)."""
    try:
        lo, hi = (float(x) for x in text.split("-"))
    except ValueError:
        raise ValueError(f"BUDDY_FARMER_DAY_H={text!r}: <min>-<max> hours") from None
    if not 0.5 <= lo <= hi <= 18:
        raise ValueError(f"BUDDY_FARMER_DAY_H={text!r}: 0.5 ≤ min ≤ max ≤ 18")
    return lo, hi


def parse_clock(text: str) -> int:
    """"22:00" → minutes after midnight."""
    try:
        h, m = (int(x) for x in text.split(":"))
    except ValueError:
        raise ValueError(f"time {text!r}: HH:MM") from None
    if not (0 <= h < 24 and 0 <= m < 60):
        raise ValueError(f"time {text!r}: HH:MM")
    return h * 60 + m


def parse_clock_range(text: str) -> tuple[int, int]:
    """BUDDY_FARMER_SLEEP "22:00-06:00" → (bed, wake) in minutes after midnight."""
    parts = text.split("-")
    if len(parts) != 2:
        raise ValueError(f"BUDDY_FARMER_SLEEP={text!r}: HH:MM-HH:MM")
    bed, wake = parse_clock(parts[0]), parse_clock(parts[1])
    if not (bed >= 18 * 60 or bed <= 2 * 60) or not 4 * 60 <= wake <= 11 * 60:
        raise ValueError(f"BUDDY_FARMER_SLEEP={text!r}: bed 18:00–02:00, wake 04:00–11:00")
    return bed, wake


@dataclass
class Session:
    start: float   # unix time
    end: float
    moved: float | None = None   # the drawn start, if `align` moved it (#117)
    drop: bool = False           # a drop-in after an upgrade's finish (#136): no raids, ends once done

    @property
    def minutes(self) -> float:
        return (self.end - self.start) / 60


@dataclass
class Plan:
    day: str                    # ISO date of the plan's day
    wake: float                 # unix times
    bed: float
    play_h: float               # drawn target
    sessions: list[Session] = field(default_factory=list)
    kind: str = "normal"        # rest | light | normal (#136)

    @property
    def planned_min(self) -> float:
        return sum(s.minutes for s in self.sessions)

    def current(self, now: float) -> Session | None:
        return next((s for s in self.sessions if s.start <= now < s.end), None)

    def next_start(self, now: float) -> float | None:
        return next((s.start for s in self.sessions if s.start > now), None)

    def to_json(self) -> dict:
        return asdict(self)

    @classmethod
    def from_json(cls, d: dict) -> "Plan":
        return cls(d["day"], d["wake"], d["bed"], d["play_h"], [Session(**s) for s in d["sessions"]],
                   d.get("kind", "normal"))


def plan_day(now: float) -> dt.date:
    """The plan's day for a moment: before DAY_START_H it's still yesterday's."""
    return (dt.datetime.fromtimestamp(now) - dt.timedelta(hours=DAY_START_H)).date()


def day_seed(day: dt.date, secret: bytes, seed: int = 0) -> int:
    """Fixed per day (a restart redraws the same plan), not guessable from the repo: the host's secret in it."""
    base = str(seed).encode() if seed else secret
    return int.from_bytes(hashlib.sha256(base + day.isoformat().encode()).digest()[:8], "little")


def _lognorm(rng: random.Random, spec: tuple[float, float, float, float], scale: float = 1.0) -> float:
    median, sigma, lo, hi = spec
    return min(hi, max(lo, math.exp(rng.gauss(math.log(median), sigma)) * scale))


def _at(day: dt.date, minutes: float) -> float:
    """Unix time of `minutes` after the day's midnight (local; DST handled by the datetime)."""
    return (dt.datetime.combine(day, dt.time()) + dt.timedelta(minutes=minutes)).timestamp()


def day_kind(day: dt.date, seed: int, yesterday: "Plan | None" = None) -> str:
    """rest | light | normal, from its own draw (the plan's other draws stay as they were)."""
    rng = random.Random(seed ^ 0x6B696E64)
    r = rng.random()
    if day.weekday() < 5 and (yesterday is None or yesterday.kind != "rest") and r < REST_P:
        return "rest"
    return "light" if r < REST_P + LIGHT_P else "normal"


def make_plan(day: dt.date, seed: int, hours: tuple[float, float], night: tuple[int, int], jitter_min: float,
              yesterday: "Plan | None" = None, kinds: bool = True) -> Plan:
    """`kinds` False: every day normal (tests of the session rules)."""
    rng = random.Random(seed)
    kind = day_kind(day, seed, yesterday) if kinds else "normal"

    def shift() -> float:
        return rng.choice((-1, 1)) * rng.uniform(jitter_min / 3, jitter_min)
    bed_min, wake_min = night
    wake = wake_min + shift()
    bed = (bed_min if bed_min >= 12 * 60 else bed_min + 24 * 60) + shift()
    shape = rng.getrandbits(64)   # the day's shape: both builds below draw the same breaks, meals, gaps

    if kind == "rest":
        return Plan(day.isoformat(), _at(day, wake), _at(day, bed), 0.0, [], kind)
    # what the window holds at most (breaks at their floors), then today's play time inside that
    lo, hi = (LIGHT_H[0], min(LIGHT_H[1], hours[1])) if kind == "light" else hours
    cap = _build(random.Random(shape), wake, bed, hi * 60, room_only=True)
    top = max(lo, min(hi, cap / 60))
    last = yesterday.planned_min if yesterday else None
    for _ in range(30):   # what's planned (not the draw) differs from yesterday's
        play_h = lo + (top - lo) * rng.betavariate(2.5, 2.5)
        sessions = _build(random.Random(shape), wake, bed, play_h * 60)
        planned = sum(b - a for a, b in sessions)
        if last is None or top - lo < 2 * MIN_DAY_DIFF_H or abs(planned - last) >= MIN_DAY_DIFF_H * 60:
            break
    return Plan(day.isoformat(), _at(day, wake), _at(day, bed), round(play_h, 2),
                [Session(_at(day, a), _at(day, b)) for a, b in sessions], kind)


def _build(rng: random.Random, wake: float, bed: float, play_min: float, room_only: bool = False):
    """Sessions (minutes after midnight) for `play_min` of play between `wake` and `bed`; `room_only`: the play
    minutes the window holds at most instead. Heavy days get longer sessions (fewer breaks to fit)."""
    window = bed - wake
    median = SESSION_MIN[0] * min(1.4, max(0.85, play_min / 600))
    lengths: list[float] = []
    while sum(lengths) < play_min:
        lengths.append(_lognorm(rng, (median, *SESSION_MIN[1:])))
    lengths[-1] -= sum(lengths) - play_min
    if lengths[-1] < SESSION_MIN[2]:   # a stub: into the one before if it stays a session's length, else the minimum
        if len(lengths) > 1 and lengths[-2] + lengths[-1] <= SESSION_MIN[3]:
            stub = lengths.pop()   # popped first: `lengths[-2] += lengths.pop()` breaks on two sessions
            lengths[-1] += stub
        else:
            lengths[-1] = SESSION_MIN[2]
    n = len(lengths) + 400   # enough draws for any shrinking below
    raw_breaks = [_lognorm(rng, (1.0, BREAK_MIN[1], 0.0, 1e9)) for _ in range(n)]
    floors = [BREAK_MIN[2] * rng.uniform(1.0, 1.8) for _ in range(n)]   # a soft floor: short breaks vary too
    meals = [rng.uniform(a * 60, b * 60) for a, b in MEALS]
    meal_len = [rng.uniform(*MEAL_MIN) for _ in MEALS]
    aways = [(rng.uniform(wake + 60, bed - 120), rng.uniform(*AWAY_MIN)) for p in AWAY_P if rng.random() < p]
    if room_only or play_min > 0.6 * window:
        aways = aways[:1] if not room_only else []   # a heavy day has no room for long absences
    # few sessions (a light day) spread over the day, not packed into its morning
    break_cap = max(BREAK_MIN[3], (window - play_min) / max(1, len(lengths) - 1))
    lead = rng.uniform(*LEAD_MIN)
    end_slack = rng.uniform(*END_SLACK_MIN)
    target_end = bed - end_slack

    def lay_out(scale: float) -> tuple[list[tuple[float, float]], float]:
        t = wake + lead
        out: list[tuple[float, float]] = []
        streak = 0.0
        meal_done = [False] * len(meals)
        away_done = [False] * len(aways)
        for i, length in enumerate(lengths):
            out.append((t, t + length))
            t += length
            streak += length
            if i == len(lengths) - 1:
                break
            gap = min(break_cap, max(floors[i], BREAK_MIN[0] * raw_breaks[i] * scale))
            for k, at in enumerate(meals):
                if not meal_done[k] and t >= at:
                    gap, meal_done[k] = max(gap, meal_len[k]), True
            for k, (at, length_) in enumerate(aways):
                if not away_done[k] and t >= at:
                    gap, away_done[k] = max(gap, length_), True
            if streak + lengths[i + 1] > MAX_STREAK_MIN:
                gap = max(gap, STREAK_BREAK_MIN)
            if gap >= STREAK_BREAK_MIN:
                streak = 0.0
            t += gap
        return out, t

    lo, hi = 0.0, 20.0
    while aways and lay_out(lo)[1] > target_end:   # too full even with the shortest breaks: no time to be away
        aways.pop()
    out, end = lay_out(lo)
    while out and end > target_end:   # still too full: drop the last session
        lengths.pop()
        out, end = lay_out(lo)
    if room_only:
        return sum(b - a for a, b in out)
    for _ in range(40):   # bisect the break scale: the last session ends near target_end
        mid = (lo + hi) / 2
        if lay_out(mid)[1] > target_end:
            hi = mid
        else:
            lo = mid
    return lay_out(lo)[0]


def _min_gap(plan: Plan, i: int, length: float) -> float:
    """Minutes a session of `length` s put at index `i` keeps from the one before: a short break, or the 2 h rule's."""
    streak, k = plan.sessions[i - 1].minutes, i - 1   # play before it without a long-enough break
    while k > 0 and plan.sessions[k].start - plan.sessions[k - 1].end < STREAK_BREAK_MIN * 60:
        k -= 1
        streak += plan.sessions[k].minutes
    return STREAK_BREAK_MIN if streak + length / 60 > MAX_STREAK_MIN else BREAK_MIN[2]


def align(plan: Plan, now: float, finishes: list[tuple[float, str]], seed: str) -> tuple[Session, str, str] | None:
    """A session soon after the first upgrade or research that ends after the last session and before the next
    (#117, #136), in place: (that session, what finished, "moved" | "drop-in"), or None. Each finish draws from its
    own seed (`seed` + its time): called again, the same finish gives the same start, so nothing jitters."""
    if plan.current(now) is not None:
        return None
    nxt = next((s for s in plan.sessions if s.start > now), None)
    i = plan.sessions.index(nxt) if nxt is not None else len(plan.sessions)
    prev = plan.sessions[i - 1] if i > 0 else None
    after = prev.end if prev else plan.wake
    limit = nxt.start - ALIGN_GAIN_MIN * 60 if nxt is not None else plan.bed
    for t, name in finishes:
        if not after < t < limit:
            continue
        rng = random.Random(f"{seed}:{round(t)}")
        if rng.random() < SKIP_P:
            continue
        delay = rng.uniform(*LATE_MIN) if rng.random() < LATE_P else rng.uniform(*ALIGN_DELAY_MIN)
        length = _lognorm(rng, DROP_MIN) * 60
        start = max(t + delay * 60, now)
        if nxt is not None and (nxt.start - start <= MOVE_WITHIN_MIN * 60
                                or start + length + BREAK_MIN[2] * 60 > nxt.start):
            if prev is not None:
                start = max(start, prev.end + _min_gap(plan, i, nxt.end - nxt.start) * 60)
            if start > nxt.start - ALIGN_GAIN_MIN * 60:
                continue
            span = nxt.end - nxt.start
            nxt.moved = nxt.moved if nxt.moved is not None else nxt.start
            nxt.start, nxt.end = start, start + span
            return nxt, name, "moved"
        if prev is not None:
            start = max(start, prev.end + _min_gap(plan, i, length) * 60)
        if start + length > (nxt.start - BREAK_MIN[2] * 60 if nxt is not None else plan.bed):
            continue
        drop = Session(start, start + length, drop=True)
        plan.sessions.insert(i, drop)
        return drop, name, "drop-in"
    return None
