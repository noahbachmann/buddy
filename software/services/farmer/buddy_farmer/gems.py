"""The gem ledger read back (#106, pure): what came in from where, the rate per day, and when the next builder's
hut is paid for. The rows come from `store.gems()`; the hut price from the game data (`GameData.hut_price`)."""

from dataclasses import dataclass, field

DAY = 86400.0


@dataclass
class Summary:
    gems: int | None                  # the last reading
    days: float                       # the time the rows cover (≥ 1 day: a short window doesn't make a rate)
    income: int                       # gems gained (every positive change)
    spent: int                        # gems gone (every negative change)
    by_source: dict[str, int] = field(default_factory=dict)   # positive changes per source
    next_builder: int | None = None
    price: int | None = None

    @property
    def per_day(self) -> float:
        return self.income / self.days

    def eta_days(self) -> float | None:
        """Days until the next hut's price is in (0: it is), None without a price or an income."""
        if self.price is None or self.gems is None:
            return None
        if self.gems >= self.price:
            return 0.0
        return (self.price - self.gems) / self.per_day if self.per_day > 0 else None

    def lines(self) -> list[str]:
        out = [f"gems {self.gems if self.gems is not None else '?'}; over {self.days:.1f} days +{self.income} "
               f"−{self.spent}, {self.per_day:.1f} a day"]
        out += [f"  {src}: +{n}" for src, n in sorted(self.by_source.items(), key=lambda kv: -kv[1])]
        if self.price is not None:
            eta = self.eta_days()
            when = "now" if eta == 0 else ("never at this rate" if eta is None else f"in ~{eta:.0f} days")
            out.append(f"builder {self.next_builder}: {self.price} gems, {when}")
        return out


def summarize(rows: list[tuple], now: float, since: float, builders_total: int | None = None,
              hut_price=lambda n: None) -> Summary:
    """`rows`: (ts, gems, delta, source) oldest first since `since`."""
    income = sum(d for _, _, d, _ in rows if d and d > 0)
    spent = -sum(d for _, _, d, _ in rows if d and d < 0)
    by: dict[str, int] = {}
    for _, _, d, src in rows:
        if d and d > 0:
            by[src] = by.get(src, 0) + d
    start = rows[0][0] if rows else now
    nxt = builders_total + 1 if builders_total else None
    return Summary(rows[-1][1] if rows else None, max(1.0, (now - max(since, start)) / DAY), income, spent, by,
                   nxt, hut_price(nxt) if nxt else None)
