import json
import random

import cv2
import numpy as np
import pytest
from flowphone import FlowPhone
from synth import frame
from test_gamedata import gd  # noqa: F401  (fixture: the synthetic game data)
from test_planner import village
from test_session import VILLAGE, Clock, FakeHub

from buddy_farmer import lab, pieces
from buddy_farmer import session as sess
from buddy_farmer.human import Human
from buddy_farmer.layout import (FILTER_BUTTON, FILTERS, GHOST_BELOW, GHOST_ZOOM, MARKS, NEW_COIN, NEW_PRICE, NUMBERS,
                                 ROW_PRICE, row_mark)
from buddy_farmer.phone import Box, parse_clip_parcel
from buddy_farmer.screens import Forbidden, Kind, classify, stroke, target
from buddy_farmer.session import Limits, Session
from buddy_farmer.store import Store
from buddy_farmer.upgrades import UpgradeConfig, Upgrades
from buddy_farmer.village import Village

ENDED = (sess.PLANNED, sess.DONE)   # a flow then its end: the time ran out, or nothing was left (#136)

HOME = VILLAGE
PROFILE = ["profile_inbox", "profile_close"]
SETTINGS = PROFILE + ["settings_more"]
MORE = PROFILE + ["settings_back"]
MENU = ["builder_title", "builder_close"]
FILTER = ["filter_heading", "filter_sorting"]
LAB_MENU = ["lab_menu_title", "builder_close"]
WINDOW = ["upgrade_time", "upgrade_confirm", "popup_close"]
NEW_AT = {"row_new": Box(1712, 500, 46, 22)}
NEW_BOMB_AT = {**NEW_AT, "new_bomb": Box(1712, 463, 120, 28)}   # its green name 34 px above the "New"
NEW_BOMB = ["row_new", "new_bomb"]
PLACE_OK = ["place_cancel", "place_ok"]
PLACE_GREY = ["place_cancel", "place_grey"]

# The game as the upgrade round meets it: the export's way (profile → Settings → More Settings, a scroll to Data
# Export, Copy) and the builder menu with a Bomb row whose window takes gold.
SCREENS = {
    "home": HOME, "profile": PROFILE, "settings": SETTINGS, "more": MORE, "more_export": MORE + ["export_row"],
    "menu": MENU + [row_mark("Bomb")], "window": WINDOW + ["coin_gold"], "filter": FILTER,
}
EDGES = {
    ("home", "profile"): "profile", ("profile", "settings"): "settings", ("settings", "more"): "more",
    ("more", "drag"): "more_export", ("more_export", "close"): "home",
    ("home", "builders"): "menu", ("menu", "close"): "home",
    ("menu", row_mark("Bomb")): "window", ("window", "confirm"): "menu", ("window", "close"): "menu",
    ("menu", "filter"): "filter", ("filter", "close"): "menu",
}


class Game(FlowPhone):
    """The flow phone plus the game's state: the export the clipboard gets on Copy (stamped now), the free
    builders (one taken per Confirm), the lab's counter, the builder menu's filter (its toggles that are on)."""
    last = None   # the game of the running test: the patched colour check reads its filter

    def __init__(self, tpl, export, clock, screens=None, edges=None, effects=None, at=None, free=2,  # noqa: F811
                 wall_price=1000, lab=0, filters=(), new_price=(500, "gold"), row_prices=None, hud_dimmed=()):
        fx = {("more_export", "copy"): lambda p: setattr(p, "clip", json.dumps({**export, "timestamp": int(clock())})),
              ("window", "confirm"): lambda p: setattr(p, "free", p.free - 1),
              **{("filter", n): (lambda p, n=n: p.filters.symmetric_difference_update({n})) for n in FILTERS}}
        super().__init__(tpl, {**SCREENS, **(screens or {})}, {**EDGES, **(edges or {})}, "home",
                         {**fx, **(effects or {})}, at)
        self.free, self.lab, self.filters = free, lab, set(filters)
        self.hud: dict[str, int] = {}   # the HUD's loot where a test moves it (else 10**6 each)
        self.hud_dimmed = set(hud_dimmed)   # screens whose popup dims the HUD: its loot doesn't read
        self.wall_price = wall_price   # one "Wall x N" row's price (synthetic data: level 1 → 2 costs 1000)
        self.new_price = new_price     # every "New" row's price and coin ((None, None): unread)
        self.row_prices = row_prices or {}   # a row's price per screen, else per row y (else `wall_price`)
        Game.last = self


@pytest.fixture(autouse=True)
def filter_colours(monkeypatch):
    """Synthetic frames have no yellow: a toggle reads as on while the game has it on, the button while any is."""
    def yellow(frame, box):
        g = Game.last
        if g is None:
            return False
        if box == FILTER_BUTTON:
            return bool(g.filters) and g.name == "menu"
        return g.name == "filter" and any(FILTERS[n] == box for n in g.filters)
    monkeypatch.setattr("buddy_farmer.colours.is_yellow", yellow)
    coin = __import__("buddy_farmer.colours", fromlist=["coin"]).coin

    def new_coin(frame, box):   # a "New" row's coin: the game's; any other the real check
        g = Game.last
        if g is not None and (box.w, box.h) == (NEW_COIN.w, NEW_COIN.h):
            return g.new_price[1]
        return coin(frame, box)
    monkeypatch.setattr("buddy_farmer.colours.coin", new_coin)
    yield
    Game.last = None


class Reader:
    glyphs = []

    def __init__(self, phone):
        self.phone = phone

    def read_int(self, frame, box, coloured=False, right=False):
        if (box.w, box.h) == (ROW_PRICE.w, ROW_PRICE.h):   # a menu row's price
            p = self.phone.row_prices
            return p.get(self.phone.name, p.get(box.y - ROW_PRICE.y, self.phone.wall_price))
        if (box.w, box.h) == (NEW_PRICE.w, NEW_PRICE.h):    # a "New" row's price
            return self.phone.new_price[0]
        for k in ("gold", "elixir", "dark"):
            if box == NUMBERS[k]:
                return None if self.phone.name in self.phone.hud_dimmed else self.phone.hud.get(k, 10**6)
        return 10**6

    def read_ratio(self, frame, box):
        if box == NUMBERS["lab"]:
            return (self.phone.lab, 1)
        return (self.phone.free, 4)


def run(tpl, tmp_path, gd, extra=None, th_yes=0, minutes=3, bases=None, reserve=0, before=None, hud=None,
        **game):  # noqa: F811
    """`before(store, clock)`: the store as earlier sessions left it; `hud`: the HUD's loot to start with."""
    clock = Clock()
    phone = Game(tpl, village(extra), clock, **game)
    phone.hud.update(hud or {})
    store = Store(tmp_path / "f.db")
    if before:
        before(store, clock)
    s = Session(phone, tpl, Reader(phone), Human(random.Random(1)), store, FakeHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    s.village = Village(upgrades=Upgrades(s, UpgradeConfig(gd, tmp_path / "village.json", th_yes,
                                                        finishes_file=tmp_path / "finishes.json",
                                                        pace_file=tmp_path / "pace.json", gold_reserve=reserve),
                                          bases(phone) if bases else None))
    return s, phone, s.run(clock() + minutes * 60)


def events(s, kind):
    return [r[0] for r in s.store.db.execute("SELECT detail FROM events WHERE kind = ?", (kind,))]


BOMBS = {12000000: [(1, 1), (2, 1)]}
BOMB_SHORT = {12000000: [(2, 1)]}   # TH3 allows 2: a new Bomb is the plan's step


def test_the_searches_gold_is_never_spent(tpl, tmp_path, gd):  # noqa: F811
    # 12-07: walls and new pieces spent gold to 123k under the 200k search floor: no raid all evening
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS, reserve=10**6 - 999)   # the HUD reads 10**6, Bomb → 2 costs 1,000
    assert ("window", "confirm") not in phone.trail and events(s, "upgrade") == []
    _, phone, _ = run(tpl, tmp_path, gd, BOMBS, reserve=10**6 - 1000)
    assert ("window", "confirm") in phone.trail


