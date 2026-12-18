import random

import pytest
from flowphone import FlowPhone
from synth import frame

from buddy_farmer import session as sess
from buddy_farmer.human import Human
from buddy_farmer.layout import NUMBERS
from buddy_farmer.phone import Battery, Box, Dialog
from buddy_farmer.session import Limits, Session
from buddy_farmer.store import Store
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
    """A screen with numbers: a scouted base (loot_*, our gold) by default, or `marks` with any numbers (a battle,
    the results)."""

    def __init__(self, marks=None, **nums):
        self.marks = marks
        self.nums = nums


class Sticky:
    """A screen that stays for `inputs` inputs (a scout view while the Dragons go down)."""

    def __init__(self, screen, inputs):
        self.screen, self.left = screen, inputs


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
        self.closed = self.homed = self.screen_is_off = False
        self.reads = 0
        self.cloud_reads = 0

    def current(self):
        c = self.screens[0]
        return c.screen if isinstance(c, Sticky) else c

    def on_input(self, frames):
        c = self.screens[0]
        if isinstance(c, Sticky) and c.left > 1:
            c.left -= 1
        elif len(self.screens) > 1:
            self.screens.pop(0)
        self.cloud_reads = 0

    def game_in_front(self):
        return self.current() != "away"

    def focus(self):
        return ("other.app", "Main") if self.current() == "away" else ("com.supercell.clashofclans", "GameApp")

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
            return frame(c.marks or SCOUT_MARKS)
        if c == "loading":
            if self.reads > 6:   # the game finishes loading
                self.screens.pop(0)
            return frame([])
        return frame(c) if isinstance(c, list) else frame([])

    def battery(self):
        return Battery(self.level, self.temp, False, 500)

    def open_game(self, tap=None):
        self.guard()
        self.opens = getattr(self, "opens", 0) + 1

    def start_input(self):
        pass

    def close_game(self):
        self.guard()
        self.closed = True

    def home(self):
        self.guard()
        self.homed = True

    def screen_off(self):
        self.screen_is_off = True

    def close(self):
        pass


class FakeHub:
    def __init__(self):
        self.holds = []
        self.images = []
        self.notices = []

    def hold(self, kind, why="", image=None):
        self.holds.append(kind)
        self.images.append(image)

    def notify(self, text):
        self.notices.append(text)


def run(tpl, tmp_path, phone, minutes=10, mode="idle", log=None, **lim):
    clock = Clock()
    hub = FakeHub()
    lim = {"done_tail_s": None, **lim}   # the session rules below play to the planned end; #136's end: own tests
    s = Session(phone, tpl, _Reader(phone), Human(random.Random(1)), Store(tmp_path / "f.db"), hub, Limits(**lim),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=log or (lambda m: None), mode=mode)
    reason = s.run(clock() + minutes * 60)
    return s, reason, hub, clock


class _Reader:
    """Village: 1000 of everything, 300,000 gold; a scout view: its `Scout` numbers (missing = unreadable)."""
    glyphs = []

    def __init__(self, phone, gold=300_000):
        self.phone, self.gold = phone, gold

    def read_int(self, frame, box, coloured=False, right=False):
        key = next(k for k, b in NUMBERS.items() if b == box)
        c = self.phone.current()
        if isinstance(c, Scout):
            return c.nums.get(key)
        return self.gold if key == "gold" else 1000

    def read_ratio(self, frame, box):
        key = next((k for k, b in NUMBERS.items() if b == box), None)
        c = self.phone.current()
        if isinstance(c, Scout) and key in c.nums:   # My Army's counters where a test sets them
            return c.nums[key]
        return ARMY_FULL.get(key, (2, 4))


ARMY_FULL = {"army_space": (200, 200), "spell_space": (7, 7)}   # TH8's camps and factories, full


