"""Walls (#105, walked 2026-11-30 and 12-01): n walls of one level one up at once, instant.

The builder menu lists one "Wall x N" row per level (its price: one wall up from that level; the "Wall x N / New"
row is walls to place). The row whose price is the step's (the game data's, or half of it at a sale) selects one
wall of that level → Upgrade More → +10 / +1 until n are selected (one comes preselected; with fewer than 10
left the +10 turns red or is gone: +1 only, at most 9) → the Upgrade of the step's resource (from level 4 one each
for gold and elixir, told apart by their coin) → "Upgrade Walls … for N Gold/Elixir" → Okay. A free builder is needed, none is taken.
"""

from . import builder, hub
from .layout import WALL_PRICE
from .phone import Box
from .screens import Kind, Screen


def wall_row(s, m: Screen, cost: int):
    """The "Wall x N" row in menu `m` whose one-wall price is `cost` (or half: a sale); None if none shows. Never the
    "New" row of walls to place."""
    if "row_wall" not in m.hits:
        return None
    for h in builder.upgrade_rows(s, "row_wall"):
        p = WALL_PRICE
        price = s.reader.read_int(s._frame, Box(h.box.x + p.x, h.box.y + p.y, p.w, p.h))
        if price is not None and price in (cost, cost // 2):
            return h
    return None


def raise_level(s, level: int, n: int, resource: str, cost: int) -> int:
    """n walls at `level` one up for `resource`, `cost` each by the game data; how many went up (0: none, the flow
    left)."""
    from .session import HOLD, End
    if n < 1:
        return 0
    got = builder.open_row(s, lambda m: wall_row(s, m, cost))
    if got is None:
        s.store.add_event(s.sid, "walls_skip", f"no row at {cost:,} for level {level}", ts=s.clock())
        return 0
    m, row = got
    s.tap(m, "row_wall", spend=True, at=row.box.center)
    b = s.look()
    if b.kind != Kind.WALL_BAR:
        return _left(s, b)
    s.tap(b, "more")
    w = s.look()
    if w.kind != Kind.WALL_MULTI:
        return _left(s, w)
    if "wall_add10" in w.hits:
        tens, ones = (n - 1) // 10, (n - 1) % 10
    else:   # no +10: fewer than 10 left at this level (an export can be stale: never more than the bar takes)
        tens, ones = 0, min(n - 1, 9)
        n = 1 + ones
    for action, k in (("add10", tens), ("add1", ones)):
        for _ in range(k):
            s.tap(w, action, wait="tap")
    w = s.look()
    up = f"upgrade_{resource}"
    if w.kind != Kind.WALL_MULTI or f"wall_{up}" not in w.hits:
        return _left(s, w)
    s.sleep(s.human.delay("read"))
    s.tap(w, up, spend=True)
    c = s.look()
    if c.kind != Kind.WALL_CONFIRM:   # not enough loot asks for gems, or anything else: never answered
        s._save_frame("walls")
        s._hold(hub.UNKNOWN, f"after the walls' Upgrade: {c.kind.value}")
        raise End(HOLD, "walls")
    s.tap(c, "okay", spend=True)
    s.store.add_event(s.sid, "walls", f"{n} from level {level} to {level + 1}, {resource}", ts=s.clock())
    s.log(f"walls: {n} from level {level} to {level + 1} for {resource}")
    s.back(s.look())
    return n


def _left(s, screen: Screen) -> int:
    s._save_frame("walls")
    s.back(screen)
    return 0
