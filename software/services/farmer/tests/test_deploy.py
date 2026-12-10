import random

import cv2
import numpy as np
import pytest

from buddy_farmer.deploy import (HUD, LATER, RAGE_R, SIDES, TILE, base_centre, busy_side, drop_points, in_hud,
                                 path_spells, side_rage)
from buddy_farmer.layout import DIAMOND

W, H = 1140, 540


def grass(buildings_at=None) -> np.ndarray:
    """A green map with grey blocks (buildings) around a point (full px)."""
    img = np.zeros((H, W, 3), np.uint8)
    img[:] = (40, 170, 90)   # BGR grass: hue ~45 of 180
    if buildings_at:
        x, y = buildings_at[0] // 2, buildings_at[1] // 2
        for dx in range(-60, 61, 30):
            for dy in range(-30, 31, 20):
                cv2.rectangle(img, (x + dx, y + dy), (x + dx + 12, y + dy + 10), (120, 120, 120), -1)
    return img


@pytest.mark.parametrize("side", list(SIDES))
def test_the_side_with_the_buildings_is_chosen(side):
    a, b = (np.array(DIAMOND[i]) for i in SIDES[side])
    c = np.mean(np.array(DIAMOND, float), axis=0)
    near = (a + b) / 2 * 0.6 + c * 0.4   # buildings between the side and the centre
    assert busy_side(grass(tuple(int(v) for v in near))) == side


def test_drop_points_stay_outside_the_side_and_off_every_button():
    rng = random.Random(4)
    for side in SIDES:
        pts = drop_points(side, 10, rng)
        assert len(pts) == 10 and len(set(pts)) > 5
        for x, y in pts:
            assert not any(x0 <= x < x1 and y0 <= y < y1 for x0, y0, x1, y1 in HUD)
            inside = cv2.pointPolygonTest(np.array(DIAMOND, np.float32), (float(x), float(y)), True)
            assert -60 < inside < 0, (side, x, y, inside)   # outside, but only just


def test_with_a_frame_no_drop_point_lands_near_a_building_on_the_edge():
    # 12-10 18:33: a building on the diamond's edge, right on the drop line: 5 of 10 Dragons on its red zone
    a, b = (np.array(DIAMOND[i], float) for i in SIDES["top_left"])
    hut = a + (b - a) * 0.5                                    # on the side's middle, half outside the diamond
    img = grass()
    x, y = int(hut[0]) // 2, int(hut[1]) // 2
    cv2.rectangle(img, (x - 15, y - 12), (x + 15, y + 12), (120, 120, 120), -1)
    for seed in range(50):
        pts = drop_points("top_left", 10, random.Random(seed), img)
        assert len(pts) == 10
        assert all(np.hypot(px - hut[0], py - hut[1]) > 30 + 2 * TILE for px, py in pts), (seed, pts)
    # a side with no clear spot still drops: anywhere on its middle rather than not at all
    full = grass()
    full[:] = (120, 120, 120)
    assert len(drop_points("top_left", 10, random.Random(1), full)) == 10


def test_no_drop_point_rounds_onto_the_hud():
    # 12-04 12:41 and 16:13: bottom_left's (615.6, 719.7) passed the check, its tap (616, 720) was refused → hold
    for seed in range(2000):
        for x, y in drop_points("bottom_left", 10, random.Random(seed)):
            assert not any(x0 <= x < x1 and y0 <= y < y1 for x0, y0, x1, y1 in HUD), (seed, x, y)


def test_no_drop_point_near_next():
    # 12-05 18:59: bottom_right's first drops (1813–1828, ~695) hit Next: another search, the Dragons on the clouds
    assert in_hud(1813, 695) and in_hud(1828, 698) and in_hud(1720, 620)
    for seed in range(2000):
        pts = drop_points("bottom_right", 10, random.Random(seed))
        assert len(pts) == 10 and all(x < 1700 or y < 600 for x, y in pts), (seed, pts)


def test_rage_goes_on_the_base_centre():
    x, y = base_centre(grass((1300, 400)))
    assert abs(x - 1300) < 60 and abs(y - 400) < 60
    assert base_centre(grass()) == (1180, 490)   # nothing there: the map's centre


def _towards(side: str, f: float) -> tuple[int, int]:
    """The point `f` of the way from the side's middle to the map's centre (full px)."""
    a, b = (np.array(DIAMOND[i], float) for i in SIDES[side])
    c = np.mean(np.array(DIAMOND, float), axis=0)
    p = (a + b) / 2 * (1 - f) + c * f
    return round(p[0]), round(p[1])


def block(img: np.ndarray, at: tuple[int, int], half: int = 160) -> np.ndarray:
    """A solid base (full px square around `at`) on the half-size frame."""
    x, y = at[0] // 2, at[1] // 2
    cv2.rectangle(img, (x - half // 2, y - half // 2), (x + half // 2, y + half // 2), (120, 120, 120), -1)
    return img


@pytest.mark.parametrize("side", list(SIDES))
def test_the_first_rage_goes_just_inside_the_base_on_the_drop_side(side):
    # Dev 12-04: Rage on the centre missed most Dragons; the first goes where they meet the base
    base = _towards(side, 0.6)
    img = block(grass(), base)
    centre = base_centre(img)
    (x, y), fly = side_rage(img, side, centre)
    dx, dy = abs(x - base[0]), abs(y - base[1])
    assert max(dx, dy) < 160   # inside the base (a square ±160 full px)
    assert 160 - max(dx, dy) < 3 * TILE   # but only just: ~2 tiles past its edge
    assert not in_hud(x, y) and 0 < fly < 10


def test_a_lone_tree_is_not_the_base_edge():
    tree = _towards("top_left", 0.2)
    img = block(grass(), _towards("top_left", 0.7))
    cv2.rectangle(img, (tree[0] // 2 - 6, tree[1] // 2 - 6), (tree[0] // 2 + 6, tree[1] // 2 + 6), (120, 120, 120), -1)
    (x, y), _ = side_rage(img, "top_left", base_centre(img))
    assert np.linalg.norm(np.array((x, y)) - np.array(tree)) > 4 * TILE


def test_no_base_found_puts_the_first_rage_halfway_and_never_on_the_hud():
    for side in SIDES:
        (x, y), fly = side_rage(grass(), side, (1180, 490))
        assert not in_hud(x, y)
        assert fly >= 0


@pytest.mark.parametrize("side", list(SIDES))
def test_the_later_spells_go_on_the_dragons_path_short_of_the_centre(side):
    # Dev 12-09: on the centre the later spells were mostly wasted
    img = block(grass(), _towards(side, 0.6), half=320)
    centre = base_centre(img)
    first, _ = side_rage(img, side, centre)
    to_centre = np.linalg.norm(np.array(centre) - np.array(first))
    for name, p in path_spells(first, centre).items():
        d_first = np.linalg.norm(np.array(p) - np.array(first))
        assert not in_hud(*p)
        assert d_first <= LATER[name] + 1 and d_first <= to_centre + 1
        # on the line from the first Rage to the centre
        (ux, uy), (vx, vy) = np.array(centre) - np.array(first), np.array(p) - np.array(first)
        cross = ux * vy - uy * vx
        assert abs(cross) / max(to_centre, 1) < 3
    if to_centre > 1.5 * RAGE_R:
        assert np.linalg.norm(np.array(path_spells(first, centre)["rage3"]) - np.array(centre)) > 1


def test_a_first_rage_on_the_centre_keeps_every_spell_there():
    assert set(path_spells((1180, 490), (1180, 490)).values()) == {(1180, 490)}