def test_a_session_zooms_collects_idles_and_logs_off(tpl, tmp_path):
    phone = FakePhone(["loading", VILLAGE, VILLAGE + ["bubble_gold"], VILLAGE + ["bubble_elixir"], VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path, phone)
    assert reason == sess.PLANNED and hub.holds == []
    kinds = [a for a in s.store.db.execute("SELECT kind, action FROM actions").fetchall()]
    assert kinds[0] == ("pinch", "zoom_out")
    assert ("tap", "collect_gold") in kinds and ("tap", "collect_elixir") in kinds
    assert s.status.collected == 2 and phone.homed and not phone.closed and phone.screen_is_off
    # never quiet for long: the game drops idle players after ~8 min
    ts = [r[0] for r in s.store.db.execute("SELECT ts FROM actions ORDER BY ts")]
    assert max(b - a for a, b in zip(ts, ts[1:])) < 240
    assert s.store.last_reading()["gems"] == 1000
    assert s.store.sessions(0)[0].reason == "planned"


def test_nothing_left_to_do_ends_the_session_after_a_short_tail_without_detours(tpl, tmp_path):
    # #136, 12-03: 8.4 h for 877 inputs; idle mode, every builder busy: a person would close the game
    phone = FakePhone(["loading", VILLAGE, VILLAGE + ["bubble_gold"], VILLAGE])
    s, reason, hub, clock = run(tpl, tmp_path, phone, minutes=45, done_tail_s=(75, 20, 240))
    assert reason == sess.DONE and hub.holds == [] and phone.homed and not phone.closed and phone.screen_is_off
    assert s.store.sessions(0)[0].reason == "done"
    assert clock() - 1_800_000_000 < 6 * 60   # the bubble, the tail, the log-off: minutes, not the planned 45
    taps = [a for _, a in acts(s)]
    assert "collect_gold" in taps and not {"grass", "builders", "battle"} & set(taps)


def test_a_sitting_still_to_come_keeps_the_session_going(tpl, tmp_path):
    phone = FakePhone(["loading", VILLAGE, VILLAGE, ["battle_find"], PRE_ATTACK] + scouting(3) + [VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=20, mode="scout", sitting=(3, 3),
                            done_tail_s=(75, 20, 240))
    assert reason == sess.PLANNED and hub.holds == [] and s.status.searches == 3


def test_a_view_left_zoomed_in_closes_the_game_at_log_off_or_restarts_it_for_work(tpl, tmp_path):
    phone = FakePhone(["loading", VILLAGE, VILLAGE])
    clock = Clock()
    s = Session(phone, tpl, _Reader(phone), Human(random.Random(1)), Store(tmp_path / "f.db"), FakeHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    s.rewards.due = lambda *a, **k: False   # the session's rewards done
    s.reopen(lazy=True)   # a round ended in a builder row's zoom: nothing restarted yet
    assert phone.closed is False and getattr(phone, "opens", 0) == 0
    assert s.run(clock() + 30 * 60) == sess.DONE
    assert phone.closed and not phone.homed and phone.opens == 1   # no restart for nothing: closed at log-off
    phone = FakePhone(["loading", VILLAGE, VILLAGE, VILLAGE])
    s = Session(phone, tpl, _Reader(phone), Human(random.Random(1)), Store(tmp_path / "g.db"), FakeHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None, mode="scout")
    s.reopen(lazy=True)
    s.run(clock() + 5 * 60)
    assert phone.opens == 2 and phone.closed   # a sitting due: the game restarted for its start view first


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
    assert hub.images[0] == str(next((tmp_path / "unknown").glob("*.png")))   # sent with the question
    assert not phone.closed and phone.screen_is_off   # a hold leaves the game as it is for Dev, the screen off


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


def test_the_in_game_maintenance_screen_ends_the_session_and_logs_off(tpl, tmp_path):
    phone = FakePhone([VILLAGE, ["maint_banner"]])
    _, got, hub, _ = run(tpl, tmp_path, phone)
    assert got == sess.MAINTENANCE and hub.holds == [] and phone.homed and phone.screen_is_off


def test_another_app_in_front_holds_with_its_name_and_no_picture(tpl, tmp_path):
    phone = FakePhone([VILLAGE, "away"])
    s, reason, hub, _ = run(tpl, tmp_path, phone)
    assert reason == sess.HOLD and hub.holds == ["unknown"] and hub.images == [None]
    detail = s.store.db.execute("SELECT detail FROM events WHERE kind = 'unknown'").fetchone()[0]
    assert detail.endswith("in front: other.app")


def test_update_and_unknown_dialogs_hold(tpl, tmp_path):
    for title, kind in (("Update required", "update"), ("Something new", "dialog")):
        phone = FakePhone([VILLAGE, Dialog(title, "", {"OK": Box(0, 0, 9, 9)})])
        _, reason, hub, _ = run(tpl, tmp_path, phone)
        assert reason == sess.HOLD and hub.holds == [kind]


@pytest.mark.parametrize("battery, reason", [((25, 30.0), sess.BATTERY), ((80, 43.5), sess.HOT)])
def test_battery_and_heat_end_the_session_and_log_off(tpl, tmp_path, battery, reason):
    phone = FakePhone([VILLAGE], battery=battery)
    s, got, _, _ = run(tpl, tmp_path, phone)
    assert got == reason and phone.homed
    assert [(r[1], r[2], r[3]) for r in s.store.battery(0, float("inf"))] == [(s.sid, *battery)]   # logged first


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
    assert reason == sess.STOPPED and len(phone.touch.gestures) == 1 and not phone.closed and not phone.homed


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


def test_my_army_without_attack_is_stored_then_held_the_second_time(tpl, tmp_path):
    covered = ["army_tab", "army_close"]   # 12-04: the Hero Hall's tutorial over Attack!
    once = FakePhone(["loading", VILLAGE, VILLAGE, ["battle_find"], covered, VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path / "a", once, minutes=5, mode="scout", sitting_gap_s=(600, 600))
    assert reason == sess.PLANNED and hub.holds == [] and s.store.searches() == []
    assert [e[0] for e in s.store.db.execute("SELECT kind FROM events WHERE kind = 'no_attack'")] == ["no_attack"]
    assert any("no-attack" in f.name for f in (tmp_path / "a" / "unknown").glob("*.png"))
    twice = FakePhone(["loading", VILLAGE, VILLAGE, ["battle_find"], covered, VILLAGE, ["battle_find"], covered])
    s, reason, hub, _ = run(tpl, tmp_path / "b", twice, minutes=30, mode="scout", sitting_gap_s=(60, 60))
    assert reason == sess.HOLD and len(hub.holds) == 1 and ("army", "attack") not in acts(s)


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


def test_three_unread_offers_in_a_row_end_the_searching(tpl, tmp_path):
    blind = []
    for i in range(3):
        blind += ["clouds", Scout(gold=299_650 - 350 * i)]
    phone = FakePhone(["loading", VILLAGE, VILLAGE, ["battle_find"], PRE_ATTACK] + blind + [VILLAGE])
    s, reason, _, _ = run(tpl, tmp_path, phone, minutes=10, mode="scout", sitting=(5, 5))
    scout = [a for a in acts(s) if a[0] == "scout"]
    assert len(s.store.searches()) == 3 and scout == [("scout", "next")] * 2 + [("scout", "end")] and s._blind
    assert [d for _, _, d in s.store.events(0, "blind")] == ["3 offers unread in a row: no more searches"]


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


def test_an_attack_on_us_is_logged_told_and_left(tpl, tmp_path):
    phone = FakePhone(["loading", Scout(["defense_home", "defense_loot"], lost_gold=547_565, lost_elixir=467_063,
                                        lost_dark=1_800), VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=3)
    assert reason == sess.PLANNED and hub.holds == []
    assert ("defense", "home") in acts(s)
    ev = [d for _, k, d in s.store.events(0) if k == "defense"]
    assert ev == ["0 stars, lost 547,565 gold, 467,063 elixir, 1,800 dark"]   # synthetic frames: no stars drawn
    assert hub.notices == ["we were raided: 0 stars, they took 547,565 gold, 467,063 elixir, 1,800 dark."]


def test_a_search_whose_gold_did_not_read_shares_the_next_cost(tpl, tmp_path):
    phone = FakePhone(["loading", VILLAGE, VILLAGE, ["battle_find"], PRE_ATTACK, "clouds",
                       Scout(loot_gold=1, loot_elixir=2), "clouds", Scout(loot_gold=3, loot_elixir=4, gold=299_300),
                       VILLAGE])
    s, reason, _, _ = run(tpl, tmp_path, phone, minutes=10, mode="scout", sitting=(2, 2))
    assert reason == sess.PLANNED and [r[4] for r in s.store.searches()] == [None, 350]


def test_a_search_never_pays_a_stale_gold_stores_no_cost(tpl, tmp_path):
    """Live 12-02/12-04: our gold read before a raid's loot came in made the next sitting's first search "cost"
    −423,250. The village reads 300,000; the scout view 700,000."""
    phone = FakePhone(["loading", VILLAGE, VILLAGE, ["battle_find"], PRE_ATTACK, "clouds", Scout(gold=700_000),
                       Scout(gold=699_650), VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=10, mode="scout", sitting=(2, 2))
    assert reason == sess.PLANNED and hub.holds == []
    assert [r[4] for r in s.store.searches()] == [None, 350]


def test_a_battle_with_troops_down_is_left_alone_until_its_results(tpl, tmp_path):
    phone = FakePhone([VILLAGE, ["battle_damage", "battle_surrender"]], )
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=1)
    assert ("battle", "end") not in acts(s) and hub.holds == []


def test_a_dialog_inside_the_game_window_is_still_found(tpl, tmp_path):
    d = Dialog("Anyone there?", "", {"RELOAD GAME": Box(489, 620, 356, 144)})
    phone = FakePhone([VILLAGE, ("in-game", d), "loading", VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=5)
    assert hub.holds == [] and ("inactivity", "RELOAD GAME") in acts(s)


def test_a_reward_chest_is_tapped_open_never_skipped(tpl, tmp_path):
    phone = FakePhone([VILLAGE, Sticky(["chest_skip"], 4), ["reward_continue"], VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=3)
    a = acts(s)
    assert hub.holds == [] and a.count(("chest", "open")) == 4 and ("chest", "skip") not in a


def test_the_season_hall_s_chest_is_tapped_through_its_hammer_swings(tpl, tmp_path):
    # 12-12: between taps the swing hides Tap! and Skip; the hall alone still reads as the chest
    phone = FakePhone([VILLAGE, ["room_tap", "chest_skip", "room_scene2"], ["room_scene2"],
                       ["room_tap", "chest_skip", "room_scene2"], ["room_scene2"], ["room_continue"], VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=3)
    a = acts(s)
    assert hub.holds == [] and a.count(("chest", "open")) == 4 and ("chest", "skip") not in a
    assert ("reward", "continue_room") in a


def test_end_battle_s_question_outside_a_raid_ends_the_battle(tpl, tmp_path):
    phone = FakePhone([VILLAGE, ["confirm_okay", "confirm_cancel", "confirm_end"], VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=3)
    assert hub.holds == [] and ("confirm", "end_okay") in acts(s) and ("confirm", "cancel") not in acts(s)


def test_a_question_nobody_asked_is_cancelled(tpl, tmp_path):
    phone = FakePhone([VILLAGE, ["confirm_okay", "confirm_cancel", "confirm_troops"], VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=3)
    assert ("confirm", "cancel") in acts(s) and ("confirm", "okay") not in acts(s)


# --- raids ---

SCOUT_ARMY = SCOUT_MARKS + ["slot_dragon", "slot_rage"]
FARM_ARMY = PRE_ATTACK + ["army_dragon", "army_rage", "army_poison", "troop_bin", "spell_bin"]
TROOPS_DOWN = ["battle_damage", "battle_surrender", "slot_rage", "slot_poison"]
STAR_IN = ["battle_damage", "scout_end", "slot_rage"]
END_Q = ["confirm_okay", "confirm_cancel", "confirm_end"]   # "End Battle?"


def raid_screens(army=FARM_ARMY, offers=((400_000, 300_000),), menu=(["battle_find", "ranked_signed"],)):
    out = ["loading", VILLAGE, VILLAGE, *menu] + (army if isinstance(army[0], (list, Sticky, Scout)) else [army])
    gold = 300_000
    for i, (g, e) in enumerate(offers):
        gold -= 350
        base = Scout(SCOUT_ARMY, loot_gold=g, loot_elixir=e, gold=gold)
        last = i == len(offers) - 1
        out += ["clouds", Sticky(base, 12) if last else base]   # the last one: a pinch, the slot, then 10 drops
    return out + [Sticky(Scout(TROOPS_DOWN, loot_gold=200_000, loot_elixir=100_000), 8),   # 3 Rages, a Poison: slot + drop
                  Scout(STAR_IN, loot_gold=1_000, loot_elixir=500),
                  END_Q,   # the game asks after End Battle (12-02)
                  Scout(["results_home"], won_gold=399_000, won_elixir=299_000, won_dark=0), VILLAGE]


JOIN = ["join_title", "join_close", "join_go"]   # "Join a Tournament" (#135)


def test_a_raid_sitting_signs_up_for_ranked_first(tpl, tmp_path):
    """12-14: "Stay signed up" didn't carry over, the card read Join Tournament again."""
    menu = (["battle_find", "ranked_join"], JOIN, ["battle_find", "ranked_signed"])
    s, reason, hub, _ = run(tpl, tmp_path, FakePhone(raid_screens(menu=menu)), minutes=15, mode="farm")
    assert hub.holds == [] and reason == sess.PLANNED
    a = acts(s)
    assert a[:4] == [("village", "battle"), ("battle_menu", "ranked_join"), ("ranked_join", "join"),
                     ("battle_menu", "find")]
    assert [d for _, _, d in s.store.events(0, "ranked")] == ["signed up"]
    assert len(s.store.raids()) == 1


def test_a_signed_up_card_is_left_and_scouting_never_signs_up(tpl, tmp_path):
    s, _, hub, _ = run(tpl, tmp_path / "a", FakePhone(raid_screens()), minutes=15, mode="farm")
    assert hub.holds == [] and len(s.store.raids()) == 1
    assert [d for _, _, d in s.store.events(0, "ranked")] == ["waiting: signed up"]
    assert not any(a[0] == "battle_menu" and a[1] != "find" for a in acts(s))
    phone = FakePhone(["loading", VILLAGE, VILLAGE, ["battle_find", "ranked_join"], PRE_ATTACK] + scouting(3) + [VILLAGE])
    s, _, _, _ = run(tpl, tmp_path / "b", phone, minutes=10, mode="scout", sitting=(3, 3))
    assert ("battle_menu", "ranked_join") not in acts(s) and s.store.searches()


def test_an_unseen_ranked_card_saves_its_frame_once_and_taps_nothing_on_it(tpl, tmp_path):
    """The battle phase (from ~12-18 06:00) is unwalked: neither Join nor Signed up! shows."""
    s, _, hub, _ = run(tpl, tmp_path, FakePhone(raid_screens(menu=(["battle_find"],))), minutes=15, mode="farm")
    assert hub.holds == [] and len(s.store.raids()) == 1
    (ev,) = [d for _, _, d in s.store.events(0, "ranked")]
    assert ev.startswith("card unseen: ")
    assert any(f.name.endswith("-ranked.png") for f in (tmp_path / "unknown").glob("*.png"))
    assert not any(a[0] == "battle_menu" and a[1] != "find" for a in acts(s))


RANKED_CONFIRM = ["rconfirm_title", "rconfirm_attack"]   # "Confirm Attack" (12-18)


def ranked_screens(count=(0, 6), after=(VILLAGE,)):
    """The battle phase's card (12-18) → My Army → Ranked's one base (no Next) → the drops and spells → results."""
    card = Scout(["battle_find", "ranked_find"], ranked_attacks=count)
    base = Scout(["battle_surrender", "slot_dragon", "slot_rage"], loot_gold=385_000, loot_elixir=385_000)
    return ["loading", VILLAGE, VILLAGE, card, FARM_ARMY, RANKED_CONFIRM, "clouds",
            Sticky(base, 12),   # a pinch, the slot, 10 drops
            Sticky(Scout(TROOPS_DOWN), 8),   # 3 Rages, a Poison
            Scout(["results_home"], won_gold=10_000, won_elixir=9_000, won_dark=0), *after]


def test_ranked_s_battle_phase_attacks_its_one_base_to_the_end(tpl, tmp_path):
    """#135, 12-18: the card reads Find a Match ⚔ 0/6; storages full (no regular raid) don't matter."""
    s, reason, hub, _ = run(tpl, tmp_path, FakePhone(ranked_screens()), minutes=15, mode="farm")
    assert hub.holds == [] and reason == sess.PLANNED
    a = acts(s)
    assert a[:4] == [("village", "battle"), ("battle_menu", "ranked_find"), ("army", "attack"),
                     ("ranked_confirm", "attack")]
    assert ("ranked_scout", "dragons") in a and ("results", "home") in a
    assert not any(act in (("battle", "end"), ("confirm", "end_okay")) or act[1] == "next" for act in a)
    assert [d for _, _, d in s.store.events(0, "ranked")] == ["attack 1 of 6"]
    assert len(s.store.raids(mode="ranked")) == 1 and s.store.raids(mode="battle") == []
    assert s.store.raids(mode="ranked")[0][1:3] == (385_000, 385_000)   # its Available Loot


def test_a_confirm_attack_met_outside_ranked_s_flow_is_cancelled(tpl, tmp_path):
    s, _, hub, _ = run(tpl, tmp_path, FakePhone([VILLAGE, RANKED_CONFIRM, VILLAGE]), minutes=3, mode="farm")
    assert ("ranked_confirm", "cancel") in acts(s) and ("ranked_confirm", "attack") not in acts(s)


def test_ranked_s_count_unread_falls_back_on_our_own_attacks(tpl, tmp_path):
    s, _, hub, _ = run(tpl, tmp_path, FakePhone(ranked_screens(count=None)), minutes=15, mode="farm")
    assert hub.holds == [] and len(s.store.raids(mode="ranked")) == 1
    (ev,) = [d for _, _, d in s.store.events(0, "ranked_count")]
    assert ev.startswith("unread (None, None): 0 of 6 by our raids")
    assert any(f.name.endswith("-ranked-count.png") for f in (tmp_path / "unknown").glob("*.png"))


def test_ranked_s_week_done_goes_on_to_a_regular_raid(tpl, tmp_path):
    menu = (Scout(["battle_find", "ranked_find"], ranked_attacks=(6, 6)),)
    s, _, hub, _ = run(tpl, tmp_path, FakePhone(raid_screens(menu=menu)), minutes=15, mode="farm")
    assert hub.holds == [] and len(s.store.raids(mode="battle")) == 1
    assert [d for _, _, d in s.store.events(0, "ranked")] == ["all 6 of 6 attacks in"]
    assert ("battle_menu", "ranked_find") not in acts(s)


def test_ranked_waits_its_gap_after_the_last_attack(tpl, tmp_path):
    Store(tmp_path / "f.db").add_raid(1, None, "left", {}, {}, 3, 150, "all", ts=1_800_000_000 - 3600, mode="ranked")
    s, _, hub, _ = run(tpl, tmp_path, FakePhone(raid_screens(menu=(Scout(["battle_find", "ranked_find"],
                                                                          ranked_attacks=(1, 6)),))),
                       minutes=15, mode="farm")
    assert hub.holds == [] and s.store.events(0, "ranked") == [] and len(s.store.raids(mode="battle")) == 1
    assert ("battle_menu", "ranked_find") not in acts(s)


def test_an_unseen_screen_after_ranked_s_find_a_match_holds(tpl, tmp_path):
    phone = FakePhone(["loading", VILLAGE, VILLAGE, Scout(["battle_find", "ranked_find"], ranked_attacks=(0, 6)), []])
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=15, mode="farm")
    assert reason == sess.HOLD and len(hub.holds) == 1 and s.store.raids() == []
    assert ("battle_menu", "ranked_find") in acts(s)


def test_a_raid_picks_the_offer_drops_rages_and_poison_ends_and_stores_the_result(tpl, tmp_path):
    phone = FakePhone(raid_screens(offers=((50_000, 40_000), (400_000, 300_000))))
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=15, mode="farm")
    assert hub.holds == [] and reason == sess.PLANNED
    a = acts(s)
    assert ("scout", "next") in a and a.count(("scout", "drop")) == 10
    assert a.count(("battle", "rage")) == 3 and a.count(("battle", "poison")) == 1 and a.count(("battle", "drop")) == 4
    assert ("battle", "end") in a and ("confirm", "end_okay") in a and ("results", "home") in a
    (r,) = s.store.raids()
    # won = the HUD's gain: village after (300,000 gold, 1,000 elixir) − scout before (299,300 gold, unread elixir)
    assert r[1:3] == (400_000, 300_000) and r[4] == 700 and r[5] == 299_000 and r[9] == "stall"
    assert [x[6] for x in s.store.searches()] == [0, 1]   # the attacked one is marked
    drops = s.store.db.execute("SELECT x, y FROM actions WHERE action = 'drop' AND screen = 'scout'").fetchall()
    from buddy_farmer.deploy import in_hud
    assert not any(in_hud(x, y) for x, y in drops)


def _picked(screens):
    """The raid's end replaced: 3 stars bring an event's "Pick a Reward!" (12-18), then the results."""
    i = screens.index(END_Q)
    return screens[:i - 1] + [["reward_pick_title"]] + screens[i + 1:]   # STAR_IN and End Battle? out


@pytest.mark.parametrize("full,card", [((True, True, False), "card2"), ((False, True, True), "card0"),
                                       ((True, True, True), "card1")])
def test_three_stars_pick_a_reward_without_full_and_the_raid_ends(tpl, tmp_path, monkeypatch, full, card):
    # 12-18: twice held as "a battle that never ended" on it
    from buddy_farmer.layout import REWARD_PICK_FULL
    monkeypatch.setattr("buddy_farmer.colours.is_red_text", lambda f, b: any(
        b == x and f_ for x, f_ in zip(REWARD_PICK_FULL, full)))
    s, reason, hub, _ = run(tpl, tmp_path, FakePhone(_picked(raid_screens())), minutes=15, mode="farm")
    a = acts(s)
    assert hub.holds == [] and reason == sess.PLANNED, a
    assert ("reward_pick", card) in a and a.count(("reward_pick", card)) == 1 and ("results", "home") in a
    assert len(s.store.raids()) == 1 and [k for k, _, _ in s.store.events(0, "reward_pick")]


def test_a_pick_that_stays_holds_after_three_taps(tpl, tmp_path, monkeypatch):
    monkeypatch.setattr("buddy_farmer.colours.is_red_text", lambda f, b: False)
    screens = raid_screens()
    i = screens.index(END_Q)
    screens = screens[:i - 1] + [Sticky(["reward_pick_title"], 10)] + screens[i + 1:]
    s, reason, hub, _ = run(tpl, tmp_path, FakePhone(screens), minutes=15, mode="farm")
    assert hub.holds and reason == sess.HOLD
    assert acts(s).count(("reward_pick", "card0")) == sess.PICK_TAPS


def test_a_hero_in_the_bar_goes_in_behind_the_dragons_and_uses_his_ability(tpl, tmp_path):
    # Dev 12-09: the heroes fight when they're there. The Queen's card: tapped, dropped on the Dragons' side,
    # tapped again once she's in (her ability)
    screens = raid_screens()
    i = next(i for i, x in enumerate(screens) if isinstance(x, Sticky))
    base = screens[i].screen
    base.marks = base.marks + ["slot_queen"]
    screens[i] = Sticky(base, 12)
    screens.insert(i + 1, Sticky(Scout(SCOUT_MARKS + ["slot_rage", "slot_queen"], loot_gold=1, loot_elixir=1), 2))
    # once she's down her card rises with a health bar: matched by her face's top (12-10: the King's never was)
    screens[i + 2] = Sticky(Scout(TROOPS_DOWN + ["slot_queen_up"], loot_gold=200_000, loot_elixir=100_000), 9)
    phone = FakePhone(screens)
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=15, mode="farm")
    a = acts(s)
    assert hub.holds == [] and reason == sess.PLANNED, a
    assert a.count(("scout", "queen")) == 1 and a.count(("scout", "drop")) == 11
    assert a.count(("battle", "queen_ability")) == 1 and a.count(("battle", "rage")) == 3 and len(s.store.raids()) == 1
    assert a.index(("scout", "queen")) > max(j for j, x in enumerate(a) if x == ("scout", "dragons"))


def test_a_free_hero_takes_the_upgrading_one_s_slot(tpl, tmp_path, monkeypatch):
    # 12-09: the King upgrading, greyed in the only slot ("0/1 !"): Select Hero, the Queen (in colour) ticked
    from buddy_farmer.layout import ARMY_HEROES_BANG, HERO_PICKS
    pick = ["hero_pick_title"]
    army = [Sticky(FARM_ARMY, 1), pick, pick, FARM_ARMY]
    bang = iter([True])
    monkeypatch.setattr("buddy_farmer.colours.has_badge", lambda f, b: b == ARMY_HEROES_BANG and next(bang, False))
    monkeypatch.setattr("buddy_farmer.colours.is_colourful", lambda f, b: b == HERO_PICKS[1])
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: False)
    phone = FakePhone(raid_screens(army=army))
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=15, mode="farm")
    a = acts(s)
    assert hub.holds == [], a
    assert a[a.index(("army", "heroes")):a.index(("army", "attack")) + 1] == [
        ("army", "heroes"), ("hero_pick", "pick1"), ("hero_pick", "close"), ("army", "attack")]
    assert any(d.endswith("Archer Queen in") for d in
               (r[0] for r in s.store.db.execute("SELECT detail FROM events WHERE kind = 'army'")))


def test_no_free_hero_opens_select_equipment_and_the_raid_goes_without(tpl, tmp_path, monkeypatch):
    # 12-09: King and Queen both upgrading: the slot opens Select Equipment (no Select Hero): closed, no hold
    from buddy_farmer.layout import ARMY_HEROES_BANG
    equip = ["equip_pick_title"]
    army = [Sticky(FARM_ARMY, 1), equip, FARM_ARMY]
    bang = iter([True])
    monkeypatch.setattr("buddy_farmer.colours.has_badge", lambda f, b: b == ARMY_HEROES_BANG and next(bang, False))
    phone = FakePhone(raid_screens(army=army))
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=15, mode="farm")
    a = acts(s)
    assert hub.holds == [], a
    assert a[a.index(("army", "heroes")):a.index(("army", "attack")) + 1] == [
        ("army", "heroes"), ("equip_pick", "close"), ("army", "attack")]
    assert any(d.endswith("no hero free") for d in
               (r[0] for r in s.store.db.execute("SELECT detail FROM events WHERE kind = 'army'")))


def my_army(marks, troops, spells):
    """My Army with its counters: (used, cap) each."""
    return Scout(PRE_ATTACK + marks, army_space=troops, spell_space=spells)


def army_events(s):
    return [r[0] for r in s.store.db.execute("SELECT detail FROM events WHERE kind = 'army'")]


def test_the_army_is_fixed_once_when_it_isn_t_the_farming_army(tpl, tmp_path):
    army = [my_army(["troop_bin", "spell_bin"], (200, 200), (7, 7)),              # Barch, some spells
            ["confirm_okay", "confirm_cancel", "confirm_troops"],
            my_army(["spell_bin"], (0, 200), (7, 7)),                            # troops gone
            Sticky(["train_label", "train_dragon"], 10), ["train_label"],        # 10 Dragons, the card greys
            my_army(["army_dragon", "troop_bin", "spell_bin"], (200, 200), (7, 7)),
            ["confirm_okay", "confirm_cancel", "confirm_spells"],
            my_army(["army_dragon", "troop_bin"], (200, 200), (0, 7)),
            Sticky(["spell_label", "spell_rage"], 3), ["spell_label", "spell_poison"], ["spell_label"],
            my_army(["army_dragon", "army_rage", "army_poison", "troop_bin", "spell_bin"], (200, 200), (7, 7))]
    phone = FakePhone(raid_screens(army=army))
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=15, mode="farm")
    a = acts(s)
    assert hub.holds == [], a
    assert a.count(("train", "dragon")) == 10 and a.count(("spells", "rage")) == 3 and a.count(("spells", "poison")) == 1
    assert a.count(("confirm", "okay")) == 2 and ("army", "attack") in a and len(s.store.raids()) == 1
    assert army_events(s) == ["farming army checked: 10 Dragons, 3 Rage, 1 Poison (200/200, 7/7)"]


def test_new_space_is_filled_and_attacked_with(tpl, tmp_path):
    # 12-15: Army Camps at 7 (200/220) and Spell Factory 4 (9/9, 4 Rage): "checked" every session on the x10 / x3
    # marks, 10 Dragons and 3 Rages went down
    farm = ["army_dragon", "army_rage", "army_poison", "troop_bin", "spell_bin"]
    army = [my_army(farm, (200, 220), (7, 9)),
            Sticky(["train_label", "train_dragon"], 1), ["train_label"],        # the 11th Dragon, the card greys
            my_army(farm, (220, 220), (7, 9)),
            Sticky(["spell_label", "spell_rage"], 1), ["spell_label"],           # the 4th Rage: full
            my_army(farm, (220, 220), (9, 9))]
    screens = raid_screens(army=army)
    i = next(i for i, x in enumerate(screens) if isinstance(x, Sticky) and isinstance(x.screen, Scout))
    screens[i] = Sticky(screens[i].screen, 13)           # a pinch, the slot, 11 drops
    screens[i + 1] = Sticky(screens[i + 1].screen, 10)   # 4 Rages, a Poison: slot + drop
    phone = FakePhone(screens)
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=15, mode="farm")
    a = acts(s)
    assert hub.holds == [], a
    assert ("army", "bin_troops") not in a and ("army", "bin_spells") not in a   # nothing foreign: topped up
    assert a.count(("train", "dragon")) == 1 and a.count(("spells", "rage")) == 1 and ("spells", "poison") not in a
    assert army_events(s) == ["farming army checked: 11 Dragons, 4 Rage, 1 Poison (220/220, 9/9)"]
    assert a.count(("scout", "drop")) == 11
    assert a.count(("battle", "rage")) == 4 and a.count(("battle", "poison")) == 1


def test_an_army_that_won_t_fill_holds(tpl, tmp_path):
    farm = ["army_dragon", "army_rage", "army_poison", "troop_bin", "spell_bin"]
    army = [my_army(farm, (200, 220), (9, 9)), ["train_label"],   # the Dragon's card grey: nothing taps
            my_army(farm, (200, 220), (9, 9))]
    phone = FakePhone(raid_screens(army=army))
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=15, mode="farm")
    assert reason == sess.HOLD and hub.holds == ["unknown"] and s.store.raids() == []


def test_dragons_left_in_the_bar_go_down_again_one_by_one(tpl, tmp_path):
    # 12-10 18:33: 5 of 10 fell on the red zone of a building at the map's edge ("x5" still in the bar): held
    screens = raid_screens()
    i = next(i for i, x in enumerate(screens) if isinstance(x, Sticky))
    screens.insert(i + 1, Sticky(Scout(SCOUT_ARMY, loot_gold=1, loot_elixir=1), 4))   # two more drops (card + drop)
    phone = FakePhone(screens)
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=15, mode="farm")
    a = acts(s)
    assert hub.holds == [] and reason == sess.PLANNED, a
    assert a.count(("scout", "drop")) == 12 and a.count(("scout", "dragons")) == 3 and len(s.store.raids()) == 1


