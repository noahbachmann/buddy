import datetime as dt
import json

import pytest

from buddy_farmer import session as sess
from buddy_farmer.config import Config
from buddy_farmer.day import Day
from buddy_farmer.hub import Hub
from buddy_farmer.main import handle, state_payload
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


def make_day(cfg, clock, ends=(), battery=(80, 30.0), screener=False):
    ran, holds = [], []
    ends = list(ends)

    def run(until):
        ran.append((clock(), until))
        clock.t = until if not ends or ends[0] == sess.PLANNED else clock.t + 60
        return ends.pop(0) if ends else sess.PLANNED
    d = Day(cfg, Store(cfg.db_path), run, lambda: battery, lambda: screener, lambda k, w: holds.append(k),
            clock=clock, log=lambda m: None)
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
    out = state_payload(cfg, {"day": d, "session": None, "died": False}, "ok", hub)
    assert out["state"] in ("break", "night") and out["plan"]["sessions"] > 0 and out["last_end"] == "planned"
    assert set(out) <= {"state", "mode", "phone", "until", "plan", "last_end"}
    assert state_payload(cfg, {"day": None, "session": None, "died": True}, "missing", hub)["state"] == "failed"
