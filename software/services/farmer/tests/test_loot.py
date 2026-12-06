import random

import pytest

from buddy_farmer.loot import MIN_SAMPLE, RAID_S, WIN, Need, Offer, best_threshold, percentiles, raid_stats


def test_value_weighs_what_is_needed_and_dark_may_be_missing():
    n = Need(gold=1, elixir=0.5, dark=100)
    assert n.value(Offer(1000, 2000, 30)) == 1000 + 1000 + 3000
    assert n.value(Offer(1000, 2000)) == 2000


def test_value_counts_only_what_fits_the_storages():
    # 12-01: gold overfilled (room 0), 1.55M elixir free: a gold-heavy base is worth its elixir only
    o = Offer(600_000, 100_000, 2_000)
    assert Need().value(o, {"gold": 0, "elixir": 1_550_000}) == 100_000
    assert Need().value(o, {"gold": 250_000, "elixir": 50_000}) == 300_000
    assert Need().value(o, {"elixir": 0}) == 600_000   # gold's room unknown: unlimited


def test_dark_weighs_a_full_storage_like_a_full_gold_one():
    assert Need.of_caps({"gold": 6_000_000, "elixir": 6_000_000, "dark": 80_000}) == Need(dark=75)
    assert Need.of_caps({"gold": 1_000_000, "elixir": 1_000_000, "dark": 0}) == Need()   # no dark storage yet
    # 12-06: gold and elixir full, 46k dark free: a dark-rich base is worth its dark
    assert Need(dark=75).value(Offer(500_000, 400_000, 2_000), {"gold": 0, "elixir": 0, "dark": 46_000}) == 150_000


def test_the_win_share_weighs_dark_by_the_need():
    #        ts offer g, e, d     won g, e, d       stars secs ended
    rows = [(0, 100_000, 100_000, 1_000, 50_000, 50_000, 1_000, 2, 100.0, "all")]
    assert raid_stats(rows).win == pytest.approx(0.5)
    assert raid_stats(rows, Need(dark=100)).win == pytest.approx(200_000 / 300_000)


def test_too_few_offers_give_no_threshold():
    assert best_threshold([100_000.0] * (MIN_SAMPLE - 1), 350, 5, 180) is None


def brute(values, cost, search_s, raid_s, win):
    """Every candidate threshold the slow way."""
    best = None
    for x in set(values):
        passing = [v for v in values if v >= x]
        p = len(passing) / len(values)
        net = win * sum(passing) / len(passing) - cost / p
        rate = net / (search_s / p + raid_s)
        if best is None or rate > best[1]:
            best = (x, rate)
    return best


@pytest.mark.parametrize("seed", range(5))
def test_the_threshold_maximises_net_loot_per_hour(seed):
    rng = random.Random(seed)
    values = [round(rng.lognormvariate(11, 0.7), -2) for _ in range(300)]   # ~60 k median, a long tail
    t = best_threshold(values, cost=350, search_s=6, raid_s=180, win=0.8)
    x, rate = brute(values, 350, 6, 180, 0.8)
    assert t.value == x and t.per_hour == pytest.approx(rate * 3600)
    assert t.searches == pytest.approx(1 / t.share) and t.search_s == pytest.approx(6 * t.searches)


def test_a_dearer_or_slower_search_lowers_the_bar():
    rng = random.Random(7)
    values = [rng.lognormvariate(11, 0.7) for _ in range(400)]
    cheap = best_threshold(values, cost=0, search_s=3, raid_s=180)
    dear = best_threshold(values, cost=20_000, search_s=3, raid_s=180)
    slow = best_threshold(values, cost=0, search_s=30, raid_s=180)
    assert dear.value < cheap.value and slow.value < cheap.value


def test_the_search_time_cap_and_nothing_that_pays():
    rng = random.Random(3)
    values = [rng.lognormvariate(11, 0.7) for _ in range(200)]
    free = best_threshold(values, cost=0, search_s=6, raid_s=180)
    capped = best_threshold(values, cost=0, search_s=6, raid_s=180, max_search_s=30)
    assert capped.search_s <= 30 < free.search_s
    assert best_threshold([100.0] * 100, cost=350, search_s=6, raid_s=180) is None


def test_ties_let_every_equal_value_through():
    t = best_threshold([10.0] * 60 + [1.0] * 40, cost=0, search_s=1, raid_s=1)
    assert t.value == 10.0 and t.share == pytest.approx(0.6)


def test_percentiles_are_offered_values():
    vs = list(range(1, 101))
    assert percentiles(vs) == {10: 10, 25: 25, 50: 50, 75: 75, 90: 90, 95: 95}
    assert percentiles([]) == {}


def test_raid_stats_measure_length_and_win_share():
    # (ts, offer_gold, offer_elixir, offer_dark, won_gold, won_elixir, won_dark, stars, secs, ended)
    raids = [(0, 400_000, 300_000, 0, 399_000, 299_000, 0, 2, 60.0, "stall"),
             (0, 600_000, 100_000, 0, 300_000, 0, 0, 1, 120.0, "stall"),
             (0, None, None, None, 5, 5, 0, 1, 90.0, "stall"),          # offer unread: left out
             (0, 1, 1, 0, 1, 1, 0, 0, None, "stall")]                   # no length: left out
    s = raid_stats(raids)
    assert s.raids == 2 and s.raid_s == 90.0 and s.win == pytest.approx(998_000 / 1_400_000)
    assert raid_stats([]) == raid_stats(raids[2:]) and raid_stats([]).raid_s == RAID_S and raid_stats([]).win == WIN
