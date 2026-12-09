"""The loader on tiny CSVs in the game's format (ours: Supercell's files stay on the host), and on the real data
where the host has it."""

import os
from pathlib import Path

import pytest

from buddy_farmer.gamedata import GameData

CSV = {
    "buildings": [
        "Name,GlobalID,BuildingLevel,BuildTimeD,BuildTimeH,BuildTimeM,BuildTimeS,BuildResource,BuildCost,TownHallLevel,"
        "AltBuildResource",
        "String,int,int,int,int,int,int,String,int,int,String",
        "Town Hall,1000001,1,,,,,Gold,0,0",
        ",,2,,,,10,,1000,1",
        ",,3,,1,,,,4000,2",
        "Hero Hall,1000071,1,,,,10,Elixir,30000,1",
        ",,2,,,1,,,60000,3",
        "Laboratory,1000007,1,,,1,,Elixir,500,1",
        ",,2,,2,,,,5000,2",
        ",,3,1,,,,,50000,3",
        "Cannon,1000008,1,,,,,Gold,250,1",
        ",,2,,,,30,,1000,1",
        ",,3,,,5,,,4000,2",
        ",,4,,1,,,,16000,3",
        "Gold Storage,1000002,1,,,,10,Elixir,300,1",
        ",,2,,,10,,,3000,2",
        ",,3,,2,,,,20000,3",
        "Army Camp,1000003,1,,,,10,Elixir,200,1",
        ",,2,,,20,,,2000,3",
        "Spell Factory,1000020,1,,,,10,Elixir,200,1",
        ",,2,,,20,,,2000,3",
        "Dark Spell Factory,1000026,1,,,,10,Elixir,200,1",
        ",,2,,,20,,,2000,3",
        "Squad Barracks,1000099,1,,,,10,Elixir,200,1",
        ",,2,,,20,,,2000,3",
        "Bomb Tower,1000028,1,,,,20,Gold,300,1",
        ",,2,,,30,,,3000,3",
        "Wall,1000010,1,,,,,Gold,100,1",
        ",,2,,,,,,1000,2,Elixir",
        ",,3,,,,,,5000,3,Elixir",
    ],
    "traps": ["Name,GlobalID,Level,BuildResource,BuildTimeD,BuildTimeH,BuildTimeM,BuildCost,TownHallLevel,"
              "EnabledByCalendar",
              "String,int,int,String,int,int,int,int,int,boolean",
              "Bomb,12000000,1,Gold,,,,400,1,", ",,2,,,,1,1000,3,",
              "FreezeBomb,12000009,1,Gold,,,,12500,1,TRUE"],
    "characters": ["Name,GlobalID,LaboratoryLevel,UpgradeTimeH,UpgradeTimeM,UpgradeResource,UpgradeCost,Deprecated",
                   "String,int,int,int,int,String,int,boolean",
                   "Barbarian,4000000,1,,30,Elixir,10000,", ",,1,1,,,50000,", ",,3,,,,,",
                   "Old,4000001,1,,,Elixir,1,TRUE"],
    "spells": ["Name,GlobalID,Level,LaboratoryLevel,UpgradeTimeH,UpgradeResource,UpgradeCost",
               "String,int,int,int,int,String,int",
               "Rage,26000002,1,2,6,Elixir,400000", ",,2,2,,,"],
    "heroes": ["Name,VisualLevel,UpgradeTimeH,UpgradeResource,UpgradeCost,RequiredTownHallLevel,"
               "RequiredHeroTavernLevel,VillageType",
               "String,int,int,String,int,int,int,int",
               "Barbarian King,1,2,DarkElixir,5000,2,,", ",2,4,,5500,3,,", ",3,,,,3,,",
               "Archer Queen,1,2,DarkElixir,10000,3,,", ",2,4,,12000,3,,", ",3,,,,3,1,",   # Queen 3: Hero Hall 1
               "BB Battle Machine,1,1,Elixir2,9,1,,1"],
    "townhall_levels": ["Name,Cannon,Laboratory,Bomb,Wall,Gold Storage,FreezeBomb,TreasuryGold,TreasuryWarGold,"
                        "TreasuryWarElixir,TreasuryWarDarkElixir",
                        "String,int,int,int,int,int,int,int,int,int,int",
                        "1,1,,,,1,,0,50000,50000,0", "2,2,1,,2,1,1,,200000,200000,", "3,,,2,4,1,,,400000,400000,2000"],
    "globals": ["Name,NumberValue,BooleanValue", "String,int,boolean",
                "WORKER_COST_3RD,500,", "WORKER_COST_5TH,2000,", "SOME_FLAG,,TRUE"],
}


@pytest.fixture
def gd(tmp_path) -> GameData:
    logic = tmp_path / "1.0" / "logic"
    logic.mkdir(parents=True)
    (tmp_path / "0.9" / "logic").mkdir(parents=True)   # older and empty: never read
    for name, lines in CSV.items():
        (logic / f"{name}.csv").write_text("\n".join(lines) + "\n")
    return GameData.newest(tmp_path)


