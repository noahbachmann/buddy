import json
import random

import pytest
from synth import frame
from test_gamedata import gd  # noqa: F401  (fixture: the synthetic game data)
from test_planner import village
from test_session import VILLAGE, Clock, FakeHub, FakePhone, tpl  # noqa: F401  (fixture)

from buddy_farmer import session as sess
from buddy_farmer.human import Human
from buddy_farmer.layout import MARKS, row_mark
from buddy_farmer.phone import Box, parse_clip_parcel
from buddy_farmer.screens import Forbidden, Kind, classify, stroke, target
from buddy_farmer.session import Limits, Session
from buddy_farmer.village import Village
from buddy_farmer.store import Store
from buddy_farmer.upgrades import UpgradeConfig, Upgrades

HOME = VILLAGE
PROFILE = ["profile_inbox", "profile_close"]
SETTINGS = PROFILE + ["settings_more"]
MORE = PROFILE + ["settings_back"]
MENU = ["builder_title", "builder_close"]
WINDOW = ["upgrade_time", "upgrade_confirm", "popup_close"]


class Phone(FakePhone):
    """The script plus a clipboard (the export, stamped when Copy is tapped) and the HUD's free builders, one fewer
    per Confirm tapped."""

    def __init__(self, screens, export, clock, free=2):
        super().__init__(screens)
        self.export, self.clock, self.free = export, clock, free
        self.clip = ""
        self.confirms = 0

    def on_input(self, frames):
        c = self.current()
        x, y = frames[0][1][0].x, frames[0][1][0].y   # where the gesture began (full px)
        if isinstance(c, list) and "export_row" in c and 1436 <= x <= 1720:
            self.clip = json.dumps({**self.export, "timestamp": int(self.clock())})
        if isinstance(c, list) and "upgrade_confirm" in c and 1380 <= x <= 1676 and 870 <= y <= 1004:
            self.confirms += 1
        super().on_input(frames)

    def clipboard(self):
        return self.clip


class Reader:
    glyphs = []

    def __init__(self, phone):
        self.phone = phone

    def read_int(self, frame, box):
        return 10**6

    def read_ratio(self, frame, box):
        return (self.phone.free - self.phone.confirms, 4)


