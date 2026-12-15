"""Where the farming army goes down (#104, deploy v1): pure geometry on a scout or battle frame, no phone.

The map at full zoom-out is a diamond (`layout.DIAMOND`). A raid drops all Dragons along the middle stretch of one
side, just outside it, with jittered points: the side facing the most buildings, read off the frame as the share
of non-grass pixels in the triangle between the side and the map's centre. The first Rage goes where the Dragons
meet the base: on the line from the drops to the base's centre (the mean of those pixels), a bit past the base's
edge, so it catches all of them on their way in (Dev, 2026-12-04: on the centre most Dragons missed it). The later
Rages and the Poison go further along that line, but short of the centre (Dev, 2026-12-09: on the centre they were
mostly wasted, the Dragons work the drop side's half of the base): `path_spells`.
"""

import random

import cv2
import numpy as np

from .layout import DIAMOND
from .phone import SCREEN_W

SIDES = {"top_left": (0, 1), "top_right": (1, 2), "bottom_right": (2, 3), "bottom_left": (3, 0)}
STRETCH = (0.375, 0.625)   # the side's middle quarter, a quarter of the base wide
OUT = 24                   # full px outside the side (today's drops: ~25 out, all went in)
TILE = 20                  # full px per tile across a side (22 tiles from a side to the map's centre: 446 px)
EDGE = 0.5                 # non-grass share of a ~2.5-tile box that is the base, two steps in a row (a tree: one)
IN = 2 * TILE              # the first Rage this far past the edge: its 5-tile radius takes Dragons hitting the edge
                           # from their 2.5-tile range and still holds them 3 tiles in
RAGE_R = 5 * TILE          # Rage's radius (5 tiles)
WIDE = (0.2, 0.8)          # the stretch when the middle quarter has too few clear points
# a drop this far from anything but grass: the game's red zone reaches about a tile around each building (12-10
# 18:33: a building on the diamond's edge, right on the drop line, took 5 of 10 Dragons: "You cannot deploy troops
# on the red area!"); looked for this far past the diamond too, where such a building sticks out
CLEAR = 2 * TILE
REACH = OUT + 16
# the later spells this far past the first Rage, towards the centre (never past it): the second Rage and the Poison
# one radius on (next to the first, barely overlapping), the third half a radius further
LATER = {"rage2": RAGE_R, "poison": RAGE_R, "rage3": 1.5 * RAGE_R}   # past the first Rage; rage4 on: +0.5 R each
DRAGON_SPEED = 2.0         # tiles/s ⚠️ (data Speed 200, 100 units a tile; not timed in the game)
# Where a tap isn't a drop, with a margin: loot and resources (top corners), End Battle + Boost Army (Boost spends
# potions or gems: never near it), Next, and the troop bar. Next takes touches well left of its picture (drawn from
# x 1894): 12-05 a drop at (1813, 695) searched on (550 gold, the rest fell on clouds); 1807 had gone in (12-04)
HUD = ((0, 0, 420, 320), (1780, 0, 2280, 260), (0, 720, 720, 1080), (1700, 600, 2280, 1080), (0, 860, 2280, 1080))


def _centre() -> np.ndarray:
    return np.mean(np.array(DIAMOND, float), axis=0)


def in_hud(x: float, y: float) -> bool:
    return any(x0 <= x < x1 and y0 <= y < y1 for x0, y0, x1, y1 in HUD)


