"""The builder menu (Buildings & Heroes, #105/#108): open it, scroll to a row, and an upgrade step through it.

Every flow that starts in the menu (an upgrade step, new pieces, walls, research) goes through `open_row`: the menu
opened from the village, its filter set, scrolled (one stroke at a time, row text to row text) until `find` sees its
row in the frame. The filter outlives the menu (Dev's own taps, a flow cut short): every opening sets it, New for
new pieces (all of them at the list's top, Dev 2026-12-02), off for everything else.
"""

from collections.abc import Callable

from . import colours, hub
from .layout import FILTER_BUTTON, FILTERS, MARKS, NEW_NAME_DY, row_mark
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
    got = open_row(s, lambda m: upgrade_row(s, row))
    if got is None:
        return skipped(s, step, skip, None, "row not found")
    m, hit = got
    m.hits[row] = hit   # that row, not the name's best match (it may be a "New" one to buy)
    s.tap(m, row, spend=True)
    w = s.look()
    if w.kind != Kind.UPGRADE:   # Upgrade Locked (a TH before its buildings), or a hero's own window
        s._save_frame("upgrade")
        return skipped(s, step, skip, w, f"opened {w.kind.value}")
    if f"coin_{step.resource}" not in w.hits:
        return skipped(s, step, skip, w, f"no {step.resource} price")
    s.sleep(s.human.delay("read"))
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
                      f"{step.item.name} → {step.to}, {step.cost:,} {step.resource} (data price)", ts=s.clock())
    s.log(f"upgrade {'started' if ok else 'unconfirmed'}: {step}")
    return STARTED if ok else STOP


def skipped(s, step: Step, skip: set[str], screen: Screen | None, why: str) -> str:
    skip.add(step.item.name)
    s.store.add_event(s.sid, "upgrade_skip", f"{step.item.name}: {why}", ts=s.clock())
    if screen is not None:
        s.back(screen)
    return SKIPPED