def test_a_round_reads_the_export_and_starts_the_planned_steps(tpl, tmp_path, gd):  # noqa: F811
    s, phone, reason = run(tpl, tmp_path, gd, BOMBS)
    assert reason in ENDED and s.hub.holds == []
    assert ("more_export", "copy") in phone.trail and ("window", "confirm") in phone.trail
    assert events(s, "upgrade")[0] == "Bomb → 2, 1,000 gold (data price, 60 s in the window)"
    assert json.loads((tmp_path / "village.json").read_text())["timestamp"] > 0
    assert (tmp_path / "village.json").stat().st_mode & 0o077 == 0
    ends = json.loads((tmp_path / "finishes.json").read_text())   # the started Bomb's end, for the day plan
    assert ["Bomb" in n for _, n in ends] == [True] and ends[0][0] > 0


def test_at_a_sale_the_window_s_time_is_the_end(tpl, tmp_path, gd, monkeypatch, real_fits):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.struck", lambda f, b: True)
    real_fits.texts = ["30S", "30S"]   # Bomb 1 → 2 is 60 s in the data: a sale halves it
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS)
    (end, name), = json.loads((tmp_path / "finishes.json").read_text())
    assert "Bomb" in name and s.window_seconds == 30 and events(s, "window_time") == []
    assert events(s, "upgrade") == ["Bomb → 2, 1,000 gold (data price, 30 s in the window)"]


def test_a_step_alone_takes_its_window_and_teaches_the_pace(tpl, tmp_path, gd, real_fits):  # noqa: F811
    # 12-07: Laboratory → 7 read 12 h, the data 24 h, no sale (a content patch): skipped as another level's
    real_fits.texts = ["30S", "30S"]   # both Bombs at 1: any Bomb window is 1 → 2 (60 s in the data)
    s, phone, _ = run(tpl, tmp_path, gd, {12000000: [(1, 2)]})
    assert events(s, "upgrade")[0] == "Bomb → 2, 1,000 gold (data price, 30 s in the window)"
    assert json.loads((tmp_path / "pace.json").read_text()) == {"builder": 0.5}
    assert events(s, "pace") == ["builder 0.5 (Bomb → 2: 30 s, data 60 s)"]


def test_the_learned_pace_tells_the_levels_apart(tpl, tmp_path, gd, real_fits):  # noqa: F811
    (tmp_path / "pace.json").write_text('{"builder": 0.5}')
    real_fits.texts = ["30S", "30S"]   # Bombs at 1 and 2: the time must fit 1 → 2's 60 s × 0.5
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS)
    assert events(s, "upgrade") == ["Bomb → 2, 1,000 gold (data price, 30 s in the window)"]
    assert events(s, "upgrade_level") == [] and events(s, "pace") == []


def test_a_window_time_that_does_not_read_starts_nothing(tpl, tmp_path, gd, real_fits):  # noqa: F811
    # 12-03 17:02: Archer Tower → 2 unread on the name's only row in view; the level-8 one went up
    real_fits.texts = ["30S", "1H"]   # two reads differ
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS, row_prices={"menu": None})   # nor does the row's price
    assert ("window", "confirm") not in phone.trail and s.village.upgrades._skip == {"Bomb"}
    assert events(s, "upgrade_skip") == ["Bomb: window time unread"]


def test_the_exact_price_names_the_level_when_the_time_does_not_read(tpl, tmp_path, gd, real_fits):  # noqa: F811
    # 12-10 19:48: Hidden Tesla → 2 skipped after 5 windows, the last one's time unread
    real_fits.texts = []   # Bomb 1 → 2: 1,000 gold, the row's price
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS)
    assert phone.trail.count(("window", "confirm")) == 1 and events(s, "upgrade_skip") == []
    assert events(s, "upgrade") == ["Bomb → 2, 1,000 gold (data price)"] and s.window_seconds == 60


def test_at_a_sale_an_unread_time_never_trusts_the_price(tpl, tmp_path, gd, monkeypatch, real_fits):  # noqa: F811
    # a half price can be another level's full one (walls 12-01)
    monkeypatch.setattr("buddy_farmer.colours.struck", lambda f, b: True)
    real_fits.texts = []
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS)
    assert ("window", "confirm") not in phone.trail and events(s, "upgrade_skip") == ["Bomb: window time unread"]


def twice(s, row):
    """Two rows of the name in the menu (synthetic frames draw a mark once: the same row stands in for both); their
    prices don't read unless a test says so (`unpriced`)."""
    return list(s.tpl.find_all(row, s._frame)) * 2 if s._frame is not None else []


def unpriced():
    """`row_prices` for every menu screen: no row's price reads."""
    return {"menu": None}


def test_a_row_of_another_level_is_closed_and_the_next_one_taken(tpl, tmp_path, gd, monkeypatch, real_fits):  # noqa: F811
    # 12-03: two Wizard Tower rows, the first the level-4 one (10 h): the plan's 1 → 2 went to it
    monkeypatch.setattr("buddy_farmer.builder.upgrade_rows", twice)
    real_fits.texts = ["10H", "10H", "1M", "1M"]   # Bomb 1 → 2 is 60 s in the data
    s, phone, reason = run(tpl, tmp_path, gd, BOMBS, row_prices=unpriced())
    assert reason in ENDED and s.hub.holds == []
    assert phone.trail.count(("window", "close")) == 1 and phone.trail.count(("window", "confirm")) == 1
    assert events(s, "upgrade_level") == ["Bomb → 2: 36,000 s in the window, another level's"]
    assert events(s, "upgrade") == ["Bomb → 2, 1,000 gold (data price, 60 s in the window)"]


def test_another_level_s_window_without_the_coin_is_passed_not_the_step(tpl, tmp_path, gd, monkeypatch, real_fits):  # noqa: F811
    # 12-08: the first row's window (another level's) showed no gold coin: the step was dropped every round
    monkeypatch.setattr("buddy_farmer.builder.upgrade_rows", twice)
    real_fits.texts = ["10H", "10H", "1M", "1M"]
    own = {("window", "close"): lambda p: p.screens.update(window=WINDOW + ["coin_gold"])}
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS, screens={"window": WINDOW + ["coin_elixir"]}, effects=own,
                      row_prices=unpriced())
    assert phone.trail.count(("window", "close")) == 1 and phone.trail.count(("window", "confirm")) == 1
    assert events(s, "upgrade_skip") == [] and events(s, "upgrade") == ["Bomb → 2, 1,000 gold (data price, 60 s in the window)"]


def test_its_own_window_without_the_coin_skips_with_a_frame(tpl, tmp_path, gd, real_fits):  # noqa: F811
    real_fits.texts = ["1M", "1M"]
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS, screens={"window": WINDOW + ["coin_elixir"]})
    assert ("window", "confirm") not in phone.trail and events(s, "upgrade_skip") == ["Bomb: no gold price"]
    assert any((tmp_path / "unknown").glob("*-price.png"))


def test_the_row_of_its_level_is_looked_for_down_the_menu(tpl, tmp_path, gd, real_fits):  # noqa: F811
    # 12-03 17:01: the level-1 Wizard Tower sat views below the level-4 and 5 ones
    real_fits.texts = ["10H", "10H", "10H", "10H", "1M", "1M"]   # two of another level, then its own
    menus = {"menu2": SCREENS["menu"], "menu3": SCREENS["menu"]}
    down = {("menu", "drag"): "menu2", ("menu2", "drag"): "menu3", ("menu2", "close"): "home",
            ("menu3", "close"): "home", ("menu2", row_mark("Bomb")): "window2", ("window2", "close"): "menu2",
            ("menu3", row_mark("Bomb")): "window", ("window", "close"): "menu"}
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS, screens={**menus, "window2": SCREENS["window"]}, edges=down,
                      row_prices={"menu": None, "menu2": None, "menu3": None},
                      effects={("window2", "confirm"): lambda p: setattr(p, "free", p.free - 1)})
    assert phone.trail.count(("window", "close")) == 1 and phone.trail.count(("window2", "close")) == 1
    assert phone.trail.count(("window", "confirm")) == 1
    assert events(s, "upgrade_level") == ["Bomb → 2: 36,000 s in the window, another level's"]   # once per time
    assert events(s, "upgrade") == ["Bomb → 2, 1,000 gold (data price, 60 s in the window)"]


