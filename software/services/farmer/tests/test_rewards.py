import random

import cv2
import numpy as np

import pytest
from flowphone import FlowPhone
from synth import frame
from test_session import VILLAGE, Clock, FakeHub

from buddy_farmer import session as sess
from buddy_farmer.human import Human
from buddy_farmer.colours import green_tiles
from buddy_farmer.layout import CLAIM_BAND, NUMBERS
from buddy_farmer.phone import Box
from buddy_farmer.screens import Forbidden, Kind, actions, classify, target
from buddy_farmer.session import Limits, Session
from buddy_farmer.store import Store

ENDED = (sess.PLANNED, sess.DONE)   # a flow then its end: the time ran out, or nothing was left (#136)

HOME = VILLAGE + ["hud_season"]
TRACK = ["season_bank", "season_close"]
CLAIM_AT = Box(1300, 650, 98, 30)


class Reader:
    """The HUD: the phone's own numbers (gold grows when the cart is collected)."""
    glyphs = []

    def __init__(self, phone):
        self.phone = phone

    def read_int(self, f, box, coloured=False, right=False):
        key = next(k for k, b in NUMBERS.items() if b == box)
        return self.phone.hud.get(key, 1000)

    def read_ratio(self, f, box):
        return (0, 4)

    def read_amount(self, f, box):
        return getattr(self.phone, "full_amount", None)   # Storage Full's "<n>x"


