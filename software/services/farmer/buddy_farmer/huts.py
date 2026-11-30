"""Builder's huts (#106): the one thing gems buy, and only after Dev's yes on Telegram.

When the HUD's gems reach the next hut's price (the game data's `WORKER_COST_*`: 3rd 500, 4th 1000, 5th 2000) and
fewer than 5 builders exist, the hub asks Dev (Buy / Not now). The answer lands in `huts.json` (written by the
service's main thread, `Hub.answer`); "Not now" isn't asked again for `NO_AGAIN_S`, an unanswered question is
asked again after `ASK_AGAIN_S`. A yes for builder n is used once: the builder menu's Builder's Hut "New" row → the
ghost (dragged to grass if its ✓ is grey) → ✓, then the HUD must show n builders. ⚠️ The screens after the row
were never seen (gems ≥ 500 never happened while the bot ran): anything but a ghost, or anything after ✓ but the
village, holds with the frame saved.
"""

import json
import os
import time
from pathlib import Path

from . import builder, hub
from .layout import NEW_NAME_DY, NUMBERS
from .screens import Kind

MAX_BUILDERS = 5            # the 6th is B.O.B from the Builder Base (#107)
NO_AGAIN_S = 7 * 86400
ASK_AGAIN_S = 3 * 86400


def load(path: Path) -> dict:
    try:
        d = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def save(path: Path, d: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(d))
    os.replace(tmp, path)


class Huts:
    def __init__(self, session, price, state: Path):
        """`price(n)`: gems for the n-th builder (`GameData.hut_price`), None if gems don't buy it."""
        self.s, self.price, self.path = session, price, state
        self._done = False   # tried this session (bought, asked, or held): not again

    def due(self, gems: int | None, builders: tuple[int, int] | None) -> bool:
        if self._done or gems is None or builders is None or builders[1] >= MAX_BUILDERS:
            return False
        n = builders[1] + 1
        p = self.price(n)
        if p is None or gems < p:
            return False
        st, now = load(self.path), self.s.clock()
        if st.get("yes") == n:
            return True
        no = st.get("no") or {}
        if no.get("builder") == n and now - no.get("ts", 0) < NO_AGAIN_S:
            return False
        asked = st.get("asked") or {}
        return not (asked.get("builder") == n and now - asked.get("ts", 0) < ASK_AGAIN_S)

    def run(self, gems: int, builders: tuple[int, int]) -> None:
        self._done = True
        n = builders[1] + 1
        st = load(self.path)
        if st.get("yes") == n:
            self.buy(n)
            return
        p = self.price(n)
        ask = self.s.hub.ask_hut(n, gems, p)
        st["asked"] = {"builder": n, "ask": ask, "ts": self.s.clock()}
        save(self.path, st)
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
        st = load(self.path)
        st.pop("yes", None)
        save(self.path, st)
        ok = r is not None and r[1] == n
        s.store.add_event(s.sid, "hut" if ok else "hut_unsure", f"builder {n}: HUD {r}", ts=s.clock())
        s.log(f"builder's hut {n}: {'bought' if ok else 'not confirmed'} (HUD {r})")
        s._next_reading = 0.0
        if not ok:
            s._save_frame("hut")
            s._hold(hub.UNKNOWN, f"builders after the hut: {r}")
            raise End(HOLD, "hut")


def answer(path: Path, ask_id: str, yes: bool, now: float | None = None) -> bool:
    """Dev's answer to the open hut question (`id`); False if it isn't the open one."""
    st = load(path)
    asked = st.get("asked") or {}
    if asked.get("ask") != ask_id:
        return False
    n = asked["builder"]
    st.pop("asked", None)
    if yes:
        st["yes"] = n
        st.pop("no", None)
    else:
        st["no"] = {"builder": n, "ts": now if now is not None else time.time()}
    save(path, st)
    return True