def test_drops_that_did_not_go_in_hold(tpl, tmp_path):
    screens = raid_screens()
    i = next(i for i, x in enumerate(screens) if isinstance(x, Sticky))
    screens[i + 1:] = [Scout(SCOUT_ARMY, loot_gold=1, loot_elixir=1)]   # all 10 Dragons still in the bar
    phone = FakePhone(screens)
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=15, mode="farm")
    assert reason == sess.HOLD and hub.holds == ["unknown"] and s.store.raids() == []


def test_no_raid_below_the_threshold_or_in_scout_mode(tpl, tmp_path):
    phone = FakePhone(raid_screens(offers=((50_000, 40_000),) * 3))
    s, _, _, _ = run(tpl, tmp_path, phone, minutes=6, mode="farm", raid_searches=3)
    assert ("scout", "drop") not in acts(s) and s.store.raids() == []
    phone = FakePhone(raid_screens())
    s, _, _, _ = run(tpl, tmp_path, phone, minutes=6, mode="scout")
    assert ("scout", "drop") not in acts(s) and ("army", "bin_troops") not in acts(s)


def test_the_star_bonus_is_claimed_and_its_chest_tapped_open(tpl, tmp_path):
    phone = FakePhone([VILLAGE, ["bonus_claim"], Sticky(["chest_tap"], 4), ["reward_continue"], ["popup_close"],
                       VILLAGE])   # a popup right after: its own count
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=3)
    a = acts(s)
    assert hub.holds == [] and ("star_bonus", "claim") in a and a.count(("chest", "open")) == 4
    assert ("reward", "continue") in a


