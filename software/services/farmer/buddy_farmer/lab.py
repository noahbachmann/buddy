"""The Laboratory's research (#105): one planner lab step through the builder menu's Army Upgrades tab.

Dev, 2026-12-02: the lab never idles; the farming army's troops first, then its spells (`planner.FARM_TROOPS`,
`FARM_SPELLS`), then the rest. The way (walked 2026-12-02): the HUD's lab counter reads 1/1 → the builder menu →
Army Upgrades → the item's row (scrolled to) → the research window (the upgrade window's layout) → Confirm when its
coin is the step's resource (never the left one: it spends a Hammer item) → the window stays, "Upgrading …" with
Finish Now (gems) where Confirm was: its X → the counter reads 0/1.
"""

from . import builder, colours, hub
from .gamedata import Item
from .layout import MARKS, SALE_STRIKE, row_mark
from .pace import Pace
from .planner import Step
from .screens import Kind


def row_name(item: Item) -> str:
    """The name on its row: a spell's reads "<name> Spell" (data "Rage", row "Rage Spell")."""
    return f"{item.name} Spell" if item.kind == "spell" else item.name


def row_known(s, item: Item) -> bool:
    """Its row has a mark and a cut template: a row without one is never looked for (no tap spent)."""
    row = row_mark(row_name(item))
    return row in MARKS and row in s.tpl.known()


def start(s, step: Step, skip: set[str], pace: Pace | None = None) -> str:
    """STARTED (the lab counter went to 0), SKIPPED (the item joins `skip`) or STOP (lab busy, unread or unsure).
    A research window is always its item's next level: its time teaches `pace` (the lab's)."""
    from .session import HOLD, End
    if s.lab_free() != 1:
        return builder.STOP
    if not row_known(s, step.item):
        return builder.skipped(s, step, skip, None, "no row template")
    row = row_mark(row_name(step.item))
    if builder.in_village(s) is None:   # not the item's fault: the round ends, it stays planned
        return builder.STOP
    got = builder.open_row(s, lambda m: _row(s, row), lab=True)
    if got is None:
        return builder.skipped(s, step, skip, None, "row not found")
    m, hit = got
    m.hits[row] = hit
    s.tap(m, row, spend=True)
    w = s.look()
    if w.kind != Kind.UPGRADE:
        s._save_frame("research")
        return builder.skipped(s, step, skip, w, f"opened {w.kind.value}")
    if f"coin_{step.resource}" not in w.hits:
        return builder.skipped(s, step, skip, w, f"no {step.resource} price")
    s.sleep(s.human.delay("read"))
    pace = pace or Pace(None)
    s.window_seconds = builder.window_seconds(s, step, pace.of("lab"))
    if (s.window_read is not None and not colours.struck(s._frame, SALE_STRIKE)
            and pace.learn("lab", s.window_read, step.seconds)):
        s.store.add_event(s.sid, "pace", f"lab {pace.of('lab')} ({step.item.name} → {step.to}: {s.window_read:,} s, "
                          f"data {step.seconds:,} s)", ts=s.clock())
    s.tap(w, "confirm", spend=True)
    after = s.look()
    if after.kind == Kind.NEED_MORE:
        return builder.short(s, step, skip, after)
    if after.kind != Kind.RESEARCHING:   # the lab busy after all, anything else: never answered
        s._save_frame("research")
        s._hold(hub.UNKNOWN, f"after Confirm on {step.item.name}: {after.kind.value}")
        raise End(HOLD, "research")
    s.sleep(s.human.delay("read"))
    s.tap(after, "close")
    s.back(s.look())
    ok = s.lab_free() == 0
    s.store.add_event(s.sid, "research" if ok else "research_unsure",
                      f"{step.item.name} → {step.to}, {step.cost:,} {step.resource} {builder.priced(s)}", ts=s.clock())
    s.log(f"research {'started' if ok else 'unconfirmed'}: {step}")
    return builder.STARTED if ok else builder.STOP


def _row(s, row: str):
    """The topmost row of that name (the running research's row sits further left: never matched)."""
    if s._frame is None:
        return None
    return next(iter(sorted(s.tpl.find_all(row, s._frame), key=lambda h: h.box.y)), None)
