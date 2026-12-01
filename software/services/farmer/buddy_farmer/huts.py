"""Builder's huts (#106): the one thing gems buy, and only after Dev's yes on Telegram.

When the HUD's gems reach the next hut's price (the game data's `WORKER_COST_*`: 3rd 500, 4th 1000, 5th 2000) and
fewer than 5 builders exist, the hub asks Dev (Buy / Not now). The answer lands in `huts.json` (written by the
service's main thread, `Hub.answer`; the asking rules: `questions.py`). A yes for builder n is used once: the builder menu's Builder's Hut "New" row → the
ghost (dragged to grass if its ✓ is grey) → ✓, then the HUD must show n builders. ⚠️ The screens after the row
were never seen (gems ≥ 500 never happened while the bot ran): anything but a ghost, or anything after ✓ but the
village, holds with the frame saved.
"""

from pathlib import Path

from . import builder, hub
from .layout import NEW_NAME_DY, NUMBERS
from .questions import HUT, Question
from .screens import Kind

MAX_BUILDERS = 5            # the 6th is B.O.B from the Builder Base (#107)


class Huts:
    def __init__(self, session, price, state: Path):
        """`price(n)`: gems for the n-th builder (`GameData.hut_price`), None if gems don't buy it."""
        self.s, self.price, self.q = session, price, Question(state, HUT)
        self._done = False   # tried this session (bought, asked, or held): not again

    def due(self, gems: int | None, builders: tuple[int, int] | None) -> bool:
        if self._done or gems is None or builders is None or builders[1] >= MAX_BUILDERS:
            return False
        n = builders[1] + 1
        p = self.price(n)
        if p is None or gems < p:
            return False
        return self.q.yes() == n or self.q.may_ask(n, self.s.clock())

    def run(self, gems: int, builders: tuple[int, int]) -> None:
        self._done = True
        n = builders[1] + 1
        if self.q.yes() == n:
            self.buy(n)
            return
        p = self.price(n)
        self.q.asked(n, self.s.hub.ask_hut(n, gems, p), self.s.clock())
        self.s.store.add_event(self.s.sid, "hut_asked", f"builder {n} for {p} gems, {gems} held", ts=self.s.clock())

    def buy(self, n: int) -> None:
        """Dev said yes to builder n: the row, the ghost, ✓; the HUD's total checked."""
        from .pieces import _free_spot, _ok
        from .session import HOLD, End
        s = self.s
        got = builder.open_row(s, lambda m: m.hits.get("new_builders_hut"))
        if got is None:
            s.store.add_event(s.sid, "hut_skip", "no Builder's Hut row", ts=s.clock())
            return
        m, hit = got
        x, y = hit.box.center
        s.sleep(s.human.delay("read"))
        s.tap(m, "buy_hut", at=(x, y + NEW_NAME_DY // 2), gems=True)
        g = s.look()
        if g.kind != Kind.PLACE:
            s._save_frame("hut")
            s._hold(hub.UNKNOWN, f"the Builder's Hut row opened {g.kind.value}")
            raise End(HOLD, "hut")
        g = _free_spot(s, g)
        if not _ok(s, g):
            s.tap(g, "cancel")
            s.store.add_event(s.sid, "hut_skip", "no free spot", ts=s.clock())
            s.back(s.look())
            return
        s.sleep(s.human.delay("read"))
        s.tap(g, "ok", spend=True)
        s.note_gems("builder_hut")
        after = s.look()
        if after.kind not in (Kind.VILLAGE, Kind.BUILDING):
            s._save_frame("hut")
            s._hold(hub.UNKNOWN, f"after placing the Builder's Hut: {after.kind.value}")
            raise End(HOLD, "hut")
        s.back(after)
        s.sleep(1.0)
        r = s.reader.read_ratio(s.phone.frame(), NUMBERS["builders"])
        self.q.used()
        ok = r is not None and r[1] == n
        s.store.add_event(s.sid, "hut" if ok else "hut_unsure", f"builder {n}: HUD {r}", ts=s.clock())
        s.log(f"builder's hut {n}: {'bought' if ok else 'not confirmed'} (HUD {r})")
        s._next_reading = 0.0
        if not ok:
            s._save_frame("hut")
            s._hold(hub.UNKNOWN, f"builders after the hut: {r}")
            raise End(HOLD, "hut")

