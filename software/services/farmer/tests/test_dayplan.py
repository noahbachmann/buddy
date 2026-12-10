import datetime as dt
import statistics

import pytest

from buddy_farmer.dayplan import (ALIGN_DELAY_MIN, BREAK_MIN, DROP_MIN, LATE_MIN, LIGHT_H, MAX_STREAK_MIN,
                                  MIN_DAY_DIFF_H, SESSION_MIN, STREAK_BREAK_MIN, Plan, Session, align, day_seed,
                                  make_plan, parse_clock_range, parse_hours, plan_day)

NIGHT = (22 * 60, 6 * 60)


def plans(n=120, hours=(6, 14), kinds=False):
    prev, out = None, []
    for d in range(n):
        day = dt.date(2026, 12, 1) + dt.timedelta(days=d)
        prev = make_plan(day, day_seed(day, b"secret"), hours, NIGHT, 90, prev, kinds=kinds)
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


def test_rest_and_light_days_come_now_and_then_never_two_rests_running_nor_at_weekends():
    ps = plans(280, hours=(3, 8), kinds=True)
    kinds = [p.kind for p in ps]
    assert 0.08 < kinds.count("rest") / len(ps) < 0.16 and 0.18 < kinds.count("light") / len(ps) < 0.35
    assert all(not (a == b == "rest") for a, b in zip(kinds, kinds[1:]))
    for p in ps:
        if p.kind == "rest":
            assert p.sessions == [] and dt.date.fromisoformat(p.day).weekday() < 5
        elif p.kind == "light":
            assert LIGHT_H[0] - 0.4 <= p.planned_min / 60 <= LIGHT_H[1] + 0.1
            # spread over the day, not packed into its morning
            assert p.sessions[-1].end - p.sessions[0].start > 4 * 3600 or len(p.sessions) == 1
        else:
            assert 3 - 0.4 <= p.planned_min / 60 <= 8 + 0.1
    assert Plan.from_json(ps[0].to_json()) == ps[0]
    assert Plan.from_json({k: v for k, v in ps[0].to_json().items() if k != "kind"}).kind == "normal"   # old file


M = 60.0


def day_of(*sessions):
    """A plan from (start, end) minutes; wake at 0, bed at 1000 min."""
    return Plan("2026-12-03", 0.0, 1000 * M, 8.0, [Session(a * M, b * M) for a, b in sessions])


def first_taken(p, now, t, seeds=range(200)):
    """The first seed whose draw doesn't skip the finish at `t` (min), with what align did."""
    for k in seeds:
        q = Plan.from_json(p.to_json())
        got = align(q, now * M, [(t * M, "Cannon")], f"s{k}")
        if got is not None:
            return q, got, f"s{k}"
    raise AssertionError("every seed skipped")


def test_a_finish_shortly_before_the_next_session_pulls_it():
    p = day_of((10, 60), (200, 250), (400, 450))
    q, (s, name, how), seed = first_taken(p, 100, 170)
    assert how == "moved" and s is q.sessions[1] and s.moved == 200 * M and len(q.sessions) == 3
    assert 170 + ALIGN_DELAY_MIN[0] <= s.start / M <= 195
    assert s.end - s.start == pytest.approx(50 * M)   # its length kept
    assert align(q, 100 * M, [(170 * M, "Cannon")], seed) is None   # done once: no jitter again


def test_a_finish_far_from_the_next_session_gets_a_drop_in():
    p = day_of((10, 60), (400, 450))
    q, (s, name, how), seed = first_taken(p, 100, 130)
    assert how == "drop-in" and s.drop and q.sessions[1] is s and len(q.sessions) == 3
    assert 130 + ALIGN_DELAY_MIN[0] <= s.start / M <= 130 + LATE_MIN[1]
    assert DROP_MIN[2] * M - 1 <= s.end - s.start <= DROP_MIN[3] * M + 1
    assert q.sessions[2].start == 400 * M and q.sessions[2].moved is None   # the planned one stays
    assert align(q, 100 * M, [(130 * M, "Cannon")], seed) is None   # done once
    assert Plan.from_json(q.to_json()) == q


def test_drop_ins_after_the_last_session_and_on_a_rest_day_but_never_into_the_night():
    p = day_of((10, 60))
    q, (s, _, how), _ = first_taken(p, 100, 300)
    assert how == "drop-in" and q.sessions[-1] is s
    rest = Plan("2026-12-03", 0.0, 1000 * M, 0.0, [], "rest")
    q, (s, _, how), _ = first_taken(rest, 100, 300)
    assert how == "drop-in" and q.sessions == [s]
    for k in range(50):   # too close to bed for a drop-in
        assert align(Plan.from_json(rest.to_json()), 100 * M, [(995 * M, "Cannon")], f"s{k}") is None


def test_finish_timing_varies_sometimes_late_sometimes_skipped():
    p = day_of((10, 60), (600, 650))
    delays, skipped = [], 0
    for k in range(400):
        q = Plan.from_json(p.to_json())
        got = align(q, 100 * M, [(130 * M, "Cannon")], f"s{k}")
        if got is None:
            skipped += 1
        else:
            delays.append(got[0].start / M - 130)
    late = sum(d >= LATE_MIN[0] for d in delays)
    assert 0.05 < skipped / 400 < 0.16
    assert 0.15 < late / len(delays) < 0.35 and max(delays) <= LATE_MIN[1] + 1e-6
    assert min(delays) >= ALIGN_DELAY_MIN[0] - 1e-6


def test_a_moved_session_or_drop_in_keeps_a_break_and_the_two_hour_rule():
    _, (s, _, _), _ = first_taken(day_of((10, 60), (200, 250)), 61, 61)
    assert s.start >= 60 * M + BREAK_MIN[2] * M   # a short break after the session before, at least
    _, (s, _, _), _ = first_taken(day_of((0, 50), (55, 115), (300, 340)), 116, 116)   # 110 min in a row before it
    assert s.start >= 115 * M + STREAK_BREAK_MIN * M


def test_nothing_moves_without_a_finish_in_the_break():
    p = day_of((10, 60), (200, 250))
    for k in range(30):
        assert align(p, 100 * M, [], f"s{k}") is None
        assert align(p, 100 * M, [(197 * M, "Cannon")], f"s{k}") is None   # gains too little
        assert align(p, 100 * M, [(40 * M, "Cannon")], f"s{k}") is None    # the session before had it
        assert align(p, 30 * M, [(31 * M, "Cannon")], f"s{k}") is None     # a session runs now
        assert align(p, 300 * M, [(1500 * M, "Cannon")], f"s{k}") is None  # after bed: night
    assert len(p.sessions) == 2


def test_a_moved_plan_survives_json():
    q, _, _ = first_taken(day_of((10, 60), (200, 250)), 100, 170)
    assert Plan.from_json(q.to_json()) == q
    assert Plan.from_json({**q.to_json(), "sessions": [{"start": 1.0, "end": 2.0}]}).sessions[0].moved is None