def run(tpl, tmp_path, screens, edges, effects=None, at=None, start="home", minutes=3, store=None, sell=False):
    clock = Clock()
    phone = FlowPhone(tpl, screens, edges, start, effects, at)
    phone.hud = {"gold": 3_000_000, "elixir": 4_000_000, "dark": 20_000, "gems": 312}
    s = Session(phone, tpl, Reader(phone), Human(random.Random(1)), store or Store(tmp_path / "f.db"), FakeHub(),
                Limits(sell_full=sell), tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    return s, phone, s.run(clock() + minutes * 60)


def events(s, kind):
    return [r[0] for r in s.store.db.execute("SELECT detail FROM events WHERE kind = ?", (kind,))]


def test_the_loot_cart_is_collected_once_and_its_gain_stored(tpl, tmp_path):
    s, phone, reason = run(tpl, tmp_path, {"home": VILLAGE + ["cart"], "bar": VILLAGE + ["cart_title", "cart_collect"],
                                           "after": VILLAGE},
                           {("home", "cart"): "bar", ("bar", "grass"): "after"},
                           effects={("bar", "collect"): lambda p: p.hud.update(gold=4_000_000)})
    assert reason in ENDED and s.hub.holds == []
    assert phone.trail.count(("home", "cart")) == 1 and ("bar", "collect") in phone.trail
    assert events(s, "cart") == ["gold +1,000,000"]


def test_a_cart_reading_that_dropped_is_a_misread_not_a_gain(tpl, tmp_path):
    # 12-02 06:12: elixir read 12.4M before Collect → "elixir +-8,230,179"
    s, phone, reason = run(tpl, tmp_path, {"home": VILLAGE + ["cart"], "bar": VILLAGE + ["cart_title", "cart_collect"],
                                           "after": VILLAGE},
                           {("home", "cart"): "bar", ("bar", "grass"): "after"},
                           effects={("bar", "collect"): lambda p: p.hud.update(gold=4_000_000, elixir=400_000)})
    assert reason in ENDED
    assert events(s, "cart") == ["gold +1,000,000"]
    assert events(s, "cart_misread") == ["elixir 4,000,000 → 400,000"]
    assert list((tmp_path / "unknown").glob("*-cart.png"))


def test_the_cart_is_tried_again_after_a_spend_round(tpl, tmp_path):
    s, phone, _ = run(tpl, tmp_path, {"home": VILLAGE + ["cart"], "bar": VILLAGE + ["cart_title", "cart_collect"]},
                      {("home", "cart"): "bar", ("bar", "grass"): "home"}, minutes=30)
    assert phone.trail.count(("home", "cart")) == 1   # not every look: once a session
    s.clock.t += 3600   # the session ended once nothing was left (#136): a spend round later
    s.rewards.after_spend()
    assert s.rewards._cart_due()


@pytest.mark.parametrize("detail,age_h,retry", [("2 claimed, 25 didn't fit, scrolled 16×", 2, True),
                                                ("2 claimed, 25 didn't fit, scrolled 16×", 0.5, False),
                                                ("7 claimed, 0 didn't fit, scrolled 9×", 2, False)])
def test_an_upgrade_round_sends_the_season_back_for_what_was_left(tpl, tmp_path, detail, age_h, retry):
    store = Store(tmp_path / "f.db")
    store.add_event(1, "season", detail, ts=Clock()() - age_h * 3600)
    s, phone, _ = run(tpl, tmp_path, {"home": HOME}, {}, store=store, minutes=1)
    assert ("home", "season") not in phone.trail   # 6 h not over: no visit on its own
    s.rewards.after_spend()
    assert s.rewards._season_due() == retry


@pytest.mark.parametrize("detail,space,retry", [
    ("0 claimed, 1 didn't fit, scrolled 5×, left elixir 150000", {"gold": 0, "elixir": 100_000}, False),
    ("0 claimed, 1 didn't fit, scrolled 5×, left elixir 150000", {"gold": 0, "elixir": 150_000}, True),
    ("0 claimed, 2 didn't fit, scrolled 5×, left elixir 150000, left gold 5000", {"gold": 9000, "elixir": 0}, True),
    ("0 claimed, 2 didn't fit, scrolled 5×, left elixir 150000, left ?", {"gold": 0, "elixir": 0}, True),
    ("0 claimed, 1 didn't fit, scrolled 5×, left elixir 150000", None, True),        # room unknown: tried
    ("0 claimed, 1 didn't fit, scrolled 5×", {"gold": 0, "elixir": 0}, True)])     # before the ledger
def test_the_season_is_visited_again_only_when_a_left_tile_fits(tpl, tmp_path, monkeypatch, detail, space, retry):
    # 12-02: from 16:47 every upgrade round reopened the track for a 150,000 elixir tile, into full storages
    store = Store(tmp_path / "f.db")
    store.add_event(1, "season", detail, ts=Clock()() - 2 * 3600)
    s, _, _ = run(tpl, tmp_path, {"home": HOME}, {}, store=store, minutes=1)
    monkeypatch.setattr(s, "_space", lambda: space)
    s.rewards.after_spend()
    assert s.rewards._season_due() == retry


@pytest.mark.parametrize("since_h,on_its_own", [(7, True), (2, False)])
def test_with_selling_on_a_left_tile_is_fetched_after_six_hours_or_a_spend(tpl, tmp_path, monkeypatch, since_h,
                                                                           on_its_own):
    store = Store(tmp_path / "f.db")
    store.add_event(1, "season", "0 claimed, 1 didn't fit, scrolled 5×, left elixir 150000",
                    ts=Clock()() - since_h * 3600)
    s, _, _ = run(tpl, tmp_path, {"home": VILLAGE}, {}, store=store, minutes=1, sell=True)
    monkeypatch.setattr(s, "_space", lambda: {"gold": 0, "elixir": 0})
    s.rewards._season_checked = False   # the run looked once already (no season button in this village)
    assert s.rewards._season_due() == on_its_own   # the 24 h wait after a visit that claimed nothing: not now
    s.rewards.after_spend()
    assert s.rewards._season_due()                 # full storages: sold, so no room needed


@pytest.mark.parametrize("full,reading,pick", [({"gold"}, {}, "elixir"), ({"elixir"}, {}, "gold"),
                                               (set(), {"gold": 4_000_000, "elixir": 2_000_000}, "elixir"),
                                               ({"gold", "elixir"}, {}, None)])
def test_a_choice_takes_the_side_with_room_never_a_full_one(tpl, tmp_path, monkeypatch, full, reading, pick):
    _choice(tpl, tmp_path, monkeypatch, full, reading, pick, sell=False)


def test_a_choice_with_both_full_is_taken_when_selling(tpl, tmp_path, monkeypatch):
    # Dev 2026-12-03: resource rewards may be sold; the side the HUD holds less of, its Storage Full sells it
    _choice(tpl, tmp_path, monkeypatch, {"gold", "elixir"}, {"gold": 4_000_000, "elixir": 3_000_000}, "elixir",
            sell=True)


def _choice(tpl, tmp_path, monkeypatch, full, reading, pick, sell):
    from buddy_farmer.layout import CHOICE_FULL
    monkeypatch.setattr("buddy_farmer.colours.is_red_text",
                        lambda f, box: any(box == CHOICE_FULL[k] for k in full))
    s, _, _ = run(tpl, tmp_path, {"home": VILLAGE}, {}, minutes=1, sell=sell)
    s.status.reading = reading
    s._frame = frame([])
    assert s.rewards._choice() == pick


# The season: the track opens on a claim (an item: claimed in place), the next view's claim is a chest (its room:
# Tap!, the item, Continue), then a resource that doesn't fit (Storage Full: X, left), a stroke back shows nothing
# more and the next stroke doesn't move: the start. Then the window's X.
SEASON = {"home": HOME, "track": TRACK, "chest": ["room_tap"], "item": ["room_continue"], "track2": TRACK,
          "track3": TRACK, "full": ["storage_title", "storage_close"], "start": TRACK}
TILES = {"track", "track2", "track3"}   # a green tile at CLAIM_AT (synthetic frames carry no colour: patched)
SEASON_EDGES = {("home", "season"): "track", ("track", "tap"): "track2", ("track2", "tap"): "chest",
                ("chest", "open"): "item", ("item", "continue_room"): "track3",
                ("track3", "tap"): "full", ("full", "close"): "track3", ("track3", "drag"): "start",
                ("start", "close"): "home"}


def test_the_season_claims_every_free_reward_and_leaves_what_does_not_fit(tpl, tmp_path, monkeypatch):
    phones = []
    monkeypatch.setattr("buddy_farmer.colours.green_tiles",
                        lambda f, band: [CLAIM_AT.center] if phones and phones[0].name in TILES else [])
    orig = FlowPhone.__init__
    monkeypatch.setattr(FlowPhone, "__init__", lambda self, *a, **k: (orig(self, *a, **k), phones.append(self))[0])
    s, phone, reason = run(tpl, tmp_path, SEASON, SEASON_EDGES)
    assert reason in ENDED and s.hub.holds == []
    t = phone.trail
    assert [x for x in t if x[1] == "tap"] == [("track", "tap"), ("track2", "tap"), ("track3", "tap")]
    assert ("chest", "open") in t and ("item", "continue_room") in t and ("full", "close") in t
    assert ("start", "close") in t and t.count(("home", "season")) == 1
    assert events(s, "season") == ["2 claimed, 1 didn't fit, scrolled 1×, left ?"]   # the start view looked the same
    taps = s.store.db.execute("SELECT x, y FROM actions WHERE action = 'claim_tile'").fetchall()
    c = CLAIM_AT.center
    assert all(abs(x - c[0]) < 45 and abs(y - c[1]) < 20 for x, y in taps)


def test_a_tile_that_does_not_fit_is_kept_with_its_amount(tpl, tmp_path, monkeypatch):
    phones = []
    monkeypatch.setattr("buddy_farmer.colours.green_tiles",
                        lambda f, band: [CLAIM_AT.center] if phones and phones[0].name in TILES else [])
    monkeypatch.setattr("buddy_farmer.colours.reward", lambda f, box: "elixir")
    orig = FlowPhone.__init__

    def init(self, *a, **k):
        orig(self, *a, **k)
        self.full_amount = 150_000
        phones.append(self)
    monkeypatch.setattr(FlowPhone, "__init__", init)
    s, _, _ = run(tpl, tmp_path, SEASON, SEASON_EDGES)
    assert events(s, "season") == ["2 claimed, 1 didn't fit, scrolled 1×, left elixir 150000"]


def test_the_season_waits_six_hours_across_sessions(tpl, tmp_path):
    store = Store(tmp_path / "f.db")
    store.add_event(1, "season", "earlier", ts=Clock()() - 3600)
    _, phone, _ = run(tpl, tmp_path, {"home": HOME}, {}, store=store)
    assert ("home", "season") not in phone.trail


def test_a_visit_that_claimed_nothing_waits_a_day(tpl, tmp_path):
    for age_h, detail, opened in ((7, "0 claimed, 9 didn't fit, scrolled 3×", False), (25, "0 claimed", True),
                                  (7, "2 claimed, 0 didn't fit, scrolled 1×", True)):
        store = Store(tmp_path / f"{age_h}{detail[0]}.db")
        store.add_event(1, "season", detail, ts=Clock()() - age_h * 3600)
        _, phone, _ = run(tpl, tmp_path, {"home": HOME}, {}, store=store)
        assert (("home", "season") in phone.trail) == opened, (age_h, detail)


def test_no_season_button_is_no_tap(tpl, tmp_path):
    s, phone, reason = run(tpl, tmp_path, {"home": VILLAGE}, {})
    assert reason in ENDED and not [x for x in phone.trail if x[1] in ("season", "claim_tile")]


def test_a_claim_is_allowed_only_in_the_free_row(tpl):
    w = classify(frame(TRACK), tpl)
    assert w.kind == Kind.SEASON
    target(w, "claim_tile", at=CLAIM_AT.center)
    for at in ((300, 700), (1300, 300), (1300, 900), None):   # the CHF offer, the paid row, the task cards
        with pytest.raises(Forbidden):
            target(w, "claim_tile", at=at)
    with pytest.raises(Forbidden):
        target(classify(frame(VILLAGE), tpl), "claim_tile", at=CLAIM_AT.center)
    full = classify(frame(["storage_title", "storage_close"]), tpl)
    assert full.kind == Kind.STORAGE_FULL and actions(full, farm=True, spend=True) == ["close"]


def test_selling_a_reward_needs_the_gems_flag(tpl):
    full = classify(frame(["storage_title", "storage_close", "storage_sell"]), tpl)
    assert full.kind == Kind.STORAGE_FULL and "storage_sell" in full.hits
    assert actions(full, farm=True, spend=True) == ["close"]   # never by a way out (`_leave`)
    with pytest.raises(Forbidden):
        target(full, "sell", spend=True)
    target(full, "sell", gems=True)


@pytest.mark.parametrize("sell,detail,tapped", [
    (True, "3 claimed, 0 didn't fit, scrolled 1×, sold elixir 150000", ("full", "sell")),
    (False, "2 claimed, 1 didn't fit, scrolled 1×, left elixir 150000", ("full", "close"))])
def test_a_reward_that_does_not_fit_is_sold_only_when_switched_on(tpl, tmp_path, monkeypatch, sell, detail, tapped):
    phones = []
    monkeypatch.setattr("buddy_farmer.colours.green_tiles",
                        lambda f, band: [CLAIM_AT.center] if phones and phones[0].name in TILES - {"track4"} else [])
    monkeypatch.setattr("buddy_farmer.colours.reward", lambda f, box: "elixir")
    orig = FlowPhone.__init__

    def init(self, *a, **k):
        orig(self, *a, **k)
        self.full_amount = 150_000
        phones.append(self)
    monkeypatch.setattr(FlowPhone, "__init__", init)
    screens = {**SEASON, "full": ["storage_title", "storage_close", "storage_sell"], "track4": TRACK}
    edges = {**SEASON_EDGES, ("full", "sell"): "track4", ("track4", "drag"): "start"}
    s, phone, reason = run(tpl, tmp_path, screens, edges, sell=sell)
    assert reason in ENDED and s.hub.holds == []
    assert tapped in phone.trail and ("full", "close" if sell else "sell") not in phone.trail
    assert events(s, "season") == [detail]


@pytest.mark.parametrize("icon,amount", [(None, 1), ("elixir", 1), ("elixir", None), (None, 150_000)])
def test_only_a_resource_is_ever_sold(tpl, tmp_path, monkeypatch, icon, amount):
    # an item's full popup is unseen: a book (1x, no resource colour) or anything unread is closed, never sold
    phones = []
    monkeypatch.setattr("buddy_farmer.colours.green_tiles",
                        lambda f, band: [CLAIM_AT.center] if phones and phones[0].name in TILES else [])
    monkeypatch.setattr("buddy_farmer.colours.reward", lambda f, box: icon)
    orig = FlowPhone.__init__

    def init(self, *a, **k):
        orig(self, *a, **k)
        self.full_amount = amount
        phones.append(self)
    monkeypatch.setattr(FlowPhone, "__init__", init)
    screens = {**SEASON, "full": ["storage_title", "storage_close", "storage_sell"], "track4": TRACK}
    s, phone, _ = run(tpl, tmp_path, screens, {**SEASON_EDGES, ("full", "sell"): "track4"}, sell=True)
    assert ("full", "sell") not in phone.trail and ("full", "close") in phone.trail


def test_a_sale_that_does_not_go_is_closed_not_repeated(tpl, tmp_path, monkeypatch):
    phones = []
    monkeypatch.setattr("buddy_farmer.colours.green_tiles",
                        lambda f, band: [CLAIM_AT.center] if phones and phones[0].name in TILES else [])
    monkeypatch.setattr("buddy_farmer.colours.reward", lambda f, box: "elixir")
    orig = FlowPhone.__init__

    def init(self, *a, **k):
        orig(self, *a, **k)
        self.full_amount = 150_000
        phones.append(self)
    monkeypatch.setattr(FlowPhone, "__init__", init)
    screens = {**SEASON, "full": ["storage_title", "storage_close", "storage_sell"]}
    s, phone, reason = run(tpl, tmp_path, screens, {**SEASON_EDGES, ("full", "sell"): "full"}, sell=True)
    assert reason in ENDED and phone.trail.count(("full", "sell")) == 1 and ("full", "close") in phone.trail
    assert events(s, "season") == ["2 claimed, 1 didn't fit, scrolled 1×, left elixir 150000"]


def test_the_new_marks_sit_off_each_other(tpl):
    assert classify(frame(VILLAGE + ["cart_title", "cart_collect"]), tpl).kind == Kind.CART
    assert classify(frame(["room_tap"]), tpl).kind == Kind.CHEST
    assert classify(frame(["room_continue"]), tpl).kind == Kind.REWARD
    room = classify(frame(["room_scene"]), tpl)
    assert room.kind == Kind.CHEST and actions(room, farm=True, spend=True) == ["open"]
    hall = classify(frame(["room_scene2"]), tpl)
    assert hall.kind == Kind.CHEST and actions(hall, farm=True, spend=True) == ["open"]
    hog = classify(frame(["room_scene", "hog_title", "hog_continue"]), tpl)
    assert hog.kind == Kind.REWARD and actions(hog, farm=True, spend=True) == ["continue_hog"]
    choose = classify(frame(["choose_title", "choose_close"]), tpl)
    assert choose.kind == Kind.CHOOSE and actions(choose, farm=True, spend=True) == ["close", "gold", "elixir"]
    thup = classify(frame(VILLAGE + ["thup_title", "thup_close"]), tpl)
    assert thup.kind == Kind.TH_UPGRADED and actions(thup, farm=True, spend=True) == ["close"]
    league = classify(frame(VILLAGE + ["league_title", "league_close"]), tpl)
    assert league.kind == Kind.LEAGUE and actions(league, farm=True, spend=True) == ["close"]
    promoted = classify(frame(VILLAGE + ["league_promoted", "league_close"]), tpl)
    assert promoted.kind == Kind.LEAGUE and actions(promoted, farm=True, spend=True) == ["close"]
    ad = classify(frame(VILLAGE + ["passad_icon", "passad_close"]), tpl)
    assert ad.kind == Kind.PASS_AD and actions(ad, farm=True, spend=True) == ["close"]
    assert CLAIM_BAND.x >= 560 and CLAIM_BAND.y >= 560   # right of the CHF offer, below the paid row


def test_green_tiles_are_claimable_ones_whole_and_left_to_right():
    img = np.full((540, 1140, 3), (60, 70, 20), np.uint8)   # the track's dark teal
    green, grey = (40, 220, 90), (150, 150, 150)              # BGR
    cv2.rectangle(img, (570, 300), (670, 360), green, -1)     # half px; a tile split by its art:
    cv2.rectangle(img, (360, 300), (395, 360), green, -1)
    cv2.rectangle(img, (398, 300), (462, 360), green, -1)
    cv2.rectangle(img, (780, 300), (880, 360), grey, -1)      # claimed
    cv2.rectangle(img, (900, 300), (915, 360), green, -1)     # a sliver: no tile
    pts = green_tiles(img, CLAIM_BAND)
    assert pts == [(823, 661), (1241, 661)]
    assert green_tiles(None, CLAIM_BAND) == []


# Achievements: a red badge on the Town Hall icon (synthetic frames carry no colour: patched by screen name). The
# window opens on Settings once (the export left it there): My Profile's tab, then each opening shows one claim.
PROF = ["profile_inbox", "profile_close"]
ACH = {"home": VILLAGE, "settings": PROF + ["settings_more"], "mine": PROF + ["profile_village", "ach_claim"],
       "claimed": PROF + ["profile_village"], "mine2": PROF + ["profile_village", "ach_claim"],
       "claimed2": PROF + ["profile_village"], "done": VILLAGE, "empty": PROF + ["profile_village"]}
ACH_EDGES = {("home", "profile"): "settings", ("settings", "mine"): "mine", ("mine", "claim"): "claimed",
             ("claimed", "close"): "home2", ("home2", "profile"): "mine2", ("mine2", "claim"): "claimed2",
             ("claimed2", "close"): "done"}


def badge_on(monkeypatch, names):
    phones = []
    monkeypatch.setattr("buddy_farmer.colours.has_badge", lambda f, box: bool(phones) and phones[0].name in names)
    orig = FlowPhone.__init__
    monkeypatch.setattr(FlowPhone, "__init__", lambda self, *a, **k: (orig(self, *a, **k), phones.append(self))[0])


def test_achievements_are_claimed_one_per_opening_until_the_badge_is_gone(tpl, tmp_path, monkeypatch):
    badge_on(monkeypatch, {"home", "home2"})
    s, phone, reason = run(tpl, tmp_path, {**ACH, "home2": VILLAGE}, ACH_EDGES)
    assert reason in ENDED and s.hub.holds == []
    t = phone.trail
    assert [x for x in t if x[1] in ("profile", "mine", "claim", "close")] == [
        ("home", "profile"), ("settings", "mine"), ("mine", "claim"), ("claimed", "close"),
        ("home2", "profile"), ("mine2", "claim"), ("claimed2", "close")]
    assert events(s, "achievements") == ["2 claimed, badge gone"]


def test_a_badge_without_a_claim_is_looked_at_once_a_session(tpl, tmp_path, monkeypatch):
    badge_on(monkeypatch, {"home"})
    s, phone, reason = run(tpl, tmp_path, ACH, {("home", "profile"): "empty", ("empty", "close"): "home"},
                           minutes=20)
    assert reason in ENDED and s.hub.holds == []
    assert phone.trail.count(("home", "profile")) == 1 and ("empty", "claim") not in phone.trail
    assert events(s, "achievements") == ["0 claimed, none to claim"]


def test_no_badge_no_profile(tpl, tmp_path, monkeypatch):
    badge_on(monkeypatch, set())
    s, phone, _ = run(tpl, tmp_path, ACH, {("home", "profile"): "mine"})
    assert ("home", "profile") not in phone.trail and events(s, "achievements") == []


def test_claim_reward_only_in_the_profile(tpl):
    w = classify(frame(PROF + ["profile_village", "ach_claim"]), tpl)
    assert w.kind == Kind.PROFILE and "claim" in actions(w) and "village" not in actions(w, farm=True, spend=True)
    with pytest.raises(Forbidden):
        target(classify(frame(PROF), tpl), "claim")


# The Trader (#121): its bubble over the village → Weekly Deals → the green FREE card → Sold Out! in place → X.
# Synthetic frames carry no colour: the card's green is patched by screen name.
TRADER = ["trader_title", "trader_close"]
TRADE = {"home": VILLAGE + ["trader"], "deals": TRADER + ["trader_free"], "sold": TRADER + ["trader_free"],
         "after": VILLAGE}
TRADE_EDGES = {("home", "trader"): "deals", ("deals", "claim"): "sold", ("sold", "close"): "after"}


def green_on(monkeypatch, names):
    phones = []
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, box: bool(phones) and phones[0].name in names)
    orig = FlowPhone.__init__
    monkeypatch.setattr(FlowPhone, "__init__", lambda self, *a, **k: (orig(self, *a, **k), phones.append(self))[0])


