"""The books (#106): which running upgrade a book pays most on (pure), and the walk on a flow phone."""

import json
import random

import pytest
from test_gamedata import gd  # noqa: F401  (fixture: the synthetic game data)
from test_planner import village
from test_session import Clock, FakeHub
from test_upgrades import MENU, Game, Reader, events

from buddy_farmer import books, builder
from buddy_farmer.human import Human
from buddy_farmer.inventory import from_export
from buddy_farmer.layout import MARKS, NUMBERS, RUN_HEADER_DY, RUN_NAME_X, RUN_PITCH, RUN_Y0
from buddy_farmer.pace import Pace
from buddy_farmer.phone import Box
from buddy_farmer.screens import Forbidden, Kind, classify, target
from buddy_farmer.session import Limits, Session
from buddy_farmer.store import Store
from buddy_farmer.upgrades import UpgradeConfig, Upgrades
from buddy_farmer.village import Village

H = 3600
TS = 1_000_000


def export(running: dict[int, tuple[int, int]], extra=None) -> dict:
    """The synthetic TH3 village with `running`: GlobalID → (level, seconds left) on one more piece of it."""
    d = village(extra)
    kinds = {1: "buildings", 12: "traps", 28: "heroes"}
    for gid, (lvl, left) in running.items():
        key = kinds[gid // 1_000_000]
        d[key] = [e for e in d[key] if e["data"] != gid] + [{"data": gid, "lvl": lvl, "timer": left}]
    return {**d, "timestamp": TS}


@pytest.fixture
def no_floor(monkeypatch):
    """The synthetic data's steps run minutes to hours: the day's floor would stop every one."""
    monkeypatch.setattr(books, "MIN_LEFT_S", 0)


def test_a_book_goes_on_the_longest_running_step_once_it_is_most_of_the_longest_left(gd, no_floor):  # noqa: F811
    # Gold Storage 2 → 3 takes 2 h, the longest step at TH3: the bar is 1.5 h
    inv = from_export(export({1000002: (2, 100 * 60), 1000008: (3, 50 * 60)}), gd)
    (u,) = books.pick(inv, gd, TS, books=("building",))
    assert (u.piece.item.name, u.left, u.bar) == ("Gold Storage", 100 * 60, 1.5 * H)
    assert str(u) == "Book of Building on Gold Storage → 3, 1.7 h left (bar 1.5 h)"
    assert books.pick(inv, gd, TS + 11 * 60, books=("building",)) == []   # 89 min left: under the bar


def test_the_game_s_pace_scales_the_bar(gd, no_floor, tmp_path):  # noqa: F811
    (tmp_path / "pace.json").write_text(json.dumps({"builder": 0.5}))
    inv = from_export(export({1000008: (3, 40 * 60)}), gd)   # Cannon 3 → 4: 1 h, the longest: bar 45 min, × 0.5
    assert [u.piece.item.name for u in books.pick(inv, gd, TS, Pace(tmp_path / "pace.json"))] == ["Cannon"]
    assert books.pick(inv, gd, TS) == []


def test_never_on_less_than_a_day(gd):  # noqa: F811
    inv = from_export(export({1000002: (2, 2 * H)}), gd)   # the whole longest step left: still hours
    assert books.pick(inv, gd, TS) == []


def test_the_next_town_hall_counts_while_there_is_one(gd):  # noqa: F811
    assert books.longest(from_export(export({}, {1000001: [(2, 1)]}), gd), gd, "building") == H   # TH 3: 1 h
    assert books.longest(from_export(export({}), gd), gd, "building") == 0   # TH3 is the top, the rest maxed


def test_the_book_of_heroes_weighs_hero_steps_only(gd, no_floor):  # noqa: F811
    # King 2 → 3: 4 h; a building running longer doesn't count for this book
    inv = from_export(export({28000000: (2, 3.5 * H), 1000002: (2, 100 * 60)}), gd)
    hero = [u for u in books.pick(inv, gd, TS) if u.book == "hero"]
    assert [(u.piece.item.name, u.bar) for u in hero] == [("Barbarian King", 3 * H)]


def test_the_running_rows_are_ordered_by_their_end(gd):  # noqa: F811
    inv = from_export(export({1000002: (2, 3 * H), 28000000: (2, H), 1000008: (3, 2 * H)}), gd)
    assert [p.item.name for p in books.running(inv)] == ["Barbarian King", "Cannon", "Gold Storage"]


def test_a_running_row_is_tapped_only_on_a_name_in_the_menu_s_top(tpl):
    from synth import frame
    m = classify(frame(MENU), tpl)
    assert m.kind == Kind.BUILDER_MENU
    target(m, "run_row", at=(RUN_NAME_X, 182), spend=True)
    for at, spend in (((RUN_NAME_X, 182), False), ((RUN_NAME_X + 5, 182), True), ((RUN_NAME_X, 900), True)):
        with pytest.raises(Forbidden):
            target(m, "run_row", at=at, spend=spend)


# The game for the walk: the builder menu with two running rows (Cannon ends first, then the Gold Storage), the
# storage's row selects it (its bar beside the menu), its book asks, the book's button finishes it.
def header(n: int) -> dict:
    """The "Suggested upgrades" header under n running rows (#143)."""
    y = RUN_Y0 + (n - 1) * RUN_PITCH + RUN_HEADER_DY
    return {"run_header": Box(1780, y - 13, 270, 26)}


class RunTimes:
    """The rows' time font: each row's text (#143)."""
    def __init__(self, texts):
        self.texts = texts

    def read(self, frame, box):
        i = round((box.y - NUMBERS["run_time"].y) / RUN_PITCH)
        return self.texts[i] if i < len(self.texts) else None


@pytest.fixture(autouse=True)
def run_times(monkeypatch):
    times = RunTimes(["50MM", "1H40MM"])   # the Cannon's, the storage's
    monkeypatch.setattr(builder, "run_reader", lambda s: times)
    return times


ROWS = header(2)
SELECTED = MENU + ["bar_cancel", "village_battle"]
BAR = {"book_bar": Box(900, 866, 170, 166)}   # right of Info (the cut's place overlaps the synthetic Cancel)
SCREENS = {"menu": MENU + ["run_header"], "picked": SELECTED + ["book_bar"],
           "nobook": SELECTED, "ask": ["finish_title", "finish_close", "finish_building"],
           "ask_other": ["finish_title", "finish_close", "finish_hero"]}
EDGES = {("ask", "use_building"): "picked", ("ask", "close"): "picked", ("ask_other", "close"): "picked",
         ("picked", "close"): "home", ("nobook", "close"): "home", ("picked", "book"): "ask"}


def run(tpl, tmp_path, gd, row_to="picked", edges=None, before=None, rows=ROWS, model=None):  # noqa: F811
    """`model(clock)`: the bot's model of the village as an earlier session left it (#143)."""
    clock = Clock()
    ex = export({1000002: (2, 100 * 60), 1000008: (3, 50 * 60)})
    phone = Game(tpl, ex, clock, screens=SCREENS, edges={**EDGES, **(edges or {})}, free=0,
                 effects={("ask", "use_building"): lambda p: setattr(p, "free", p.free + 1)},
                 at={"menu": rows, "picked": BAR})
    phone.edges[("menu", "tap")] = row_to   # the row is a computed point: "tap" to the flow phone
    store = Store(tmp_path / "f.db")
    if before:
        before(store, clock)
    s = Session(phone, tpl, Reader(phone), Human(random.Random(1)), store, FakeHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    if model:
        (tmp_path / "inventory.json").write_text(model(clock).to_json())
    s.village = Village(upgrades=Upgrades(s, UpgradeConfig(gd, tmp_path / "village.json",
                                                        pace_file=tmp_path / "pace.json",
                                                        model_file=tmp_path / "inventory.json")))
    return s, phone, s.run(clock() + 3 * 60)


def test_a_book_finishes_the_storage_from_its_row(tpl, tmp_path, gd, no_floor, monkeypatch):  # noqa: F811
    monkeypatch.setattr(books, "SHARE", 0.0)   # the flow's clock runs from 0: every running step clears the bar
    s, phone, _ = run(tpl, tmp_path, gd)
    assert s.hub.holds == []
    assert ("menu", "tap") in phone.trail and ("picked", "book") in phone.trail
    assert ("ask", "use_building") in phone.trail
    (detail,) = events(s, "book")
    assert detail.startswith("Book of Building on Gold Storage → 3")
    assert s.village.upgrades.inv.levels("building", "Gold Storage")[3] == 1


def test_the_rows_tapped_is_the_targets_by_the_order(tpl, tmp_path, gd, no_floor, monkeypatch):  # noqa: F811
    monkeypatch.setattr(books, "SHARE", 0.0)
    taps = []
    real = Session.tap

    def tap(self, screen, action, *a, **k):
        if action == "run_row":
            taps.append(k["at"])
        return real(self, screen, action, *a, **k)
    monkeypatch.setattr(Session, "tap", tap)
    run(tpl, tmp_path, gd)
    y = RUN_Y0 + RUN_PITCH   # the storage ends last: the second row
    assert taps and all(abs(at[1] - y) <= 4 and at[0] == RUN_NAME_X for at in taps)


def test_no_book_held_is_noted_and_not_looked_for_again_that_day(tpl, tmp_path, gd, no_floor,  # noqa: F811
                                                                 monkeypatch):
    monkeypatch.setattr(books, "SHARE", 0.0)
    s, phone, _ = run(tpl, tmp_path, gd, row_to="nobook")
    assert ("nobook", "book") not in phone.trail
    assert events(s, "book") == ["none: Book of Building (Gold Storage)"]
    assert books.held_none(s.store, s.clock(), "building") and not books.held_none(s.store, s.clock(), "hero")


def test_a_row_count_off_the_export_uses_nothing(tpl, tmp_path, gd, no_floor, monkeypatch):  # noqa: F811
    monkeypatch.setattr(books, "SHARE", 0.0)
    # the menu shows one row where the export has two running (Dev started or finished one by hand)
    s, phone, _ = run(tpl, tmp_path, gd, rows=header(1))
    assert ("menu", "tap") not in phone.trail
    assert events(s, "book_skip") == ["Book of Building on Gold Storage: 1 running rows, the model 2"]


def test_a_popup_offering_another_book_is_closed(tpl, tmp_path, gd, no_floor, monkeypatch):  # noqa: F811
    monkeypatch.setattr(books, "SHARE", 0.0)
    s, phone, _ = run(tpl, tmp_path, gd, edges={("picked", "book"): "ask_other"})
    assert ("ask_other", "close") in phone.trail and not any(a.startswith("use_") for _, a in phone.trail)
    assert events(s, "book_skip") == ["Book of Building on Gold Storage: the popup offers another item"]


def test_the_book_s_buttons_need_the_caller_s_spend(tpl):
    from synth import frame
    q = classify(frame(SCREENS["ask"]), tpl)
    assert q.kind == Kind.FINISH_ITEM
    target(q, "use_building", spend=True)
    with pytest.raises(Forbidden):
        target(q, "use_building")
    with pytest.raises(Forbidden):
        target(q, "use_hero", spend=True)   # its picture isn't on this popup
    assert MARKS["finish_building"].box == MARKS["finish_hero"].box


def model_of(gd, ends: dict[int, float], exported_ago: float = 3600):  # noqa: F811
    """A model saved by an earlier session: the export's running pieces ending `ends` seconds from now."""
    def make(clock):
        inv = from_export({**export({1000002: (2, 1), 1000008: (3, 1)}), "timestamp": clock()}, gd)
        for p in inv.running():
            inv.set_end(p, clock() + ends[p.item.gid])
        inv.exported, inv.due, inv.gap = clock() - exported_ago, clock() + 2 * 86400, 3 * 86400
        return inv
    return make


def test_the_rows_set_a_model_end_the_game_shows_otherwise(tpl, tmp_path, gd):  # noqa: F811
    # #143: the Cannon ends in 50 min as the model has it, the storage in 1 h 40 (shown) against the model's 3 h
    s, phone, _ = run(tpl, tmp_path, gd, model=model_of(gd, {1000008: 50 * 60, 1000002: 3 * H}))
    assert events(s, "model_fix") == ["Gold Storage 2: 1.7 h left, model 3.0 h"]
    ends = {p.item.name: p.ends for p in s.village.upgrades.inv.running()}
    assert abs(ends["Gold Storage"] - (1_800_000_000 + 100 * 60 + 30)) < 60   # shown + half its last unit
    assert not events(s, "export")


def test_a_row_count_off_the_model_reads_the_export_once_it_is_a_day_old(tpl, tmp_path, gd, run_times):  # noqa: F811
    run_times.texts = ["50MM"]
    s, _, _ = run(tpl, tmp_path, gd, rows=header(1),
                  model=model_of(gd, {1000008: 50 * 60, 1000002: 3 * H}, exported_ago=1.5 * 86400))
    assert events(s, "export") == ["TH3, 2 running (menu 1 running, model 2)"]
    assert events(s, "model_diff")[0].endswith("next in 3.0 d") and not events(s, "model_fix")