def test_a_row_priced_for_another_level_is_never_opened(tpl, tmp_path, gd, real_fits):  # noqa: F811
    # 12-10 19:46: five Wizard Tower windows for one step; the rows' prices tell the levels apart unopened
    real_fits.texts = []
    down = {("menu", "drag"): "menu2", ("menu2", "close"): "home", ("menu2", row_mark("Bomb")): "window",
            ("window", "confirm"): "menu2"}
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS, screens={"menu2": SCREENS["menu"]}, edges=down,
                      row_prices={"menu": 4000, "menu2": 1000})   # Bomb 1 → 2: 1,000 gold
    assert ("menu", row_mark("Bomb")) not in phone.trail and ("menu", "drag") in phone.trail
    assert phone.trail.count(("window", "confirm")) == 1 and ("window", "close") not in phone.trail
    assert events(s, "upgrade_level") == []


def test_a_row_tried_once_is_not_opened_again_after_the_scroll(tpl, tmp_path, gd, real_fits):  # noqa: F811
    # 12-10: each stroke brought the rows already opened ~425 px up, and they were opened again
    real_fits.texts = ["10H", "10H"]   # the one row is another level's; the rest of the menu shows it again
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS)   # the stroke moves nothing: the same row at its price
    assert phone.trail.count(("menu", row_mark("Bomb"))) == 1 and ("window", "confirm") not in phone.trail
    assert events(s, "upgrade_skip") == ["Bomb: no row of its level"]


def test_the_menu_s_scroll_is_measured_off_its_rows():
    from buddy_farmer.builder import menu_shift
    a = frame([]).copy()
    a[60:480, 860:1100] = np.random.default_rng(3).integers(0, 255, (420, 240, 3), dtype=np.uint8)
    b = a.copy()
    b[50:480 - 212, 860:1100] = a[50 + 212:480, 860:1100]   # 212 frame px up: 424 full px, new rows below
    b[480 - 212:480, 860:1100] = np.random.default_rng(4).integers(0, 255, (212, 240, 3), dtype=np.uint8)
    assert menu_shift(a, b) == 424
    assert menu_shift(a, frame([])) is None   # the rows not found again


def test_a_window_closed_into_the_village_skips_the_step(tpl, tmp_path, gd, monkeypatch, real_fits):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.builder.upgrade_rows", twice)
    real_fits.texts = ["10H", "10H"]
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS, edges={("window", "close"): "home"}, row_prices=unpriced())
    assert ("window", "confirm") not in phone.trail
    assert events(s, "upgrade_skip") == ["Bomb: no row of its level (menu left)"]


def test_a_locked_row_is_closed_and_skipped_for_the_session(tpl, tmp_path, gd):  # noqa: F811
    s, phone, reason = run(tpl, tmp_path, gd, BOMBS, screens={"locked": ["locked_title"]},
                           edges={("menu", row_mark("Bomb")): "locked", ("locked", "close"): "menu"})
    assert reason in ENDED and s.hub.holds == []
    assert ("locked", "close") in phone.trail and ("window", "confirm") not in phone.trail
    assert s.village.upgrades._skip == {"Bomb"}
    assert phone.trail.count(("menu", row_mark("Bomb"))) == 1   # not tried again this session


def test_a_window_priced_in_another_resource_is_closed_unpaid(tpl, tmp_path, gd):  # noqa: F811
    _, phone, _ = run(tpl, tmp_path, gd, BOMBS, screens={"window": WINDOW + ["coin_dark"]})
    assert ("window", "confirm") not in phone.trail and ("window", "close") in phone.trail


def test_anything_but_the_menu_after_confirm_holds(tpl, tmp_path, gd):  # noqa: F811
    s, phone, reason = run(tpl, tmp_path, gd, BOMBS, screens={"question": ["confirm_yes", "confirm_no"]},
                           edges={("window", "confirm"): "question"})
    assert reason == sess.HOLD and ("question", "yes") not in phone.trail


def test_a_stale_clipboard_is_no_inventory(tpl, tmp_path, gd):  # noqa: F811
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS, minutes=1,
                      effects={("more_export", "copy"): lambda p: setattr(p, "clip", json.dumps({"timestamp": 1}))})
    assert not (tmp_path / "village.json").exists()
    assert ("menu", row_mark("Bomb")) not in phone.trail


def _sold_out(n):
    """After n pieces the menu has no "New" row left."""
    def fx(p):
        p.placed = getattr(p, "placed", 0) + 1
        if p.placed >= n:
            p.screens["menu"] = MENU
    return fx


def test_new_pieces_are_placed_where_the_game_puts_them(tpl, tmp_path, gd, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)   # synthetic marks aren't green
    s, phone, _ = run(tpl, tmp_path, gd, BOMB_SHORT, at={"menu": NEW_BOMB_AT},
                      screens={"menu": MENU + NEW_BOMB, "ghost": PLACE_OK},
                      edges={("menu", "tap"): "ghost", ("ghost", "ok"): "home"},
                      effects={("ghost", "ok"): _sold_out(2)})
    # TH3 allows 2, one there: the placed one goes into the model, none planned again (12-18: before the model
    # didn't know until the next export, and a second went down when the menu still showed one)
    assert phone.trail.count(("ghost", "ok")) == 1 and events(s, "new") == ["1 new pieces placed"]
    assert s.village.upgrades.inv.count("trap", "Bomb") == 2


def test_a_trap_s_next_ghost_after_its_check_is_cancelled_and_planned_again(tpl, tmp_path, gd, monkeypatch):  # noqa: F811
    # 12-02: a Spring Trap's ✓ paid and placed it, then the game put the second one's ghost up at once (held as
    # "after placing a new piece: place"). The bot cancels it: the next plan buys it with its loot reserved.
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)
    s, phone, reason = run(tpl, tmp_path, gd, BOMB_SHORT, at={"menu": NEW_BOMB_AT},
                           screens={"menu": MENU + NEW_BOMB, "ghost": PLACE_OK, "next": PLACE_OK},
                           edges={("menu", "tap"): "ghost", ("ghost", "ok"): "next", ("next", "cancel"): "home"},
                           effects={("ghost", "ok"): _sold_out(1)})
    assert reason != sess.HOLD and phone.trail.count(("ghost", "ok")) == 1 and ("next", "cancel") in phone.trail
    assert events(s, "new") == ["1 new pieces placed"]


def test_a_chained_ghost_is_placed_while_more_are_wanted(tpl, tmp_path, gd, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)
    _, phone, _ = run(tpl, tmp_path, gd, {1000010: [(3, 3)]}, at={"menu": WALL_NEW_AT}, free=1,
                      screens={"menu": MENU + ["row_new", "row_wall_new"], "ghost": PLACE_OK, "next": PLACE_OK},
                      edges={("menu", "tap"): "ghost", ("ghost", "ok"): "next", ("next", "ok"): "home"},
                      effects={("next", "ok"): _sold_out(1)})
    assert ("next", "ok") in phone.trail and phone.trail.count(("menu", "tap")) == 1   # no second trip to the menu


