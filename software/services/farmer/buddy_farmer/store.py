"""SQLite `data/farmer/farmer.db` (WAL): sessions, every input action, events, readings, searches (every base the
game offered, #104), raids, the gem ledger (#106), the battery during sessions. Counts and kinds only: never a name, a tag or a screenshot."""

import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

VACUUM_ROWS = 10_000   # a prune that deleted this many rewrites the file
SCHEMA = 6   # 2: searches, 3: raids, 4: gems, 5: battery (new tables: CREATE IF NOT EXISTS), 6: raids.mode (`MIGRATE`)
TABLES = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY, start REAL NOT NULL, planned_end REAL NOT NULL, end REAL, reason TEXT,
    inputs INTEGER NOT NULL DEFAULT 0, screens INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS actions (
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, session INTEGER, kind TEXT NOT NULL, screen TEXT NOT NULL,
    action TEXT NOT NULL, x INTEGER, y INTEGER, ms INTEGER);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, session INTEGER, kind TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS readings (
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, session INTEGER, gold INTEGER, elixir INTEGER, dark INTEGER,
    gems INTEGER, builders_free INTEGER, builders_total INTEGER);
CREATE TABLE IF NOT EXISTS searches (
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, session INTEGER, gold INTEGER, elixir INTEGER, dark INTEGER,
    cost INTEGER, secs REAL, attacked INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS searches_ts ON searches(ts);
CREATE TABLE IF NOT EXISTS raids (
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, session INTEGER, search INTEGER, side TEXT,
    offer_gold INTEGER, offer_elixir INTEGER, offer_dark INTEGER,
    won_gold INTEGER, won_elixir INTEGER, won_dark INTEGER, stars INTEGER, secs REAL, ended TEXT,
    mode TEXT NOT NULL DEFAULT 'battle');
CREATE INDEX IF NOT EXISTS raids_ts ON raids(ts);
CREATE TABLE IF NOT EXISTS gems (
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, session INTEGER, gems INTEGER NOT NULL, delta INTEGER,
    source TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS battery (
    id INTEGER PRIMARY KEY, ts REAL NOT NULL, session INTEGER, level INTEGER, temp_c REAL, charging INTEGER);
CREATE INDEX IF NOT EXISTS battery_ts ON battery(ts);
CREATE INDEX IF NOT EXISTS actions_ts ON actions(ts);
CREATE INDEX IF NOT EXISTS events_ts ON events(ts);
"""

# Columns added to existing tables, by the schema that added them (a new database gets them from `TABLES`)
MIGRATE = {6: ("raids", "mode", "TEXT NOT NULL DEFAULT 'battle'")}   # battle | ranked (#135)


@dataclass
class SessionRow:
    id: int
    start: float
    planned_end: float
    end: float | None
    reason: str | None
    inputs: int
    screens: int

    @property
    def minutes(self) -> float:
        return ((self.end or time.time()) - self.start) / 60


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA:
            raise RuntimeError(f"{path}: schema {version} is newer than this code's {SCHEMA}")
        self.db.executescript(TABLES)
        for table, col, decl in (MIGRATE[v] for v in sorted(MIGRATE) if v > version):
            if col not in {r[1] for r in self.db.execute(f"PRAGMA table_info({table})")}:
                self.db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
        self.db.execute(f"PRAGMA user_version={SCHEMA}")

    def start_session(self, start: float, planned_end: float) -> int:
        return self.db.execute("INSERT INTO sessions(start, planned_end) VALUES (?, ?)",
                               (start, planned_end)).lastrowid

    def end_session(self, sid: int, end: float, reason: str) -> None:
        self.db.execute("UPDATE sessions SET end = ?, reason = ? WHERE id = ?", (end, reason, sid))

    def close_open(self, now: float, reason: str = "restart") -> int:
        """Sessions a crash left open: ended at their last action (or start)."""
        rows = self.db.execute("SELECT id, start FROM sessions WHERE end IS NULL").fetchall()
        for sid, start in rows:
            last = self.db.execute("SELECT MAX(ts) FROM actions WHERE session = ?", (sid,)).fetchone()[0]
            self.end_session(sid, min(now, last or start), reason)
        return len(rows)

    def add_action(self, session: int | None, kind: str, screen: str, action: str, x: int | None = None,
                   y: int | None = None, ms: int | None = None, ts: float | None = None) -> None:
        self.db.execute("INSERT INTO actions(ts, session, kind, screen, action, x, y, ms) VALUES (?,?,?,?,?,?,?,?)",
                        (ts or time.time(), session, kind, screen, action, x, y, ms))
        if session is not None:
            self.db.execute("UPDATE sessions SET inputs = inputs + 1 WHERE id = ?", (session,))

    def count_screen(self, session: int) -> None:
        self.db.execute("UPDATE sessions SET screens = screens + 1 WHERE id = ?", (session,))

    def add_event(self, session: int | None, kind: str, detail: str = "", ts: float | None = None) -> None:
        self.db.execute("INSERT INTO events(ts, session, kind, detail) VALUES (?,?,?,?)",
                        (ts or time.time(), session, kind, detail))

    def add_reading(self, session: int | None, values: dict[str, int | None], ts: float | None = None) -> None:
        b = values.get("builders")
        free, total = b if isinstance(b, tuple) else (None, None)
        self.db.execute("INSERT INTO readings(ts, session, gold, elixir, dark, gems, builders_free, builders_total) "
                        "VALUES (?,?,?,?,?,?,?,?)",
                        (ts or time.time(), session, values.get("gold"), values.get("elixir"), values.get("dark"),
                         values.get("gems"), free, total))

    def add_battery(self, session: int | None, level: int, temp_c: float, charging: bool,
                    ts: float | None = None) -> None:
        self.db.execute("INSERT INTO battery(ts, session, level, temp_c, charging) VALUES (?,?,?,?,?)",
                        (ts or time.time(), session, level, temp_c, int(charging)))

    def battery(self, since: float, until: float) -> list[tuple[float, int | None, int, float, int]]:
        """(ts, session, level, temp_c, charging) oldest first."""
        return self.db.execute("SELECT ts, session, level, temp_c, charging FROM battery WHERE ts >= ? AND ts < ? "
                               "ORDER BY ts", (since, until)).fetchall()

    def add_search(self, session: int | None, gold: int | None, elixir: int | None, dark: int | None,
                   cost: int | None, secs: float | None, ts: float | None = None) -> int:
        """One base offered: its loot (None = unread), the gold the search took (HUD before − after) and the
        seconds from the tap to a readable offer."""
        return self.db.execute("INSERT INTO searches(ts, session, gold, elixir, dark, cost, secs) "
                               "VALUES (?,?,?,?,?,?,?)",
                               (ts or time.time(), session, gold, elixir, dark, cost, secs)).lastrowid

    def searches(self, since: float = 0) -> list[tuple]:
        """(ts, gold, elixir, dark, cost, secs, attacked) oldest first."""
        return self.db.execute("SELECT ts, gold, elixir, dark, cost, secs, attacked FROM searches WHERE ts >= ? "
                               "ORDER BY ts", (since,)).fetchall()

    def add_raid(self, session: int | None, search: int | None, side: str, offer: dict, won: dict,
                 stars: int | None, secs: float, ended: str, ts: float | None = None, mode: str = "battle") -> int:
        """One raid: the offer it was picked for, what the results screen says came home, how long from the first
        drop to the results, how it ended (stall | timer | all), in which mode (battle | ranked: no offer, #135)."""
        if search is not None:
            self.db.execute("UPDATE searches SET attacked = 1 WHERE id = ?", (search,))
        return self.db.execute(
            "INSERT INTO raids(ts, session, search, side, offer_gold, offer_elixir, offer_dark, won_gold, won_elixir, "
            "won_dark, stars, secs, ended, mode) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (ts or time.time(), session, search, side, offer.get("loot_gold"), offer.get("loot_elixir"),
             offer.get("loot_dark"), won.get("won_gold"), won.get("won_elixir"), won.get("won_dark"), stars, secs,
             ended, mode)).lastrowid

    def raids(self, since: float = 0, mode: str | None = None) -> list[tuple]:
        """(ts, offer_gold, offer_elixir, offer_dark, won_gold, won_elixir, won_dark, stars, secs, ended), every
        mode or only `mode`'s."""
        q = ("SELECT ts, offer_gold, offer_elixir, offer_dark, won_gold, won_elixir, won_dark, stars, secs, ended "
             "FROM raids WHERE ts >= ?" + (" AND mode = ?" if mode else "") + " ORDER BY ts")
        return self.db.execute(q, (since, mode) if mode else (since,)).fetchall()

    def searches_since(self, since: float) -> int:
        return self.db.execute("SELECT COUNT(*) FROM searches WHERE ts >= ?", (since,)).fetchone()[0]

    def sessions(self, since: float) -> list[SessionRow]:
        rows = self.db.execute("SELECT id, start, planned_end, end, reason, inputs, screens FROM sessions "
                               "WHERE start >= ? ORDER BY start", (since,)).fetchall()
        return [SessionRow(*r) for r in rows]

    def events(self, since: float, kind: str | None = None) -> list[tuple[float, str, str]]:
        q = "SELECT ts, kind, detail FROM events WHERE ts >= ?" + (" AND kind = ?" if kind else "") + " ORDER BY ts"
        return self.db.execute(q, (since, kind) if kind else (since,)).fetchall()

    def session_events(self, since: float, until: float) -> list[tuple[float, int | None, str, str]]:
        """(ts, session, kind, detail) oldest first."""
        return self.db.execute("SELECT ts, session, kind, detail FROM events WHERE ts >= ? AND ts < ? ORDER BY ts",
                               (since, until)).fetchall()

    def last_reading(self) -> dict[str, int | None] | None:
        r = self.db.execute("SELECT ts, gold, elixir, dark, gems, builders_free, builders_total FROM readings "
                            "ORDER BY ts DESC LIMIT 1").fetchone()
        if r is None:
            return None
        return dict(zip(("ts", "gold", "elixir", "dark", "gems", "builders_free", "builders_total"), r))

    def add_gems(self, session: int | None, gems: int, delta: int | None, source: str,
                 ts: float | None = None) -> None:
        """A change of the HUD's gems (the first reading: delta None), with what the session did since the last
        reading (`source`: obstacle, season, builder_hut, … joined by '+'; unknown when nothing)."""
        self.db.execute("INSERT INTO gems(ts, session, gems, delta, source) VALUES (?,?,?,?,?)",
                        (ts or time.time(), session, gems, delta, source))

    def last_gems(self) -> int | None:
        r = self.db.execute("SELECT gems FROM gems ORDER BY ts DESC, id DESC LIMIT 1").fetchone()
        return r[0] if r else None

    def gems(self, since: float = 0) -> list[tuple]:
        """(ts, gems, delta, source) oldest first."""
        return self.db.execute("SELECT ts, gems, delta, source FROM gems WHERE ts >= ? ORDER BY ts, id",
                               (since,)).fetchall()

    def inputs_since(self, since: float) -> int:
        return self.db.execute("SELECT COUNT(*) FROM actions WHERE ts >= ?", (since,)).fetchone()[0]

    def prune(self, before: float, events_before: float) -> int:
        """Rows older than the cut-offs (#144): the tap log and battery checks before `before`, events and readings
        before `events_before`; sessions, searches, raids and gems stay (stats, the ledger). Rows deleted."""
        n = 0
        for table, ts in (("actions", before), ("battery", before), ("events", events_before),
                          ("readings", events_before)):
            n += self.db.execute(f"DELETE FROM {table} WHERE ts < ?", (ts,)).rowcount
        if n >= VACUUM_ROWS:   # the file only shrinks by a rewrite (~2 MB: a second)
            self.db.execute("VACUUM")
        self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return n
