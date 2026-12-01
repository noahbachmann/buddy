"""New pieces (#108): bought from the builder menu's green "New" rows (never the Builder's Hut's: gems).

The game puts a ghost on a free spot with ✗ and ✓ above it. A grey ✓ (blocked spot) → the ghost is dragged to
open grass near the base until ✓ turns green; then ✓. Where the pieces stand is the TH layout's job later.
"""

from . import builder, colours, hub
from .layout import GHOST_BELOW, NEW_NAME_DY
from .screens import Kind, Screen

MOVES = 4


def new_row(s, m: Screen) -> tuple[int, int] | None:
    """The first "New" row's centre that isn't the Builder's Hut's."""
    hut = m.hits.get("new_builders_hut")
    for h in sorted(s.tpl.find_all("row_new", s._frame), key=lambda h: h.box.y):
        c = h.box.center
        if hut is None or abs(hut.box.center[1] + NEW_NAME_DY - c[1]) >= 20:
            return c
    return None


def new_wall_row(s, m: Screen) -> tuple[int, int] | None:
    """The new walls' "New" (under "Wall x N"): free, no builder, the TH's layout needs them (Dev, 2026-12-01)."""
    walls = [h.box.center[1] for h in s.tpl.find_all("row_wall_new", s._frame)]
    for h in s.tpl.find_all("row_new", s._frame):
        c = h.box.center
        if any(abs(c[1] - NEW_NAME_DY - y) < 20 for y in walls):
            return c
    return None


def buy(s, limit: int, walls: bool = False) -> tuple[int, bool]:
    """Up to `limit` new pieces placed (`walls`: only new walls); (how many, whether such a "New" row was left)."""
    from .session import HOLD, End
    n, left = 0, True
    find = new_wall_row if walls else new_row
    while n < limit:
        got = builder.open_row(s, lambda m: find(s, m))
        if got is None:
            left = False   # none to buy (the planner also counts event traps the shop doesn't sell)
            break
        m, at = got
        s.tap(m, "new", at=at, spend=True)
        g = s.look()
        if g.kind != Kind.PLACE:
            s._save_frame("new")
            s.store.add_event(s.sid, "new_skip", f"the row opened {g.kind.value}", ts=s.clock())
            s.back(g)
            break
        g = _free_spot(s, g)
        if not _ok(s, g):   # no free spot even after dragging
            s.tap(g, "cancel")
            s.store.add_event(s.sid, "new_skip", "no free spot", ts=s.clock())
            s.back(s.look())
            break
        s.sleep(s.human.delay("tap"))
        s.tap(g, "ok", spend=True)
        after = s.look()
        if after.kind == Kind.BUSY:   # pieces bought earlier still building: the rest waits for a later round
            s.sleep(s.human.delay("read"))
            s.tap(after, "close")
            g = s.look()
            if g.kind == Kind.PLACE:
                s.tap(g, "cancel")
                g = s.look()
            s.store.add_event(s.sid, "new_skip", "all builders busy", ts=s.clock())
            s.back(g)
            break
        if after.kind not in (Kind.VILLAGE, Kind.BUILDING):
            s._save_frame("new")
            s._hold(hub.UNKNOWN, f"after placing a new piece: {after.kind.value}")
            raise End(HOLD, "new piece")
        n += 1
        s.back(after)
    if n:
        s.store.add_event(s.sid, "new", f"{n} new pieces placed", ts=s.clock())
        s.log(f"new pieces: {n} placed")
    return n, left


def _ok(s, g: Screen) -> bool:
    return g.kind == Kind.PLACE and "place_ok" in g.hits and colours.is_green(s._frame, g.hits["place_ok"].box)


def _free_spot(s, g: Screen) -> Screen:
    tried: list[tuple[int, int]] = []
    for _ in range(MOVES):
        if g.kind != Kind.PLACE or "place_cancel" not in g.hits or _ok(s, g):
            return g
        spots = [p for p in colours.grass_spots(s._frame)
                 if all(abs(p[0] - a) + abs(p[1] - b) > 120 for a, b in tried)]
        if not spots:
            return g
        tried.append(spots[0])
        c = g.hits["place_cancel"].box
        s.move_ghost(g, (c.x + GHOST_BELOW[0], c.y + GHOST_BELOW[1]), spots[0])
        g = s.look()
    return g
