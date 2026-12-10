import datetime as dt
import json

import pytest

from buddy_farmer import session as sess
from buddy_farmer.config import Config
from buddy_farmer.day import Day
from buddy_farmer.hub import Hub
from buddy_farmer.main import Shown, handle, state_payload
from buddy_farmer.store import Store
from buddy_shared import topics
from buddy_shared.android import Stopped


@pytest.fixture
def cfg(tmp_path):
    return Config(data_dir=tmp_path, mode="idle", seed=7)


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def make_day(cfg, clock, ends=(), battery=(80, 30.0), screener=False, finishes=None):
    ran, holds = [], []
    ends = list(ends)

    def run(until, drop=False):
        ran.append((clock(), until))
        clock.t = until if not ends or ends[0] == sess.PLANNED else clock.t + 60
        return ends.pop(0) if ends else sess.PLANNED
    d = Day(cfg, Store(cfg.db_path), run, lambda: battery, lambda: screener, lambda k, w: holds.append(k),
            clock=clock, log=lambda m: None, finishes=finishes)
    return d, ran, holds


def in_first_session(cfg):
    clock = Clock(dt.datetime(2026, 12, 3, 12).timestamp())
    d, _, _ = make_day(cfg, clock)
    s = d.plan(clock()).sessions[0]
    return Clock((s.start + s.end) / 2)


def test_plays_the_planned_session_then_waits_for_the_next(cfg):
    clock = in_first_session(cfg)
    d, ran, _ = make_day(cfg, clock)
    d.step()
    p = d.plan(clock())
    assert ran == [(ran[0][0], p.sessions[0].end)] and d.state.last_end == sess.PLANNED
    wait = d.step()
    assert d.state.state == "break" and d.state.until == p.sessions[1].start and 1 <= wait <= 300


def test_screen_tidied_once_per_break_and_after_a_hold(cfg):
    clock = in_first_session(cfg)
    d, _, _ = make_day(cfg, clock)
    tidied = []
    d.tidy = lambda: tidied.append(clock())
    d.step()                          # the session
    d.step(); d.step()                # the break, looked at twice
    assert len(tidied) == 1
    cfg.hold_file.write_text("{}")
    d.step()
    cfg.hold_file.unlink()            # Dev resumed: the game may be on screen again
    d.step()
    assert len(tidied) == 2 and d.state.state == "break"


def test_a_failing_tidy_never_stops_the_day(cfg):
    clock = in_first_session(cfg)
    d, _, _ = make_day(cfg, clock)

    def boom():
        raise RuntimeError("adb gone")
    d.tidy = boom
    d.step()
    d.step()
    assert d.state.state == "break"


def test_the_plan_is_stored_and_reused(cfg):
    clock = in_first_session(cfg)
    d, _, _ = make_day(cfg, clock)
    p = d.plan(clock())
    again, _, _ = make_day(cfg, clock)
    assert again.plan(clock()) == p and p.day in json.loads(cfg.plan_file.read_text())
    assert (cfg.data_dir / "plan-secret").stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("setup, state", [
    (lambda c: c.stop_file.touch(), "stopped"),
    (lambda c: c.pause_file.touch(), "paused"),
    (lambda c: c.hold_file.write_text("{}"), "hold"),
])
def test_files_keep_it_from_playing(cfg, setup, state):
    clock = in_first_session(cfg)
    setup(cfg)
    d, ran, _ = make_day(cfg, clock)
    d.step()
    assert ran == [] and d.state.state == state


def test_off_and_screener_block_sessions(cfg):
    clock = in_first_session(cfg)
    d, ran, _ = make_day(cfg, clock, screener=True)
    d.step()
    assert ran == [] and d.state.state == "screener"
    cfg.mode = "off"
    d.step()
    assert d.state.state == "off"


def test_low_battery_waits_until_it_charged(cfg):
    clock = in_first_session(cfg)
    d, ran, _ = make_day(cfg, clock, battery=(25, 30.0))
    d.step()
    assert ran == [] and d.state.state == "charging"
    d.battery = lambda: (50, 30.0)   # charging, not yet at BATTERY_RESUME
    d.step()
    assert ran == [] and d.state.state == "charging"
    d.battery = lambda: (61, 30.0)
    d.step()
    assert len(ran) == 1


def test_a_hot_end_waits_until_cool(cfg):
    clock = in_first_session(cfg)
    d, ran, _ = make_day(cfg, clock, ends=[sess.HOT])
    d.step()
    d.battery = lambda: (80, 38.0)
    d.step()
    assert len(ran) == 1 and d.state.state == "cooling"
    d.battery = lambda: (80, 35.5)
    d.step()
    assert len(ran) == 2