def test_buildings_cost_and_need_per_level_reached(gd):
    lab = gd.get("building", "Laboratory")
    assert lab.gid == 1000007 and lab.top == 3
    assert lab.level(2).cost == 5000 and lab.level(2).resource == "elixir"   # the resource repeats down the rows
    assert lab.level(3).seconds == 86400 and lab.level(3).th == 3
    assert gd.get("building", "Cannon").level(2).seconds == 30
    assert gd.items[12000000].level(2).resource == "gold"


def test_troops_and_heroes_cost_moves_one_row_up(gd):
    b = gd.get("unit", "Barbarian")
    assert [(lv.cost, lv.seconds, lv.lab) for lv in b.levels] == [(0, 0, 1), (10000, 1800, 1), (50000, 3600, 3)]
    assert b.level(2).resource == "elixir"
    k = gd.get("hero", "Barbarian King")
    assert k.gid == 28_000_000 and gd.get("hero", "Archer Queen").gid == 28_000_001   # no GlobalID column
    assert [(lv.cost, lv.resource, lv.th) for lv in k.levels] == [(0, "", 2), (5000, "dark", 3), (5500, "dark", 3)]
    assert [lv.hall for lv in gd.get("hero", "Archer Queen").levels] == [0, 0, 1]
    assert gd.get("unit", "Old").deprecated
    assert gd.get("trap", "FreezeBomb").calendar and not gd.get("trap", "Bomb").calendar
    assert ("hero", "BB Battle Machine") not in gd.by_name and 28_000_002 not in gd.items   # Builder Base


def test_counts_repeat_down_the_town_halls(gd):
    assert [gd.count("Cannon", th) for th in (1, 2, 3)] == [1, 2, 2]
    assert [gd.count("Laboratory", th) for th in (1, 2, 3)] == [0, 1, 1]
    assert gd.count("Bomb", 3) == 2 and gd.count("Bomb", 2) == 0


def test_max_levels_per_town_hall(gd):
    assert gd.max_level(gd.get("building", "Cannon"), 2) == 3
    assert gd.max_level(gd.get("building", "Town Hall"), 2) == 2
    assert gd.max_level(gd.get("unit", "Barbarian"), 2) == 2     # Laboratory 2 at TH2: level 3 needs lab 3
    assert gd.max_level(gd.get("unit", "Barbarian"), 3) == 3
    assert gd.max_level(gd.get("unit", "Barbarian"), 1) == 1     # no Laboratory at TH1: no research
    assert gd.max_level(gd.get("hero", "Barbarian King"), 1) == 0
    assert gd.max_level(gd.get("hero", "Barbarian King"), 3) == 3


def test_builder_hut_prices_from_the_globals(gd):
    assert (gd.hut_price(3), gd.hut_price(5), gd.hut_price(4), gd.hut_price(6)) == (500, 2000, None, None)
    assert "SOME_FLAG" not in gd.globals


def test_no_game_data_is_a_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        GameData.newest(tmp_path)


# --- the real files: host only ---

REAL = Path(os.environ.get("BUDDY_FARMER_DATA", Path.home() / "buddy/data/farmer")) / "gamedata"


@pytest.mark.skipif(not REAL.is_dir(), reason="no game data on this host")
def test_real_data_gives_the_th7_table_of_101():
    g = GameData.newest(REAL)
    want = {"Cannon": (5, 8), "Archer Tower": (4, 8), "Mortar": (3, 5), "Air Defense": (3, 5), "Wizard Tower": (2, 4),
            "Air Sweeper": (1, 3), "Hidden Tesla": (2, 3), "Wall": (175, 7), "Gold Mine": (6, 11),
            "Gold Storage": (2, 11), "Dark Elixir Drill": (1, 3), "Army Camp": (4, 6), "Barracks": (1, 9),
            "Laboratory": (1, 5), "Clan Castle": (1, 3)}
    for name, (n, top) in want.items():
        assert (g.count(name, 7), g.max_level(g.get("building", name), 7)) == (n, top), name
    assert g.max_level(g.get("unit", "Dragon"), 7) == 2 and g.max_level(g.get("trap", "Bomb"), 7) == 4
    assert g.get("building", "Wall").level(7).cost == 50_000
    assert g.get("building", "Wall").level(7).alt == "elixir" and g.get("building", "Wall").level(4).alt == ""
    assert [g.hut_price(n) for n in (3, 4, 5)] == [500, 1000, 2000]


def test_the_treasury_s_cap_is_the_war_columns(gd):
    assert gd.treasury(3) == {"gold": 400_000, "elixir": 400_000, "dark": 2000}
    assert gd.treasury(2) == {"gold": 200_000, "elixir": 200_000, "dark": 0}   # an empty cell repeats the row above
