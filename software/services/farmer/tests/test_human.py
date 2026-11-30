import math
import random
import statistics

from buddy_farmer.human import DELAYS, Human, Tempo
from buddy_farmer.phone import Box


def test_tap_points_stay_in_the_safe_box_and_never_repeat():
    h = Human(random.Random(1))
    box = Box(100, 200, 120, 60)
    pts = [h.point(box) for _ in range(500)]
    inner = box.inset(0.15)
    assert all(inner.x <= x < inner.x + inner.w and inner.y <= y < inner.y + inner.h for x, y in pts)
    assert all(a != b for a, b in zip(pts, pts[1:]))
    xs = [x for x, _ in pts]
    assert abs(statistics.mean(xs) - (box.x + box.w / 2)) < 3      # centred
    assert len(set(pts)) > 150                                     # spread, not a grid of a few points


def test_a_tap_is_down_hold_up():
    h = Human(random.Random(2))
    for _ in range(50):
        frames, (x, y) = h.tap(Box(0, 0, 100, 100))
        assert frames[-1] == (0, {})
        held = sum(w for w, _ in frames)
        assert 45 <= held <= 140
        assert all(abs(c.x - x) <= 1 and abs(c.y - y) <= 1 for _, cs in frames for c in cs.values())


def test_delays_are_log_normal_around_their_median():
    h = Human(random.Random(3), Tempo(1.0, 1.0, drift=0.0))
    for kind, (median, sigma) in DELAYS.items():
        xs = [h.delay(kind) for _ in range(2000)]
        assert 0.8 * median < statistics.median(xs) < 1.25 * median, kind
        spread = statistics.pstdev(math.log(x) for x in xs)
        assert sigma * 0.8 < spread < sigma * 1.8, kind   # thinking pauses widen it


def test_tempo_drifts_but_stays_near_its_base():
    rng = random.Random(4)
    t = Tempo(1.3, 1.3)
    levels = [t.step(rng) for _ in range(2000)]
    assert 1.1 < statistics.mean(levels) < 1.5 and min(levels) >= 0.5 and max(levels) <= 2.0


def test_swipe_path_is_curved_and_ends_where_asked():
    h = Human(random.Random(5))
    frames = h.path((100, 500), (1100, 500), 400, hold_end_ms=80)
    pts = [cs[0] for _, cs in frames if cs]
    assert (pts[0].x, pts[0].y) == (100, 500) and (pts[-1].x, pts[-1].y) == (1100, 500)
    assert frames[-1] == (0, {}) and frames[-2][0] == 80
    assert max(abs(p.y - 500) for p in pts) > 3   # bent, not a ruler line
    total = sum(w for w, _ in frames[:-2])
    assert 250 < total < 700


def test_pinch_uses_two_fingers_that_meet_near_the_centre():
    h = Human(random.Random(6))
    frames = h.pinch_out((1140, 560), 650)
    both = [cs for _, cs in frames if len(cs) == 2]
    first, last = both[0], both[-1]
    assert first[1].x - first[0].x > 500 and last[1].x - last[0].x < 160
    assert frames[-1] == (0, {}) and len(frames[-2][1]) == 1   # one finger lifts first
