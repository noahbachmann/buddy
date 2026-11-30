"""A clean village (#108): trees, bushes, rocks, logs and trunks removed as they appear (gems now and then, room for
the layouts).

Found by their templates (`layout.OBSTACLES`, every match on the playfield at the game's start view), tapped one at
a time: removed only when the bar that opens shows **Remove** (a building or decoration opens another bar: the
spot is remembered and left alone this session). Remove turns into Cancel in the same place while the obstacle
goes: the next tap is always on the grass, never on a remembered spot. A few per round, busy builders or not (a
bush went with all 4 shown free throughout); anything else after Remove ends the round, the session's step closes
it and never pays.
"""

from .layout import GRAVES, OBSTACLES, on_playfield
from .screens import Kind

MERGE_PX = 40          # matches of two kinds this close are one obstacle
PER_ROUND = 40         # all of them: a clean village comes first (Dev, 2026-11-30)
GRAVES_PER_ROUND = 30


def candidates(frame, tpl, graves: bool = False) -> list[tuple[int, int]]:
    """Obstacle centres on the playfield (full px), best matches first, one per obstacle; `graves`: the
    tombstones instead (tapped, no bar)."""
    names = [n for n in OBSTACLES if (n in GRAVES) == graves]
    hits = sorted(((h.score, h.box.center) for n in names for h in tpl.find_all(n, frame)), reverse=True)
    out: list[tuple[int, int]] = []
    for _, (x, y) in hits:
        if on_playfield(x, y) and all(abs(x - a) > MERGE_PX or abs(y - b) > MERGE_PX for a, b in out):
            out.append((x, y))
    return out


class Obstacles:
    def __init__(self, session, every_s: float = 600):
        self.s, self.every_s = session, every_s
        self._next = 0.0
        self._not: list[tuple[int, int]] = []   # spots whose bar had no Remove: not obstacles

    def due(self) -> bool:
        return self.s.clock() >= self._next

    def run(self) -> int:
        """Removes up to PER_ROUND obstacles; returns how many."""
        s = self.s
        self._next = s.clock() + self.every_s
        v = s.look()
        if v.kind != Kind.VILLAGE or s._frame is None:
            return 0
        pts = [p for p in candidates(s._frame, s.tpl) if not self._known_not(p)]
        removed = 0
        for p in pts[:PER_ROUND]:
            v = s.look()
            if v.kind != Kind.VILLAGE:
                break
            s.sleep(s.human.delay("tap"))
            s.tap(v, "spot", at=p)
            b = s.look()
            if b.kind == Kind.OBSTACLE:
                s.sleep(s.human.delay("read"))
                s.tap(b, "remove", spend=True)
                removed += 1
                s.note_gems("obstacle")
                s.store.add_event(s.sid, "obstacle", f"removed at {p[0]},{p[1]}", ts=s.clock())
                after = s.look()
                if after.kind not in (Kind.VILLAGE, Kind.OBSTACLE):
                    break   # anything else (a builder question): the session's step deals with it, never answered here
                s.tap(after, "grass")
            elif b.kind == Kind.BUILDING:
                self._not.append(p)
                s.tap(b, "grass")
            elif b.kind == Kind.VILLAGE:
                self._not.append(p)   # nothing opened: grass or a decoration without a bar
            else:
                break
        removed += self._graves()
        if pts:
            s.log(f"obstacles: {len(pts)} seen, {removed} removed")
        return removed

    def _graves(self) -> int:
        """Tombstones go with a tap (Dev): tapped where seen; one that opens a bar was no grave (left, remembered)."""
        s = self.s
        v = s.look()
        if v.kind != Kind.VILLAGE or s._frame is None:
            return 0
        n = 0
        for p in [p for p in candidates(s._frame, s.tpl, graves=True) if not self._known_not(p)][:GRAVES_PER_ROUND]:
            if v.kind != Kind.VILLAGE:
                break
            s.sleep(s.human.delay("tap"))
            s.tap(v, "spot", at=p)
            v = s.look()
            if v.kind in (Kind.BUILDING, Kind.OBSTACLE):
                self._not.append(p)
                s.tap(v, "grass")
                v = s.look()
            else:
                n += 1
        if n:
            s.store.add_event(s.sid, "graves", f"{n} tapped", ts=s.clock())
        return n

    def _known_not(self, p: tuple[int, int]) -> bool:
        return any(abs(p[0] - a) <= MERGE_PX and abs(p[1] - b) <= MERGE_PX for a, b in self._not)
