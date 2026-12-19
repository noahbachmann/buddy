"""The builder menu (Buildings & Heroes, #105/#108): open it, scroll to a row, and an upgrade step through it.

Every flow that starts in the menu (an upgrade step, new pieces, walls, research) goes through `open_row`: the menu
opened from the village, its filter set, scrolled (one stroke at a time, row text to row text) until `find` sees its
row in the frame. The filter outlives the menu (Dev's own taps, a flow cut short): every opening sets it, New for
new pieces (all of them at the list's top, Dev 2026-12-02), off for everything else.
"""

from collections.abc import Callable
from typing import NamedTuple

import cv2
import numpy as np

from . import colours, digits, hub
from .layout import (FILTER_BUTTON, FILTERS, MARKS, NEW_NAME_DY, NUMBERS, ROW_PRICE, ROW_SEARCH, RUN_HEADER_DY,
                     RUN_PITCH, RUN_Y0, SALE_STRIKE, row_mark)
from .phone import SCREEN_W, Box
from .pace import Pace
from .planner import Step
from .screens import Kind, Screen

SCROLLS = 12   # strokes down the menu; TH8 lists ~10 views, the walls at the bottom (5–9 strokes)
STARTED, SKIPPED, STOP = "started", "skipped", "stop"


def open_row(s, find: Callable[[Screen], object], only_new: bool = False,
             lab: bool = False) -> tuple[Screen, object] | None:
    """The menu with the row `find` returns (anything not None) on screen; None (back in the village) if the menu
    didn't open or the row never showed. `only_new`: the New filter on; `lab`: the Army Upgrades tab."""
    v = in_village(s)
    if v is None:
        return None
    s.tap(v, "builders")
    m = s.look()
    if m.kind != Kind.BUILDER_MENU:
        s.back(m)
        return None
    m = set_filter(s, m, {"filter_new"} if only_new else set())
    if m is None:
        return None
    want = Kind.BUILDER_MENU
    if lab:
        s.tap(m, "tab_lab")
        m, want = s.look(), Kind.LAB_MENU
        if m.kind != want:
            s.back(m)
            return None
    for i in range(SCROLLS + 1):
        got = find(m)
        if got is not None:
            return m, got
        if i < SCROLLS:
            s.scroll(m)
            m = s.look()
            if m.kind != want:
                break
    s.back(m)
    return None


def in_village(s) -> Screen | None:
    """The village, out of whatever is open (`back`); still not there, the game reopened (12-07: a piece left
    selected in a row's zoomed view, its bar outlived three grass taps; after a ✓ the next ghost: the King, Archer
    Tower and Air Bomb were skipped as "row not found" without a menu opened). None if not even then."""
    v = s.look()
    if v.kind != Kind.VILLAGE:
        s.back(v)
        v = s.look()
    if v.kind != Kind.VILLAGE:
        s.store.add_event(s.sid, "reopen", f"not in the village: {v.kind.value}", ts=s.clock())
        s.reopen()
        v = s.look()
    return v if v.kind == Kind.VILLAGE else None


def set_filter(s, m: Screen, want: set[str]) -> Screen | None:
    """The menu's filter set to exactly the toggles in `want`, read off their colours (yellow = on); the menu again,
    or None (back in the village) if the popup didn't behave."""
    if not want and not colours.is_yellow(s._frame, FILTER_BUTTON):
        return m
    s.tap(m, "filter")
    f = s.look()
    for _ in range(len(FILTERS) + 1):
        if f.kind != Kind.MENU_FILTER:
            break
        wrong = [n for n, box in FILTERS.items() if colours.is_yellow(s._frame, box) != (n in want)]
        if not wrong:
            s.tap(f, "close")
            m = s.look()
            if m.kind == Kind.BUILDER_MENU:
                return m
            f = m
            break
        s.tap(f, wrong[0], wait="tap")
        f = s.look()
    s._save_frame("filter")
    s.store.add_event(s.sid, "filter", f"not set to {sorted(want)}: {f.kind.value}", ts=s.clock())
    s.back(f)
    return None


def upgrade_rows(s, row: str) -> list:
    """The rows of that name that upgrade a piece, top to bottom: a green "New" under the name is a piece to buy
    (Hidden Tesla, Wizard Tower, … at TH8: both rows in the menu), never taken for one."""
    if s._frame is None:
        return []
    news = [h.box.center[1] for h in s.tpl.find_all("row_new", s._frame)]
    return [h for h in sorted(s.tpl.find_all(row, s._frame), key=lambda h: h.box.y)
            if all(abs(h.box.center[1] + NEW_NAME_DY - y) >= 20 for y in news)]


