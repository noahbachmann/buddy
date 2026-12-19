from test_gamedata import gd  # noqa: F401  (fixture: the synthetic game data)

from buddy_farmer.inventory import from_export

EXPORT = {
    "tag": "#NOT0A0REAL", "timestamp": 1796000000,
    "buildings": [{"data": 1000001, "lvl": 3}, {"data": 1000008, "lvl": 2, "cnt": 1},
                  {"data": 1000008, "lvl": 3, "cnt": 1, "timer": 250}, {"data": 1000999, "lvl": 1}],
    "traps": [{"data": 12000000, "lvl": 1, "cnt": 2}],
    "units": [{"data": 4000000, "lvl": 2}],
    "heroes": [{"data": 28000000, "lvl": 1, "timer": 7000}],
    "buildings2": [{"data": 1000001, "lvl": 9}],   # Builder Base: ignored
}


def test_the_export_against_the_game_data(gd):  # noqa: F811
    inv = from_export(EXPORT, gd)
    assert inv.th == 3 and inv.ts == 1796000000
    assert inv.levels("building", "Cannon") == {2: 1, 3: 1} and inv.count("trap", "Bomb") == 2
    assert inv.levels("unit", "Barbarian") == {2: 1}
    assert [(p.item.name, p.timer) for p in inv.running()] == [("Cannon", 250), ("Barbarian King", 7000)]
    assert inv.unknown == [1000999]   # a newer game's building: listed, not guessed


def test_a_pasted_string_reads_the_same(gd):  # noqa: F811
    import json
    assert from_export(json.dumps(EXPORT), gd).th == 3


def test_a_started_piece_runs_until_the_next_export(gd):  # noqa: F811
    inv = from_export(EXPORT, gd)
    bomb = gd.get("trap", "Bomb")
    before = inv.count("trap", "Bomb")
    lvl = min(inv.levels("trap", "Bomb"))
    inv.started(bomb, lvl)
    assert inv.count("trap", "Bomb") == before
    assert [(p.level, p.count) for p in inv.running() if p.item is bomb] == [(lvl, 1)]



def test_caps_add_up_the_storages_and_the_town_hall():
    from buddy_farmer.gamedata import Item, Level
    from buddy_farmer.inventory import Inventory, Piece
    th = Item("building", "Town Hall", 1, [Level(1, stores=(1000, 1000, 0)), Level(2, stores=(500_000, 500_000, 2500))])
    gs = Item("building", "Gold Storage", 2, [Level(1, stores=(1500, 0, 0)), Level(2, stores=(2_000_000, 0, 0))])
    cannon = Item("building", "Cannon", 3, [Level(1)])
    inv = Inventory([Piece(th, 2), Piece(gs, 2, count=2), Piece(gs, 1), Piece(cannon, 1)])
    assert inv.caps() == {"gold": 4_501_500, "elixir": 500_000, "dark": 2500}


def test_finishes_from_the_export_and_from_our_own_starts(gd):  # noqa: F811
    inv = from_export(EXPORT, gd)
    assert inv.finishes() == [(1796000250, "Cannon"), (1796007000, "Barbarian King")]
    bomb = gd.get("trap", "Bomb")
    inv.started(bomb, 1, now=1796000100)   # Bomb 1 → 2: 60 s in the synthetic data
    assert inv.finishes()[0] == (1796000160, "Bomb")


def test_diff_names_what_the_model_got_wrong_and_leaves_ends_about_now(gd):  # noqa: F811
    from buddy_farmer.inventory import diff
    now = EXPORT["timestamp"]
    fresh = from_export(EXPORT, gd)
    model = from_export(EXPORT, gd)
    assert diff(model, fresh, now) == []
    model.raised(gd.get("building", "Cannon"), 2, 1)                     # a Cannon 2 → 3 the game doesn't have
    model.pieces[-1] = type(model.pieces[-1])(model.pieces[-1].item, 1, 1, timer=7000, ends=now + 3 * 3600)
    assert diff(model, fresh, now) == ["Barbarian King 1 running: ends in 1.9 h, model 3.0 h",
                                       "Cannon 2: 1, model 0", "Cannon 3: 0, model 1"]
    # the export's Cannon 3 ends 250 s from now: either level may be right, left out
    model = from_export(EXPORT, gd)
    model.pieces = [p for p in model.pieces if not (p.item.name == "Cannon" and p.timer)]
    assert diff(model, fresh, now) == []