def test_a_chest_that_never_opens_holds(tpl, tmp_path):
    phone = FakePhone([VILLAGE] + [["chest_tap"]] * 30)
    _, reason, hub, _ = run(tpl, tmp_path, phone, minutes=10)
    assert reason == sess.HOLD and hub.holds == ["loop"]


def test_no_raid_into_full_storages(tpl, tmp_path):
    from types import SimpleNamespace
    from buddy_farmer.gamedata import Item, Level
    from buddy_farmer.inventory import Inventory, Piece
    s, _, _, _ = run(tpl, tmp_path, FakePhone(["loading", VILLAGE, VILLAGE]), minutes=1)
    th = Item("building", "Town Hall", 1, [Level(1, stores=(1_000_000, 1_000_000, 0))])
    s.village = SimpleNamespace(upgrades=SimpleNamespace(inv=Inventory([Piece(th, 1)])))
    s.status.reading = {"gold": 800_000, "elixir": 850_000}
    assert s._room()                                  # 350k room
    s.status.reading = {"gold": 1_000_000, "elixir": 950_000}
    assert not s._room() and not s._room()           # 50k: no raid, noted once
    assert len(s.store.events(0, "raid_skip")) == 1
    s.status.reading = {"gold": 1_250_000, "elixir": 500_000}
    assert s._space() == {"gold": 0, "elixir": 500_000}   # overfilled by a reward: 0, not negative
    s.village = SimpleNamespace(upgrades=SimpleNamespace(inv=None))
    assert s._room() and s._space() is None          # no export yet: room assumed


