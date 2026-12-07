"""The Treasury (#105): when it's worth collecting (pure), and the walk on a flow phone."""

import pytest
from test_gamedata import gd  # noqa: F401  (fixture: the synthetic game data)
from test_session import VILLAGE
from test_upgrades import BOMBS, events, run

from buddy_farmer.treasury import amounts, wanted

CAP = {"gold": 2_000_000, "elixir": 2_000_000, "dark": 10_000}   # TH8's


@pytest.mark.parametrize("held,room,want", [
    # 12-07: 1.86M gold and elixir held while the storages ran down to 30k: collected, the round spends it (Dev)
    ({"gold": 1_859_779, "elixir": 1_859_779}, {"gold": 6_200_000, "elixir": 6_000_000}, ["gold", "elixir"]),
    ({"elixir": 1_940_000}, {"elixir": 100_000}, ["elixir"]),          # the storages take 5 % of the cap: worth it
    ({"elixir": 1_940_000}, {"elixir": 90_000}, []),                   # … less: not worth the walk
    ({"gold": 90_000}, {"gold": 5_000_000}, []),                       # a little in the Treasury: left
    ({"dark": 9_700}, {"dark": 0}, []),                                # no room
    ({"dark": 9_700}, {"dark": 3_000}, ["dark"]),
])
def test_what_is_worth_collecting(held, room, want):
    assert wanted(held, CAP, room) == want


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
    monkeypatch.setattr("buddy_farmer.colours.bar_fill", lambda f, b: 0.04)
    screens = {**SCREENS, "home": VILLAGE + ["cc_empty"]}   # 12-04: bare roof after a Collect, `cc` missed it
    edges = {**EDGES, ("home", "clan_castle_empty"): "ccbar"}
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS, screens=screens, edges=edges, minutes=30)
    assert ("home", "clan_castle_empty") in phone.trail and ("vault", "close") in phone.trail
    assert events(s, "treasury") == ["gold 16000 elixir 16000 dark 80"]


def test_a_nearly_empty_treasury_is_looked_at_and_left(tpl, tmp_path, gd, storages, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.bar_fill", lambda f, b: 0.04)
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS, screens=SCREENS, edges=EDGES, minutes=30)
    assert ("vault", "collect") not in phone.trail and ("vault", "close") in phone.trail
    assert events(s, "treasury") == ["gold 16000 elixir 16000 dark 80"]   # once: the next look in 6 h


def test_a_castle_out_of_the_start_view_is_found_with_the_map_panned(tpl, tmp_path, gd,  # noqa: F811
                                                                     storages, monkeypatch):
    # 12-07: TH9's layout put the castle under the bottom HUD: "no Clan Castle in view" every visit
    monkeypatch.setattr("buddy_farmer.colours.bar_fill", lambda f, b: 0.04)
    monkeypatch.setattr("buddy_farmer.colours.grass_spots", lambda f, **k: [(1000, 400), (1000, 700)])
    screens = {**SCREENS, "home": VILLAGE, "panned": HOME_CC}
    edges = {**EDGES, ("home", "drag"): "panned", ("panned", "clan_castle"): "ccbar", ("ccbar", "grass"): "panned",
             ("panned", "drag"): "home"}
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS, screens=screens, edges=edges, minutes=30)
    assert phone.trail.index(("home", "drag")) < phone.trail.index(("panned", "clan_castle"))
    assert phone.trail.index(("vault", "close")) < phone.trail.index(("panned", "drag"))   # panned back after
    assert events(s, "treasury") == ["gold 16000 elixir 16000 dark 80"]


def test_no_castle_even_panned_saves_the_frame_and_pans_back(tpl, tmp_path, gd, storages, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.grass_spots", lambda f, **k: [(1000, 400), (1000, 700)])
    screens = {**SCREENS, "home": VILLAGE, "panned": VILLAGE}
    edges = {**EDGES, ("home", "drag"): "panned", ("panned", "drag"): "home"}
    s, phone, _ = run(tpl, tmp_path, gd, BOMBS, screens=screens, edges=edges, minutes=30)
    assert ("panned", "drag") in phone.trail
    assert events(s, "treasury")[0] == "no Clan Castle in view (village)"
    assert any("treasury" in p.name for p in (tmp_path / "unknown").glob("*.png"))
