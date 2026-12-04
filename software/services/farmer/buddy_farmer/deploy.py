"""Where the farming army goes down (#104, deploy v1): pure geometry on a scout or battle frame, no phone.

The map at full zoom-out is a diamond (`layout.DIAMOND`). A raid drops all Dragons along the middle stretch of one
side, just outside it, with jittered points: the side facing the most buildings, read off the frame as the share
of non-grass pixels in the triangle between the side and the map's centre. Rage goes on the base's centre (the
mean of those pixels): where Dragons meet the core and the storages.
"""

import random

import cv2
import numpy as np

from .layout import DIAMOND
from .phone import SCREEN_W

SIDES = {"top_left": (0, 1), "top_right": (1, 2), "bottom_right": (2, 3), "bottom_left": (3, 0)}
STRETCH = (0.375, 0.625)   # the side's middle quarter, a quarter of the base wide
OUT = 24                   # full px outside the side (today's drops: ~25 out, all went in)
# Where a tap isn't a drop, with a margin: loot and resources (top corners), End Battle + Boost Army (Boost spends
# potions or gems: never near it), Next, and the troop bar
HUD = ((0, 0, 420, 320), (1780, 0, 2280, 260), (0, 720, 720, 1080), (1840, 660, 2280, 1080), (0, 860, 2280, 1080))


def _centre() -> np.ndarray:
    return np.mean(np.array(DIAMOND, float), axis=0)


def _in_hud(x: float, y: float) -> bool:
    return any(x0 <= x < x1 and y0 <= y < y1 for x0, y0, x1, y1 in HUD)


def stuff(frame: np.ndarray) -> np.ndarray:
    """Mask (frame px) of what isn't grass inside the diamond: buildings, walls, the base."""
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    grass = (hsv[:, :, 0] >= 28) & (hsv[:, :, 0] <= 58) & (hsv[:, :, 1] >= 70) & (hsv[:, :, 2] >= 90)
    k = frame.shape[1] / SCREEN_W
    inside = np.zeros(frame.shape[:2], np.uint8)
    cv2.fillPoly(inside, [np.array([(x * k, y * k) for x, y in DIAMOND], np.int32)], 1)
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


def drop_points(side: str, n: int, rng: random.Random) -> list[tuple[int, int]]:
    """`n` points (full px) along the side's middle stretch, just outside it, jittered; none on the HUD."""
    a, b = (np.array(DIAMOND[i], float) for i in SIDES[side])
    c = _centre()
    mid = (a + b) / 2
    normal = mid - c
    normal /= np.linalg.norm(normal)
    out = []
    for _ in range(200):
        if len(out) == n:
            break
        t = rng.uniform(*STRETCH)
        p = a + (b - a) * t + normal * (OUT + rng.gauss(0, 6))
        q = (round(p[0]), round(p[1]))
        if not _in_hud(*q):   # rounded first: (615.6, 719.7) passed, its tap (616, 720) sat on End Battle's box
            out.append(q)
    out.sort(key=lambda p: (p[0], p[1]))   # one sweep along the side, like a finger
    if rng.random() < 0.5:
        out.reverse()
    return out


def base_centre(frame: np.ndarray) -> tuple[int, int]:
    """The mean of the non-grass pixels inside the map (full px); the map's centre when there are none."""
    ys, xs = np.nonzero(stuff(frame))
    k = SCREEN_W / frame.shape[1]
    if len(xs) == 0:
        c = _centre()
        return round(c[0]), round(c[1])
    return round(float(xs.mean()) * k), round(float(ys.mean()) * k)