def test_full_gold_and_elixir_still_raid_for_dark(tpl, tmp_path):
    # Dev 12-06: 6M / 6M full, 34k of 80k dark, every builder busy: the bot sat idle all afternoon
    from types import SimpleNamespace
    from buddy_farmer.gamedata import Item, Level
    from buddy_farmer.inventory import Inventory, Piece
    s, _, _, _ = run(tpl, tmp_path, FakePhone(["loading", VILLAGE, VILLAGE]), minutes=1)
    th = Item("building", "Town Hall", 1, [Level(1, stores=(6_000_000, 6_000_000, 80_000))])
    s.village = SimpleNamespace(upgrades=SimpleNamespace(inv=Inventory([Piece(th, 1)])))
    assert s._need().dark == 75
    s.status.reading = {"gold": 6_000_000, "elixir": 6_000_000, "dark": 33_744}
    assert s._room()                                  # 46k dark × 75
    s.status.reading = {"gold": 6_000_000, "elixir": 6_000_000, "dark": 78_000}
    assert not s._room()                              # 2k dark × 75 = 150k: not worth a raid
    assert "2,000 dark" in s.store.events(0, "raid_skip")[0][-1]


def test_a_number_read_differently_twice_keeps_its_last_value_for_the_room_check(tpl, tmp_path):
    # 12-02 10:31: gold unread → room assumed → a raid with 120k room
    from types import SimpleNamespace
    from buddy_farmer.gamedata import Item, Level
    from buddy_farmer.inventory import Inventory, Piece
    s, _, _, _ = run(tpl, tmp_path, FakePhone(["loading", VILLAGE, VILLAGE]), minutes=1)
    th = Item("building", "Town Hall", 1, [Level(1, stores=(1_000_000, 1_000_000, 0))])
    s.village = SimpleNamespace(upgrades=SimpleNamespace(inv=Inventory([Piece(th, 1)])))
    s.status.reading = {"gold": 900_000, "elixir": 950_000}
    reads = iter([{"gold": 910_000, "elixir": 950_000}, {"gold": 920_000, "elixir": 950_000}])
    s._numbers = lambda f: next(reads)
    s._read_numbers()
    assert s.status.reading == {"gold": 900_000, "elixir": 950_000} and not s._room()


