"""New pieces (#108): bought from the builder menu's green "New" rows (never the Builder's Hut's: gems).

The game puts a ghost on a free spot with ✗ and ✓ above it. A grey ✓ (blocked spot) → the ghost is dragged to
open grass near the base until ✓ turns green; then ✓. Where the pieces stand is the TH layout's job later.

New walls go in rows (Dev, 2026-12-01): the placed wall stays selected with an arrow per free direction; dragging
one out lays a wall per tile up to the first obstacle, and the row's end is selected with its own arrows. One ✓
and a few drags instead of a ✓ per wall (~30 s each).

Traps (12-02): after a ✓ the game puts the next ghost of the same trap up at once while more are to place. It counts
as placed; its ghost is placed too while `limit` allows, else cancelled (✗).
"""

import math
from typing import NamedTuple

from . import builder, colours, hub
from .layout import BASE_CENTRE, GHOST_BELOW, MARKS, NEW_COIN, NEW_NAME_DY, NEW_PRICE, new_mark, on_playfield
from .phone import Box
from .screens import Kind, Screen

MOVES = 4
ROW_STEP = 26       # full px per wall along a row at full zoom-out (6 walls over ~160 px, 12-01)
ARROW_NEAR = 90     # an arrow from its wall (full px; 40–65 measured)
ISO = (0.77, 0.64)  # a row's direction on screen (|dx|, |dy|): the grid's diagonals, ~40° (12-01)
MAX_DRAGS = 8


def new_row(s, m: Screen, budget: dict[str, int] | None = None, seen: list | None = None,
            picked: list | None = None) -> tuple[int, int] | None:
    """The first "New" row's centre that isn't the Builder's Hut's. With `budget` (resource → what may be spent)
    only a row whose price and coin read and fit it: an unnamed row is any piece, not the planned one (12-07: a
    300-elixir Gold Storage planned, the first row cost 180,000 → "You need more Elixir", a gem offer). `seen` gets
    each "New" row passed over for its price, `picked` the taken one's (price, coin)."""
    hut = m.hits.get("new_builders_hut")
    for h in sorted(s.tpl.find_all("row_new", s._frame), key=lambda h: h.box.y):
        c = h.box.center
        if hut is not None and abs(hut.box.center[1] + NEW_NAME_DY - c[1]) < 20:
            continue
        got = row_price(s, h.box) if budget is not None else None
        if budget is None or (got is not None and got[0] <= budget.get(got[1], 0)):
            if picked is not None and got is not None:
                picked.append(got)
            return c
        if seen is not None:
            seen.append(c)
    return None


def row_price(s, new: Box) -> tuple[int, str] | None:
    """A "New" row's price and resource (gold/elixir by its coin) from its "New" mark's box; None if either
    doesn't read (FREE, dark, an unknown digit)."""
    p, c = NEW_PRICE, NEW_COIN
    price = s.reader.read_int(s._frame, Box(new.x + p.x, new.y + p.y, p.w, p.h))
    coin = colours.coin(s._frame, Box(new.x + c.x, new.y + c.y, c.w, c.h))
    return None if price is None or coin is None else (price, coin)


def named_row(s, mark: str) -> tuple[int, int] | None:
    """The "New" under a name matched by `mark` (green, 34 px above it)."""
    names = [h.box.center[1] for h in s.tpl.find_all(mark, s._frame)]
    for h in s.tpl.find_all("row_new", s._frame):
        c = h.box.center
        if any(abs(c[1] - NEW_NAME_DY - y) < 20 for y in names):
            return c
    return None


def new_wall_row(s, m: Screen) -> tuple[int, int] | None:
    """The new walls' "New" (under "Wall x N"): free, no builder, the TH's layout needs them (Dev, 2026-12-01)."""
    return named_row(s, "row_wall_new")


def named(s, name: str) -> bool:
    """Whether `name`'s "New" row is found by its green name (its template cut), not taken as the first one."""
    return new_mark(name) in MARKS and new_mark(name) in s.tpl.known()