def test_the_traders_free_deal_is_claimed_once(tpl, tmp_path, monkeypatch):
    green_on(monkeypatch, {"deals"})   # sold: the card beige, FREE still printed
    s, phone, reason = run(tpl, tmp_path, TRADE, TRADE_EDGES)
    assert reason in ENDED and s.hub.holds == []
    assert [x for x in phone.trail if x[1] != "pinch" and x[0] in ("home", "deals", "sold")] == [
        ("home", "trader"), ("deals", "claim"), ("sold", "close")]
    assert events(s, "trader") == ["claimed"]


def test_a_trader_without_a_free_card_is_left_and_not_visited_for_a_day(tpl, tmp_path, monkeypatch):
    green_on(monkeypatch, set())   # FREE on a beige card: sold already
    store = Store(tmp_path / "f.db")
    s, phone, reason = run(tpl, tmp_path, {**TRADE, "after": VILLAGE + ["trader"]}, TRADE_EDGES, minutes=20,
                           store=store)
    assert reason in ENDED and s.hub.holds == []
    assert ("deals", "claim") not in phone.trail and phone.trail.count(("home", "trader")) == 1
    assert events(s, "trader") == ["none free"]
    _, phone, _ = run(tpl, tmp_path, TRADE, TRADE_EDGES, store=store)   # the next session, the bubble still up
    assert ("home", "trader") not in phone.trail