def test_the_hud_is_read_again_while_it_counts_down_after_a_spend():
    from types import SimpleNamespace
    frames = iter([0, 1, 2, 2, 2, 2])                  # the gold counts 5.40M → 5.39M → settles
    gold = {0: 5_401_000, 1: 5_398_500, 2: 5_395_850}
    fake = SimpleNamespace(phone=SimpleNamespace(frame=lambda: next(frames)), sleep=lambda s: None,
                           reader=SimpleNamespace(read_int=lambda f, box, coloured=False, right=False:
                                                  gold[f] if box == NUMBERS["gold"] else 1000))
    assert Session._hud(fake) == {"gold": 5_395_850, "elixir": 1000, "dark": 1000}


def test_a_ghost_left_by_a_hold_is_cancelled_never_placed(tpl, tmp_path):
    """Seen live 2026-12-02: a trap's next ghost stayed up after a hold; ✓ would pay for it."""
    phone = FakePhone([VILLAGE, ["place_cancel", "place_ok"], VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=3)
    taps = s.store.db.execute("SELECT kind, action FROM actions").fetchall()
    assert reason == sess.PLANNED and hub.holds == [] and ("tap", "cancel") in taps and ("tap", "ok") not in taps


def test_the_drill_s_bubble_is_collected_only_with_room(tpl, tmp_path, monkeypatch):
    phone = FakePhone(["loading", VILLAGE, VILLAGE + ["bubble_dark"], VILLAGE])
    s, _, _, _ = run(tpl, tmp_path, phone, minutes=3)
    assert ("tap", "collect_dark") in s.store.db.execute("SELECT kind, action FROM actions").fetchall()
    monkeypatch.setattr(sess.Session, "_space", lambda self: {"gold": 0, "elixir": 0, "dark": 0})
    phone = FakePhone(["loading", VILLAGE, VILLAGE + ["bubble_dark"], VILLAGE + ["bubble_dark"], VILLAGE])
    s, _, _, _ = run(tpl, tmp_path / "full", phone, minutes=3)
    assert ("tap", "collect_dark") not in s.store.db.execute("SELECT kind, action FROM actions").fetchall()


class Attacked(FlowPhone):
    """A game start into an attack on us (12-03 13:08): the live view for `reads` frames, then its results."""

    def __init__(self, tpl, reads):
        super().__init__(tpl, {"attack": ["attack_banner", "defense_loot"], "results": ["defense_home", "defense_loot"],
                               "home": VILLAGE}, {("results", "home"): "home"}, "attack", loading_reads=0)
        self.left = reads

    def frame(self, fresh_after=None):
        if self.name == "attack":
            self.left -= 1
            if self.left < 0:
                self.name = "results"
        return super().frame(fresh_after)

    def current(self):   # `_Reader`: no scout numbers here
        return None


def test_an_attack_still_running_is_watched_untouched_then_left_by_its_results(tpl, tmp_path):
    phone = Attacked(tpl, reads=30)
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=5)
    assert reason == sess.PLANNED and hub.holds == []
    assert phone.trail[0] == ("results", "home")   # not a single input before its results
    assert [k for _, k, _ in s.store.events(0) if k in ("attacked", "defense")] == ["attacked", "defense"]


