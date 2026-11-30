import random

import pytest
from synth import frame

from buddy_farmer import session as sess
from buddy_farmer.human import Human
from buddy_farmer.layout import MARKS, NUMBERS
from buddy_farmer.phone import Battery, Box, Dialog
from buddy_farmer.session import Limits, Session
from buddy_farmer.store import Store
from buddy_farmer.templates import Templates
from buddy_shared.android import Stopped

VILLAGE = ["village_battle", "village_build"]


class Clock:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class FakeTouch:
    def __init__(self, phone):
        self.phone = phone
        self.gestures = []

    def install(self):
        pass

    def run(self, frames):
        self.phone.guard()
        self.gestures.append(frames)
        self.phone.on_input(frames)


class FakeStream:
    def install(self):
        pass

    def start(self):
        pass


class Scout:
    """A scouted base: the numbers the scout view shows (loot_*, our gold)."""

    def __init__(self, **nums):
        self.nums = nums


SCOUT_MARKS = ["scout_next", "scout_end"]
PRE_ATTACK = ["army_tab", "army_close", "army_attack"]   # My Army as Find a Match opens it


class FakePhone:
    """Screens as a script: `screens` is a list of (marks or Dialog or "loading"); an input moves to the next one
    unless `stay` says how many inputs a screen takes."""

    def __init__(self, screens, battery=(80, 30.0), guard=lambda: None):
        self.screens = list(screens)
        self.touch = FakeTouch(self)
        self.stream = FakeStream()
        self.level, self.temp = battery
        self.guard = guard
        self.closed = self.screen_is_off = False
        self.reads = 0
        self.cloud_reads = 0

    def current(self):
        return self.screens[0]

    def on_input(self, frames):
        if len(self.screens) > 1:
            self.screens.pop(0)
        self.cloud_reads = 0

    def game_in_front(self):
        return self.current() != "away"

    def dialog(self, force=False):
        c = self.current()
        if isinstance(c, tuple) and c[0] == "in-game":   # a dialog the focus check misses (seen 2026-11-30)
            return c[1] if force else None
        return c if isinstance(c, Dialog) else None

    def frame(self, fresh_after=None):
        self.reads += 1
        c = self.current()
        if c == "clouds":   # Find a Match / Next: the next base after a few frames
            self.cloud_reads += 1
            if self.cloud_reads > 2:
                self.screens.pop(0)
            return frame([])
        if isinstance(c, Scout):
            return frame(SCOUT_MARKS)
        if c == "loading":
            if self.reads > 6:   # the game finishes loading
                self.screens.pop(0)
            return frame([])
        return frame(c) if isinstance(c, list) else frame([])

    def battery(self):
        return Battery(self.level, self.temp, False, 500)

    def open_game(self):
        self.guard()

    def start_input(self):
        pass

    def close_game(self):
        self.guard()
        self.closed = True

    def screen_off(self):
        self.screen_is_off = True

    def close(self):
        pass


class FakeHub:
    def __init__(self):
        self.holds = []

    def hold(self, kind, why=""):
        self.holds.append(kind)


@pytest.fixture
def tpl(tmp_path):
    t = Templates(tmp_path / "tpl")
    for name in MARKS:   # one frame per mark: some share a place (End Battle / Surrender)
        t.cut(name, frame([name]))
    return t


def run(tpl, tmp_path, phone, minutes=10, mode="idle", **lim):
    clock = Clock()
    hub = FakeHub()
    s = Session(phone, tpl, _Reader(phone), Human(random.Random(1)), Store(tmp_path / "f.db"), hub, Limits(**lim),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None, mode=mode)
    reason = s.run(clock() + minutes * 60)
    return s, reason, hub, clock


class _Reader:
    """Village: 1000 of everything, 300,000 gold; a scout view: its `Scout` numbers (missing = unreadable)."""
    glyphs = []

    def __init__(self, phone, gold=300_000):
        self.phone, self.gold = phone, gold

    def read_int(self, frame, box):
        key = next(k for k, b in NUMBERS.items() if b == box)
        c = self.phone.current()
        if isinstance(c, Scout):
            return c.nums.get(key)
        return self.gold if key == "gold" else 1000

    def read_ratio(self, frame, box):
        return (2, 4)


