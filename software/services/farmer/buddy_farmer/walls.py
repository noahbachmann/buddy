"""Walls (#105, walked 2026-11-30 and 12-01): n walls of one level one up at once, instant.

The builder menu lists one "Wall x N" row per level (its price: one wall up from that level; the "Wall x N / New"
row is walls to place). The row whose price is the step's selects one wall of that level. At a sale every price is
half, and a half price can be another level's full one (12-01: 4 → 5 at the sale = 3 → 4's 10,000: the level-4
walls went up instead of the level-3 ones). So all wall rows' prices decide together whether a sale is on, against
the levels the village has; prices that fit both readings select nothing. The row → Upgrade More → +10 / +1 until n are selected (one comes preselected; with fewer than 10
left the +10 turns red or is gone: +1 only, at most 9) → the Upgrade of the step's resource (from level 4 one each
for gold and elixir, told apart by their coin) → "Upgrade Walls … for N Gold/Elixir" → Okay. A free builder is needed, none is taken.
The level's only wall (walked 12-02: its row reads "Wall", no "x 1"): "Upgrade More" is red, the bar's own Upgrade
of the resource opens the ordinary upgrade window → Confirm when its coin is the resource (`_single`).
"""

from . import builder, hub
from .layout import WALL_PRICE
from .phone import Box
from .screens import Kind, Screen


def sale(prices: list[int], costs: set[int]) -> bool | None:
    """Whether the menu's wall prices are halved: True/False when only one reading fits every price (`costs`: the
    game data's one-wall prices of the levels the village has), None when both or neither do."""
    if not prices:
        return None
    full = all(p in costs for p in prices)
    half = all(p in {c // 2 for c in costs} for p in prices)
    return half if full != half else None


def wall_row(s, m: Screen, cost: int, costs: set[int]):
    """The "Wall x N" row in menu `m` whose one-wall price is `cost` (or half at a sale, `sale()` over every wall
    row shown; `costs` as there); None if none shows or the sale is unclear. Never the "New" row of walls to place."""
    if "row_wall" not in m.hits:
        return None
    rows = []
    for h in builder.upgrade_rows(s, "row_wall"):
        p = WALL_PRICE
        rows.append((h, s.reader.read_int(s._frame, Box(h.box.x + p.x, h.box.y + p.y, p.w, p.h))))
    half = sale([price for _, price in rows if price is not None], costs | {cost})
    if half is None:
        return None
    want = cost // 2 if half else cost
    return next((h for h, price in rows if price == want), None)


def raise_level(s, level: int, n: int, resource: str, cost: int, costs: set[int] = frozenset()) -> int:
    """n walls at `level` one up for `resource`, `cost` each by the game data (`costs`: every wall level's in the
    village, to tell a sale's half prices apart); how many went up (0: none, the flow left)."""
    from .session import HOLD, End
    if n < 1:
        return 0
    got = builder.open_row(s, lambda m: wall_row(s, m, cost, set(costs)))
    if got is None:
        s.store.add_event(s.sid, "walls_skip", f"no row at {cost:,} for level {level}", ts=s.clock())
        return 0
    m, row = got
    s.tap(m, "row_wall", spend=True, at=row.box.center)
    b = s.look()
    if b.kind != Kind.WALL_BAR:
        return _left(s, b)
    if "wall_more" not in b.hits:   # red: the level's only wall (an export can be stale: never more than the bar takes)
        return _single(s, b, level, resource)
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
    if c.kind == Kind.NEED_MORE:
        return _short(s, c, level)
    if c.kind != Kind.WALL_CONFIRM:   # anything else: never answered
        s._save_frame("walls")
        s._hold(hub.UNKNOWN, f"after the walls' Upgrade: {c.kind.value}")
        raise End(HOLD, "walls")
    s.tap(c, "okay", spend=True)
    return _done(s, s.look(), n, level, resource)


def _single(s, b: Screen, level: int, resource: str) -> int:
    """The level's only wall: the bar's Upgrade of `resource` → upgrade window → Confirm (its coin checked)."""
    from .session import HOLD, End
    up = f"upgrade_{resource}"
    if f"wall_{up}" not in b.hits:
        return _left(s, b)
    s.tap(b, up, spend=True)
    w = s.look()
    if w.kind != Kind.UPGRADE or f"coin_{resource}" not in w.hits:
        return _left(s, w)
    s.sleep(s.human.delay("read"))
    s.tap(w, "confirm", spend=True)
    after = s.look()
    # ⚠️ unseen after a paid one: the builder menu like other upgrades, or the wall's own bar
    if after.kind not in (Kind.BUSY, Kind.NEED_MORE, Kind.BUILDER_MENU, Kind.VILLAGE, Kind.BUILDING, Kind.WALL_BAR):
        s._save_frame("walls")
        s._hold(hub.UNKNOWN, f"after the wall's Confirm: {after.kind.value}")
        raise End(HOLD, "walls")
    return _done(s, after, 1, level, resource)


def _short(s, screen: Screen, level: int) -> int:
    """"You need more …" (gems for the rest): out, nothing went up."""
    s._save_frame("short")
    builder.leave_short(s, screen)
    s.store.add_event(s.sid, "walls_skip", f"level {level}: short of loot, the game asked for gems", ts=s.clock())
    return 0


def _done(s, after: Screen, n: int, level: int, resource: str) -> int:
    if after.kind == Kind.NEED_MORE:
        return _short(s, after, level)
    if after.kind == Kind.BUSY:   # no free builder after all (12-01: 0/4): its gem offer is closed, nothing went up
        s.sleep(s.human.delay("read"))
        s.tap(after, "close")
        s.store.add_event(s.sid, "walls_skip", f"level {level}: all builders busy", ts=s.clock())
        s.back(s.look())
        return 0
    s.store.add_event(s.sid, "walls", f"{n} from level {level} to {level + 1}, {resource}", ts=s.clock())
    s.log(f"walls: {n} from level {level} to {level + 1} for {resource}")
    s.back(after)
    return n


def _left(s, screen: Screen) -> int:
    s._save_frame("walls")
    s.back(screen)
    return 0