def test_a_new_piece_without_its_name_template_takes_the_first_new_row(tpl, tmp_path, gd, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)
    monkeypatch.setattr(tpl, "known", lambda: set(MARKS) - {"new_bomb"})   # not cut yet (#112)
    s, phone, _ = run(tpl, tmp_path, gd, BOMB_SHORT, at={"menu": NEW_AT},
                      screens={"menu": MENU + ["row_new"], "ghost": PLACE_OK},
                      edges={("menu", "tap"): "ghost", ("ghost", "ok"): "home"},
                      effects={("ghost", "ok"): _sold_out(1)})
    assert phone.trail.count(("ghost", "ok")) == 1 and s.village.upgrades._no_new


@pytest.mark.parametrize("price", [(10**6 + 1, "gold"), (None, "elixir"), (500, None)])
def test_an_unnamed_new_row_is_taken_only_when_its_price_reads_and_fits(tpl, tmp_path, gd, monkeypatch, price):  # noqa: F811
    # 12-07: a 300-elixir Gold Storage planned, the first New row cost 180,000 elixir with 179,424 in store: its ✓
    # brought "You need more Elixir" (a gem offer) and a hold. The HUD reads 10**6 of each here.
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)
    monkeypatch.setattr(tpl, "known", lambda: set(MARKS) - {"new_bomb"})
    s, phone, reason = run(tpl, tmp_path, gd, BOMB_SHORT, at={"menu": NEW_AT}, new_price=price,
                           screens={"menu": MENU + ["row_new"], "ghost": PLACE_OK},
                           edges={("menu", "tap"): "ghost", ("ghost", "ok"): "home"})
    assert reason != sess.HOLD and ("menu", "tap") not in phone.trail
    assert events(s, "new_skip") == ["no New row read within the loot"] and not s.village.upgrades._no_new
    assert "new:Bomb" not in s.village.upgrades._skip   # it waits for the loot, not skipped for the session


def test_an_unnamed_new_row_leaves_the_other_steps_their_loot(tpl, tmp_path, gd):  # noqa: F811
    from buddy_farmer.planner import Plan, Step
    s, _, _ = run(tpl, tmp_path, gd, BOMBS, minutes=0)
    u = s.village.upgrades
    u._have = {"gold": 1000, "elixir": 500}
    item = gd.get("trap", "Bomb")
    new, up = Step("new", item, 1, 400, "gold", 1, 4), Step("builder", item, 2, 700, "gold", 1, 7)
    assert u._budget(Plan(builder=[new, up]), new) == {"gold": 300, "elixir": 500}


NEED = ["need_title", "need_close"]


def test_a_new_piece_the_storage_can_t_pay_is_left_by_the_gem_offer_s_x(tpl, tmp_path, gd, monkeypatch):  # noqa: F811
    # 12-07: "You need more Elixir / Buy the missing 576 Elixir?" after a ✓ held the bot (Dev: out, not buy)
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)
    s, phone, reason = run(tpl, tmp_path, gd, BOMB_SHORT, at={"menu": NEW_BOMB_AT},
                           screens={"menu": MENU + NEW_BOMB, "ghost": PLACE_OK, "need": NEED},
                           edges={("menu", "tap"): "ghost", ("ghost", "ok"): "need", ("need", "close"): "ghost",
                                  ("ghost", "cancel"): "home"})
    assert reason != sess.HOLD and s.hub.holds == [] and phone.trail.count(("ghost", "ok")) == 1
    assert phone.trail.index(("need", "close")) < phone.trail.index(("ghost", "cancel"))
    assert "short of loot: the game asked for gems" in events(s, "new_skip") and "new:Bomb" in s.village.upgrades._skip


def test_an_upgrade_the_storage_can_t_pay_is_left_and_skipped(tpl, tmp_path, gd):  # noqa: F811
    s, phone, reason = run(tpl, tmp_path, gd, BOMBS, screens={"need": NEED},
                           edges={("window", "confirm"): "need", ("need", "close"): "menu"})
    assert reason != sess.HOLD and s.hub.holds == [] and ("need", "close") in phone.trail
    assert phone.trail.count(("window", "confirm")) == 1 and "Bomb" in s.village.upgrades._skip
    assert events(s, "upgrade_skip") == ["Bomb: short of gold: the game asked for gems"]


def test_a_new_piece_whose_row_is_not_there_is_passed_over(tpl, tmp_path, gd, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)
    s, phone, _ = run(tpl, tmp_path, gd, BOMB_SHORT, at={"menu": NEW_AT},   # a New row, not the Bomb's
                      screens={"menu": MENU + ["row_new"], "ghost": PLACE_OK},
                      edges={("menu", "tap"): "ghost", ("ghost", "ok"): "home"})
    assert ("ghost", "ok") not in phone.trail and "new:Bomb" in s.village.upgrades._skip
    assert not s.village.upgrades._no_new and events(s, "new_skip") == ["no Bomb row"]


def test_an_upgrade_takes_the_row_without_new_under_its_name(tpl, tmp_path, gd):  # noqa: F811
    bomb = row_mark("Bomb")
    at = {bomb: Box(1712, 300, 120, 36), "row_new": Box(1712, 300 + 18 + 34 - 11, 46, 22)}   # a New Bomb row on top
    _, phone, _ = run(tpl, tmp_path, gd, BOMBS, at={"menu": at}, screens={"menu": MENU + [bomb, "row_new"]})
    assert ("menu", bomb) not in phone.trail   # the only Bomb row is a New one: not taken for the upgrade


def test_a_laboratory_that_can_t_start_no_longer_holds_back_new_pieces(tpl, tmp_path, gd, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)
    s, phone, _ = run(tpl, tmp_path, gd, {1000007: [(2, 1)], **BOMB_SHORT}, at={"menu": NEW_BOMB_AT},   # Lab 2 → 3
                      screens={"menu": MENU + NEW_BOMB, "ghost": PLACE_OK},     # no Laboratory row in the menu
                      edges={("menu", "tap"): "ghost", ("ghost", "ok"): "home"})
    assert "Laboratory" in s.village.upgrades._skip
    assert ("ghost", "ok") in phone.trail   # the list goes on (Dev, #112; before: new pieces waited for it)

def test_busy_builders_end_the_buying_without_gems(tpl, tmp_path, gd, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)
    s, phone, reason = run(tpl, tmp_path, gd, BOMB_SHORT, at={"menu": NEW_BOMB_AT},
                           screens={"menu": MENU + NEW_BOMB, "ghost": PLACE_OK,
                                    "busy": ["busy_title", "busy_close"]},
                           edges={("menu", "tap"): "ghost", ("ghost", "ok"): "busy", ("busy", "close"): "ghost",
                                  ("ghost", "cancel"): "home"})
    assert reason != sess.HOLD and phone.trail.count(("ghost", "ok")) == 1
    assert ("busy", "close") in phone.trail and ("ghost", "cancel") in phone.trail
    assert "all builders busy" in events(s, "new_skip") and not s.village.upgrades._no_new


WALL_NEW_AT = {**NEW_AT, "row_wall_new": Box(1712, 459, 96, 36)}   # green "Wall x 50", its "New" 34 px below


def test_new_walls_go_in_first_and_only_with_a_free_builder(tpl, tmp_path, gd, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)
    _, phone, _ = run(tpl, tmp_path, gd, {1000010: [(3, 3)]}, at={"menu": WALL_NEW_AT}, free=0,
                      screens={"menu": MENU + ["row_new", "row_wall_new"], "ghost": PLACE_OK},
                      edges={("menu", "tap"): "ghost", ("ghost", "ok"): "home"})
    assert ("menu", "tap") not in phone.trail   # instant, but its ✓ needs a free builder
    s, phone, _ = run(tpl, tmp_path, gd, {1000010: [(3, 3)]}, at={"menu": WALL_NEW_AT}, free=1,   # a wall short
                      screens={"menu": MENU + ["row_new", "row_wall_new"], "ghost": PLACE_OK},
                      edges={("menu", "tap"): "ghost", ("ghost", "ok"): "home"}, effects={("ghost", "ok"): _sold_out(1)})
    assert phone.trail.count(("ghost", "ok")) == 1 and s.village.upgrades._no_new_walls


