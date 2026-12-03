import datetime as dt
import random
import statistics

import pytest

from buddy_farmer.dayplan import (ALIGN_DELAY_MIN, BREAK_MIN, MAX_STREAK_MIN, MIN_DAY_DIFF_H, SESSION_MIN,
                                  STREAK_BREAK_MIN, Plan, Session, align, day_seed, make_plan, parse_clock_range,
                                  parse_hours, plan_day)

NIGHT = (22 * 60, 6 * 60)


def plans(n=120, hours=(6, 14)):
    prev, out = None, []
    for d in range(n):
        day = dt.date(2026, 12, 1) + dt.timedelta(days=d)
        prev = make_plan(day, day_seed(day, b"secret"), hours, NIGHT, 90, prev)
        out.append(prev)
    return out


def test_every_day_keeps_dev_s_rules():
    for p in plans():
        s = p.sessions
        assert s and p.wake < s[0].start and s[-1].end <= p.bed
        assert all(SESSION_MIN[2] - 1e-6 <= x.minutes <= SESSION_MIN[3] + 1e-6 for x in s)
        gaps = [(b.start - a.end) / 60 for a, b in zip(s, s[1:])]
        assert all(g >= BREAK_MIN[2] - 1e-6 for g in gaps)
        streak = 0.0
        for i, x in enumerate(s):   # never more than 2 h of play without a ≥ 20 min break
            streak += x.minutes
            assert streak <= MAX_STREAK_MIN + 1e-6
            if i < len(gaps) and gaps[i] >= STREAK_BREAK_MIN:
                streak = 0.0
        wake = dt.datetime.fromtimestamp(p.wake)
        bed = dt.datetime.fromtimestamp(p.bed)
        assert 4 * 60 + 30 <= wake.hour * 60 + wake.minute <= 7 * 60 + 30
        assert 20 * 60 + 30 <= bed.hour * 60 + bed.minute <= 23 * 60 + 30


def test_play_time_varies_and_is_never_the_same_two_days_running():
    ps = plans()
    hours = [p.planned_min / 60 for p in ps]
    assert 6 - 0.2 <= min(hours) and max(hours) <= 14
    assert statistics.pstdev(hours) > 0.8
    diffs = [abs(a - b) for a, b in zip(hours, hours[1:])]
    assert sum(d >= MIN_DAY_DIFF_H for d in diffs) / len(diffs) > 0.95 and min(diffs) > 0.25
    med = statistics.median(statistics.median(x.minutes for x in p.sessions) for p in ps)
    assert 30 <= med <= 55   # fewer, longer sessions (Dev 2026-12-01)
    assert statistics.mean(len(p.sessions) for p in ps) <= 14


def test_a_plan_is_fixed_per_day_and_survives_json():
    day = dt.date(2026, 12, 24)
    a = make_plan(day, day_seed(day, b"k"), (6, 14), NIGHT, 90)
    assert a == make_plan(day, day_seed(day, b"k"), (6, 14), NIGHT, 90)
    assert a != make_plan(day, day_seed(day, b"other"), (6, 14), NIGHT, 90)
    assert Plan.from_json(a.to_json()) == a
    mid = a.sessions[1]
    assert a.current((mid.start + mid.end) / 2) == mid and a.current(mid.end + 1) is None
    assert a.next_start(mid.end) == a.sessions[2].start


def test_the_day_starts_at_four():
    assert plan_day(dt.datetime(2026, 12, 2, 3, 59).timestamp()) == dt.date(2026, 12, 1)
    assert plan_day(dt.datetime(2026, 12, 2, 4, 0).timestamp()) == dt.date(2026, 12, 2)


@pytest.mark.parametrize("bad", ["6", "14-6", "0-3", "a-b"])
def test_bad_hours(bad):
    with pytest.raises(ValueError):
        parse_hours(bad)


def test_sleep_range():
    assert parse_clock_range("22:00-06:00") == (1320, 360)
    for bad in ("22:00", "12:00-06:00", "22:00-13:00", "25:00-06:00"):
        with pytest.raises(ValueError):
            parse_clock_range(bad)


M = 60.0


def day_of(*sessions):
    """A plan from (start, end) minutes; wake at 0, bed at 1000 min."""
    return Plan("2026-12-03", 0.0, 1000 * M, 8.0, [Session(a * M, b * M) for a, b in sessions])


def test_a_finish_in_a_break_pulls_the_next_session_to_it():
    p = day_of((10, 60), (200, 250), (400, 450))
    got = align(p, 100 * M, [(50 * M, "Gold Storage"), (130 * M, "Elixir Storage"), (300 * M, "Laboratory")],
                random.Random(1))
    s, name = got
    assert name == "Elixir Storage" and s is p.sessions[1] and s.moved == 200 * M
    assert 130 + ALIGN_DELAY_MIN[0] <= s.start / M <= 130 + ALIGN_DELAY_MIN[1]
    assert s.end - s.start == pytest.approx(50 * M) and p.planned_min == pytest.approx(150)   # play unchanged
    assert align(p, 100 * M, [(130 * M, "Elixir Storage")], random.Random(2)) is None   # done once: no jitter again


def test_a_moved_session_keeps_a_break_and_the_two_hour_rule():
    p = day_of((10, 60), (200, 250))
    s, _ = align(p, 61 * M, [(61 * M, "Cannon")], random.Random(1))
    assert s.start >= 60 * M + BREAK_MIN[2] * M   # a short break after the session before, at least
    p = day_of((0, 50), (55, 115), (300, 340))   # 110 min in a row before it
    s, _ = align(p, 116 * M, [(116 * M, "Cannon")], random.Random(1))
    assert s.start >= 115 * M + STREAK_BREAK_MIN * M


def test_nothing_moves_without_a_finish_before_the_next_session():
    p = day_of((10, 60), (200, 250))
    assert align(p, 100 * M, [], random.Random(1)) is None
    assert align(p, 100 * M, [(197 * M, "Cannon")], random.Random(1)) is None   # gains too little
    assert align(p, 100 * M, [(40 * M, "Cannon")], random.Random(1)) is None    # the session before had it
    assert align(p, 30 * M, [(31 * M, "Cannon")], random.Random(1)) is None     # a session runs now
    assert align(p, 300 * M, [(500 * M, "Cannon")], random.Random(1)) is None   # no session left today: night


def test_a_moved_plan_survives_json():
    p = day_of((10, 60), (200, 250))
    align(p, 100 * M, [(130 * M, "Cannon")], random.Random(1))
    assert Plan.from_json(p.to_json()) == p
    assert Plan.from_json({**p.to_json(), "sessions": [{"start": 1.0, "end": 2.0}]}).sessions[0].moved is None
