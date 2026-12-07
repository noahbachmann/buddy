"""The game's pace: its upgrade times ÷ the CSVs' (Dev 12-07: every window since 12-03 ran at half the data's time,
with full prices and no sale sign, on the same app version: a server-side content patch the CSVs we hold don't have).

Learned per queue (`builder`, `lab`) from windows whose level can't be another's (`Step.alone`; research always),
never at a sale; the latest wins (the game changes it in steps). Kept in `pace.json` beside the village: the level
check (`builder.fits`), the unread time's fallback and the timing rule scale the data's seconds by it."""

import json
from pathlib import Path

LOW, HIGH = 0.1, 2.0   # a ratio outside: a misread, not a pace


class Pace:
    def __init__(self, path: Path | None):
        self.path = path   # None: in memory only (tests, `--cmd upgrades` without a data dir)
        self._d: dict[str, float] = {}
        if path is not None:
            try:
                self._d = {k: float(v) for k, v in json.loads(path.read_text()).items()}
            except (OSError, ValueError, TypeError, AttributeError):
                self._d = {}

    def of(self, who: str) -> float:
        return self._d.get(who, 1.0)

    def learn(self, who: str, read: int, data: int) -> bool:
        """A window's time `read` against the data's `data` seconds; True if the pace changed."""
        if data <= 0 or not LOW <= read / data <= HIGH:
            return False
        r = round(read / data, 2)
        if self._d.get(who) == r:
            return False
        self._d[who] = r
        if self.path is not None:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._d))
            tmp.replace(self.path)
        return True