def run(tpl, tmp_path, gd, screens, extra, th_yes=0, minutes=3):  # noqa: F811
    clock = Clock()
    phone = Phone(screens, village(extra), clock)
    s = Session(phone, tpl, Reader(phone), Human(random.Random(1)), Store(tmp_path / "f.db"), FakeHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    s.village = Village(upgrades=Upgrades(s, UpgradeConfig(gd, tmp_path / "village.json", th_yes)))
    reason = s.run(clock() + minutes * 60)
    return s, phone, reason


def taps(s):
    return [r for r in s.store.db.execute("SELECT kind, screen, action FROM actions").fetchall()]


EXPORT = [HOME, PROFILE, SETTINGS, MORE, MORE + ["export_row"], MORE + ["export_row"], HOME]   # ends where the round goes on


def test_a_round_reads_the_export_and_starts_the_planned_step(tpl, tmp_path, gd):  # noqa: F811
    screens = ["loading", HOME] + EXPORT + [
        MENU, MENU + [row_mark("Bomb")], WINDOW + ["coin_gold"], MENU, HOME, HOME]
    s, phone, reason = run(tpl, tmp_path, gd, screens, {12000000: [(1, 1), (2, 1)]})
    assert reason == sess.PLANNED and s.hub.holds == []
    t = taps(s)
    assert ("tap", "village", "profile") in t and ("tap", "more_settings", "copy") in t
    assert ("scroll", "more_settings", "down") in t and ("scroll", "builder_menu", "down") in t
    assert ("tap", "builder_menu", "row_bomb") in t and ("tap", "upgrade", "confirm") in t
    assert phone.confirms == 1
    assert json.loads((tmp_path / "village.json").read_text())["timestamp"] > 0
    assert (tmp_path / "village.json").stat().st_mode & 0o077 == 0
    ev = [r[0] for r in s.store.db.execute("SELECT detail FROM events WHERE kind = 'upgrade'")]
    assert ev == ["Bomb → 2, 1,000 gold (data price)"]


def test_a_locked_row_is_closed_and_skipped_for_the_session(tpl, tmp_path, gd):  # noqa: F811
    screens = ["loading", HOME] + EXPORT + [
        MENU + [row_mark("Bomb")], ["locked_title"], HOME, HOME]
    s, phone, reason = run(tpl, tmp_path, gd, screens, {12000000: [(1, 1), (2, 1)]})
    assert reason == sess.PLANNED and s.hub.holds == [] and phone.confirms == 0
    assert ("tap", "locked", "close") in taps(s)
    assert s.village.upgrades._skip == {"Bomb"}


def test_a_window_priced_in_another_resource_is_closed_unpaid(tpl, tmp_path, gd):  # noqa: F811
    screens = ["loading", HOME] + EXPORT + [
        MENU + [row_mark("Bomb")], WINDOW + ["coin_dark"], MENU, HOME, HOME]
    s, phone, _ = run(tpl, tmp_path, gd, screens, {12000000: [(1, 1), (2, 1)]})
    assert phone.confirms == 0 and ("tap", "upgrade", "close") in taps(s)


def test_anything_but_the_menu_after_confirm_holds(tpl, tmp_path, gd):  # noqa: F811
    screens = ["loading", HOME] + EXPORT + [
        MENU + [row_mark("Bomb")], WINDOW + ["coin_gold"], ["confirm_yes", "confirm_no"]]
    s, phone, reason = run(tpl, tmp_path, gd, screens, {12000000: [(1, 1), (2, 1)]})
    assert reason == sess.HOLD and phone.confirms == 1
    assert ("tap", "confirm", "yes") not in taps(s)


def test_a_stale_clipboard_is_no_inventory(tpl, tmp_path, gd):  # noqa: F811
    screens = ["loading", HOME] + EXPORT + [HOME]
    clock = Clock()
    phone = Phone(screens, village({12000000: [(1, 1), (2, 1)]}), clock)
    phone.on_input = lambda frames, p=phone: FakePhone.on_input(p, frames)   # Copy never stamps
    phone.clip = json.dumps({**phone.export, "timestamp": int(clock()) - 3600})
    s = Session(phone, tpl, Reader(phone), Human(random.Random(1)), Store(tmp_path / "f.db"), FakeHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    s.village = Village(upgrades=Upgrades(s, UpgradeConfig(gd, tmp_path / "village.json")))
    s.run(clock() + 120)
    assert not (tmp_path / "village.json").exists()
    assert ("tap", "village", "builders") not in taps(s)


def test_spending_taps_need_the_upgrader(tpl):  # noqa: F811
    w = classify(frame(WINDOW + ["coin_gold"]), tpl)
    assert w.kind == Kind.UPGRADE
    with pytest.raises(Forbidden):
        target(w, "confirm")
    with pytest.raises(Forbidden):
        target(w, "coin_gold", spend=True)   # looked at, never tapped
    b = target(w, "confirm", spend=True)
    m = MARKS["upgrade_confirm"]
    assert (b.x, b.y) == (m.box.x + m.tap.x, m.box.y + m.tap.y)
    menu = classify(frame(MENU + [row_mark("Bomb")]), tpl)
    with pytest.raises(Forbidden):
        target(menu, row_mark("Bomb"))


def test_copy_taps_the_button_beside_the_rows_text(tpl):  # noqa: F811
    s = classify(frame(MORE + ["export_row"], at={"export_row": Box(592, 400, 560, 40)}), tpl)
    assert s.kind == Kind.MORE_SETTINGS
    b = target(s, "copy")
    assert abs(b.x - (592 + 844)) <= 2 and abs(b.y - (400 - 12)) <= 2


def test_scrolling_only_in_the_two_lists(tpl):  # noqa: F811
    assert stroke(classify(frame(MORE), tpl))[0][1] > stroke(classify(frame(MORE), tpl))[1][1]
    stroke(classify(frame(MENU), tpl))
    with pytest.raises(Forbidden):
        stroke(classify(frame(HOME), tpl))


def test_a_row_name_matches_only_at_the_column_start(tpl):  # noqa: F811
    left = frame(MENU + [row_mark("Bomb")], at={row_mark("Bomb"): Box(1712, 600, 120, 36)})
    inside = frame(MENU + [row_mark("Bomb")], at={row_mark("Bomb"): Box(1790, 600, 120, 36)})
    assert row_mark("Bomb") in classify(left, tpl).hits
    assert row_mark("Bomb") not in classify(inside, tpl).hits


def test_the_clipboard_parcel_decodes_to_the_json_text():
    text = '{"tag":"#X","timestamp":1796035767,"buildings":[{"data":1000001,"lvl":7}]}'
    raw = b"\x00" * 16 + "text".encode("utf-16-le") + b"\x00" * 8 + text.encode("utf-16-le") + b"\xff\xff\xff\xff"
    raw += b"\x00" * (-len(raw) % 4)
    words = [int.from_bytes(raw[i:i + 4], "little") for i in range(0, len(raw), 4)]
    lines = [f"  0x{i * 4:08x}: " + " ".join(f"{w:08x}" for w in words[i:i + 4]) + " '....'"
             for i in range(0, len(words), 4)]
    out = "Result: Parcel(\n" + "\n".join(lines) + ")\n"
    assert parse_clip_parcel(out) == text
    assert parse_clip_parcel("Result: Parcel(00000000 '....')") == ""


NEW_AT = {"row_new": Box(1712, 500, 46, 22)}
PLACE_OK = ["place_cancel", "place_ok"]


def test_new_pieces_are_placed_where_the_game_puts_them(tpl, tmp_path, gd, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)   # synthetic marks aren't green
    screens = ["loading", HOME] + EXPORT + [MENU + ["row_new"], PLACE_OK, HOME, MENU + ["row_new"], PLACE_OK,
                                            HOME, MENU, MENU, MENU, MENU, MENU, HOME]
    clock = Clock()
    phone = Phone(screens, village({1000010: [(3, 3)]}), clock)   # one wall short
    phone.frame = lambda fresh_after=None, p=phone: (
        frame(p.current(), at=NEW_AT) if isinstance(p.current(), list) else FakePhone.frame(p))
    s = Session(phone, tpl, Reader(phone), Human(random.Random(1)), Store(tmp_path / "f.db"), FakeHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    s.village = Village(upgrades=Upgrades(s, UpgradeConfig(gd, tmp_path / "village.json")))
    s.run(clock() + 180)
    t = taps(s)
    assert t.count(("tap", "builder_menu", "new")) == 2 and t.count(("tap", "place", "ok")) == 2
    assert s.village.upgrades._no_new


def test_the_builders_hut_row_is_never_bought(tpl):  # noqa: F811
    hut = {"new_builders_hut": Box(1712, 466, 184, 28), "row_new": Box(1712, 500, 46, 22)}
    m = classify(frame(MENU + ["new_builders_hut", "row_new"], at=hut), tpl)
    with pytest.raises(Forbidden):
        target(m, "new", at=(1735, 511), spend=True)
    target(m, "new", at=(1735, 711), spend=True)   # another row
    with pytest.raises(Forbidden):
        target(m, "new", at=(1735, 711))            # not without spend


def test_a_grey_check_cancels_the_ghost(tpl):  # noqa: F811
    g = classify(frame(["place_cancel", "place_grey"], at={"place_cancel": Box(1082, 436, 26, 26)}), tpl)
    assert g.kind == Kind.PLACE
    with pytest.raises(Forbidden):
        target(g, "ok", spend=True)
    target(g, "cancel")


def test_a_check_and_a_cross_apart_are_no_ghost(tpl):  # noqa: F811
    apart = frame(VILLAGE + ["place_cancel", "place_ok"], at={"place_ok": Box(1500, 300, 26, 26)})
    assert classify(apart, tpl).kind == Kind.VILLAGE



def test_a_blocked_ghost_is_dragged_to_grass_then_placed(tpl, tmp_path, gd, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)
    monkeypatch.setattr("buddy_farmer.colours.grass_spots", lambda f: [(700, 600), (1500, 650)])
    grey = ["place_cancel", "place_grey"]
    screens = ["loading", HOME] + EXPORT + [MENU + ["row_new"], grey, PLACE_OK, HOME, MENU, MENU, MENU, MENU, MENU,
                                            HOME]
    clock = Clock()
    phone = Phone(screens, village({1000010: [(3, 3)]}), clock)
    at = {**NEW_AT, "place_cancel": Box(1082, 436, 26, 26)}
    phone.frame = lambda fresh_after=None, p=phone: (
        frame(p.current(), at=at if p.current() == grey else NEW_AT) if isinstance(p.current(), list)
        else FakePhone.frame(p))
    s = Session(phone, tpl, Reader(phone), Human(random.Random(1)), Store(tmp_path / "f.db"), FakeHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    s.village = Village(upgrades=Upgrades(s, UpgradeConfig(gd, tmp_path / "village.json")))
    s.run(clock() + 180)
    t = taps(s)
    assert ("drag", "place", "ghost") in t and t.count(("tap", "place", "ok")) == 1


def test_the_town_halls_warning_is_answered_continue(tpl):  # noqa: F811
    w = classify(frame(["th_warning", "popup_close"]), tpl)
    assert w.kind == Kind.TH_WARNING
    with pytest.raises(Forbidden):
        target(w, "continue")
    target(w, "continue", spend=True)


def test_the_excess_goes_into_walls_a_level_at_a_time(tpl, tmp_path, gd, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.upgrades.MAX_WALL_LEVELS", 1)
    bar = ["wall_more"]
    multi = ["wall_add10", "wall_add1", "wall_upgrade", "builder_close"]
    screens = ["loading", HOME] + EXPORT + [MENU + ["row_wall"], bar, multi] + [multi] * 4 + [
        ["walls_title"], MENU, HOME, HOME]
    clock = Clock()
    phone = Phone(screens, village({1000010: [(1, 14)]}), clock)   # 14 walls at level 1 (synthetic: 4 at 3)
    s = Session(phone, tpl, Reader(phone), Human(random.Random(1)), Store(tmp_path / "f.db"), FakeHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    s.village = Village(upgrades=Upgrades(s, UpgradeConfig(gd, tmp_path / "village.json")))
    s.run(clock() + 180)
    t = taps(s)
    assert t.count(("tap", "wall_multi", "add10")) == 1 and t.count(("tap", "wall_multi", "add1")) == 3
    assert ("tap", "wall_confirm", "okay") in t
    ev = [r[0] for r in s.store.db.execute("SELECT detail FROM events WHERE kind = 'walls'")]
    assert ev == ["14 from level 1 to 2"]


def test_a_wall_question_outside_the_flow_is_cancelled(tpl):  # noqa: F811
    c = classify(frame(["walls_title"]), tpl)
    assert c.kind == Kind.WALL_CONFIRM
    with pytest.raises(Forbidden):
        target(c, "okay")
