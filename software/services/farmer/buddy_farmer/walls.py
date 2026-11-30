"""Walls (#105, walked 2026-11-30): n walls of the lowest level one up at once, instant.

The builder menu's "Wall x N" row (its price, not the "Wall x N / New" row of walls to place) selects one wall of
the lowest level → Upgrade More → +10 / +1 until n are selected (one comes preselected; +10 turns red when fewer
are left) → Upgrade → "Upgrade Walls … for N Gold" → Okay. A free builder is needed, none is taken.
"""

from . import builder, hub
from .layout import NEW_NAME_DY
from .screens import Kind, Screen


def wall_row(s, m: Screen):
    """The "Wall x N" upgrade row in menu `m`; None for none, or for the "New" row of walls to place."""
    h = m.hits.get("row_wall")
    if h is None:
        return None
    news = s.tpl.find_all("row_new", s._frame) if s._frame is not None else []
    if any(abs(n.box.center[1] - NEW_NAME_DY - h.box.center[1]) < 20 for n in news):
        return None
    return h


def raise_level(s, level: int, n: int) -> int:
    """n walls at `level` one up; how many went up (0: none, the flow left)."""
    from .session import HOLD, End
    if n < 1:
        return 0
    got = builder.open_row(s, lambda m: wall_row(s, m))
    if got is None:
        return 0
    m, _ = got
    s.tap(m, "row_wall", spend=True)
    b = s.look()
    if b.kind != Kind.WALL_BAR:
        return _left(s, b)
    s.tap(b, "more")
    w = s.look()
    if w.kind != Kind.WALL_MULTI:
        return _left(s, w)
    for action, k in (("add10", (n - 1) // 10), ("add1", (n - 1) % 10)):
        for _ in range(k):
            s.tap(w, action, wait="tap")
    w = s.look()
    if w.kind != Kind.WALL_MULTI:
        return _left(s, w)
    s.sleep(s.human.delay("read"))
    s.tap(w, "upgrade", spend=True)
    c = s.look()
    if c.kind != Kind.WALL_CONFIRM:   # not enough loot asks for gems, or anything else: never answered
        s._save_frame("walls")
        s._hold(hub.UNKNOWN, f"after the walls' Upgrade: {c.kind.value}")
        raise End(HOLD, "walls")
    s.tap(c, "okay", spend=True)
    s.store.add_event(s.sid, "walls", f"{n} from level {level} to {level + 1}", ts=s.clock())
    s.log(f"walls: {n} from level {level} to {level + 1}")
    s.back(s.look())
    return n


def _left(s, screen: Screen) -> int:
    s._save_frame("walls")
    s.back(screen)
    return 0