def test_an_attack_that_never_ends_holds(tpl, tmp_path):
    phone = Attacked(tpl, reads=10**6)
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=15)
    assert reason == sess.HOLD and len(hub.holds) == 1 and phone.trail == []


BUBBLE = ["tut_bubble", "tut_bubble_r"]
BUBBLE_ON_WINDOW = BUBBLE + ["popup_close"]


def test_a_guide_is_tapped_through_and_its_arrow_followed(tpl, tmp_path):
    """The Blacksmith's (#137, 12-10): bubbles over the village, the arrow over the Blacksmith, bubbles over its
    window, the explainer's Continue, the window closed by its X."""
    arrow = VILLAGE + ["tut_arrow"]
    phone = FakePhone([VILLAGE, BUBBLE, ["tut_card", "tut_card_r"], arrow, BUBBLE_ON_WINDOW, BUBBLE_ON_WINDOW,
                       ["tut_continue", "popup_close"], ["popup_close"], VILLAGE])
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=3)
    a = acts(s)
    assert hub.holds == []
    assert a.count(("tutorial", "next")) == 3 and ("tutorial", "next_card") in a and ("tutorial", "continue") in a and ("village", "point") in a
    assert a.index(("village", "point")) < a.index(("tutorial", "continue")) < a.index(("popup", "close"))
    ev = [d for _, _, d in s.store.events(0, "tutorial")]
    assert len(ev) == 2 and ev[0].startswith("a guide tapped through") and ev[1].startswith("the arrow followed")


