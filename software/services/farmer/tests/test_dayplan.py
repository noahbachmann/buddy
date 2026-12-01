import datetime as dt
import statistics

import pytest

from buddy_farmer.dayplan import (BREAK_MIN, MAX_STREAK_MIN, MIN_DAY_DIFF_H, SESSION_MIN, STREAK_BREAK_MIN, Plan,
                                  day_seed, make_plan, parse_clock_range, parse_hours, plan_day)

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
