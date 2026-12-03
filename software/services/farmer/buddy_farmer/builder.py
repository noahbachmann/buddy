"""The builder menu (Buildings & Heroes, #105/#108): open it, scroll to a row, and an upgrade step through it.

Every flow that starts in the menu (an upgrade step, new pieces, walls, research) goes through `open_row`: the menu
opened from the village, its filter set, scrolled (one stroke at a time, row text to row text) until `find` sees its
row in the frame. The filter outlives the menu (Dev's own taps, a flow cut short): every opening sets it, New for
new pieces (all of them at the list's top, Dev 2026-12-02), off for everything else.
"""

from collections.abc import Callable

from . import colours, digits, hub
from .layout import FILTER_BUTTON, FILTERS, MARKS, NEW_NAME_DY, NUMBERS, SALE_STRIKE, row_mark
from .planner import Step
from .screens import Kind, Screen

SCROLLS = 12   # strokes down the menu; TH8 lists ~10 views, the walls at the bottom (5–9 strokes)
STARTED, SKIPPED, STOP = "started", "skipped", "stop"


def open_row(s, find: Callable[[Screen], object], only_new: bool = False,
             lab: bool = False) -> tuple[Screen, object] | None:
    """The menu with the row `find` returns (anything not None) on screen; None (back in the village) if the menu
    didn't open or the row never showed. `only_new`: the New filter on; `lab`: the Army Upgrades tab."""
    v = s.look()
    if v.kind != Kind.VILLAGE:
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


def start(s, step: Step, skip: set[str]) -> str:
    """One planner step: its row → the upgrade window → the resource Confirm (only when the window's coin is the
    step's resource; the Town Hall's warning answered Continue: Dev's yes). STARTED (the HUD's free builders
    dropped), SKIPPED (the item joins `skip`: left out of this session's plans) or STOP."""
    from .session import HOLD, End
    free = s.free_builders()
    if free is None or free < 1:
        return STOP
    row = row_mark(step.item.name)
    if row not in MARKS or row not in s.tpl.known():
        return skipped(s, step, skip, None, "no row template")
    got = open_row(s, lambda m: upgrade_rows(s, row) or None)
    if got is None:
        return skipped(s, step, skip, None, "row not found")
    m, rows = got
    for i in range(len(rows)):
        m.hits[row] = rows[i]   # that row, not the name's best match (it may be a "New" one to buy)
        s.tap(m, row, spend=True)
        w = s.look()
        if w.kind != Kind.UPGRADE:   # Upgrade Locked (a TH before its buildings), or a hero's own window
            s._save_frame("upgrade")
            return skipped(s, step, skip, w, f"opened {w.kind.value}")
        if f"coin_{step.resource}" not in w.hits:
            return skipped(s, step, skip, w, f"no {step.resource} price")
        s.sleep(s.human.delay("read"))
        sale, read = colours.struck(s._frame, SALE_STRIKE), window_time(s)
        if read is not None and fits(read, step, sale):
            break
        if read is None and len(rows) == 1:
            break   # the name's only piece: its level can't be another
        # 12-03: the first Wizard Tower row was the level-4 one, the plan's level 1 waited
        why = "time unread" if read is None else f"{read:,} s in the window, another level's"
        s.store.add_event(s.sid, "upgrade_level", f"{step.item.name} → {step.to}: {why}", ts=s.clock())
        if read is None or i + 1 == len(rows):
            return skipped(s, step, skip, w, "no row of its level")
        s.sleep(s.human.delay("tap"))
        s.tap(w, "close")
        m = s.look()
        if m.kind != Kind.BUILDER_MENU:   # ⚠️ unseen live: the window's X may leave the zoomed village, not the menu
            s.back(m)
            got = open_row(s, lambda m: r if len(r := upgrade_rows(s, row)) > i + 1 else None)
            m, rows = got if got is not None else (m, [])
        else:
            rows = upgrade_rows(s, row)
        if len(rows) <= i + 1:
            s.back(m)
            return skipped(s, step, skip, None, "no row of its level")
    s.window_read = read
    s.window_seconds = read if sale and read is not None else window_seconds(s, step, sale)
    s.tap(w, "confirm", spend=True)
    after = s.look()
    if after.kind == Kind.TH_WARNING and step.item.name == "Town Hall":
        s.sleep(s.human.delay("read"))
        s.tap(after, "continue", spend=True)
        after = s.look()
    if after.kind not in (Kind.BUILDER_MENU, Kind.VILLAGE):
        # not enough loot asks for gems, or anything else: never answered here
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


def fits(seconds: int, step: Step, sale: bool) -> bool:
    """The window's time is the step's level: near the data's (half at a sale; 12-03's sale windows ran 0.375–0.48
    of the data, so a wide band). Another piece of that name at another level is far off (Wizard Tower 1 → 2 is
    1.5 h, 4 → 5 10 h)."""
    want = step.seconds / 2 if sale else step.seconds
    return want <= 0 or 0.6 * want <= seconds <= 1.25 * want


def window_seconds(s, step: Step, sale: bool | None = None) -> int:
    """How long the step in the open window takes (#117): outside a sale the data's (exact); at a sale (the old
    price struck through: `colours.struck`) the window's own (`window_time`; `s.window_read` if already read),
    unread → half the data's (every sale seen at least halved), an event says so."""
    if sale is None:
        sale = colours.struck(s._frame, SALE_STRIKE)
        s.window_read = window_time(s) if sale else None
    if not sale:
        return step.seconds
    if s.window_read is not None:
        return s.window_read
    s.store.add_event(s.sid, "sale_time", f"{step.item.name}: time unread, half the data's", ts=s.clock())
    return step.seconds // 2


def priced(s) -> str:
    """The event's note: the price is the data's; the window's time when it was read (#117: ends checked later)."""
    read = getattr(s, "window_read", None)
    return "(data price)" if read is None else f"(data price, {read:,} s in the window)"


def time_reader(s) -> "digits.Reader":
    """The window time's own glyphs (`glyphs-time/` beside the HUD's), the HUD's for the characters it lacks."""
    r = getattr(s, "_time_reader", None)
    if r is None:
        r = s._time_reader = digits.Reader(s.reader.dir.with_name("glyphs-time"), fallback=s.reader.dir)
    return r
