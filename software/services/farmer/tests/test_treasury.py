"""The Treasury (#105): when it's worth collecting (pure), and the walk on a flow phone."""

import pytest
from test_gamedata import gd  # noqa: F401  (fixture: the synthetic game data)
from test_session import VILLAGE
from test_upgrades import BOMBS, events, run

from buddy_farmer.treasury import amounts, wanted

CAP = {"gold": 2_000_000, "elixir": 2_000_000, "dark": 10_000}   # TH8's


@pytest.mark.parametrize("held,room,short,want", [
    # 12-03 after the walk: 847,629 gold left, a step lacks 500k of it, 1.09M room → paid
    ({"gold": 847_629}, {"gold": 1_092_371}, {"gold": 500_000}, ["gold"]),
    ({"gold": 847_629}, {"gold": 1_092_371}, {"gold": 830_000}, []),     # within what the bars over-read: not surely there
    ({"gold": 847_629}, {"gold": 400_000}, {"gold": 500_000}, []),       # the room holds less than the step lacks
    ({"elixir": 1_940_000}, {"elixir": 2_000_000}, {}, ["elixir"]),     # nearly full: Star Bonus would be lost
    ({"elixir": 1_940_000}, {"elixir": 100_000}, {}, []),               # … but the storages take little of it
    ({"elixir": 1_000_000}, {"elixir": 2_000_000}, {}, []),             # half full, nothing waits: stays safe
    ({"dark": 9_700}, {"dark": 0}, {"dark": 100}, []),                  # no room
])
def test_what_is_worth_collecting(held, room, short, want):
    assert wanted(held, CAP, room, short) == want


def test_a_visit_s_event_reads_back():
    assert amounts("gold 847629 elixir 1940000 dark 6700; for gold: gold +1,092,371") == {
        "gold": 847_629, "elixir": 1_940_000, "dark": 6700}
    assert amounts("no Clan Castle in view (village)") == {}


HOME_CC = VILLAGE + ["cc"]
SCREENS = {"home": HOME_CC, "ccbar": VILLAGE + ["cc_title", "bar_treasury"],
           "vault": ["treasury_title", "treasury_close", "treasury_collect"],
           "ask": ["confirm_collect", "confirm_okay", "confirm_cancel"]}
EDGES = {("home", "clan_castle"): "ccbar", ("ccbar", "treasury"): "vault", ("vault", "collect"): "ask",
         ("ask", "collect_okay"): "ccbar", ("vault", "close"): "ccbar", ("ccbar", "grass"): "home",
         ("more_export", "close"): "home"}


@pytest.fixture
def storages(monkeypatch):
    """Room in the storages (the synthetic village stores nothing): 4M gold and elixir over the HUD's 1M."""
    monkeypatch.setattr("buddy_farmer.inventory.Inventory.caps",
                        lambda self: {"gold": 5_000_000, "elixir": 5_000_000, "dark": 2_000_000})


def test_a_nearly_full_treasury_is_collected_and_what_is_left_stored(tpl, tmp_path, gd,  # noqa: F811
                                                                     storages, monkeypatch):
    fills = iter([0.95, 0.95, 0.0, 0.3, 0.3, 0.0])   # gold, elixir, dark before Collect; after it
    monkeypatch.setattr("buddy_farmer.colours.bar_fill", lambda f, b: next(fills))
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS, screens=SCREENS, edges=EDGES)
    assert s.hub.holds == []
    assert ("ask", "collect_okay") in phone.trail and phone.trail.count(("ccbar", "treasury")) == 2
    (detail,) = events(s, "treasury")
    assert detail.startswith("gold 120000 elixir 120000 dark 0; for gold, elixir")   # TH3's cap 400k × 0.3


def test_the_castle_is_found_with_an_empty_treasury_too(tpl, tmp_path, gd, storages, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.bar_fill", lambda f, b: 0.5)
    screens = {**SCREENS, "home": VILLAGE + ["cc_empty"]}   # 12-04: bare roof after a Collect, `cc` missed it
    edges = {**EDGES, ("home", "clan_castle_empty"): "ccbar"}
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS, screens=screens, edges=edges, minutes=30)
    assert ("home", "clan_castle_empty") in phone.trail and ("vault", "close") in phone.trail
    assert events(s, "treasury") == ["gold 200000 elixir 200000 dark 1000"]


def test_a_half_full_treasury_is_looked_at_and_left(tpl, tmp_path, gd, storages, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.bar_fill", lambda f, b: 0.5)
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS, screens=SCREENS, edges=EDGES, minutes=30)
    assert ("vault", "collect") not in phone.trail and ("vault", "close") in phone.trail
    assert events(s, "treasury") == ["gold 200000 elixir 200000 dark 1000"]   # once: the next look in 6 h


def test_a_castle_out_of_the_start_view_is_found_with_the_map_panned(tpl, tmp_path, gd,  # noqa: F811
                                                                     storages, monkeypatch):
    # 12-07: TH9's layout put the castle under the bottom HUD: "no Clan Castle in view" every visit
    monkeypatch.setattr("buddy_farmer.colours.bar_fill", lambda f, b: 0.5)
    monkeypatch.setattr("buddy_farmer.colours.grass_spots", lambda f, **k: [(1000, 400), (1000, 700)])
    screens = {**SCREENS, "home": VILLAGE, "panned": HOME_CC}
    edges = {**EDGES, ("home", "drag"): "panned", ("panned", "clan_castle"): "ccbar", ("ccbar", "grass"): "panned",
             ("panned", "drag"): "home"}
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS, screens=screens, edges=edges, minutes=30)
    assert phone.trail.index(("home", "drag")) < phone.trail.index(("panned", "clan_castle"))
    assert phone.trail.index(("vault", "close")) < phone.trail.index(("panned", "drag"))   # panned back after
    assert events(s, "treasury") == ["gold 200000 elixir 200000 dark 1000"]


def test_no_castle_even_panned_saves_the_frame_and_pans_back(tpl, tmp_path, gd, storages, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.grass_spots", lambda f, **k: [(1000, 400), (1000, 700)])
    screens = {**SCREENS, "home": VILLAGE, "panned": VILLAGE}
    edges = {**EDGES, ("home", "drag"): "panned", ("panned", "drag"): "home"}
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS, screens=screens, edges=edges, minutes=30)
    assert ("panned", "drag") in phone.trail
    assert events(s, "treasury")[0] == "no Clan Castle in view (village)"
    assert any("treasury" in p.name for p in (tmp_path / "unknown").glob("*.png"))
