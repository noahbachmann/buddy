from test_gamedata import gd  # noqa: F401  (fixture: the synthetic game data)

from buddy_farmer.inventory import from_export
from buddy_farmer.planner import plan


def village(extra=None):
    """TH3, maxed except what `extra` changes: GlobalIDs → [(level, count)]."""
    base = {1000001: [(3, 1)], 1000007: [(3, 1)], 1000008: [(4, 2)], 1000010: [(3, 4)], 12000000: [(2, 2)],
            4000000: [(3, 1)], 26000002: [(2, 1)], 28000000: [(3, 1)], 28000001: [(2, 1)]}
    base.update(extra or {})
    kinds = {1: "buildings", 12: "traps", 4: "units", 26: "spells", 28: "heroes"}
    out: dict = {k: [] for k in kinds.values()}
    for gid, pieces in base.items():
        for lvl, cnt in pieces:
            out[kinds[gid // 1_000_000]].append({"data": gid, "lvl": lvl, "cnt": cnt})
    return out


def run(gd, have, extra, free=2, th_yes=False):  # noqa: F811
    return plan(from_export(village(extra), gd), gd, have, free, th_yes=th_yes)


def names(steps):
    return [(s.item.name, s.to) for s in steps]


def test_heroes_and_the_lab_before_defences(gd):  # noqa: F811
    p = run(gd, {"gold": 10**6, "elixir": 10**6, "dark": 10**5},
            {1000008: [(3, 1), (4, 1)], 28000000: [(2, 1)], 4000000: [(2, 1)]})
    assert names(p.builder) == [("Barbarian King", 3), ("Cannon", 4)]
    assert (p.lab.item.name, p.lab.to) == ("Barbarian", 3)


def test_a_hero_the_th_allows_is_unlocked_first(gd):  # noqa: F811
    v = village()
    v["heroes"] = [h for h in v["heroes"] if h["data"] != 28000001]   # no Archer Queen yet
    p = plan(from_export(v, gd), gd, {"gold": 0, "elixir": 0, "dark": 0}, 1)
    assert names(p.builder) == [("Archer Queen", 1)]


def test_a_step_too_dear_reserves_its_resource_for_everything_below(gd):  # noqa: F811
    p = run(gd, {"gold": 10_000, "elixir": 10**6, "dark": 0},
            {1000007: [(2, 1)], 1000008: [(3, 1), (4, 1)], 12000000: [(1, 2)]})
    # the Laboratory (rule 1, 50,000 elixir) starts; the Cannon (16,000 gold) can't: the Bombs wait behind it
    assert names(p.builder) == [("Laboratory", 3)]
    assert p.waiting["gold"].item.name == "Cannon" and p.short({"gold": 10_000}) == {"gold": 6_000}
    assert p.need.gold == 1 and p.need.elixir == 0


def test_walls_get_only_the_excess_from_the_richer_resource(gd):  # noqa: F811
    p = run(gd, {"gold": 3_000, "elixir": 12_000, "dark": 0}, {1000010: [(1, 2), (2, 2)]}, free=1)
    # lowest first: level 1 → 2 (1,000, gold only below level 5 … here: level 2 takes elixir too), then → 3
    assert [(s.to, s.resource) for s in p.walls] == [(2, "elixir"), (2, "elixir"), (3, "elixir"), (3, "elixir")]
    p = run(gd, {"gold": 3_000, "elixir": 12_000, "dark": 0}, {1000010: [(1, 2)]}, free=0)
    assert p.walls == []   # walls need a free builder, if only for a moment


def test_the_next_town_hall_is_asked_once_rule_1_is_done(gd):  # noqa: F811
    v = village()
    v["buildings"] = [b if b["data"] != 1000001 else {"data": 1000001, "lvl": 2} for b in v["buildings"]]
    inv = from_export(v, gd)
    p = plan(inv, gd, {"gold": 10**6, "elixir": 10**6, "dark": 10**6}, 2)
    assert p.th_question is not None and p.th_question.to == 3 and p.builder == []
    p = plan(inv, gd, {"gold": 10**6, "elixir": 10**6, "dark": 10**6}, 2, th_yes=True)
    assert names(p.builder) == [("Town Hall", 3)] and p.th_question is None


def test_new_pieces_are_dev_s_to_place(gd):  # noqa: F811
    p = run(gd, {"gold": 10**6, "elixir": 10**6, "dark": 0}, {1000010: [(3, 3)], 12000000: [(2, 1)]})
    assert p.place == {"Wall": 1, "Bomb": 1}
    assert all(s.to > 1 or s.item.kind == "hero" for s in p.builder + p.walls)


def test_a_skipped_item_frees_its_builder_and_its_loot(gd):  # noqa: F811
    have = {"gold": 10**6, "elixir": 10**6, "dark": 10**5}
    extra = {1000008: [(3, 1), (4, 1)], 28000000: [(2, 1)]}
    assert names(run(gd, have, extra, free=1).builder) == [("Barbarian King", 3)]
    p = plan(from_export(village(extra), gd), gd, have, 1, skip=frozenset({"Barbarian King"}))
    assert names(p.builder) == [("Cannon", 4)]



def test_the_lab_takes_the_farming_army_s_troops_then_its_spells_then_the_rest(gd, monkeypatch):  # noqa: F811
    have = {"gold": 10**6, "elixir": 10**6, "dark": 10**5}
    low = {4000000: [(1, 1)], 26000002: [(1, 1)]}   # Barbarian 1, Rage 1: both below the lab's cap
    assert run(gd, have, low).lab.item.name == "Rage"        # the army's spell before a troop outside it
    monkeypatch.setattr("buddy_farmer.planner.FARM_TROOPS", ["Barbarian"])
    assert run(gd, have, low).lab.item.name == "Barbarian"   # the army's troops before its spells
    monkeypatch.setattr("buddy_farmer.planner.FARM_TROOPS", [])
    monkeypatch.setattr("buddy_farmer.planner.FARM_SPELLS", [])
    assert run(gd, have, low).lab.item.name == "Barbarian"   # outside the army: the data's order


def test_a_skipped_lab_item_makes_way_for_the_next(gd):  # noqa: F811
    p = plan(from_export(village({4000000: [(1, 1)], 26000002: [(1, 1)]}), gd), gd,
             {"gold": 10**6, "elixir": 10**6, "dark": 10**5}, 2, skip=frozenset({"Barbarian"}))
    assert p.lab.item.name == "Rage"