def stuff(frame: np.ndarray, grow: float = 0) -> np.ndarray:
    """Mask (frame px) of what isn't grass inside the diamond (grown by `grow` full px): buildings, walls, the
    base."""
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    grass = (hsv[:, :, 0] >= 28) & (hsv[:, :, 0] <= 58) & (hsv[:, :, 1] >= 70) & (hsv[:, :, 2] >= 90)
    k = frame.shape[1] / SCREEN_W
    inside = np.zeros(frame.shape[:2], np.uint8)
    cv2.fillPoly(inside, [np.array([(x * k, y * k) for x, y in DIAMOND], np.int32)], 1)
    if grow:
        r = max(1, round(grow * k))
        inside = cv2.dilate(inside, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
    for x0, y0, x1, y1 in HUD:
        inside[int(y0 * k):int(y1 * k), int(x0 * k):int(x1 * k)] = 0
    return (~grass) & inside.astype(bool)


def busy_side(frame: np.ndarray) -> str:
    """The side whose triangle (side + map centre) holds the largest share of non-grass pixels."""
    mask = stuff(frame)
    k = frame.shape[1] / SCREEN_W
    c = _centre()
    best, best_share = "top_left", -1.0
    for name, (a, b) in SIDES.items():
        tri = np.zeros(mask.shape, np.uint8)
        cv2.fillPoly(tri, [np.array([np.array(DIAMOND[a]) * k, np.array(DIAMOND[b]) * k, c * k], np.int32)], 1)
        area = int(tri.sum())
        share = float(mask[tri.astype(bool)].sum()) / area if area else 0.0
        if share > best_share:
            best, best_share = name, share
    return best


def drop_points(side: str, n: int, rng: random.Random, frame: np.ndarray | None = None,
                out: float = OUT) -> list[tuple[int, int]]:
    """`n` points (full px) along the side's middle stretch, `out` px outside it, jittered; none on the HUD. With
    `frame`: only points `CLEAR` of anything but grass (the red zone), the stretch widened when the middle has too
    few, then any point rather than none."""
    a, b = (np.array(DIAMOND[i], float) for i in SIDES[side])
    c = _centre()
    mid = (a + b) / 2
    normal = mid - c
    normal /= np.linalg.norm(normal)
    blocked = _blocked(frame) if frame is not None else None
    k = frame.shape[1] / SCREEN_W if frame is not None else 1.0
    out_pts: list[tuple[int, int]] = []
    for stretch, check in ((STRETCH, True), (WIDE, True), (STRETCH, False)):
        if blocked is None and check:
            continue
        for _ in range(200):
            if len(out_pts) == n:
                break
            t = rng.uniform(*stretch)
            p = a + (b - a) * t + normal * (out + rng.gauss(0, 6))
            q = (round(p[0]), round(p[1]))
            if in_hud(*q):   # rounded first: (615.6, 719.7) passed, its tap (616, 720) sat on End Battle's box
                continue
            if check:
                fx, fy = int(q[0] * k), int(q[1] * k)
                if not (0 <= fy < blocked.shape[0] and 0 <= fx < blocked.shape[1]) or blocked[fy, fx]:
                    continue
            out_pts.append(q)
    out_pts.sort(key=lambda p: (p[0], p[1]))   # one sweep along the side, like a finger
    if rng.random() < 0.5:
        out_pts.reverse()
    return out_pts


def _blocked(frame: np.ndarray) -> np.ndarray:
    """Mask (frame px): within `CLEAR` of anything but grass inside the diamond grown by `REACH`."""
    k = frame.shape[1] / SCREEN_W
    mask = stuff(frame, grow=REACH).astype(np.uint8)
    # the grass's thin tile lines around building plots read as stuff: opened away (a building is a blob)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    r = max(1, round(CLEAR * k))
    return cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0


def base_centre(frame: np.ndarray) -> tuple[int, int]:
    """The mean of the non-grass pixels inside the map (full px); the map's centre when there are none."""
    ys, xs = np.nonzero(stuff(frame))
    k = SCREEN_W / frame.shape[1]
    if len(xs) == 0:
        c = _centre()
        return round(c[0]), round(c[1])
    return round(float(xs.mean()) * k), round(float(ys.mean()) * k)


def side_rage(frame: np.ndarray, side: str, centre: tuple[int, int]) -> tuple[tuple[int, int], float]:
    """Where the first Rage goes (full px) and the seconds until the Dragons reach the edge: from the drops' middle towards
    `centre`, the first two steps (a tile each) whose box is mostly non-grass are the base's edge; `IN` past it, never
    past the centre. No edge: halfway. Off the HUD: moved further in."""
    mask = stuff(frame)
    k = frame.shape[1] / SCREEN_W
    a, b = (np.array(DIAMOND[i], float) for i in SIDES[side])
    mid = (a + b) / 2
    start = mid + (mid - _centre()) / np.linalg.norm(mid - _centre()) * OUT   # where the drops are
    d = np.array(centre, float) - start
    span = float(np.linalg.norm(d))
    if span < 1:
        return (round(start[0]), round(start[1])), 0.0
    u = d / span
    r = max(1, round(1.25 * TILE * k))
    edge, run = None, 0
    for t in np.arange(0, span, TILE):
        x, y = ((start + u * t) * k).astype(int)
        box = mask[max(0, y - r):y + r, max(0, x - r):x + r]
        run = run + 1 if box.size and box.mean() >= EDGE else 0
        if run == 2:
            edge = t - TILE
            break
    if edge is None:
        edge = span / 2 - IN
    t = min(span, edge + IN)
    p = start + u * t
    while in_hud(round(p[0]), round(p[1])) and t < span:
        t += TILE / 2
        p = start + u * t
    fly = max(0.0, edge / TILE - 2.5) / DRAGON_SPEED   # they stop at their 2.5-tile range from the edge
    return (round(p[0]), round(p[1])), fly


def path_spells(first: tuple[int, int], centre: tuple[int, int], rages: int = 3) -> dict[str, tuple[int, int]]:
    """The later spells (full px, `LATER`'s keys and "rage4" … "rage<rages>" another half radius on each): on the line
    from the first Rage to `centre`, `LATER` past the first Rage, never past the centre; off the HUD (pulled back
    towards the first Rage, which is off it)."""
    a, c = np.array(first, float), np.array(centre, float)
    d = c - a
    span = float(np.linalg.norm(d))
    out = {}
    dists = {**LATER, **{f"rage{i}": (1.5 + 0.5 * (i - 3)) * RAGE_R for i in range(4, rages + 1)}}
    for name, dist in dists.items():
        t = min(dist, span)
        p = a + d / span * t if span >= 1 else a
        while in_hud(round(p[0]), round(p[1])) and t > 0:
            t = max(0.0, t - TILE / 2)
            p = a + d / span * t
        out[name] = (round(p[0]), round(p[1]))
    return out