def test_a_laboratory_with_a_builder_comes_before_the_new_walls(tpl, tmp_path, gd, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)
    lab = row_mark("Laboratory")
    _, phone, _ = run(tpl, tmp_path, gd, {1000007: [(2, 1)], 1000010: [(3, 3)]},
                      at={"menu": {**WALL_NEW_AT, lab: Box(1712, 300, 120, 36)}},
                      screens={"menu": MENU + ["row_new", "row_wall_new", lab], "window": WINDOW + ["coin_elixir"],
                               "ghost": PLACE_OK},
                      edges={("menu", lab): "window", ("menu", "tap"): "ghost", ("ghost", "ok"): "home"},
                      effects={("ghost", "ok"): _sold_out(1)})
    assert ("window", "confirm") in phone.trail and ("ghost", "ok") in phone.trail
    assert phone.trail.index(("window", "confirm")) < phone.trail.index(("ghost", "ok"))


def test_no_new_piece_is_bought_without_a_free_builder(tpl, tmp_path, gd):  # noqa: F811
    s, phone, _ = run(tpl, tmp_path, gd, {1000010: [(3, 3)]}, at={"menu": NEW_AT}, free=0,
                      screens={"menu": MENU + ["row_new"], "ghost": PLACE_OK},
                      edges={("menu", "tap"): "ghost", ("ghost", "ok"): "home"})
    assert ("menu", "tap") not in phone.trail and events(s, "new_skip") == []


def test_a_blocked_ghost_is_dragged_to_grass_then_placed(tpl, tmp_path, gd, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)
    monkeypatch.setattr("buddy_farmer.colours.grass_spots", lambda f, **k: [(700, 600), (1500, 650)])
    _, phone, _ = run(tpl, tmp_path, gd, BOMB_SHORT,
                      at={"menu": NEW_BOMB_AT, "grey": {"place_cancel": Box(1082, 436, 26, 26)}},
                      screens={"menu": MENU + NEW_BOMB, "grey": PLACE_GREY, "ghost": PLACE_OK},
                      edges={("menu", "tap"): "grey", ("grey", "drag"): "ghost", ("ghost", "ok"): "home"},
                      effects={("ghost", "ok"): _sold_out(1)})
    assert ("grey", "drag") in phone.trail and phone.trail.count(("ghost", "ok")) == 1


# the multi bar as from level 4 beside the menu: two "Add Wall" (+10 left, +1 right), the Upgrades below
WALL_SCREENS = {"bar": ["wall_more"], "question": ["walls_title"],
                "multi": ["wall_add", "wall_add#2", "wall_upgrade", "wall_upgrade#2", "builder_close"]}
WALL_AT = {"multi": {"wall_add#2": Box(936, 784, 148, 44), "wall_upgrade": Box(730, 880, 164, 116),
                     "wall_upgrade#2": Box(950, 880, 164, 116)}}
WALL_EDGES = {("menu", "row_wall"): "bar", ("bar", "more"): "multi", ("multi", "upgrade_gold"): "question",
              ("multi", "upgrade_elixir"): "question",
              ("question", "okay"): "menu", ("multi", "close"): "home"}


@pytest.fixture
def gold_coin(monkeypatch):
    """Only the left Upgrade's coin reads (gold): the right one is something else."""
    monkeypatch.setattr("buddy_farmer.colours.coin", lambda f, b: "gold" if b.x < 900 else None)


@pytest.fixture
def both_coins(monkeypatch):
    monkeypatch.setattr("buddy_farmer.colours.coin", lambda f, b: "gold" if b.x < 900 else "elixir")


def test_the_excess_goes_into_walls_a_level_at_a_time(tpl, tmp_path, gd, monkeypatch, gold_coin):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.upgrades.MAX_WALL_LEVELS", 1)
    # 28 walls at level 1 (synthetic data: 4 at TH3): the excess is split, 14 for gold (this trip), 14 for elixir
    s, phone, _ = run(tpl, tmp_path, gd, {1000010: [(1, 28)]},
                      screens={"menu": MENU + ["row_wall"], **WALL_SCREENS}, edges=WALL_EDGES, at=WALL_AT)
    assert phone.trail.count(("multi", "add10")) == 1 and phone.trail.count(("multi", "add1")) == 3
    assert ("question", "okay") in phone.trail
    assert events(s, "walls") == ["14 from level 1 to 2, gold"]


def test_without_a_plus_ten_the_plus_one_takes_at_most_nine(tpl, tmp_path, gd, monkeypatch, gold_coin):  # noqa: F811
    # 2026-12-01 live: 5 walls at level 2 → Remove, one "Add Wall" (+1), Upgrade: the +10 is gone
    monkeypatch.setattr("buddy_farmer.upgrades.MAX_WALL_LEVELS", 1)
    screens = {**WALL_SCREENS, "multi": ["wall_add#2", "wall_upgrade", "wall_upgrade#2", "builder_close"]}
    s, phone, _ = run(tpl, tmp_path, gd, {1000010: [(1, 28)]},
                      screens={"menu": MENU + ["row_wall"], **screens}, edges=WALL_EDGES, at=WALL_AT)
    assert ("multi", "add10") not in phone.trail and phone.trail.count(("multi", "add1")) == 9
    assert events(s, "walls") == ["10 from level 1 to 2, gold"]


def test_the_plus_one_is_the_rightmost_add_wall(tpl):  # noqa: F811
    at = WALL_AT["multi"]
    both = classify(frame(WALL_SCREENS["multi"], at=at), tpl)
    assert both.hits["wall_add10"].box.x < both.hits["wall_add1"].box.x == 936
    one = classify(frame([m for m in WALL_SCREENS["multi"] if m != "wall_add"], at=at), tpl)   # +10 red or gone
    assert one.kind == Kind.WALL_MULTI and "wall_add10" not in one.hits and one.hits["wall_add1"].box.x == 936


def test_the_bar_stays_the_wall_bar_once_the_level_s_last_wall_is_selected(tpl):  # noqa: F811
    # 12-01 18:26: all 7 selected, both "Add Wall" red: the bar read as the builder menu, the walls left
    full = classify(frame(["wall_remove", "wall_upgrade", "builder_close"], at=WALL_AT["multi"]), tpl)
    assert full.kind == Kind.WALL_MULTI and "wall_add1" not in full.hits


# the level's only wall (12-02, walked): "Upgrade More" red, the bar's own Upgrades → the ordinary upgrade window
ONE_WALL_SCREENS = {"bar": ["wall_more_off", "wall_upgrade_one", "wall_upgrade_one#2", "builder_close"],
                    "window": WINDOW + ["coin_gold"]}
ONE_WALL_AT = {"bar": {"wall_upgrade_one": Box(626, 906, 146, 104), "wall_upgrade_one#2": Box(836, 906, 146, 104)}}
ONE_WALL_EDGES = {("menu", "row_wall"): "bar", ("bar", "upgrade_gold"): "window", ("bar", "upgrade_elixir"): "window",
                  ("window", "confirm"): "menu", ("window", "close"): "menu", ("bar", "close"): "home"}


def test_the_level_s_only_wall_goes_up_through_the_upgrade_window(tpl, tmp_path, gd, monkeypatch,  # noqa: F811
                                                                  gold_coin):
    # 12-02: 1 wall left at level 7, every round since 11:43 left the bar unread (Upgrade More red)
    monkeypatch.setattr("buddy_farmer.upgrades.MAX_WALL_LEVELS", 1)
    s, phone, _ = run(tpl, tmp_path, gd, {1000010: [(1, 1)]},
                      screens={"menu": MENU + ["row_wall"], **ONE_WALL_SCREENS}, edges=ONE_WALL_EDGES, at=ONE_WALL_AT)
    assert ("bar", "upgrade_gold") in phone.trail and ("window", "confirm") in phone.trail
    assert events(s, "walls") == ["1 from level 1 to 2, gold"]


