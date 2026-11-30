"""SQLite `data/farmer/farmer.db` (WAL): sessions, every input action, events. Raids, upgrades and the gem ledger
come with their steps (#104–#106). Counts and kinds only: never a name, a tag or a screenshot."""

import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

SCHEMA = 1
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
CREATE INDEX IF NOT EXISTS actions_ts ON actions(ts);
CREATE INDEX IF NOT EXISTS events_ts ON events(ts);
"""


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

    def sessions(self, since: float) -> list[SessionRow]:
        rows = self.db.execute("SELECT id, start, planned_end, end, reason, inputs, screens FROM sessions "
                               "WHERE start >= ? ORDER BY start", (since,)).fetchall()
        return [SessionRow(*r) for r in rows]

    def events(self, since: float, kind: str | None = None) -> list[tuple[float, str, str]]:
        q = "SELECT ts, kind, detail FROM events WHERE ts >= ?" + (" AND kind = ?" if kind else "") + " ORDER BY ts"
        return self.db.execute(q, (since, kind) if kind else (since,)).fetchall()

    def last_reading(self) -> dict[str, int | None] | None:
        r = self.db.execute("SELECT ts, gold, elixir, dark, gems, builders_free, builders_total FROM readings "
                            "ORDER BY ts DESC LIMIT 1").fetchone()
        if r is None:
            return None
        return dict(zip(("ts", "gold", "elixir", "dark", "gems", "builders_free", "builders_total"), r))

    def inputs_since(self, since: float) -> int:
        return self.db.execute("SELECT COUNT(*) FROM actions WHERE ts >= ?", (since,)).fetchone()[0]
