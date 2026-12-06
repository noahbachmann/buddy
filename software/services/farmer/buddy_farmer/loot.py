"""Which bases are worth a raid (#104): an offer's value and the threshold that maximises loot per hour.

Every search (Find a Match, then each Next) costs gold (350 at TH7, measured per search off the HUD) and seconds.
Attacking every base whose value is ≥ `x`, with `p = P(value ≥ x)` over the scouted offers:

    searches per raid   n = 1 / p
    net loot per raid   win · E[value | value ≥ x] − n · cost
    time per raid       n · search_s + raid_s

The threshold maximises net / time: loot per hour of play, the number #104 is judged on. It's picked among the
scouted values themselves (empirical, no fitted distribution). `win` is the share of the offer a raid takes home,
`raid_s` a raid's length from the first drop to back home: both measured over the stored raids (`raid_stats`),
assumed (`RAID_S`, `WIN`) until there are any.

Value weights: gold and elixir 1, dark elixir what a full dark storage is worth against a full gold or elixir one
(`Need.of_caps`: TH8 6M / 6M / 80k → 75; Dev 12-06: raid for dark once gold and elixir are full: the King, the
Queen, dark research). Units are gold-equivalents; the search cost is gold, weighed like gold. Only what fits counts: with
`room` each resource is capped at the storages' room (12-01: gold overfilled at 4.75M of 4.5M, elixir 1.55M free,
gold-heavy bases still passed the threshold).
"""

from collections.abc import Sequence
from dataclasses import dataclass

MIN_SAMPLE = 50   # fewer scouted offers than this: no threshold (a percentile of 20 bases is noise)
RAID_S = 180.0    # a raid's length until one is stored (mass Dragons, first drop to home)
WIN = 0.8         # the share of the offer a raid takes home, likewise


@dataclass(frozen=True)
class RaidStats:
    raid_s: float
    win: float
    raids: int    # 0: both assumed


def raid_stats(raids: Sequence[tuple], need: "Need | None" = None) -> RaidStats:
    """Mean length and the value won over the value offered (`need`'s weights, default gold + elixir), from
    `Store.raids()` rows (offer_gold 1, offer_elixir 2, offer_dark 3, won_gold 4, won_elixir 5, won_dark 6, secs 8);
    raids without a length or an offer read don't count."""
    need = need or Need()
    rs = [r for r in raids if r[8] and r[1] is not None and r[4] is not None]
    if not rs:
        return RaidStats(RAID_S, WIN, 0)
    offered = sum(need.value(Offer(r[1] or 0, r[2] or 0, r[3])) for r in rs)
    won = sum(need.value(Offer(r[4] or 0, r[5] or 0, r[6])) for r in rs)
    return RaidStats(sum(r[8] for r in rs) / len(rs), min(1.0, won / offered) if offered else WIN, len(rs))


@dataclass(frozen=True)
class Offer:
    gold: int
    elixir: int
    dark: int | None = None   # no dark elixir line on the scout view (TH ≤ 6, or not read)


@dataclass(frozen=True)
class Need:
    """Gold-equivalents per unit of each resource."""
    gold: float = 1.0
    elixir: float = 1.0
    dark: float = 0.0

    @staticmethod
    def of_caps(caps: dict[str, int]) -> "Need":
        """Dark weighed so a full dark storage counts like a full gold or elixir one (no dark storage: 0)."""
        dark = caps.get("dark") or 0
        return Need(dark=(caps.get("gold", 0) + caps.get("elixir", 0)) / 2 / dark if dark else 0.0)

    def value(self, o: Offer, room: dict[str, int] | None = None) -> float:
        """The offer in gold-equivalents; `room` (per resource, a missing one unlimited): only what fits."""
        def fit(r: str, n: int) -> int:
            return n if room is None or r not in room else min(n, room[r])
        return self.gold * fit("gold", o.gold) + self.elixir * fit("elixir", o.elixir) + self.dark * fit("dark", o.dark or 0)


@dataclass(frozen=True)
class Threshold:
    value: float           # attack at or above this
    share: float           # p: the share of bases that pass
    searches: float        # n: searches per raid
    net: float             # net loot per raid (gold-equivalents)
    per_hour: float        # net loot per hour of play
    search_s: float        # seconds of searching per raid
    sample: int


def best_threshold(values: Sequence[float], cost: float, search_s: float, raid_s: float, win: float = 0.8,
                   cost_weight: float = 1.0, max_search_s: float | None = None) -> Threshold | None:
    """The threshold over `values` (one per scouted base) with the most net loot per hour; `max_search_s` caps
    the expected search time per raid. None below `MIN_SAMPLE` offers or when nothing pays."""
    n = len(values)
    if n < MIN_SAMPLE or search_s <= 0 or raid_s <= 0:
        return None
    vs = sorted(values, reverse=True)
    best: Threshold | None = None
    total = 0.0
    for k, x in enumerate(vs, start=1):   # the top k bases pass when the threshold is the k-th highest value
        total += x
        if k < n and vs[k] == x:
            continue   # ties: the threshold lets every equal value through
        p = k / n
        searches = 1 / p
        net = win * total / k - searches * cost * cost_weight
        t = searches * search_s + raid_s
        if max_search_s is not None and searches * search_s > max_search_s:
            continue
        per_hour = net / t * 3600
        if best is None or per_hour > best.per_hour:
            best = Threshold(x, p, searches, net, per_hour, searches * search_s, n)
    return best if best is not None and best.net > 0 else None


def percentiles(values: Sequence[float], ps: Sequence[int] = (10, 25, 50, 75, 90, 95)) -> dict[int, float]:
    """Nearest-rank percentiles (no interpolation: every number is a base that was offered)."""
    vs = sorted(values)
    if not vs:
        return {}
    return {p: vs[min(len(vs) - 1, max(0, -(-p * len(vs) // 100) - 1))] for p in ps}