def test_a_session_zooms_collects_idles_and_logs_off(tpl, tmp_path):
    phone = FakePhone(["loading", VILLAGE, VILLAGE + ["bubble_gold"], VILLAGE + ["bubble_elixir"], VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path, phone)
    assert reason == sess.PLANNED and hub.holds == []
    kinds = [a for a in s.store.db.execute("SELECT kind, action FROM actions").fetchall()]
    assert kinds[0] == ("pinch", "zoom_out")
    assert ("tap", "collect_gold") in kinds and ("tap", "collect_elixir") in kinds
    assert s.status.collected == 2 and phone.closed and phone.screen_is_off
    # never quiet for long: the game drops idle players after ~8 min
    ts = [r[0] for r in s.store.db.execute("SELECT ts FROM actions ORDER BY ts")]
    assert max(b - a for a, b in zip(ts, ts[1:])) < 240
    assert s.store.last_reading()["gems"] == 1000
    assert s.store.sessions(0)[0].reason == "planned"


def test_popups_are_closed_with_their_x_and_too_many_hold(tpl, tmp_path):
    phone = FakePhone([VILLAGE, ["popup_close"], VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=3)
    assert reason == sess.PLANNED and ("tap", "close") in s.store.db.execute("SELECT kind, action FROM actions")
    phone = FakePhone([VILLAGE] + [["popup_close"]] * 10)
    _, reason, hub, _ = run(tpl, tmp_path, phone, minutes=10)
    assert reason == sess.HOLD and hub.holds == ["loop"]


def test_an_unknown_screen_holds_and_is_saved(tpl, tmp_path):
    phone = FakePhone([VILLAGE, ["scout_next"]])   # half a scout view: no rule
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=10)
    assert reason == sess.HOLD and hub.holds == ["unknown"]
    assert len(list((tmp_path / "unknown").glob("*.png"))) == 1
    assert not phone.closed   # a hold leaves the phone as it is for Dev


def test_reconnect_dialog_tapped_then_a_new_zoom(tpl, tmp_path):
    d = Dialog("Anyone there?", "", {"RELOAD GAME": Box(489, 620, 356, 144)})
    phone = FakePhone([VILLAGE, d, "loading", VILLAGE])
    s, reason, _, _ = run(tpl, tmp_path, phone, minutes=5)
    acts = s.store.db.execute("SELECT kind, action FROM actions").fetchall()
    assert ("tap", "RELOAD GAME") in acts and acts.count(("pinch", "zoom_out")) == 2


@pytest.mark.parametrize("title, reason", [("Another device is connected", sess.ANOTHER_DEVICE),
                                           ("Maintenance break", sess.MAINTENANCE)])
def test_another_device_and_maintenance_end_the_session(tpl, tmp_path, title, reason):
    phone = FakePhone([VILLAGE, Dialog(title, "", {"OK": Box(0, 0, 9, 9)})])
    s, got, hub, _ = run(tpl, tmp_path, phone)
    assert got == reason and hub.holds == []
    assert ("tap", "OK") not in s.store.db.execute("SELECT kind, action FROM actions").fetchall()


def test_update_and_unknown_dialogs_hold(tpl, tmp_path):
    for title, kind in (("Update required", "update"), ("Something new", "dialog")):
        phone = FakePhone([VILLAGE, Dialog(title, "", {"OK": Box(0, 0, 9, 9)})])
        _, reason, hub, _ = run(tpl, tmp_path, phone)
        assert reason == sess.HOLD and hub.holds == [kind]


@pytest.mark.parametrize("battery, reason", [((25, 30.0), sess.BATTERY), ((80, 41.5), sess.HOT)])
def test_battery_and_heat_end_the_session_and_log_off(tpl, tmp_path, battery, reason):
    phone = FakePhone([VILLAGE], battery=battery)
    _, got, _, _ = run(tpl, tmp_path, phone)
    assert got == reason and phone.closed


def test_the_kill_switch_stops_without_another_input(tpl, tmp_path):
    stop = [False]

    def guard():
        if stop[0]:
            raise Stopped("stopped")
    phone = FakePhone([VILLAGE, VILLAGE + ["bubble_gold"], VILLAGE], guard=guard)
    orig = phone.on_input

    def on_input(frames):
        orig(frames)
        stop[0] = True   # Dev touches the stop file right after the first input
    phone.on_input = on_input
    s, reason, _, _ = run(tpl, tmp_path, phone)
    assert reason == sess.STOPPED and len(phone.touch.gestures) == 1 and not phone.closed


def scouting(n, gold=300_000, cost=350):
    out = []
    for i in range(n):
        gold -= cost
        out += ["clouds", Scout(loot_gold=10_000 * (i + 1), loot_elixir=20_000 + i, gold=gold)]
    return out


def acts(s):
    return s.store.db.execute("SELECT screen, action FROM actions WHERE kind = 'tap'").fetchall()


def test_a_scout_sitting_reads_each_base_then_ends_without_an_attack(tpl, tmp_path):
    phone = FakePhone(["loading", VILLAGE, VILLAGE, ["battle_find"], PRE_ATTACK] + scouting(3) + [VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=10, mode="scout", sitting=(3, 3))
    assert reason == sess.PLANNED and hub.holds == []
    a = acts(s)
    assert a[:6] == [("village", "battle"), ("battle_menu", "find"), ("army", "attack"), ("scout", "next"),
                     ("scout", "next"), ("scout", "end")]
    rows = s.store.searches()
    assert [(r[1], r[2], r[4]) for r in rows] == [(10_000, 20_000, 350), (20_000, 20_001, 350), (30_000, 20_002, 350)]
    assert all(r[5] > 0 for r in rows) and s.status.searches == 3


def test_idle_mode_never_searches(tpl, tmp_path):
    phone = FakePhone(["loading", VILLAGE, VILLAGE, ["battle_find"], PRE_ATTACK] + scouting(3) + [VILLAGE])
    s, _, _, _ = run(tpl, tmp_path, phone, minutes=5, mode="idle")
    assert ("battle_menu", "find") not in acts(s) and s.store.searches() == []


def test_no_sitting_below_the_gold_reserve_or_over_the_daily_cap(tpl, tmp_path):
    phone = FakePhone(["loading", VILLAGE, VILLAGE, ["battle_find"], PRE_ATTACK] + scouting(3) + [VILLAGE])
    s, _, _, _ = run(tpl, tmp_path, phone, minutes=5, mode="scout", scout_gold_min=400_000)
    assert s.store.searches() == []
    phone = FakePhone(["loading", VILLAGE, VILLAGE, ["battle_find"], PRE_ATTACK] + scouting(5) + [VILLAGE])
    s, _, _, _ = run(tpl, tmp_path, phone, minutes=5, mode="scout", sitting=(5, 5), scout_day=2)
    assert len(s.store.searches()) == 2 and acts(s)[4] == ("scout", "end")


def test_an_unreadable_base_is_stored_unread_and_saved_for_glyphs(tpl, tmp_path):
    phone = FakePhone(["loading", VILLAGE, VILLAGE, ["battle_find"], PRE_ATTACK, "clouds", Scout(gold=299_650)]
                      + scouting(1, gold=299_650) + [VILLAGE])
    s, reason, _, _ = run(tpl, tmp_path, phone, minutes=10, mode="scout", sitting=(2, 2))
    rows = s.store.searches()
    assert reason == sess.PLANNED and rows[0][1] is None and rows[1][1] == 10_000
    assert any("unread" in p.name for p in (tmp_path / "unknown").glob("*.png"))


def test_a_next_that_never_brings_a_new_base_holds(tpl, tmp_path):
    base = Scout(loot_gold=5, loot_elixir=6, gold=299_650)
    phone = FakePhone(["loading", VILLAGE, VILLAGE, ["battle_find"], PRE_ATTACK, "clouds", base, base, base])
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=10, mode="scout", sitting=(3, 3))
    assert reason == sess.HOLD and hub.holds == ["loop"] and len(s.store.searches()) == 1


def test_endless_clouds_hold_as_an_unknown_screen(tpl, tmp_path):
    phone = FakePhone(["loading", VILLAGE, VILLAGE, ["battle_find"], PRE_ATTACK, []])
    _, reason, hub, _ = run(tpl, tmp_path, phone, minutes=10, mode="scout")
    assert reason == sess.HOLD and hub.holds == ["unknown"]


def test_a_menu_known_by_its_title_is_closed_by_its_x(tpl, tmp_path):
    """Seen live 2026-11-30: My Army's X was never looked for, so close was refused and the session held."""
    for menu in (["army_tab", "army_close"], ["builder_title", "builder_close"], PRE_ATTACK):
        phone = FakePhone([VILLAGE, menu, VILLAGE])
        s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=3)
        assert reason == sess.PLANNED and hub.holds == [], menu
        assert ("tap", "close") in s.store.db.execute("SELECT kind, action FROM actions").fetchall()


