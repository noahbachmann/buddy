import sqlite3

from buddy_farmer.store import SCHEMA, Store


def test_a_schema_5_database_gains_the_raids_mode_column_and_keeps_its_raids(tmp_path):
    """#135: raids.mode (battle | ranked) on the Pi's existing farmer.db; its raids read as battles."""
    db = tmp_path / "f.db"
    old = sqlite3.connect(db)
    old.executescript("CREATE TABLE raids (id INTEGER PRIMARY KEY, ts REAL NOT NULL, session INTEGER, search INTEGER, "
                      "side TEXT, offer_gold INTEGER, offer_elixir INTEGER, offer_dark INTEGER, won_gold INTEGER, "
                      "won_elixir INTEGER, won_dark INTEGER, stars INTEGER, secs REAL, ended TEXT);"
                      "INSERT INTO raids(ts, stars, secs, ended) VALUES (1, 3, 150, 'all'); PRAGMA user_version=5;")
    old.commit()
    old.close()
    s = Store(db)
    s.add_raid(None, None, "left", {}, {}, 2, 170, "timer", ts=2, mode="ranked")
    assert [r[0] for r in s.raids(mode="battle")] == [1] and [r[0] for r in s.raids(mode="ranked")] == [2]
    assert len(s.raids()) == 2 and s.db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA
    Store(db)   # opened again: nothing left to migrate


def test_a_new_database_has_the_mode_column_from_the_start(tmp_path):
    s = Store(tmp_path / "f.db")
    s.add_raid(None, None, "left", {}, {}, 1, 100, "all", ts=1)
    assert s.raids(mode="battle") and not s.raids(mode="ranked")