def test_no_bubble_no_trader(tpl, tmp_path):
    _, phone, _ = run(tpl, tmp_path, {"home": VILLAGE}, {})
    assert not [x for x in phone.trail if x[1] in ("trader", "shop")]


def test_the_traders_claim_is_only_a_free_on_green(tpl, monkeypatch):
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, box: False)
    w = classify(frame(TRADER + ["trader_free"]), tpl)
    assert w.kind == Kind.TRADER and actions(w, farm=True, spend=True) == ["close"]
    with pytest.raises(Forbidden):
        target(w, "claim")
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, box: True)
    w = classify(frame(TRADER + ["trader_free"]), tpl)
    assert actions(w, farm=True, spend=True) == ["close", "claim"]


# The shop's free gift: "Free!" on the Shop button → the shop on Cosmetics → Offers (at the row's start) → strokes
# along the row until the Free Gift's FREE shows (12-19: mid-row) → FREE → the shop closes, the loot lands.
# (Synthetic frames of one kind look the same: a stroke counts as moved unless it lands on "end".)
SHOP = ["shop_tab", "shop_close"]
GIFT = {"home": VILLAGE + ["hud_shop_free"], "skins": SHOP, "offers": SHOP + ["shop_offers"],
        "mid": SHOP + ["shop_offers"], "gift": SHOP + ["shop_offers", "shop_gift", "shop_free"], "after": VILLAGE}