def test_another_device_yields(cfg):
    clock = in_first_session(cfg)
    d, ran, _ = make_day(cfg, clock, ends=[sess.ANOTHER_DEVICE])
    d.step()
    d.step()
    assert len(ran) == 1 and d.state.state == "yield"
    assert d.state.until == pytest.approx(clock() + cfg.yield_min * 60)


def test_three_failures_in_a_row_hold(cfg):
    clock = in_first_session(cfg)
    d, ran, holds = make_day(cfg, clock, ends=[sess.FAILED] * 3)
    for _ in range(3):
        d.step()
        clock.t += 61
    assert len(ran) == 3 and holds == ["failed"]


def test_guard_follows_the_files(cfg):
    cfg.guard()
    cfg.hold_file.write_text("{}")
    with pytest.raises(Stopped):
        cfg.guard()
    cfg.guard(dev_ok=True)   # Dev's own commands during a hold
    cfg.stop_file.touch()
    with pytest.raises(Stopped):
        cfg.guard(dev_ok=True)
    with pytest.raises(Stopped):
        Config(data_dir=cfg.data_dir / "x").guard(running=lambda: False)


def test_commands_and_holds(cfg):
    sent = []
    hub = Hub(cfg, lambda t, m: sent.append((t, m)), clock=lambda: 1000.0)
    hub.hold("unknown", "no known marks")
    assert cfg.mode_now() == "hold"
    t, m = sent[-1]
    assert t == topics.messenger_cmd and m["action"] == "ask" and m["options"] == ["Resume", "Stop"]
    assert hub.answer({"event": "answered", "id": m["id"], "option": 1}) == "stop"
    assert hub.answer({"event": "answered", "id": "other", "option": 0}) is None
    assert handle(cfg, "stop", hub, "over MQTT") is None and cfg.mode_now() == "stopped"
    assert handle(cfg, "resume", hub, "on Telegram") is None and cfg.mode_now() == "active"
    assert sent[-1][1] == {"action": "cancel", "id": m["id"], "note": "▶ resumed on Telegram"}
    assert handle(cfg, "jump", hub, "") == "unknown action 'jump'"
    handle(cfg, "pause", hub, "")
    assert cfg.mode_now() == "paused"


def test_state_shows_counts_never_texts(cfg):
    clock = in_first_session(cfg)
    d, _, _ = make_day(cfg, clock)
    d.step()
    hub = Hub(cfg, lambda t, m: None)
    shown = Shown(cfg, Store(cfg.db_path))
    out = state_payload(cfg, {"day": d, "session": None, "died": False}, "ok", hub, shown)
    assert out["state"] in ("break", "night") and out["plan"]["sessions"] > 0 and out["last_end"] == "planned"
    assert set(out) <= {"state", "mode", "phone", "until", "plan", "last_end", "reading"}
    assert state_payload(cfg, {"day": None, "session": None, "died": True}, "missing", hub, shown)["state"] == "failed"


def test_state_keeps_the_last_reading_between_sessions(cfg):
    store = Store(cfg.db_path)
    store.add_reading(None, {"gold": 5, "elixir": 6, "dark": None, "gems": 7, "builders": (1, 4)}, ts=1.0)
    shown = Shown(cfg, store)
    hub = Hub(cfg, lambda t, m: None)
    out = state_payload(cfg, {"day": None, "session": None, "died": False}, "ok", hub, shown)
    assert out["reading"] == {"gold": 5, "elixir": 6, "gems": 7, "builders": [1, 4]}   # an unread number left out
    assert "village" not in out   # no Data Export yet


def test_review_flags_holds_and_sessions_outside_the_hours(tmp_path):
    from buddy_farmer.day import review
    from buddy_farmer.dayplan import Plan, Session
    store = Store(tmp_path / "f.db")
    wake = dt.datetime(2026, 12, 1, 6, 30).timestamp()
    p = Plan("2026-12-01", wake, wake + 15 * 3600, 6.0, [Session(wake + 3600, wake + 7200)])
    a = store.start_session(wake + 3600, wake + 7200)
    store.end_session(a, wake + 7200 + 60, "planned")          # log-off inside the slack
    b = store.start_session(wake + 4 * 3600, wake + 5 * 3600)
    store.add_event(b, "unknown", "20261201-103000 best popup_close 0.28", ts=wake + 4 * 3600 + 50)
    store.add_event(b, "end", "hold: unknown screen", ts=wake + 4 * 3600 + 60)
    store.end_session(b, wake + 4 * 3600 + 60, "hold")
    c = store.start_session(wake - 600, wake)                    # before waking
    store.end_session(c, wake, "planned")
    since = wake - 3600
    r = review(p, store.sessions(since), store.session_events(since, p.bed + 6 * 3600))
    assert r.sessions == 2 and r.ends == {"planned": 1, "hold": 1}   # c started before the day's window
    assert len(r.holds) == 1 and "unknown screen" in r.holds[0] and "20261201-103000.png" in r.holds[0]
    assert r.outside == [] and r.lines()[-1].startswith("1 hold(s)")