class Bought(NamedTuple):
    n: int                              # placed by ✓
    left: bool                          # such a "New" row was left (a named row not found, or none within the
                                        # budget, says nothing about the others)
    laid: int = 0                       # walls: by ✓ and in rows (the rows' lengths: an estimate)
    price: tuple[int, str] | None = None   # an unnamed row's price and coin, as read before its tap


def buy(s, limit: int, walls: int = 0, name: str | None = None,
        budget: dict[str, int] | None = None) -> Bought:
    """Up to `limit` new pieces placed by ✓ (`walls`: only new walls, about that many left: the rows' lengths;
    `name`: that piece's row, by its green name once its template is cut, else the first "New" row whose price fits
    `budget`)."""
    from .session import HOLD, End
    n, left = 0, True
    dragged = 0
    by_name = name is not None and named(s, name)
    dear: list = []   # "New" rows passed over for their price
    picked: list = []   # the taken unnamed row's price and coin
    if walls:
        find = new_wall_row
    elif by_name:
        find = lambda s, m: named_row(s, new_mark(name))  # noqa: E731
    else:
        find = lambda s, m: new_row(s, m, budget, dear, picked)  # noqa: E731
    chained: Screen | None = None
    while n < limit:
        if chained is not None:   # the game's next ghost of the same piece, right after a ✓
            g, chained = chained, None
        else:
            got = builder.open_row(s, lambda m: find(s, m), only_new=True)
            if got is None:
                if by_name:
                    s.store.add_event(s.sid, "new_skip", f"no {name} row", ts=s.clock())
                elif dear:
                    s.store.add_event(s.sid, "new_skip", "no New row read within the loot", ts=s.clock())
                else:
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
        if walls - n - dragged > 1:   # a row needs room: the game's spot is beside the TH, between buildings
            g = _to_grass(s, g)
        g = _free_spot(s, g)
        if not _ok(s, g):   # no free spot even after dragging
            s.tap(g, "cancel")
            s.store.add_event(s.sid, "new_skip", "no free spot", ts=s.clock())
            s.back(s.look())
            break
        at = _ghost_at(g)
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
        if after.kind == Kind.PLACE:
            # placed and paid (12-02: Spring Trap, 2,000 gold gone): the game puts the next one's ghost up at once
            n += 1
            if n < limit:
                chained = after
                continue
            s.sleep(s.human.delay("read"))
            s.tap(after, "cancel")   # the planner plans the next one itself: its loot reserved
            s.back(s.look())
            break
        if after.kind == Kind.NEED_MORE:   # 12-07: the piece cost more than the storage held (Dev: out, never buy)
            s._save_frame("short")
            builder.leave_short(s, after)
            s.store.add_event(s.sid, "new_skip", "short of loot: the game asked for gems", ts=s.clock())
            break
        if after.kind not in (Kind.VILLAGE, Kind.BUILDING):
            s._save_frame("new")
            s._hold(hub.UNKNOWN, f"after placing a new piece: {after.kind.value}")
            raise End(HOLD, "new piece")
        n += 1
        if walls and after.kind == Kind.BUILDING:
            got, after = rows(s, after, at, walls - n - dragged)
            dragged += got
        s.back(after)
    if n:
        rest = f" (+ ~{dragged} in rows)" if dragged else ""
        s.store.add_event(s.sid, "new", f"{n} new pieces placed{rest}", ts=s.clock())
        s.log(f"new pieces: {n} placed{rest}")
    return Bought(n, left, n + dragged if walls else 0, picked[-1] if picked else None)


def _to_grass(s, g: Screen) -> Screen:
    """The ghost to the nearest open grass on the ring round the base: rows dragged from there go outward. ⚠️ Not
    seen live yet (12-01: the last walls went in before it)."""
    at = _ghost_at(g)
    spots = colours.grass_spots(s._frame) if at else []
    if not spots:
        return g
    s.move_ghost(g, at, spots[0])
    return s.look()


def _ghost_at(g: Screen) -> tuple[int, int] | None:
    c = g.hits.get("place_cancel")
    return (round(c.box.x + GHOST_BELOW[0] * c.scale), round(c.box.y + GHOST_BELOW[1] * c.scale)) if c else None