GIFT_EDGES = {("home", "shop"): "skins", ("skins", "offers"): "offers", ("offers", "drag"): "mid",
              ("mid", "drag"): "gift", ("gift", "claim"): "after"}


@pytest.fixture
def row_end(monkeypatch):
    """`_same` says the row stopped once a stroke lands on the screen named "end"."""
    phones = []
    orig = FlowPhone.__init__

    def init(self, *a, **k):
        orig(self, *a, **k)
        phones.append(self)
    monkeypatch.setattr(FlowPhone, "__init__", init)
    monkeypatch.setattr("buddy_farmer.rewards._same", lambda a, b, band=None: phones[-1].name == "end")


def test_the_shops_free_gift_is_found_along_the_row_and_claimed(tpl, tmp_path, row_end):
    s, phone, reason = run(tpl, tmp_path, GIFT, GIFT_EDGES,
                           effects={("gift", "claim"): lambda p: p.hud.update(elixir=4_115_000)})
    assert reason in ENDED and s.hub.holds == []
    assert [x for x in phone.trail if x[1] != "pinch" and x[0] != "after"] == [
        ("home", "shop"), ("skins", "offers"), ("offers", "drag"), ("mid", "drag"), ("gift", "claim")]
    assert events(s, "shop_gift") == ["claimed elixir +115,000"]