def test_review_of_a_clean_day(tmp_path):
    from buddy_farmer.day import review
    from buddy_farmer.dayplan import Plan, Session
    store = Store(tmp_path / "f.db")
    wake = dt.datetime(2026, 12, 1, 6, 30).timestamp()
    p = Plan("2026-12-01", wake, wake + 15 * 3600, 6.0, [Session(wake + 3600, wake + 7200)])
    a = store.start_session(wake + 3600, wake + 7200)
    store.end_session(a, wake + 15 * 3600 + 600, "planned")      # ran past bedtime
    r = review(p, store.sessions(wake - 3600), [])
    assert r.outside and r.lines()[-1].endswith("new screens or bugs?")
    store.db.execute("UPDATE sessions SET end = ? WHERE id = ?", (wake + 7200, a))
    r = review(p, store.sessions(wake - 3600), [])
    assert r.lines()[-1] == "clean" and round(r.played_min) == 60


def test_review_lists_dev_s_manual_session_apart_from_the_bot_s(tmp_path):
    from buddy_farmer.day import review
    from buddy_farmer.dayplan import Plan, Session
    store = Store(tmp_path / "f.db")
    wake = dt.datetime(2026, 12, 3, 6, 30).timestamp()
    bed = wake + 15 * 3600
    p = Plan("2026-12-03", wake, bed, 6.0, [Session(wake + 3600, wake + 7200)])
    a = store.start_session(bed + 1800, bed + 2700)              # 23:00 `--cmd session`
    store.add_event(a, "manual", ts=bed + 1800)
    store.end_session(a, bed + 2700, "planned")
    since = wake - 3600
    r = review(p, store.sessions(since), store.session_events(since, bed + 6 * 3600))
    assert r.outside == [] and len(r.manual) == 1 and r.lines()[-1] == "clean"
    assert any(line.startswith("  manual: session") for line in r.lines())
    b = store.start_session(bed + 3600, bed + 4000)              # the bot at night: still a fault
    store.end_session(b, bed + 4000, "planned")
    r = review(p, store.sessions(since), store.session_events(since, bed + 6 * 3600))
    assert len(r.outside) == 1 and f"session {b} " in r.outside[0]


def test_a_break_ends_at_an_upgrade_s_finish_and_the_changed_plan_is_stored(cfg):
    from buddy_farmer.day import read_finishes
    clock = in_first_session(cfg)
    first = make_day(cfg, clock)[0].plan(clock()).sessions[0]
    second = make_day(cfg, clock)[0].plan(clock()).sessions[1]
    done = first.end + (second.start - first.end) / 2   # a builder frees up mid-break
    cfg.finishes_file.write_text(json.dumps([[done, "Gold Storage"]]))
    d, _, _ = make_day(cfg, clock, finishes=lambda: read_finishes(cfg.finishes_file))
    d.step()   # the first session
    clock.t = first.end + 60
    d.step()
    s = d.plan(clock()).sessions[1]
    assert done + 8 * 60 < second.start - 5 * 60   # seed 7: the drawn break leaves room for a move or a drop-in
    assert done < s.start < second.start and (s.drop or s.moved == second.start)
    assert d.state.until == s.start
    stored = json.loads(cfg.plan_file.read_text())[d.plan(clock()).day]["sessions"][1]
    assert stored["start"] == s.start and stored["drop"] == s.drop
    assert read_finishes(cfg.data_dir / "missing.json") == []


def test_a_drop_in_runs_without_raids_and_a_done_session_is_cut_to_its_end(cfg):
    clock = in_first_session(cfg)
    ran = []

    def run(until, drop=False):
        ran.append(drop)
        clock.t += 300   # nothing left after 5 min
        return sess.DONE
    d = Day(cfg, Store(cfg.db_path), run, lambda: (80, 30.0), lambda: False, lambda k, w: None, clock=clock,
            log=lambda m: None)
    p = d.plan(clock())
    first = p.sessions[0]
    d.step()
    assert first.end == clock() and p.current(clock()) is None   # not started again
    assert json.loads(cfg.plan_file.read_text())[p.day]["sessions"][0]["end"] == clock()
    d.step()
    assert d.state.state == "break" and ran == [False]
    p.sessions.insert(1, type(first)(clock() + 60, clock() + 900, drop=True))
    clock.t += 120
    d.step()
    assert ran == [False, True]
