"""A clean village (#108): trees, bushes, rocks, logs and trunks removed as they appear (gems now and then, room for
the layouts).

Found by their templates (`layout.OBSTACLES`, every match on the playfield at the game's start view; while the
Data Export counts more than that view shows, also with the map panned to the village's top and bottom: 12-09, all
8 left sat there or under the HUD), tapped one at a time: removed only when the bar that opens shows **Remove** (a
building or decoration opens another bar: the spot is remembered and left alone this session). Remove turns into Cancel in the same place while the obstacle
goes: the next tap is always on the grass, never on a remembered spot. A few per round, busy builders or not (a
bush went with all 4 shown free throughout); anything else after Remove ends the round, the session's step closes
it and never pays.
"""

from . import colours
from .layout import GRAVES, OBSTACLES, on_playfield
from .screens import Kind

MERGE_PX = 40          # matches of two kinds this close are one obstacle
PER_ROUND = 40         # all of them: a clean village comes first (Dev, 2026-11-30)
GRAVES_PER_ROUND = 30
GRASS_ABOVE = 700      # an obstacle's bar sits below this (full px): grass to close it on is looked for above
PAN = 600              # full px dragged per edge view: ~350 px of map (the game damps a drag, 12-09)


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
    """`left`: how many obstacles the last Data Export counts (None: unknown). While the start view shows fewer, the
    round also looks at the village's top and bottom (12-09, TH9: 8 left, all off the start view or under its HUD)."""

    def __init__(self, session, every_s: float = 600, left=lambda: None):
        self.s, self.every_s, self.left = session, every_s, left
        self._next = 0.0
        self._not: dict[int, list[tuple[int, int]]] = {}   # per view (pan offset): spots whose bar had no Remove

    def due(self) -> bool:
        return self.s.clock() >= self._next

    def run(self) -> int:
        """Removes up to PER_ROUND obstacles (start view, then the edges while some are unseen); returns how many."""
        s = self.s
        self._next = s.clock() + self.every_s
        v = s.look()
        if v.kind != Kind.VILLAGE or s._frame is None:
            return 0
        seen, removed = self._view(0)
        removed += self._graves()
        left = self.left()
        if left is not None and left > seen:
            removed += self._edges()
        if seen or removed:
            s.log(f"obstacles: {seen} seen in the start view, {removed} removed")
        return removed

    def _edges(self) -> int:
        """The top (map dragged down), past the start view to the bottom (dragged up twice), each looked over, then
        back; drags as long as the grass allows (`clip`). One that finds no grass ends it there (the upgrade round
        reopens the game anyway)."""
        s, n, at = self.s, 0, 0
        for dy, look in ((PAN, True), (-PAN, False), (-PAN, True)):
            got = s.pan_by(s.look(), dy, clip=True)
            if not got:
                break
            at += got
            if look:
                n += self._view(at)[1]
        v = s.look()
        if at and v.kind == Kind.VILLAGE:
            s.pan_by(v, -at, clip=True)
        return n

    def _view(self, at: int) -> tuple[int, int]:
        """The obstacles in view (`at`: the pan offset, for the remembered spots): (seen, removed)."""
        s = self.s
        v = s.look()
        if v.kind != Kind.VILLAGE or s._frame is None:
            return 0, 0
        pts = [p for p in candidates(s._frame, s.tpl) if not self._known_not(p, at)]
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
                s.store.add_event(s.sid, "obstacle", f"removed at {p[0]},{p[1]}" + (f" (pan {at})" if at else ""),
                                  ts=s.clock())
                after = s.look()
                if after.kind not in (Kind.VILLAGE, Kind.OBSTACLE):
                    break   # anything else (a builder question): the session's step deals with it, never answered here
                self._leave(after, at)
            elif b.kind == Kind.BUILDING:
                self._not.setdefault(at, []).append(p)
                self._leave(b, at)
            elif b.kind == Kind.VILLAGE:
                self._not.setdefault(at, []).append(p)   # nothing opened: grass or a decoration without a bar
            else:
                break
        return len(pts), removed

    def _leave(self, bar, at: int) -> None:
        """A bar closed on grass: the start view's fixed spot; panned, that spot can be a building (the top view's
        collectors, 12-09), so plain grass from the frame above the bar. Also once the bar shows Cancel (it reads as
        the village then)."""
        s = self.s
        if at == 0 or s._frame is None:
            s.tap(bar, "grass")
            return
        spots = [(x, y) for x, y in colours.grass_spots(s._frame, ring=(0, 10**4)) if y < GRASS_ABOVE]
        if spots:
            s.tap(bar, "open_grass", at=spots[0])
        else:
            s.tap(bar, "grass")

    def _graves(self) -> int:
        """Tombstones go with a tap (Dev): tapped where seen; one that opens a bar was no grave (left, remembered)."""
        s = self.s
        v = s.look()
        if v.kind != Kind.VILLAGE or s._frame is None:
            return 0
        n = 0
        for p in [p for p in candidates(s._frame, s.tpl, graves=True) if not self._known_not(p, 0)][:GRAVES_PER_ROUND]:
            if v.kind != Kind.VILLAGE:
                break
            s.sleep(s.human.delay("tap"))
            s.tap(v, "spot", at=p)
            v = s.look()
            if v.kind in (Kind.BUILDING, Kind.OBSTACLE):
                self._not.setdefault(0, []).append(p)
                s.tap(v, "grass")
                v = s.look()
            else:
                n += 1
        if n:
            s.store.add_event(s.sid, "graves", f"{n} tapped", ts=s.clock())
        return n

    def _known_not(self, p: tuple[int, int], at: int) -> bool:
        return any(abs(p[0] - a) <= MERGE_PX and abs(p[1] - b) <= MERGE_PX for a, b in self._not.get(at, []))


def export_left(village_file, store=None) -> int | None:
    """Obstacles in the last Data Export (`obstacles`: home village only, graves not in it), less those removed since
    (`obstacle` events: the export comes only every few days); None without one."""
    import json
    try:
        d = json.loads(village_file.read_text())
    except (OSError, ValueError):
        return None
    obs = d.get("obstacles") if isinstance(d, dict) else None
    if not isinstance(obs, list):
        return None
    n = sum(int(o.get("cnt", 0)) for o in obs if isinstance(o, dict))
    if store is not None and isinstance(d.get("timestamp"), (int, float)):
        n -= sum(1 for _, _, x in store.events(d["timestamp"], "obstacle") if x.startswith("removed"))
    return max(0, n)