def test_a_gift_in_the_first_view_takes_no_stroke(tpl, tmp_path, row_end):
    s, phone, reason = run(tpl, tmp_path, {**GIFT, "offers": GIFT["gift"]}, {**GIFT_EDGES, ("offers", "claim"): "after"},
                           effects={("offers", "claim"): lambda p: p.hud.update(elixir=4_115_000)})
    assert reason in ENDED and s.hub.holds == []
    assert ("offers", "claim") in phone.trail and not any(x[1] == "drag" for x in phone.trail)
    assert events(s, "shop_gift") == ["claimed elixir +115,000"]


def test_a_shop_that_stays_open_after_the_claim_is_closed(tpl, tmp_path, row_end):
    # 12-06 on: the claim leaves the shop open, the card claimed (Dev 12-09: close it after)
    s, phone, reason = run(tpl, tmp_path, {**GIFT, "claimed": SHOP + ["shop_offers", "shop_gift"]},
                           {**GIFT_EDGES, ("gift", "claim"): "claimed", ("claimed", "close"): "after"},
                           effects={("gift", "claim"): lambda p: p.hud.update(elixir=4_115_000)})
    assert reason in ENDED and s.hub.holds == []
    assert ("claimed", "close") in phone.trail
    assert events(s, "shop_gift") == ["claimed elixir +115,000"]


def test_a_shop_without_a_gift_is_closed_untouched_at_the_rows_end(tpl, tmp_path, row_end):
    s, phone, reason = run(tpl, tmp_path, {**GIFT, "end": SHOP + ["shop_offers"]},
                           {**GIFT_EDGES, ("mid", "drag"): "end", ("end", "close"): "after"}, minutes=20)
    assert reason in ENDED and s.hub.holds == []
    assert ("end", "close") in phone.trail and not any(x[1] == "claim" for x in phone.trail)
    assert phone.trail.count(("home", "shop")) == 1 and events(s, "shop_gift") == ["none free (scrolled 2×)"]


def test_a_row_that_never_ends_takes_a_bounded_number_of_strokes(tpl, tmp_path, row_end):
    from buddy_farmer.rewards import SHOP_STROKES
    s, phone, reason = run(tpl, tmp_path, GIFT, {**GIFT_EDGES, ("mid", "drag"): "mid", ("mid", "close"): "after"},
                           minutes=20)
    assert reason in ENDED and s.hub.holds == []
    assert sum(x[1] == "drag" for x in phone.trail) == SHOP_STROKES
    assert events(s, "shop_gift") == [f"none free (scrolled {SHOP_STROKES}×)"]


