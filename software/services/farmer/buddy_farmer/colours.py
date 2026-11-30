"""Colour checks on frames (pure): a button green or grey, open grass to put a piece on.

Template matching is brightness- and mostly colour-shape based; a grey copy of a green button scores 0.7–0.8 on it
(seen: ✓, Save, Set as active). These checks decide the colour itself. Boxes in full-size px (`phone.Box`).
"""

import math

import cv2

from .layout import BASE_CENTRE, on_playfield
from .phone import SCREEN_W


def is_green(frame, box) -> bool:
    """The button in `box` is the green one (a disabled one is grey with the same shape)."""
    if frame is None:
        return False
    hsv = cv2.cvtColor(box.crop(frame), cv2.COLOR_BGR2HSV)
    return float(((hsv[..., 0] > 35) & (hsv[..., 0] < 85) & (hsv[..., 1] > 100)).mean()) > 0.3


def grass_spots(frame, step: int = 40, win: int = 44, ring: tuple[int, int] = (420, 900)) -> list[tuple[int, int]]:
    """Plain grass on the playfield (full px), a ring around the base, nearest first: where a piece may go."""
    k = frame.shape[1] / SCREEN_W
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    g = (hsv[..., 0] > 30) & (hsv[..., 0] < 50) & (hsv[..., 1] > 90) & (hsv[..., 2] > 140)
    out = []
    for y in range(40, 1040, step):
        for x in range(280, 2020, step):
            d = math.hypot(x - BASE_CENTRE[0], (y - BASE_CENTRE[1]) * 1.6)   # the map's diamond is flat
            if not (ring[0] <= d <= ring[1]) or not on_playfield(x, y):
                continue
            x0, y0, w = int((x - win / 2) * k), int((y - win / 2) * k), max(1, int(win * k))
            cell = g[max(0, y0):y0 + w, max(0, x0):x0 + w]
            if cell.size and cell.mean() > 0.97:
                out.append((d, x, y))
    return [(x, y) for _, x, y in sorted(out)]