def test_the_only_wall_is_left_when_the_window_asks_another_resource(tpl, tmp_path, gd, monkeypatch,  # noqa: F811
                                                                    gold_coin):
    monkeypatch.setattr("buddy_farmer.upgrades.MAX_WALL_LEVELS", 1)
    screens = {**ONE_WALL_SCREENS, "window": WINDOW + ["coin_elixir"]}
    s, phone, _ = run(tpl, tmp_path, gd, {1000010: [(1, 1)]},
                      screens={"menu": MENU + ["row_wall"], **screens}, edges=ONE_WALL_EDGES, at=ONE_WALL_AT)
    assert ("bar", "upgrade_gold") in phone.trail and ("window", "confirm") not in phone.trail
    assert events(s, "walls") == []


def test_a_wall_row_of_another_level_is_never_taken(tpl, tmp_path, gd, monkeypatch, gold_coin):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.upgrades.MAX_WALL_LEVELS", 1)
    s, phone, _ = run(tpl, tmp_path, gd, {1000010: [(1, 14)]}, wall_price=5000,   # level 2 → 3's price
                      screens={"menu": MENU + ["row_wall"], **WALL_SCREENS}, edges=WALL_EDGES, at=WALL_AT)
    assert ("menu", "row_wall") not in phone.trail
    assert events(s, "walls_skip") == ["no row at 1,000 for level 1"]
    s, phone, _ = run(tpl, tmp_path, gd, {1000010: [(1, 14)]}, wall_price=500,    # level 1 → 2 at a sale
                      screens={"menu": MENU + ["row_wall"], **WALL_SCREENS}, edges=WALL_EDGES, at=WALL_AT)
    assert ("question", "okay") in phone.trail