def test_the_shops_claim_is_only_the_gifts_free(tpl):
    from buddy_farmer.layout import MARKS
    w = classify(frame(SHOP + ["shop_offers", "shop_gift", "shop_free"]), tpl)
    assert w.kind == Kind.SHOP and "claim" in actions(w)
    b = MARKS["shop_free"].box   # a FREE that isn't under the gift's title (another card): never tapped
    moved = Box(b.x + 600, b.y, b.w, b.h)
    for marks, at in ((SHOP + ["shop_offers", "shop_free"], None),
                      (SHOP + ["shop_offers", "shop_gift", "shop_free"], {"shop_free": moved})):
        w = classify(frame(marks, at=at), tpl)
        assert w.kind == Kind.SHOP and "claim" not in actions(w, farm=True, spend=True)
        with pytest.raises(Forbidden):
            target(w, "claim")
    w = classify(frame(SHOP + ["shop_offers"]), tpl)
    assert actions(w, farm=True, spend=True) == ["close", "offers"]


# The Hero Journey (Dev 12-06): the Hero Hall → its bar → Heroes tab with Journey's "!" → Journey opens on two
# claims (equipment: "Unlocked!" for a moment, unknown; then an item), a stroke back shows a resource that doesn't
# fit (Storage Full), the next stroke doesn't move: the start. Then the window's X. (Synthetic frames of one kind
# look the same: a stroke counts as moved unless it lands on "start".)
J_HOME = VILLAGE + ["hero_hall"]
JOURNEY = ["hh_journey", "hh_close"]   # the Heroes tab open too: the tabs' colour decides (patched)
J_SCREENS = {"home": J_HOME, "bar": VILLAGE + ["bar_info", "bar_hero_hall"], "hall": JOURNEY,
             "j1": JOURNEY, "unlocked": [], "j2": JOURNEY, "j3": JOURNEY, "j4": JOURNEY,
             "full": ["storage_title", "storage_close", "storage_sell"], "start": JOURNEY}
J_CLAIMS = {"j1": [(865, 344), (1379, 344)], "j2": [(1379, 344)], "j3": [(316, 344)], "j4": []}
J_EDGES = {("home", "hero_hall"): "bar", ("bar", "hero_hall"): "hall", ("hall", "journey"): "j1",
           ("j1", "tap"): "unlocked", ("j2", "tap"): "j4", ("j4", "drag"): "j3", ("j3", "tap"): "full",
           ("full", "close"): "j3x", ("j3x", "drag"): "start", ("start", "close"): "home"}


def _journey(tpl, tmp_path, monkeypatch, left=5 * 86400, sell=False, badge=True, store=None, sold_to="j3x"):
    phones = []
    J_SCREENS["j3x"] = JOURNEY
    claims = {**J_CLAIMS, "j3x": [(316, 344)]}
    monkeypatch.setattr("buddy_farmer.colours.green_buttons",
                        lambda f, band: claims.get(phones[0].name, []) if phones else [])
    monkeypatch.setattr("buddy_farmer.colours.has_badge", lambda f, box: badge and phones and phones[0].name == "hall")
    monkeypatch.setattr("buddy_farmer.colours.brighter", lambda f, a, b: not phones or phones[0].name != "hall")
    monkeypatch.setattr("buddy_farmer.colours.reward", lambda f, box: "dark")
    monkeypatch.setattr("buddy_farmer.rewards.Rewards._node_left", lambda self, at: left)
    monkeypatch.setattr("buddy_farmer.rewards._same", lambda a, b, band=None: phones[0].name == "start")
    orig = FlowPhone.__init__

    def init(self, *a, **k):
        orig(self, *a, **k)
        self.full_amount = 10_000
        phones.append(self)
    monkeypatch.setattr(FlowPhone, "__init__", init)

    def unlocked(p):   # the overlay goes by itself
        p.name = "j2"
    edges = {**J_EDGES, ("full", "sell"): sold_to}
    s, phone, reason = run(tpl, tmp_path, J_SCREENS, edges, effects={("j1", "tap"): lambda p: None},
                           sell=sell, store=store)
    return s, phone, reason


def test_the_journey_claims_every_node_and_leaves_a_resource_with_days_left(tpl, tmp_path, monkeypatch):
    import buddy_farmer.session as S
    real = S.Session._wait_known
    monkeypatch.setattr(S.Session, "_wait_known",
                        lambda self, secs: (setattr(self.phone, "name", "j2") if self.phone.name == "unlocked"
                                            else None, real(self, secs))[1])
    s, phone, reason = _journey(tpl, tmp_path, monkeypatch, sell=True)
    assert reason in ENDED and s.hub.holds == []
    t = phone.trail
    assert [x for x in t if x[1] == "tap"] == [("j1", "tap"), ("j2", "tap"), ("j3", "tap")]
    assert ("full", "close") in t and ("full", "sell") not in t   # 5 days left: wait for room (Dev)
    assert ("start", "close") in t and t.count(("home", "hero_hall")) == 1
    assert events(s, "journey") == ["2 claimed, 1 didn't fit, scrolled 2×, left dark 10000 (120 h left)"]
    taps = s.store.db.execute("SELECT x, y FROM actions WHERE action = 'claim_node'").fetchall()
    assert all(abs(y - 344) < 20 for _, y in taps)