def test_an_arrow_without_a_guide_is_left_alone(tpl, tmp_path):
    phone = FakePhone([VILLAGE + ["tut_arrow"]] * 3)
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=2)
    assert ("village", "point") not in acts(s) and hub.holds == []


def test_a_guide_that_never_ends_holds(tpl, tmp_path):
    phone = FakePhone([VILLAGE] + [BUBBLE, VILLAGE + ["tut_arrow"]] * 40)
    s, reason, hub, _ = run(tpl, tmp_path, phone, minutes=20)
    assert reason == sess.HOLD and hub.holds == ["loop"]


def test_a_hud_read_that_fails_keeps_its_reads_and_live_frames(tpl, tmp_path):
    class Flaky:   # gold flickers between two values; the builders counter reads once, then not
        def __init__(self):
            self.n, self.ratios = 0, [(1, 4), None]

        def read_int(self, f, box, coloured=False, right=False):
            self.n += 1
            return 7_704_490 + (self.n // 3) % 2 if box is NUMBERS["gold"] else 1000

        def read_ratio(self, f, box):
            return self.ratios.pop(0)
    phone = FakePhone([VILLAGE])
    clock = Clock()
    s = Session(phone, tpl, Flaky(), Human(random.Random(1)), Store(tmp_path / "f.db"), FakeHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    assert "gold" not in s._hud()
    why, frames = s.misread
    assert why.startswith("gold 77044") and "elixir" not in why and len(frames) == 2
    assert s.free_builders() is None
    assert s.misread[0] == "builders 1/4 then unread" and len(s.misread[1]) == 2