def upgrade_row(s, row: str):
    """The first row of that name that upgrades a piece (`upgrade_rows`), or None."""
    return next(iter(upgrade_rows(s, row)), None)


def start(s, step: Step, skip: set[str], pace: Pace | None = None) -> str:
    """One planner step: its row → the upgrade window → the resource Confirm (only when the window's coin is the
    step's resource; the Town Hall's warning answered Continue: Dev's yes). STARTED (the HUD's free builders
    dropped), SKIPPED (the item joins `skip`: left out of this session's plans) or STOP. `pace`: the game's
    times against the data's, learned here from a window that can only be the step's."""
    from .session import HOLD, End
    free = s.free_builders()
    if free is None or free < 1:
        return STOP
    row = row_mark(step.item.name)
    if row not in MARKS or row not in s.tpl.known():
        return skipped(s, step, skip, None, "no row template")
    if in_village(s) is None:   # not the step's fault: the round ends, the item stays planned
        return STOP
    got = open_row(s, lambda m: upgrade_rows(s, row) or None)
    if got is None:
        return skipped(s, step, skip, None, "row not found")
    pace = pace or Pace(None)
    found = window_of_level(s, step, row, *got, pace=pace)
    if isinstance(found, str):
        return skipped(s, step, skip, None, found)
    w, sale, read = found
    s.window_read = read   # the game's own time: the end (#117); unread (its exact price named it): the data's
    s.window_seconds = read if read is not None else int(step.seconds * pace.of("builder"))
    s.tap(w, "confirm", spend=True)
    after = s.look()
    if after.kind == Kind.TH_WARNING and step.item.name == "Town Hall":
        s.sleep(s.human.delay("read"))
        s.tap(after, "continue", spend=True)
        after = s.look()
    if after.kind == Kind.NEED_MORE:
        return short(s, step, skip, after)
    if after.kind not in (Kind.BUILDER_MENU, Kind.VILLAGE):
        # anything else: never answered here
        s._save_frame("confirm")
        s._hold(hub.UNKNOWN, f"after Confirm on {step.item.name}: {after.kind.value}")
        raise End(HOLD, "upgrade")
    s.back(after)
    now = s.free_builders()
    ok = now is not None and now < free
    s.store.add_event(s.sid, "upgrade" if ok else "upgrade_unsure",
                      f"{step.item.name} → {step.to}, {step.cost:,} {step.resource} {priced(s)}", ts=s.clock())
    s.log(f"upgrade {'started' if ok else 'unconfirmed'}: {step}")
    return STARTED if ok else STOP


MAX_WINDOWS = 6   # windows opened looking for one step's row: a name has a few pieces at most
SAME_ROW_DY = 40  # px: a row this close to where a tried one went after the scroll is that one


def row_price(s, hit) -> int | None:
    """A menu row's price from its name's hit (`ROW_PRICE`); None if it doesn't read (red: the loot can't pay)."""
    p = ROW_PRICE
    return s.reader.read_int(s._frame, Box(hit.box.x + p.x, hit.box.y + p.y, p.w, p.h))


def menu_shift(before: np.ndarray, after: np.ndarray) -> int | None:
    """How far a scroll moved the menu's rows up (full-size px), from a strip of the rows' column found again in the
    next frame; None when it isn't found clearly (then a row is told apart by its price only)."""
    if before is None or after is None or before.shape != after.shape:
        return None
    x, y, w, h = ROW_SEARCH.scaled(before.shape[1])
    col_a = cv2.cvtColor(before[y:y + h, x:x + w], cv2.COLOR_BGR2GRAY)
    col_b = cv2.cvtColor(after[y:y + h, x:x + w], cv2.COLOR_BGR2GRAY)
    sy, sh = h * 5 // 8, h // 4   # the column's lower part: a stroke moves the rows up, the top's go out of view
    strip = col_a[sy:sy + sh]
    if float(strip.std()) < 8:
        return None
    res = cv2.matchTemplate(col_b, strip, cv2.TM_CCOEFF_NORMED)
    _, best, _, (_, at) = cv2.minMaxLoc(res)
    if best < 0.85:
        return None
    return round((sy - at) * SCREEN_W / before.shape[1])