def test_a_paid_next_is_a_new_base_even_unread_and_without_clouds(tpl, tmp_path):
    """Seen live 2026-11-30: Next took (gold −350), no clouds caught, neither base's loot read → wrongly held."""
    phone = FakePhone(["loading", VILLAGE, VILLAGE, ["battle_find"], PRE_ATTACK, "clouds", Scout(gold=299_650),
                       Scout(gold=299_300), VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=10, mode="scout", sitting=(2, 2))
    assert reason == sess.PLANNED and hub.holds == []
    assert [(r[1], r[4]) for r in s.store.searches()] == [(None, 350), (None, 350)]


def test_a_battle_that_started_by_itself_is_ended(tpl, tmp_path):
    phone = FakePhone([VILLAGE, ["battle_damage", "scout_end"], ["results_home"], VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=3)
    assert reason == sess.PLANNED and hub.holds == []
    assert ("battle", "end") in acts(s) and ("results", "home") in acts(s)


def test_a_search_whose_gold_did_not_read_shares_the_next_cost(tpl, tmp_path):
    phone = FakePhone(["loading", VILLAGE, VILLAGE, ["battle_find"], PRE_ATTACK, "clouds",
                       Scout(loot_gold=1, loot_elixir=2), "clouds", Scout(loot_gold=3, loot_elixir=4, gold=299_300),
                       VILLAGE])
    s, reason, _, _ = run(tpl, tmp_path, phone, minutes=10, mode="scout", sitting=(2, 2))
    assert reason == sess.PLANNED and [r[4] for r in s.store.searches()] == [None, 350]


def test_a_battle_with_troops_down_is_left_alone_until_its_results(tpl, tmp_path):
    phone = FakePhone([VILLAGE, ["battle_damage", "battle_surrender"]], )
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=1)
    assert ("battle", "end") not in acts(s) and hub.holds == []


def test_a_dialog_inside_the_game_window_is_still_found(tpl, tmp_path):
    d = Dialog("Anyone there?", "", {"RELOAD GAME": Box(489, 620, 356, 144)})
    phone = FakePhone([VILLAGE, ("in-game", d), "loading", VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=5)
    assert hub.holds == [] and ("inactivity", "RELOAD GAME") in acts(s)


def test_a_reward_chest_is_skipped_and_the_skip_confirmed(tpl, tmp_path):
    phone = FakePhone([VILLAGE, ["chest_skip"], ["confirm_yes", "confirm_no", "confirm_chest"], VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=3)
    assert hub.holds == [] and ("chest", "skip") in acts(s) and ("confirm", "yes") in acts(s)


def test_a_question_nobody_asked_is_cancelled(tpl, tmp_path):
    phone = FakePhone([VILLAGE, ["confirm_okay", "confirm_cancel", "confirm_troops"], VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=3)
    assert ("confirm", "cancel") in acts(s) and ("confirm", "okay") not in acts(s)
