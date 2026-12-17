from test_gamedata import gd  # noqa: F401  (fixture: the synthetic game data)

from buddy_farmer.inventory import from_export
from buddy_farmer.planner import Timing, plan, th_waits


def village(extra=None):
    """TH3, maxed except what `extra` changes: GlobalIDs → [(level, count)]."""
    base = {1000001: [(3, 1)], 1000002: [(3, 1)], 1000007: [(3, 1)], 1000008: [(4, 2)], 1000010: [(3, 4)],
            12000000: [(2, 2)],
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


def test_a_hero_comes_with_the_hero_hall_and_levels_wait_for_it(gd):  # noqa: F811
    have = {"gold": 0, "elixir": 0, "dark": 10**5}
    v = village()
    v["heroes"] = [h for h in v["heroes"] if h["data"] != 28000001]   # no Archer Queen yet: no unlock step
    assert names(plan(from_export(v, gd), gd, have, 1).builder) == []
    # Queen 3 needs Hero Hall 1 (the TH allows it): passed over without the Hall, planned with it (at its top)
    assert names(run(gd, have, {28000001: [(2, 1)]}).builder) == []
    assert names(run(gd, have, {28000001: [(2, 1)], 1000071: [(2, 1)]}).builder) == [("Archer Queen", 3)]


def test_the_hero_hall_comes_first_and_the_heroes_go_on_beside_it(gd):  # noqa: F811
    # Dev 12-07: the Hall is rule 1, but a hero goes up while the Hall does
    have = {"gold": 10**6, "elixir": 10**6, "dark": 10**5}
    v = {1000071: [(1, 1)], 28000000: [(2, 1)]}   # Hall 1 of 2, King 2 → 3 open
    assert names(run(gd, have, v, free=1).builder) == [("Hero Hall", 2)]
    assert names(run(gd, have, v).builder) == [("Hero Hall", 2), ("Barbarian King", 3)]
    inv = from_export(village(v), gd)
    inv.started(gd.get("building", "Hero Hall"), 1)
    assert names(plan(inv, gd, have, 1).builder) == [("Barbarian King", 3)]   # going up: the King too


def test_a_step_too_dear_is_passed_over_and_walls_get_what_the_found_steps_leave(gd):  # noqa: F811
    p = run(gd, {"gold": 10_000, "elixir": 50_000, "dark": 0},
            {1000007: [(2, 1)], 1000008: [(3, 1), (4, 1)], 12000000: [(1, 2)], 1000010: [(1, 2)]})
    # the Laboratory (50,000 elixir) is found; the Cannon (16,000 gold) can't be paid: the second builder goes on to
    # a Bomb (1,000 gold). Both reserved; the Cannon reserves nothing (Dev 12-02): the walls take from the other 9,000
    assert names(p.builder) == [("Laboratory", 3), ("Bomb", 2)]
    assert [(w.to, w.resource) for w in p.walls] == [(2, "gold"), (2, "gold")]   # both 1 → 2 (one level a round)
    assert p.waiting["gold"].item.name == "Cannon" and p.need.gold == 1

def test_two_builders_one_hero_upgrade_the_second_takes_a_storage(gd):  # noqa: F811
    # Dev's example (#112): two builders free, dark for one hero upgrade (King 5,500, Queen 10,000 of 12,000): the
    # second builder passes the Queen over and takes the storage
    p = run(gd, {"gold": 0, "elixir": 10**6, "dark": 12_000},
            {28000000: [(2, 1)], 28000001: [(1, 1)], 1000002: [(2, 1)]})
    assert names(p.builder) == [("Barbarian King", 3), ("Gold Storage", 3)]
    assert p.waiting["dark"].item.name == "Archer Queen"


def test_the_builders_list_in_dev_s_order(gd):  # noqa: F811
    have = {"gold": 10**6, "elixir": 10**6, "dark": 10**5}
    extra = {1000007: [(2, 1)], 1000002: [], 1000008: [(3, 1), (4, 1)], 12000000: [(2, 1)], 28000000: [(2, 1)]}
    v = village(extra)
    v["buildings"].append({"data": 1000002, "lvl": 2, "cnt": 1})   # a storage to upgrade …
    inv = from_export(v, gd)
    inv_new = from_export(village({**extra, 1000002: []}), gd)       # … or one to buy
    p = plan(inv, gd, have, 6)
    assert names(p.builder) == [("Laboratory", 3), ("Bomb", 1), ("Barbarian King", 3), ("Gold Storage", 3),
                                ("Cannon", 4)]
    assert [s.who for s in p.builder][:2] == ["builder", "new"]
    p = plan(inv_new, gd, have, 6)
    assert names(p.builder)[:3] == [("Laboratory", 3), ("Gold Storage", 1), ("Bomb", 1)]   # new storage first
    p = plan(inv_new, gd, have, 6, skip=frozenset({"new:Gold Storage"}), new=True)
    assert ("Gold Storage", 1) not in names(p.builder)
    p = plan(inv_new, gd, have, 6, new=False)
    assert all(s.who != "new" for s in p.builder)


def test_army_camps_after_the_heroes_before_the_storages_and_every_other_building_last(gd):  # noqa: F811
    # Dev 12-09: Army Camps and Spell Factories after rule 1 and new buildings, ahead of the rest; a building in no
    # list (the Bomb Tower) still goes up, at the end
    have = {"gold": 10**6, "elixir": 10**6, "dark": 10**5}
    extra = {1000002: [(2, 1)], 1000008: [(3, 1), (4, 1)], 28000000: [(2, 1)], 1000003: [(1, 1)], 1000028: [(1, 1)]}
    p = run(gd, have, extra, free=6)
    assert names(p.builder) == [("Barbarian King", 3), ("Army Camp", 2), ("Gold Storage", 3), ("Cannon", 4),
                                ("Bomb Tower", 2)]
    assert [s.rule for s in p.builder] == [5, 6, 7, 8, 8]


def test_the_army_s_buildings_in_dev_s_order(gd):  # noqa: F811
    # Dev 12-09: the Spell Factory, then the Dark Spell Factory; the Squad Barracks with them, never in the rest
    have = {"gold": 10**6, "elixir": 10**6, "dark": 10**5}
    extra = {1000099: [(1, 1)], 1000026: [(1, 1)], 1000020: [(1, 1)], 1000003: [(1, 1)], 1000002: [(2, 1)]}
    p = run(gd, have, extra, free=6)
    assert names(p.builder) == [("Army Camp", 2), ("Spell Factory", 2), ("Dark Spell Factory", 2),
                                ("Squad Barracks", 2), ("Gold Storage", 3)]
    assert [s.rule for s in p.builder] == [6, 6, 6, 6, 7]


def test_walls_get_only_the_excess_from_the_richer_resource(gd):  # noqa: F811
    p = run(gd, {"gold": 3_000, "elixir": 12_000, "dark": 0}, {1000010: [(1, 2), (2, 2)]}, free=1)
    # lowest first: level 1 → 2 (1,000, gold only below level 5 … here: level 2 takes elixir too), then → 3
    assert [(s.to, s.resource) for s in p.walls] == [(2, "elixir"), (2, "elixir"), (3, "elixir"), (3, "elixir")]
    p = run(gd, {"gold": 3_000, "elixir": 12_000, "dark": 0}, {1000010: [(1, 2)]}, free=0)
    assert p.walls == []   # walls need a free builder, if only for a moment


def test_walls_past_the_free_top_wait_for_the_th_s_early_work(gd, monkeypatch):  # noqa: F811
    # Dev 12-08: dear walls ate the loot the cheap new pieces and levels needed early in a TH; 12-17: only new pieces,
    # the last TH's top, and the Laboratory, the Hero Hall and the army at this TH's top hold them
    monkeypatch.setattr("buddy_farmer.planner.WALL_FREE_TOP", 2)
    have = {"gold": 10**6, "elixir": 10**6, "dark": 0}
    walls = {1000010: [(1, 2), (2, 2)]}
    p = run(gd, have, {**walls, 1000008: [(2, 1), (4, 1)]}, free=1)
    assert [s.to for s in p.walls] == [2, 2]   # up to the free top only: a Cannon below TH2's top (3)
    assert p.walls_wait == ["Cannon (1 below TH2's top)"]
    p = run(gd, have, {**walls, 1000008: [(4, 1)]}, free=1)
    assert p.walls_wait == ["Cannon (1 to build)"]   # a building still to build holds them too
    p = run(gd, have, {**walls, 1000008: [(3, 1), (4, 1)]}, free=1)
    assert [s.to for s in p.walls] == [2, 2, 3, 3] and p.walls_wait == []   # at the last TH's top: enough
    p = run(gd, have, {**walls, 1000003: [(1, 1)]}, free=1)
    assert p.walls_wait == ["Army Camp (1 levels)"]   # the army: this TH's top
    p = run(gd, have, {**walls, 1000007: [(2, 1)]}, free=1)
    assert p.walls_wait == ["Laboratory (1 levels)"]
    p = run(gd, have, {1000010: [(2, 4)], 12000000: [(1, 2)]}, free=1)
    assert len(p.walls) == 4   # a trap behind doesn't hold them


def test_the_next_town_hall_is_asked_once_the_village_is_done(gd):  # noqa: F811
    v = village()
    v["buildings"] = [b if b["data"] != 1000001 else {"data": 1000001, "lvl": 2} for b in v["buildings"]]
    inv = from_export(v, gd)
    p = plan(inv, gd, {"gold": 10**6, "elixir": 10**6, "dark": 10**6}, 2)
    assert p.th_question is not None and p.th_question.to == 3 and p.builder == []
    p = plan(inv, gd, {"gold": 10**6, "elixir": 10**6, "dark": 10**6}, 2, th_yes=True)
    assert names(p.builder) == [("Town Hall", 3)] and p.th_question is None and p.th_waits == []


def test_the_next_town_hall_waits_for_buildings_heroes_the_army_and_research(gd, monkeypatch):  # noqa: F811
    # Dev 12-06: TH9 was asked with defences and research behind. A trap or a wall behind doesn't hold it
    have = {"gold": 10**6, "elixir": 10**6, "dark": 10**6}

    def waits(extra, **kw):
        v = village(extra)
        v["buildings"] = [b if b["data"] != 1000001 else {"data": 1000001, "lvl": 2} for b in v["buildings"]]
        p = plan(from_export(v, gd), gd, have, 2, **kw)
        assert (p.th_question is None) == bool(p.th_waits)
        return p.th_waits

    assert waits({12000000: [(1, 2)], 1000010: [(1, 4)]}) == []
    assert waits({1000008: [(2, 1), (3, 1)]}) == ["Cannon (1 levels)"]   # TH2: a defence one level behind
    assert waits({1000008: [(3, 1)]}) == ["Cannon (1 to build, 0 levels)"]
    assert waits({1000008: [(2, 1), (3, 1)]}, th_yes=True) == ["Cannon (1 levels)"]   # a yes given ahead waits too
    # TH3 (the data's top: no next TH to plan, the rule alone)
    assert th_waits(from_export(village({28000000: [(2, 1)]}), gd), gd) == ["Barbarian King"]
    monkeypatch.setattr("buddy_farmer.planner.FARM_SPELLS", ["Rage"])
    # the army's spell behind; research by time: Barbarian maxed, Rage 1 of 2
    assert th_waits(from_export(village({26000002: [(1, 1)]}), gd), gd) == ["Rage", "research 20 % < 90 %"]


def test_new_pieces_are_planned_but_new_walls_are_the_flow_s(gd):  # noqa: F811
    p = run(gd, {"gold": 10**6, "elixir": 10**6, "dark": 0}, {1000010: [(3, 3)], 12000000: [(2, 1)]})
    assert p.place == {"Wall": 1, "Bomb": 1}   # FreezeBomb: the TH allows one, but only while an event runs
    assert [(s.who, s.item.name, s.to, s.cost) for s in p.builder] == [("new", "Bomb", 1, 400)]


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


def test_research_stops_at_the_lab_built_now(gd, monkeypatch):  # noqa: F811
    # 12-07: Poison 2 at lab 6 read as behind at TH9 (3 needs lab 7, TH9's top): the lab built now caps research
    monkeypatch.setattr("buddy_farmer.planner.FARM_TROOPS", ["Barbarian"])
    lab2 = {1000007: [(2, 1)], 4000000: [(2, 1)]}   # Barbarian 3 needs lab 3
    assert "Barbarian" not in th_waits(from_export(village(lab2), gd), gd)
    assert "Barbarian" in th_waits(from_export(village({4000000: [(2, 1)]}), gd), gd)   # lab 3


def test_the_laboratory_keeps_its_loot_and_research_goes_on_beside_it(gd):  # noqa: F811
    # Dev 12-07: research and the lab's upgrade run side by side; the Laboratory (rule 1) is paid first
    v = {1000007: [(2, 1)], 26000002: [(1, 1)]}   # lab 2 of 3 (50,000 elixir), Rage 1 → 2 open at lab 2
    p = run(gd, {"gold": 0, "elixir": 10**6, "dark": 0}, v)
    assert ("Laboratory", 3) in names(p.builder) and p.lab.item.name == "Rage"
    rage = p.lab.cost
    p = run(gd, {"gold": 0, "elixir": rage + 40_000, "dark": 0}, v)   # not both: the Laboratory
    assert p.lab is None and ("Laboratory", 3) in names(p.builder)
    assert run(gd, {"gold": 0, "elixir": rage + 40_000, "dark": 0}, v, free=0).lab.item.name == "Rage"   # no builder
    inv = from_export(village(v), gd)
    inv.started(gd.get("building", "Laboratory"), 2)
    assert plan(inv, gd, {"gold": 0, "elixir": 10**6, "dark": 0}, 2).lab.item.name == "Rage"   # going up: research


def test_the_research_the_free_lab_waits_for_keeps_its_loot(gd, monkeypatch):  # noqa: F811
    # 12-08: walls and builder steps took the elixir every round, the lab sat idle 1.5 days waiting for Dragon 4's 3M
    caps = {"gold": 10**7, "elixir": 10**7, "dark": 10**5}
    monkeypatch.setattr("buddy_farmer.inventory.Inventory.caps", lambda self: caps)
    v = {26000002: [(1, 1)], 1000010: [(1, 4)]}   # Rage 1 → 2 open, walls 1 → 2 (1,000, elixir too)
    rage = run(gd, {"gold": 0, "elixir": 10**7, "dark": 0}, v, free=1).lab.cost
    p = run(gd, {"gold": 0, "elixir": rage - 1, "dark": 0}, v, free=1)
    assert p.lab is None and p.walls == [] and p.waiting["elixir"].item.name == "Rage"
    p = run(gd, {"gold": 0, "elixir": rage - 1 + 2_000, "dark": 0}, v, free=1)
    assert p.lab.item.name == "Rage" and len(p.walls) == 1   # paid: the walls get what's left
    p = plan(from_export(village(v), gd), gd, {"gold": 0, "elixir": rage - 1, "dark": 0}, 1, lab_free=False)
    assert len(p.walls) == 4   # a busy lab waits for nothing
    # a builder's elixir step (Gold Storage 2 → 3, 20,000) waits too: the builder takes the Cannon's gold
    v = {26000002: [(1, 1)], 1000002: [(2, 1)], 1000008: [(3, 1), (4, 1)]}
    p = run(gd, {"gold": 10**6, "elixir": rage - 1, "dark": 0}, v, free=1)
    assert names(p.builder) == [("Cannon", 4)]
    p = run(gd, {"gold": 10**6, "elixir": rage + 20_000, "dark": 0}, v, free=1)
    assert p.lab.item.name == "Rage" and names(p.builder) == [("Gold Storage", 3)]   # both paid
    caps["elixir"] = rage - 1   # a research the storages can't hold holds nothing back
    p = run(gd, {"gold": 10**6, "elixir": rage - 1, "dark": 0}, v, free=1)
    assert names(p.builder) == [("Gold Storage", 3)]


def test_a_step_is_alone_when_its_window_can_be_no_other_level_s(gd):  # noqa: F811
    have = {"gold": 10**6, "elixir": 10**6, "dark": 10**5}
    assert [s.alone for s in run(gd, have, {1000008: [(3, 2)]}).builder] == [True, True]      # both Cannons at 3
    assert [s.alone for s in run(gd, have, {1000008: [(3, 1), (4, 1)]}).builder] == [False]   # 3 and 4


def test_the_timing_rule_runs_at_the_game_s_pace(gd):  # noqa: F811
    # Cannon 3 → 4 is 1 h in the data: at half pace it ends before a last session 40 min away
    p = timed(gd, LONG_SHORT, 1, Timing(now=0, last=2400, wake=10**6))
    assert names(p.builder) == [("Bomb", 2)] and names(p.later) == [("Cannon", 4)]
    p = timed(gd, LONG_SHORT, 1, Timing(now=0, last=2400, wake=10**6, pace=0.5))
    assert names(p.builder) == [("Cannon", 4)] and p.later == []


def test_a_skipped_lab_item_makes_way_for_the_next(gd):  # noqa: F811
    p = plan(from_export(village({4000000: [(1, 1)], 26000002: [(1, 1)]}), gd), gd,
             {"gold": 10**6, "elixir": 10**6, "dark": 10**5}, 2, skip=frozenset({"Barbarian"}))
    assert p.lab.item.name == "Rage"


# the timing rule (#105): Cannon 3 → 4 takes 1 h, Bomb 1 → 2 a minute, the King 2 → 3 4 h
LONG_SHORT = {1000008: [(3, 1), (4, 1)], 12000000: [(1, 1), (2, 1)]}
RICH = {"gold": 10**6, "elixir": 10**6, "dark": 10**5}


def timed(gd, extra, free, timing, have=RICH):  # noqa: F811
    return plan(from_export(village(extra), gd), gd, have, free, timing=timing)


def test_before_the_last_session_a_long_step_waits_and_a_short_one_takes_the_builder(gd):  # noqa: F811
    p = timed(gd, LONG_SHORT, 1, Timing(now=0, last=1800, wake=10**6))   # the last session in 30 min
    assert names(p.builder) == [("Bomb", 2)] and names(p.later) == [("Cannon", 4)]
    # the kept Cannon's 16,000 gold stays reserved: the walls only get what's left after both
    assert sum(w.cost for w in p.walls if w.resource == "gold") <= RICH["gold"] - 16_000 - 1000


def test_a_long_step_kept_for_later_still_takes_a_builder_nothing_else_would(gd):  # noqa: F811
    p = timed(gd, LONG_SHORT, 2, Timing(now=0, last=1800, wake=10**6))
    assert names(p.builder) == [("Bomb", 2), ("Cannon", 4)] and p.later == []


def test_a_step_that_ends_before_the_last_session_is_short(gd):  # noqa: F811
    p = timed(gd, LONG_SHORT, 1, Timing(now=0, last=2 * 3600, wake=10**6))   # Cannon done in 1 h: in time
    assert names(p.builder) == [("Cannon", 4)] and p.later == []


def test_at_the_last_session_the_step_that_spans_the_night_goes_first(gd):  # noqa: F811
    # Gold Storage 1 → 2 (10 min, rule 7) is ahead of the Cannon (1 h, rule 8): with the morning 30 min away only
    # the Cannon spans the night, so it goes first
    v = {**LONG_SHORT, 1000002: [(1, 1)]}
    assert names(timed(gd, v, 1, None).builder) == [("Gold Storage", 2)]
    assert names(timed(gd, v, 1, Timing(now=0, last=None, wake=30 * 60)).builder) == [("Cannon", 4)]
    two = timed(gd, v, 2, Timing(now=0, last=None, wake=30 * 60))
    assert names(two.builder) == [("Cannon", 4), ("Gold Storage", 2)]
    p = timed(gd, LONG_SHORT, 1, Timing(now=0, last=None, wake=2 * 3600))   # both end in the night: the list
    assert names(p.builder) == [("Cannon", 4)]
    p = timed(gd, {**LONG_SHORT, 1000008: [(4, 2)]}, 1, Timing(now=0, last=None, wake=2 * 3600))
    assert names(p.builder) == [("Bomb", 2)]   # only short ones: one starts anyway, no builder idles



def test_heroes_and_rule_1_are_never_moved(gd):  # noqa: F811
    p = timed(gd, {28000000: [(2, 1)], 12000000: [(1, 1), (2, 1)]}, 1, Timing(now=0, last=60, wake=10**6))
    assert names(p.builder) == [("Barbarian King", 3)] and p.later == []


def test_progress_weighs_builder_and_lab_time_and_counts_wall_levels(gd):  # noqa: F811
    from buddy_farmer.inventory import from_export
    from buddy_farmer.planner import progress
    # TH3 allows 2 Cannons (up to 4: 30 s + 5 min + 1 h), 1 Gold Storage (3), 1 Laboratory (3), 2 Bombs, 4 walls (3)
    inv = from_export({"timestamp": 1, "buildings": [
        {"data": 1000001, "lvl": 3}, {"data": 1000008, "lvl": 4}, {"data": 1000002, "lvl": 3},
        {"data": 1000007, "lvl": 3}, {"data": 1000010, "lvl": 3, "cnt": 2}, {"data": 1000010, "lvl": 1, "cnt": 2}],
        "traps": [{"data": 12000000, "lvl": 2, "cnt": 2}],
        "units": [{"data": 4000000, "lvl": 1}]}, gd)
    p = progress(inv, gd)
    assert p["th"] == 3
    assert p["walls"] == 100 * 8 // 12   # 3 + 3 + 1 + 1 of 4 × 3
    assert p["lab"] < 100 and 0 < p["builders"] < 100   # one Cannon missing, heroes at 0, Barbarian at 1
    inv.pieces = [q for q in inv.pieces if q.item.name != "Wall"]
    assert progress(inv, gd)["walls"] == 0   # walls not built yet count at level 0