def test_walls_pay_with_the_planned_resource_only(tpl, tmp_path, gd, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.upgrades.MAX_WALL_LEVELS", 1)
    monkeypatch.setattr("buddy_farmer.colours.coin", lambda f, b: "elixir")   # both read elixir: no gold one
    s, phone, _ = run(tpl, tmp_path, gd, {1000010: [(1, 14)]},
                      screens={"menu": MENU + ["row_wall"], **WALL_SCREENS}, edges=WALL_EDGES, at=WALL_AT)
    assert ("question", "okay") not in phone.trail and events(s, "walls") == []


def test_the_excess_goes_into_walls_before_a_step_takes_the_last_builder(tpl, tmp_path, gd, monkeypatch,  # noqa: F811
                                                                         both_coins):
    monkeypatch.setattr("buddy_farmer.upgrades.MAX_WALL_LEVELS", 1)
    s, phone, _ = run(tpl, tmp_path, gd, {**BOMBS, 1000010: [(1, 14)]}, free=1,
                      screens={"menu": MENU + ["row_wall", row_mark("Bomb")], **WALL_SCREENS},
                      edges=WALL_EDGES, at=WALL_AT)
    assert ("question", "okay") in phone.trail and ("window", "confirm") in phone.trail
    assert phone.trail.index(("question", "okay")) < phone.trail.index(("window", "confirm"))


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


def _zoomed(img, marks: dict[str, tuple[int, int]], k: float = GHOST_ZOOM):
    """Marks pasted `k` × their cut size at full-px top-lefts: a building's ghost after its row zoomed in."""
    img = img.copy()   # synth's frames are shared, read-only
    for name, (x, y) in marks.items():
        crop = cv2.resize(MARKS[name].box.crop(frame([name])), None, fx=k, fy=k, interpolation=cv2.INTER_NEAREST)
        x, y = x // 2, y // 2   # the stream's half size
        img[y:y + crop.shape[0], x:x + crop.shape[1]] = crop
    return img


def test_a_buildings_ghost_is_seen_zoomed_in(tpl):  # noqa: F811
    # 12-01: a building's "New" row zooms in (×2.4) before its ghost: read as the village, nothing went down
    g = classify(_zoomed(frame(VILLAGE), {"place_cancel": (1014, 330), "place_ok": (1180, 330)}), tpl)
    assert g.kind == Kind.PLACE and g.hits["place_ok"].scale == GHOST_ZOOM
    assert pieces._ghost_at(g) == (round(1014 + GHOST_BELOW[0] * GHOST_ZOOM), round(330 + GHOST_BELOW[1] * GHOST_ZOOM))
    target(g, "ok", spend=True)


def test_a_zoomed_pair_at_the_unzoomed_spacing_is_no_ghost(tpl):  # noqa: F811
    g = classify(_zoomed(frame(VILLAGE), {"place_cancel": (1014, 330), "place_ok": (1082, 330)}), tpl)
    assert g.kind == Kind.VILLAGE



def test_the_town_halls_warning_is_answered_continue(tpl):  # noqa: F811
    w = classify(frame(["th_warning", "popup_close"]), tpl)
    assert w.kind == Kind.TH_WARNING
    with pytest.raises(Forbidden):
        target(w, "continue")
    target(w, "continue", spend=True)


def test_a_wall_question_outside_the_flow_is_cancelled(tpl):  # noqa: F811
    c = classify(frame(["walls_title"]), tpl)
    assert c.kind == Kind.WALL_CONFIRM
    with pytest.raises(Forbidden):
        target(c, "okay")


def _model(gd, monkeypatch, tmp_path, clock, builders=None, lab=None):
    from buddy_farmer.inventory import from_export
    reads = []

    def read(s, g, path, why=""):
        reads.append(why)
        return from_export({**village({1000008: [(3, 1), (4, 1)]}), "timestamp": clock()}, g)
    monkeypatch.setattr("buddy_farmer.export.read", read)
    rng = type("R", (), {"uniform": staticmethod(lambda a, b: 1.0)})()
    store = Store(tmp_path / "f.db")
    s = type("S", (), {"clock": clock, "human": type("H", (), {"rng": rng})(), "_builders": builders, "_lab": lab,
                       "store": store, "sid": 1})()
    return s, reads


def test_the_model_is_kept_between_sessions_and_the_export_read_every_three_days(gd, monkeypatch, tmp_path):  # noqa: F811
    # Dev 12-18: the export every session looked like a tool; at most daily, if possible every 3 days
    clock = Clock()
    s, reads = _model(gd, monkeypatch, tmp_path, clock)
    cfg = UpgradeConfig(gd, None, model_file=tmp_path / "inventory.json")
    u = Upgrades(s, cfg)
    inv = u._inventory()
    assert reads == ["no model"]
    cannon = gd.get("building", "Cannon")
    inv.started(cannon, 3, clock(), 3600)        # our own step
    u._save()
    clock.sleep(7200)                            # the next session: the model from the file, the Cannon done
    u = Upgrades(s, cfg)
    inv = u._inventory()
    assert reads == ["no model"] and inv.levels("building", "Cannon") == {4: 2} and not inv.running()
    clock.sleep(2.9 * 86400)
    Upgrades(s, cfg)._inventory()
    assert reads == ["no model"]
    clock.sleep(0.2 * 86400)
    Upgrades(s, cfg)._inventory()
    assert reads[-1].endswith("d old") and len(reads) == 2


def test_a_model_the_hud_disagrees_with_waits_a_day_for_the_export(gd, monkeypatch, tmp_path):  # noqa: F811
    clock = Clock()
    s, reads = _model(gd, monkeypatch, tmp_path, clock, builders=(1, 2), lab=(1, 1))   # one busy, model none
    cfg = UpgradeConfig(gd, None, model_file=tmp_path / "inventory.json")
    Upgrades(s, cfg)._inventory()
    clock.sleep(3600)
    u = Upgrades(s, cfg)
    u._inventory()
    u._inventory()
    assert len(reads) == 1
    assert [d for _, _, d in s.store.events(0, "model_off")] == ["HUD 1 builders busy, model 0; the export from 1 h ago"]
    clock.sleep(86400)
    Upgrades(s, cfg)._inventory()
    assert reads[-1] == "HUD 1 builders busy, model 0"
    s._builders = (2, 2)                          # agrees, but a piece bought by an unnamed row
    u = Upgrades(s, cfg)
    u.inv.dirty = "a New row's piece unnamed"
    clock.sleep(86400)
    u._inventory()
    assert reads[-1] == "a New row's piece unnamed" and len(reads) == 3


# a placed wall stays selected (its bar) with arrows; a drag lays a row and selects its end (#110, 12-01)
PLACED = ["village_battle", "bar_info"]


def test_new_walls_are_dragged_out_in_rows(tpl, tmp_path, gd, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)
    monkeypatch.setattr("buddy_farmer.colours.grass_spots", lambda f, **k: [(700, 600)])
    arrows = {"placed": [(1080, 520)],                           # down-left of the ghost's wall (1126, 482)
              "row": [(1080 - 40 + 32, 520 + 33 + 38)]}          # the row's end: one beside the line
    game = {}
    monkeypatch.setattr("buddy_farmer.colours.wall_arrows", lambda f: arrows.get(game["p"].name, []))
    drags = []
    real = Session.drag_wall
    monkeypatch.setattr(Session, "drag_wall", lambda self, g, a, b: (drags.append((a, b)), real(self, g, a, b)))

    def seen(p):
        game["p"] = p

    s, phone, _ = run(tpl, tmp_path, gd, {1000010: [(3, 1)]}, at={"menu": WALL_NEW_AT},
                      screens={"menu": MENU + ["row_new", "row_wall_new"], "ghost": PLACE_OK,
                               "placed": PLACED, "row": PLACED},
                      edges={("menu", "tap"): "ghost", ("ghost", "ok"): "placed", ("placed", "drag"): "row",
                             ("row", "drag"): "row", ("placed", "grass"): "home", ("row", "grass"): "home"},
                      effects={("menu", "tap"): seen, ("placed", "drag"): _sold_out(1)})
    assert phone.trail.count(("ghost", "ok")) == 1 and ("placed", "drag") in phone.trail
    assert phone.trail.index(("ghost", "drag")) < phone.trail.index(("ghost", "ok"))   # to open grass first
    a, b = drags[0]
    assert a == (1080, 520) and b[0] < a[0] and b[1] > a[1]      # outward along the arrow's diagonal
    assert events(s, "wall_rows") and ("row", "grass") in phone.trail
    laid = s.village.upgrades.inv.levels("building", "Wall")[1]   # by ✓ and the rows' lengths (#143)
    assert laid >= 2 and not s.village.upgrades.inv.dirty


def test_a_drag_that_moved_nothing_ends_the_rows(tpl, tmp_path, gd, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)
    monkeypatch.setattr("buddy_farmer.colours.grass_spots", lambda f, **k: [])
    monkeypatch.setattr("buddy_farmer.colours.wall_arrows", lambda f: [(1080, 520)])   # the same arrow after it
    _, phone, _ = run(tpl, tmp_path, gd, {1000010: [(3, 1)]}, at={"menu": WALL_NEW_AT},
                      screens={"menu": MENU + ["row_new", "row_wall_new"], "ghost": PLACE_OK, "placed": PLACED},
                      edges={("menu", "tap"): "ghost", ("ghost", "ok"): "placed", ("placed", "grass"): "home"},
                      effects={("ghost", "ok"): _sold_out(1)})
    assert phone.trail.count(("placed", "drag")) == 1


def test_wall_arrows_are_pale_green_blobs_on_the_playfield():
    from buddy_farmer.colours import wall_arrows
    img = frame([]).copy()
    img[:] = (40, 160, 90)                                     # grass-ish
    for x, y in ((520, 300), (1080, 140)):                     # one beside a wall, one at the HUD's gem
        img[y - 4:y + 4, x - 5:x + 5] = (170, 250, 225)        # BGR of the measured arrows (HSV ~42, 80, 250)
    assert wall_arrows(img) == [(1039, 599)]


def test_a_sale_is_read_from_every_wall_row_together():
    from buddy_farmer.walls import sale
    costs = {10_000, 20_000, 75_000}                            # 12-01: walls at levels 3, 4 and 7
    assert sale([5_000, 10_000, 37_500], costs) is True          # the sale: 4 → 5's half is 3 → 4's full 10,000
    assert sale([10_000, 20_000, 75_000], costs) is False
    assert sale([10_000], costs) is None                         # 3 → 4 full or 4 → 5 half: never a guess
    assert sale([10_000, 37_500], costs) is True
    assert sale([12_345], costs) is None and sale([], costs) is None


def test_walls_with_every_builder_busy_count_nothing(tpl, tmp_path, gd, monkeypatch, gold_coin):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.upgrades.MAX_WALL_LEVELS", 1)
    s, phone, _ = run(tpl, tmp_path, gd, {1000010: [(1, 28)]},
                      screens={"menu": MENU + ["row_wall"], "busy": ["busy_title", "busy_close"], **WALL_SCREENS},
                      edges={**WALL_EDGES, ("question", "okay"): "busy", ("busy", "close"): "multi"}, at=WALL_AT)
    assert ("busy", "close") in phone.trail
    assert events(s, "walls") == [] and events(s, "walls_skip") == ["level 1: all builders busy"]


# --- the builder menu's filter (#108) and the lab's research (#105), walked 2026-12-02 ---

def test_new_pieces_are_bought_with_the_new_filter_on(tpl, tmp_path, gd, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)
    s, phone, _ = run(tpl, tmp_path, gd, BOMB_SHORT, at={"menu": NEW_BOMB_AT},
                      screens={"menu": MENU + NEW_BOMB, "ghost": PLACE_OK},
                      edges={("menu", "tap"): "ghost", ("ghost", "ok"): "home"},
                      effects={("ghost", "ok"): _sold_out(1)})
    assert phone.trail.index(("filter", "filter_new")) < phone.trail.index(("menu", "tap"))
    assert events(s, "new") == ["1 new pieces placed"]


def test_any_other_flow_clears_a_filter_left_on(tpl, tmp_path, gd):  # noqa: F811
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS, filters={"filter_new", "filter_gold"})   # Dev's taps, or a buying cut short
    assert ("filter", "filter_new") in phone.trail and ("filter", "filter_gold") in phone.trail and phone.filters == set()
    assert events(s, "upgrade")[0] == "Bomb → 2, 1,000 gold (data price, 60 s in the window)"


def test_a_filter_popup_that_never_opens_leaves_the_menu_untouched(tpl, tmp_path, gd):  # noqa: F811
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS, filters={"filter_new"}, edges={("menu", "filter"): "menu"})
    assert ("window", "confirm") not in phone.trail and events(s, "filter")


BARBARIAN = {4000000: [(1, 1)]}   # 1 → 2: 10,000 elixir in the synthetic data
LAB_SCREENS = {"lab": LAB_MENU + [row_mark("Barbarian")], "rwindow": WINDOW + ["coin_elixir"],
               "running": ["research_left", "popup_close"]}
LAB_EDGES = {("menu", "tab_lab"): "lab", ("lab", row_mark("Barbarian")): "rwindow", ("rwindow", "confirm"): "running",
             ("rwindow", "close"): "lab", ("running", "close"): "lab", ("lab", "close"): "home"}


def _researched(p):
    p.lab = 0


def test_a_free_lab_researches_through_army_upgrades(tpl, tmp_path, gd):  # noqa: F811
    s, phone, reason = run(tpl, tmp_path, gd, BARBARIAN, lab=1, screens=LAB_SCREENS, edges=LAB_EDGES,
                           effects={("rwindow", "confirm"): _researched})
    assert reason in ENDED and s.hub.holds == []
    assert phone.trail.index(("rwindow", "confirm")) < phone.trail.index(("running", "close"))
    assert events(s, "research") == ["Barbarian → 2, 10,000 elixir (data price, 60 s in the window)"]
    assert phone.trail.count(("rwindow", "confirm")) == 1   # never a second tap: Finish Now (gems) is there now