@pytest.mark.parametrize("left", [20 * 3600, None])
def test_on_its_last_day_a_resource_that_does_not_fit_is_sold(tpl, tmp_path, monkeypatch, left):
    import buddy_farmer.session as S
    real = S.Session._wait_known
    monkeypatch.setattr(S.Session, "_wait_known",
                        lambda self, secs: (setattr(self.phone, "name", "j2") if self.phone.name == "unlocked"
                                            else None, real(self, secs))[1])
    s, phone, reason = _journey(tpl, tmp_path, monkeypatch, left=left, sell=True, sold_to="start")
    assert reason in ENDED and ("full", "sell") in phone.trail and ("full", "close") not in phone.trail
    assert events(s, "journey") == ["3 claimed, 0 didn't fit, scrolled 2×, sold dark 10000"]


def test_without_selling_the_last_day_is_left_too(tpl, tmp_path, monkeypatch):
    import buddy_farmer.session as S
    real = S.Session._wait_known
    monkeypatch.setattr(S.Session, "_wait_known",
                        lambda self, secs: (setattr(self.phone, "name", "j2") if self.phone.name == "unlocked"
                                            else None, real(self, secs))[1])
    s, phone, _ = _journey(tpl, tmp_path, monkeypatch, left=3600, sell=False)
    assert ("full", "sell") not in phone.trail and ("full", "close") in phone.trail


def test_no_journey_badge_no_journey_tab(tpl, tmp_path, monkeypatch):
    s, phone, reason = _journey(tpl, tmp_path, monkeypatch, badge=False)
    assert reason in ENDED and ("hall", "journey") not in phone.trail and ("hall", "close") in phone.trail
    assert events(s, "journey") == ["none: no ! on Journey"]


def test_the_journey_waits_six_hours_across_sessions(tpl, tmp_path, monkeypatch):
    store = Store(tmp_path / "f.db")
    store.add_event(1, "journey", "2 claimed, 0 didn't fit, scrolled 1×", ts=Clock()() - 3600)
    _, phone, _ = _journey(tpl, tmp_path, monkeypatch, store=store)
    assert ("home", "hero_hall") not in phone.trail


def test_a_claim_node_is_allowed_only_on_the_journey_in_its_band(tpl, monkeypatch):
    journey_open = [True]
    monkeypatch.setattr("buddy_farmer.colours.brighter", lambda f, a, b: journey_open[0])
    j = classify(frame(JOURNEY), tpl)
    assert j.kind == Kind.JOURNEY and actions(j, farm=True, spend=True) == ["close"]
    assert target(j, "claim_node", at=(865, 344))
    for at in ((865, 600), (865, 100), None):
        with pytest.raises(Forbidden):
            target(j, "claim_node", at=at)
    with pytest.raises(Forbidden):
        target(classify(frame(TRACK), tpl), "claim_node", at=(865, 344))
    journey_open[0] = False
    hall = classify(frame(JOURNEY), tpl)
    assert hall.kind == Kind.HERO_HALL and actions(hall, farm=True, spend=True) == ["close", "journey"]
    hall2 = classify(frame(["hh_journey2", "hh_close"]), tpl)   # the closed tab's own label (12-14)
    assert hall2.kind == Kind.HERO_HALL and actions(hall2, farm=True, spend=True) == ["close", "journey"]
    bar = classify(frame(VILLAGE + ["bar_info", "bar_hero_hall"]), tpl)
    assert bar.kind == Kind.BUILDING and "hero_hall" in actions(bar)
    assert "hero_hall" in actions(classify(frame(J_HOME), tpl))


def test_the_open_tab_is_the_brighter_one():
    from buddy_farmer.colours import brighter
    from buddy_farmer.layout import HH_HEROES_BG, HH_JOURNEY_BG
    f = np.zeros((540, 1140, 3), np.uint8)
    for box, red in ((HH_HEROES_BG, 83), (HH_JOURNEY_BG, 120)):   # measured 12-06: closed vs open
        x, y, w, h = box.scaled(1140)
        f[y:y + h, x:x + w] = (52, 76, red)
    assert brighter(f, HH_JOURNEY_BG, HH_HEROES_BG) and not brighter(f, HH_HEROES_BG, HH_JOURNEY_BG)


def test_green_buttons_are_the_claims_whole_and_left_to_right():
    from buddy_farmer.colours import green_buttons
    from buddy_farmer.layout import JOURNEY_BAND
    f = np.full((540, 1140, 3), 60, np.uint8)
    lime = (60, 230, 150)   # BGR: hue ~45, the Claim! button
    for x in (500, 160):   # half px
        cv2.rectangle(f, (x, 152), (x + 126, 191), lime, -1)
    cv2.rectangle(f, (30, 110), (64, 134), lime, -1)   # a quest's green flag: not a button
    got = green_buttons(f, JOURNEY_BAND)
    assert [(round(x, -1), round(y, -1)) for x, y in got] == [(450, 340), (1130, 340)]
