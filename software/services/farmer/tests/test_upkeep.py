"""Housekeeping between sessions (#144): the cleanup by age, the DB's prune, once a day."""

import os
import time

from buddy_farmer.store import Store
from buddy_farmer.upkeep import Upkeep, prune_files
from test_gamefiles import PKG, FakeAdb


def test_prune_files_cuts_by_age_and_keeps_the_rest(tmp_path):
    old, now = time.time() - 40 * 86400, time.time()
    for rel in ("unknown/a.png", "unknown/b.png", "shots/c.png", "walks/w1/x.png", "walks/w2/y.png",
                "templates/t.png", "fixtures/f.png"):
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")
        os.utime(p, (old, old))
    os.utime(tmp_path / "unknown/b.png", (now, now))
    os.utime(tmp_path / "walks/w2/y.png", (now, now))   # a walk with a fresh frame stays whole
    assert prune_files(tmp_path, now - 30 * 86400) == 3
    left = sorted(str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*.png"))
    assert left == ["fixtures/f.png", "templates/t.png", "unknown/b.png", "walks/w2/y.png"]


def test_store_prune_keeps_the_stats_and_the_newer_rows(tmp_path):
    s = Store(tmp_path / "f.db")
    for ts in (10, 100):
        s.add_action(None, "tap", "village", "x")
        s.db.execute("UPDATE actions SET ts = ? WHERE id = (SELECT MAX(id) FROM actions)", (ts,))
        s.add_event(None, "e", ts=ts)
        s.add_raid(None, None, "left", {}, {}, 1, 100, "all", ts=ts)
        s.add_gems(None, 5, None, "x", ts=ts)
    assert s.prune(before=50, events_before=5) == 1   # the old tap; the events are younger than their cut
    assert [r[0] for r in s.db.execute("SELECT ts FROM actions")] == [100]
    assert len(s.events(0)) == 2 and len(s.raids()) == 2 and len(s.gems()) == 2


def test_upkeep_cleans_once_a_day_and_logs_a_failed_refresh(tmp_path):
    class Cfg:
        package, gamedata_dir, data_dir, keep_days = PKG, tmp_path / "gamedata", tmp_path, 30

    class Broken(FakeAdb):
        def app_version(self, package):
            raise OSError("no device")

    store = Store(tmp_path / "f.db")
    clock = [1_800_000_000.0]
    u = Upkeep(Cfg, store, Broken("1", {}), log=lambda m: None, clock=lambda: clock[0])
    cleaned = []
    u.prune = lambda: cleaned.append(clock[0]) or ""
    u.run()
    u.run()
    clock[0] += 86400
    u.run()
    assert len(cleaned) == 2
    assert [d for _, k, d in store.events(0) if k == "gamedata"] == ["failed: no device"] * 3