def test_a_busy_lab_is_left_alone(tpl, tmp_path, gd):  # noqa: F811
    s, phone, _ = run(tpl, tmp_path, gd, BARBARIAN, lab=0, screens=LAB_SCREENS, edges=LAB_EDGES)
    assert ("menu", "tab_lab") not in phone.trail and events(s, "research") == []


def test_a_research_priced_in_another_resource_is_closed_unpaid(tpl, tmp_path, gd):  # noqa: F811
    s, phone, _ = run(tpl, tmp_path, gd, BARBARIAN, lab=1, screens={**LAB_SCREENS, "rwindow": WINDOW + ["coin_dark"]},
                      edges=LAB_EDGES)
    assert ("rwindow", "confirm") not in phone.trail and ("rwindow", "close") in phone.trail
    assert "Barbarian" in s.village.upgrades._skip


def test_anything_but_the_running_research_after_confirm_holds(tpl, tmp_path, gd):  # noqa: F811
    s, phone, reason = run(tpl, tmp_path, gd, BARBARIAN, lab=1,
                           screens={**LAB_SCREENS, "question": ["confirm_yes", "confirm_no"]},
                           edges={**LAB_EDGES, ("rwindow", "confirm"): "question"})
    assert reason == sess.HOLD and phone.trail[-1] == ("rwindow", "confirm")


def test_a_row_without_a_template_costs_no_try(tpl, tmp_path, gd, monkeypatch):  # noqa: F811
    # 12-16 → 12-17: Barbarian, Archer, Giant had no template, used up MAX_RESEARCH, the lab sat idle a day
    monkeypatch.setattr("buddy_farmer.upgrades.MAX_RESEARCH", 1)
    known = lab.row_known
    monkeypatch.setattr("buddy_farmer.lab.row_known", lambda s, item: item.name != "Rage" and known(s, item))
    s, phone, _ = run(tpl, tmp_path, gd, {**BARBARIAN, 26000002: [(1, 1)]}, lab=1,   # Rage first: a farming spell
                      screens=LAB_SCREENS, edges=LAB_EDGES, effects={("rwindow", "confirm"): _researched})
    assert events(s, "upgrade_skip") == ["Rage: no row template"]
    assert [e.split(",")[0] for e in events(s, "research")] == ["Barbarian → 2"]


class LayoutAt:
    """A layout that is due once; `at` = the phone's trail length when it was applied."""
    def __init__(self, phone):
        self.phone, self.at = phone, None

    def due(self, th):
        return self.at is None

    def apply(self, th):
        self.at = len(self.phone.trail)
        return True


def test_the_layout_goes_in_before_the_walls(tpl, tmp_path, gd, monkeypatch, both_coins):  # noqa: F811
    # Dev 12-02: obstacles, the layout, walls, then a new piece
    monkeypatch.setattr("buddy_farmer.upgrades.MAX_WALL_LEVELS", 1)
    layouts = []
    s, phone, _ = run(tpl, tmp_path, gd, {1000010: [(1, 14)]}, free=1,
                      bases=lambda p: layouts.append(LayoutAt(p)) or layouts[-1],
                      screens={"menu": MENU + ["row_wall"], **WALL_SCREENS}, edges=WALL_EDGES, at=WALL_AT)
    at = layouts[0].at
    assert at is not None and at <= phone.trail.index(("home", "builders"))
    assert ("question", "okay") in phone.trail[at:]


def test_the_timing_comes_from_today_s_stored_day_plan(tmp_path):
    import datetime as dt

    from buddy_farmer.dayplan import Plan as DayPlan, Session as DaySession
    from buddy_farmer.upgrades import timing
    day = dt.date(2026, 12, 3)
    at = lambda h: dt.datetime.combine(day, dt.time(h)).timestamp()   # noqa: E731
    p = DayPlan(day.isoformat(), at(5), at(22), 8.0, [DaySession(at(9), at(10)), DaySession(at(14), at(15)),
                                                      DaySession(at(20), at(21))])
    f = tmp_path / "dayplan.json"
    f.write_text(json.dumps({p.day: p.to_json()}))
    t = timing(f, at(9) + 60)
    assert t.last == at(20) and t.wake == at(5) + 86400
    assert timing(f, at(20) + 60).last is None            # in the day's last session
    assert timing(f, at(9) + 86400) is None               # tomorrow: no plan stored yet
    assert timing(tmp_path / "none.json", at(9)) is None and timing(None, at(9)) is None


def test_an_export_that_finds_the_model_right_stretches_the_gap_to_a_week(gd, monkeypatch, tmp_path):  # noqa: F811
    clock = Clock()
    s, reads = _model(gd, monkeypatch, tmp_path, clock)
    cfg = UpgradeConfig(gd, None, model_file=tmp_path / "inventory.json")
    gaps = []
    for days in (0, 3, 4.5, 6.75, 7):
        clock.sleep(days * 86400)
        inv = Upgrades(s, cfg)._inventory()
        gaps.append(inv.gap / 86400)
    assert len(reads) == 5 and gaps == [3, 4.5, 6.75, 7, 7]
    assert [d for _, _, d in s.store.events(0, "model_diff")][0] == "held after 3.0 d; next in 4.5 d"
    u = Upgrades(s, cfg)
    u.inv.raised(gd.get("building", "Cannon"), 3, 1)    # a step the game never took
    u._save()
    clock.sleep(7 * 86400)
    assert Upgrades(s, cfg)._inventory().gap == 3 * 86400
    assert [d for _, _, d in s.store.events(0, "model_diff")][-1] == \
        "Cannon 3: 1, model 0; Cannon 4: 1, model 2 after 7.0 d; next in 3.0 d"


@pytest.mark.parametrize("price, named", [((400, "gold"), True), ((200, "gold"), True), ((500, "gold"), False),
                                          ((400, "elixir"), False)])
def test_an_unnamed_new_row_s_piece_is_named_by_its_price(tpl, tmp_path, gd, monkeypatch, price, named):  # noqa: F811
    # #143: the model knew a piece went down but not which: an export a day later. Bomb 1 costs 400 gold (200 at
    # a sale); any other price or coin names nothing
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)
    monkeypatch.setattr(tpl, "known", lambda: set(MARKS) - {"new_bomb"})
    s, phone, _ = run(tpl, tmp_path, gd, BOMB_SHORT, at={"menu": NEW_AT}, new_price=price,
                      screens={"menu": MENU + ["row_new"], "ghost": PLACE_OK},
                      edges={("menu", "tap"): "ghost", ("ghost", "ok"): "home"},
                      effects={("ghost", "ok"): _sold_out(1)})
    inv = s.village.upgrades.inv
    assert phone.trail.count(("ghost", "ok")) == 1
    assert (inv.levels("trap", "Bomb") == {1: 1, 2: 1}) == named
    assert (inv.dirty == "") == named and bool(events(s, "new_named")) == named


def test_new_walls_in_rows_count_in_the_model_and_none_left_sets_the_cap(gd):  # noqa: F811
    from buddy_farmer.inventory import Inventory, Piece
    wall = gd.get("building", "Wall")
    inv = Inventory([Piece(wall, 3, 2)])
    inv.placed(wall, 6)
    assert inv.levels("building", "Wall") == {3: 2, 1: 6}
    inv.fill(wall, 5)                 # the rows' estimate was 3 too many: the lowest level gives
    assert inv.levels("building", "Wall") == {3: 2, 1: 3}
    inv.fill(wall, 9)
    assert inv.count("building", "Wall") == 9 and inv.levels("building", "Wall")[1] == 7