def window_of_level(s, step: Step, row: str, m: Screen, rows: list, pace: Pace | None = None):
    """The upgrade window of the step's own piece. The menu lists a name's pieces one row per level, each with its
    price (12-15): a row whose price reads and is neither the step's nor half of it (a sale) is passed over
    unopened, the step's own price opened first; a price or a row tried once (the rows' scroll measured off the
    frames, `menu_shift`) never again (12-10: after each stroke the rows already opened ~425 px up were opened
    again, 5 windows for one Wizard Tower). Opened, the window's time must `fit` the step (another piece of the
    name at another level is far off; 12-03: the level-1 Wizard Tower sat views below the level-4 and 5 ones); a
    time that doesn't read takes the row only at its exact price without a sale (a half price can be another
    level's full one; 12-03 17:02: Archer Tower → 2 unread, the level-8 one went up), else the next row.
    (window, sale, time read or None) or why not (back in the village). A step `alone` takes its first window
    whatever its time and teaches `pace` with it (12-07: Laboratory → 7 read 12 h, the data 24 h, no sale)."""
    pace = pace or Pace(None)
    seen: set[int] = set()     # times of other levels' windows: the same time again is another such piece
    prices: set[int] = set()   # prices of rows tried or passed over
    tried: list[int] = []      # rows opened in earlier views whose price didn't read: their y in this view
    opened, unread = 0, 0
    for _ in range(SCROLLS + 1):
        todo, here = [], []   # `here`: this view's unpriced rows opened (two rows of one view are never one)
        for h in rows:
            price = row_price(s, h)
            if price is None:
                if any(abs(h.box.y - y) < SAME_ROW_DY for y in tried):
                    continue
            elif price in prices:
                continue
            elif price not in (step.cost, step.cost // 2) and not step.alone:
                prices.add(price)   # another level's: never opened (no event: every round would add one)
                continue
            todo.append((price != step.cost, h.box.y, h, price))
        for _, _, h, price in sorted(todo, key=lambda c: c[:2]):
            if opened >= MAX_WINDOWS:
                break
            if price is None:
                here.append(h.box.y)
            else:
                prices.add(price)
            m.hits[row] = h   # that row, not the name's best match (it may be a "New" one to buy)
            s.tap(m, row, spend=True)
            opened += 1
            w = s.look()
            if w.kind != Kind.UPGRADE:   # Upgrade Locked (a TH before its buildings), or a hero's own window
                s._save_frame("upgrade")
                s.back(w)
                return f"opened {w.kind.value}"
            s.sleep(s.human.delay("read"))
            sale, read = colours.struck(s._frame, SALE_STRIKE), window_time(s)
            exact = price == step.cost and not sale
            if read is None:
                unread += 1
                s._save_frame("window_time")
                mine = exact
            else:
                # the coin only on the step's own window (12-08: another level's first row, its coin unseen,
                # dropped Elixir Storage, Air Defense, … every round without a look at their other rows)
                mine = step.alone or fits(read, step, sale, pace=pace.of("builder"))
            if mine and f"coin_{step.resource}" not in w.hits:
                s._save_frame("price")
                s.back(w)
                return f"no {step.resource} price"
            if mine:
                if step.alone and read is not None and not sale and pace.learn("builder", read, step.seconds):
                    s.store.add_event(s.sid, "pace", f"builder {pace.of('builder')} ({step.item.name} → "
                                      f"{step.to}: {read:,} s, data {step.seconds:,} s)", ts=s.clock())
                return w, sale, read
            if read is not None and read not in seen:
                seen.add(read)
                s.store.add_event(s.sid, "upgrade_level",
                                  f"{step.item.name} → {step.to}: {read:,} s in the window, another level's",
                                  ts=s.clock())
            s.sleep(s.human.delay("tap"))
            s.tap(w, "close")
            m = s.look()
            if m.kind != Kind.BUILDER_MENU:   # ⚠️ unseen live: the window's X may leave the zoomed village
                s.back(m)
                return "no row of its level (menu left)"
        if opened >= MAX_WINDOWS:
            break
        before = s._frame
        s.scroll(m)   # the view's rows tried: on down the menu
        m = s.look()
        if m.kind != Kind.BUILDER_MENU:
            break
        dy = menu_shift(before, s._frame)
        tried = [] if dy is None else [y - dy for y in tried + here]
        rows = upgrade_rows(s, row)
    s.back(m)
    return "window time unread" if unread and not seen else "no row of its level"


def leave_short(s, screen: Screen) -> None:
    """Out of "You need more …" (a gem offer for the missing loot; Dev 12-07: out, never buy): its X, a ghost
    left under it cancelled, back to the village."""
    s.sleep(s.human.delay("read"))
    s.tap(screen, "close")
    g = s.look()
    if g.kind == Kind.PLACE:
        s.tap(g, "cancel")
        g = s.look()
    s.back(g)


def short(s, step: Step, skip: set[str], screen: Screen) -> str:
    """The step cost more than the storage holds (the data's price was off): out (`leave_short`), skipped."""
    s._save_frame("short")
    leave_short(s, screen)
    return skipped(s, step, skip, None, f"short of {step.resource}: the game asked for gems")


def skipped(s, step: Step, skip: set[str], screen: Screen | None, why: str) -> str:
    skip.add(step.item.name)
    s.store.add_event(s.sid, "upgrade_skip", f"{step.item.name}: {why}", ts=s.clock())
    if screen is not None:
        s.back(screen)
    return SKIPPED


def window_time(s) -> int | None:
    """The open upgrade / research window's "Upgrade time" in seconds, read twice the same; None if unread."""
    reader = time_reader(s)
    a = digits.duration(reader.read(s._frame, NUMBERS["window_time"]))
    s.sleep(0.3)
    b = digits.duration(reader.read(s.phone.frame(), NUMBERS["window_time"]))
    return a if a is not None and a == b else None


def fits(seconds: int, step: Step, sale: bool, pace: float = 1.0) -> bool:
    """The window's time is the step's level: near the data's × the game's `pace`; at a sale that or half of it (a
    sale halved the times on top 12-03, or not: the pace may be what it was). A wide band: 12-03's sale windows ran
    0.375–0.48 of the data. Another piece of that name at another level is far off (Wizard Tower 1 → 2 is 1.5 h,
    4 → 5 10 h)."""
    want = step.seconds * pace

    def near(w: float) -> bool:
        return w <= 0 or 0.6 * w <= seconds <= 1.25 * w
    return near(want) or (sale and near(want / 2))


def window_seconds(s, step: Step, pace: float = 1.0) -> int:
    """How long the step in the open window takes (#117): the window's own time (`window_time`, also kept in
    `s.window_read`); unread → the data's × the game's `pace`, halved at a sale (the old price struck through:
    `colours.struck`), an event says so."""
    s.window_read = window_time(s)
    if s.window_read is not None:
        return s.window_read
    sale = colours.struck(s._frame, SALE_STRIKE)
    s.store.add_event(s.sid, "window_time", f"{step.item.name}: time unread, the data's × {pace}"
                      f"{' / 2 (sale)' if sale else ''}", ts=s.clock())
    return int(step.seconds * pace / (2 if sale else 1))


def priced(s) -> str:
    """The event's note: the price is the data's; the window's time when it was read (#117: ends checked later)."""
    read = getattr(s, "window_read", None)
    return "(data price)" if read is None else f"(data price, {read:,} s in the window)"


def time_reader(s) -> "digits.Reader":
    """The window time's own glyphs (`glyphs-time/` beside the HUD's), the HUD's for the characters it lacks."""
    r = getattr(s, "_time_reader", None)
    if r is None:
        r = s._time_reader = digits.reader_for(s.reader.dir, "window_time")
    return r


def run_reader(s) -> "digits.Reader":
    """The running rows' time font (`glyphs-run/`, #143)."""
    r = getattr(s, "_run_reader", None)
    if r is None:
        r = s._run_reader = digits.reader_for(s.reader.dir, "run_time")
    return r


class RunRow(NamedTuple):
    y: int                   # the row's centre (full px): where `books` taps it
    seconds: int | None      # time left as shown, read on two frames; None: unread
    unit: int                # the shown time's last unit in seconds ("1d 14H": 3600): the reading's resolution


def running_rows(s) -> list[RunRow] | None:
    """The builder menu at its top (filter off): its running upgrades, soonest end first (#143). Counted by the
    "Suggested upgrades" header under them; None when it doesn't show or sits off the rows' grid."""
    h = s.tpl.found("run_header", s._frame)
    if h is None:
        return None
    k = (h.box.center[1] - RUN_HEADER_DY - RUN_Y0) / RUN_PITCH + 1
    n = round(k)
    if n < 0 or abs(k - n) > 0.25:
        return None
    reader, base = run_reader(s), NUMBERS["run_time"]
    boxes = [Box(base.x, base.y + i * RUN_PITCH, base.w, base.h) for i in range(n)]
    first = [reader.read(s._frame, b) for b in boxes]
    s.sleep(0.3)
    again = s.phone.frame()
    out = []
    for i, (b, text) in enumerate(zip(boxes, first)):
        a, c = digits.duration(text), digits.duration(reader.read(again, b))
        same = a is not None and c is not None and abs(a - c) <= 60   # seconds tick between the frames
        out.append(RunRow(RUN_Y0 + i * RUN_PITCH, a if same else None, _unit(text) if same else 1))
    return out


def _unit(text: str | None) -> int:
    """The last unit shown: "1d14H" → an hour, "20H43MM" → a minute."""
    letters = [c for c in (text or "").lower() if c.isalpha()]
    return {"d": 86400, "h": 3600, "m": 60}.get(letters[-1] if letters else "s", 1)