def _snap(dx: float, dy: float) -> tuple[float, float]:
    """A direction onto the grid's nearest diagonal (rows run only along them)."""
    return (math.copysign(ISO[0], dx), math.copysign(ISO[1], dy))


def rows(s, g: Screen, wall: tuple[int, int] | None, left: int) -> tuple[int, Screen]:
    """Rows dragged out of the selected wall at `wall` while about `left` walls remain; (walls laid, by the rows'
    lengths: an estimate; the screen at the end). Stops when no arrow shows (blocked all round, none left), the
    screen isn't the wall's bar any more, or nothing moved."""
    laid = 0
    if wall is None or g.kind != Kind.BUILDING:
        return 0, g
    # each arrow with the way it lays: from the first wall, away from it
    ways = [(a, _snap(a[0] - wall[0], a[1] - wall[1]))
            for a in colours.wall_arrows(s._frame) if math.dist(a, wall) <= ARROW_NEAR]
    for _ in range(MAX_DRAGS):
        if not ways or left - laid <= 0:
            break
        a, u = max(ways, key=lambda w: w[1][0] * (w[0][0] - BASE_CENTRE[0]) + w[1][1] * (w[0][1] - BASE_CENTRE[1]))
        k = left - laid   # outward first (fewer buildings in the way); a wall per tile, the game stops at obstacles
        while k > 0 and not on_playfield(*_along(a, u, k * ROW_STEP)):
            k -= 1
        if k == 0:
            ways.remove((a, u))
            continue
        s.drag_wall(g, a, _along(a, u, k * ROW_STEP))
        g = s.look()
        if g.kind != Kind.BUILDING:
            break
        # the row's end is selected: its arrows beside the drag's line point off it, one on the line points on
        ways, end = [], 0.0
        for p in colours.wall_arrows(s._frame):
            t = (p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1]
            off = (p[0] - a[0]) * u[1] - (p[1] - a[1]) * u[0]
            if t < -ROW_STEP or abs(off) > ARROW_NEAR:
                continue
            if abs(off) < ARROW_NEAR / 3:
                ways.append((p, u))
                end = max(end, t - 2 * ROW_STEP)   # ahead of the end wall
            else:
                foot = _along(a, u, t)
                ways.append((p, _snap(p[0] - foot[0], p[1] - foot[1])))
                end = max(end, t)
        n = round(end / ROW_STEP) + 1 if ways else k   # no arrows: the drag's length is the best guess
        if ways and end < ROW_STEP / 2:   # the selected wall didn't move: nothing laid
            break
        laid += n
    if laid:
        s.store.add_event(s.sid, "wall_rows", f"~{laid} walls in rows", ts=s.clock())
    return laid, g


def _along(p: tuple[int, int], u: tuple[float, float], d: float) -> tuple[int, int]:
    return (round(p[0] + u[0] * d), round(p[1] + u[1] * d))


def _ok(s, g: Screen) -> bool:
    return g.kind == Kind.PLACE and "place_ok" in g.hits and colours.is_green(s._frame, g.hits["place_ok"].box)


def _free_spot(s, g: Screen) -> Screen:
    tried: list[tuple[int, int]] = []
    for _ in range(MOVES):
        if g.kind != Kind.PLACE or "place_cancel" not in g.hits or _ok(s, g):
            return g
        k = g.hits["place_cancel"].scale
        # zoomed in on a building's ghost (⚠️ a grey ✓ there unseen): the start view's ring is off, any grass
        ring = {} if k == 1 else {"ring": (0, 10_000)}
        spots = [p for p in colours.grass_spots(s._frame, win=round(colours.FOOTPRINT * k), **ring)
                 if all(abs(p[0] - a) + abs(p[1] - b) > 120 * k for a, b in tried)]
        if not spots:
            return g
        tried.append(spots[0])
        s.move_ghost(g, _ghost_at(g), spots[0])
        g = s.look()
    return g
