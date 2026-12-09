"""Colour checks on frames (pure): a button green or grey, open grass to put a piece on.

Template matching is brightness- and mostly colour-shape based; a grey copy of a green button scores 0.7–0.8 on it
(seen: ✓, Save, Set as active). These checks decide the colour itself. Boxes in full-size px (`phone.Box`).
"""

import math

import cv2

import numpy as np

from .layout import BASE_CENTRE, on_playfield
from .phone import SCREEN_W


def is_green(frame, box) -> bool:
    """The button in `box` is the green one (a disabled one is grey with the same shape)."""
    if frame is None:
        return False
    hsv = cv2.cvtColor(box.crop(frame), cv2.COLOR_BGR2HSV)
    return float(((hsv[..., 0] > 35) & (hsv[..., 0] < 85) & (hsv[..., 1] > 100)).mean()) > 0.3


def is_colourful(frame, box) -> bool:
    """A hero's portrait in colour, not greyed (Select Hero, 2026-12-09): 0.60–0.82 of the box saturated for a free
    hero, ≤ 0.08 for a grey one, 0.34 for a grey one on its ticked (green) tile."""
    if frame is None:
        return False
    hsv = cv2.cvtColor(box.crop(frame), cv2.COLOR_BGR2HSV)
    return float((hsv[..., 1] > 90).mean()) > 0.5


def is_yellow(frame, box) -> bool:
    """A toggle that's on (the builder menu's filter and its button): yellow fills 0.68–0.80 of the box, a brown one
    that's off ≤ 0.10 (2026-12-02)."""
    if frame is None:
        return False
    hsv = cv2.cvtColor(box.crop(frame), cv2.COLOR_BGR2HSV)
    lit = (hsv[..., 0] >= 18) & (hsv[..., 0] <= 32) & (hsv[..., 1] > 140) & (hsv[..., 2] > 180)
    return float(lit.mean()) > 0.4


def coin(frame, box) -> str | None:
    """The resource of the coin in `box`: gold (yellow, hue ~25) or elixir (pink, ~147; measured 2026-12-01 on the
    walls' two Upgrades: the coin filled 0.45 of the box, the smaller drop 0.30, neither any of the other's
    colour); None when neither fills a fifth of it."""
    if frame is None:
        return None
    hsv = cv2.cvtColor(box.crop(frame), cv2.COLOR_BGR2HSV)
    lit = (hsv[..., 1] > 100) & (hsv[..., 2] > 140)
    for name, (lo, hi) in (("gold", (15, 35)), ("elixir", (125, 170))):
        if float((lit & (hsv[..., 0] >= lo) & (hsv[..., 0] <= hi)).mean()) > 0.2:
            return name
    return None


def reward(frame, box) -> str | None:
    """A reward's resource by its picture (Storage Full's icon): gold or elixir as `coin`, dark elixir by its
    dark purple bottles (measured 2026-12-03: 0.43 of the box, the elixir popup 0.02); None otherwise."""
    if frame is None:
        return None
    if (r := coin(frame, box)) is not None:
        return r
    hsv = cv2.cvtColor(box.crop(frame), cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    dark = (h >= 110) & (h <= 170) & (s > 40) & (v > 15) & (v < 90)
    return "dark" if float(dark.mean()) > 0.2 else None


# A building's footprint of plain grass (full px): a 3×3 at full zoom-out is ~85 wide. A tile-sized window (44) found
# the gaps between buildings inside the walls first: nothing fitted there (2026-12-01, TH8's Barracks and new pieces)
FOOTPRINT = 120


def grass_spots(frame, step: int = 40, win: int = FOOTPRINT,
                ring: tuple[int, int] = (420, 900)) -> list[tuple[int, int]]:
    """Plain grass for a whole footprint on the playfield (full px), a ring around the base (`ring`: distances from
    the start view's base centre), nearest first: where a piece may go."""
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


def green_tiles(frame, band, min_w: int = 120, min_area: int = 4800) -> list[tuple[int, int]]:
    """Bright green tiles in `band` (the season track's free row: a claimable reward; claimed ones are grey, the
    ones not reached light blue), centres in full px, left to right. A tile's art splits its green: parts whose
    columns overlap (or nearly) are one tile. `min_w`, `min_area` in full px (≈ 200 × 120 tiles seen)."""
    if frame is None:
        return []
    k = frame.shape[1] / SCREEN_W
    bx, by, _, _ = band.scaled(frame.shape[1])
    hsv = cv2.cvtColor(band.crop(frame), cv2.COLOR_BGR2HSV)
    m = ((hsv[..., 0] >= 45) & (hsv[..., 0] <= 75) & (hsv[..., 1] >= 170) & (hsv[..., 2] >= 150)).astype(np.uint8)
    n, _, st, _ = cv2.connectedComponentsWithStats(m)
    parts = sorted([int(st[i, 0]), int(st[i, 1]), int(st[i, 0] + st[i, 2]), int(st[i, 1] + st[i, 3]),
                    int(st[i, 4])] for i in range(1, n) if st[i, 4] >= 1200 * k * k)   # specks: no
    tiles: list[list[int]] = []
    for p in parts:
        if tiles and p[0] <= tiles[-1][2] + 10 * k:
            t = tiles[-1]
            tiles[-1] = [t[0], min(t[1], p[1]), max(t[2], p[2]), max(t[3], p[3]), t[4] + p[4]]
        else:
            tiles.append(p)
    out = []
    for x0, y0, x1, y1, area in tiles:
        if (x1 - x0) / k >= min_w and area / (k * k) >= min_area:
            out.append((round((bx + (x0 + x1) / 2) / k), round((by + (y0 + y1) / 2) / k)))
    return out


def green_buttons(frame, band, min_w: int = 200, min_h: int = 60) -> list[tuple[int, int]]:
    """Green buttons in `band` (the Journey's Claim!: a lighter green than the season's tiles, hue 38–48, its top
    highlight down to saturation 72), centres in full px, left to right. Measured 2026-12-06: each 254 × 80 full px;
    the quests' green flags (~70 × 50) and a dimmed track (an "Unlocked!" over it) give none."""
    if frame is None:
        return []
    k = frame.shape[1] / SCREEN_W
    bx, by, _, _ = band.scaled(frame.shape[1])
    hsv = cv2.cvtColor(band.crop(frame), cv2.COLOR_BGR2HSV)
    m = ((hsv[..., 0] >= 35) & (hsv[..., 0] <= 55) & (hsv[..., 1] >= 100) & (hsv[..., 2] >= 150)).astype(np.uint8)
    n, _, st, _ = cv2.connectedComponentsWithStats(m)
    out = [(round((bx + st[i, 0] + st[i, 2] / 2) / k), round((by + st[i, 1] + st[i, 3] / 2) / k))
           for i in range(1, n) if st[i, 2] / k >= min_w and st[i, 3] / k >= min_h]
    return sorted(out)


def brighter(frame, a, b, by: float = 15) -> bool:
    """`a`'s red channel brighter than `b`'s by `by` on average (the Hero Hall's open tab: R ~120 vs ~83)."""
    if frame is None:
        return False
    return float(a.crop(frame)[..., 2].mean()) > float(b.crop(frame)[..., 2].mean()) + by


def has_badge(frame, box) -> bool:
    """A red count badge in `box` (the Town Hall icon's: achievements to claim). Measured 2026-12-02: 0.17–0.22 of
    the box saturated red with one, 0.0 on 7 village frames without; dimmed behind a window it reads 0 too."""
    if frame is None:
        return False
    hsv = cv2.cvtColor(box.crop(frame), cv2.COLOR_BGR2HSV)
    red = ((hsv[..., 0] < 8) | (hsv[..., 0] > 172)) & (hsv[..., 1] > 150) & (hsv[..., 2] > 150)
    return float(red.mean()) > 0.08


def is_red_text(frame, box) -> bool:
    """Red lettering in `box` (a reward card's "Storage full!")."""
    if frame is None:
        return False
    hsv = cv2.cvtColor(box.crop(frame), cv2.COLOR_BGR2HSV)
    red = ((hsv[..., 0] < 10) | (hsv[..., 0] > 170)) & (hsv[..., 1] > 100) & (hsv[..., 2] > 140)
    return float(red.mean()) > 0.08


def wall_arrows(frame) -> list[tuple[int, int]]:
    """A selected wall's arrows (full px, on the playfield): pale yellow-green blobs ~20 × 14 px beside it, one per
    free direction; dragging one lays a row (measured 2026-12-01: ~160 px in area, the HUD's gem icon the only other
    hit, off the playfield)."""
    if frame is None:
        return []
    k = frame.shape[1] / SCREEN_W
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    m = ((hsv[..., 0] >= 36) & (hsv[..., 0] <= 52) & (hsv[..., 1] >= 60) & (hsv[..., 1] <= 150)
         & (hsv[..., 2] >= 235)).astype(np.uint8)
    n, _, st, cen = cv2.connectedComponentsWithStats(m)
    out = []
    for i in range(1, n):
        w, h, area = st[i, 2] / k, st[i, 3] / k, st[i, 4] / (k * k)
        x, y = round(cen[i][0] / k), round(cen[i][1] / k)
        if 80 <= area <= 400 and 12 <= w <= 36 and 10 <= h <= 32 and on_playfield(x, y):
            out.append((x, y))
    return out


def struck(frame, box) -> bool:
    """A red line across `box` (a sale's struck-through old price in the upgrade window, #117): some row of the box
    is red over a third of its width (seen 0.73–0.80; the button's green and the digits: none)."""
    if frame is None:
        return False
    c = box.crop(frame).astype(int)
    b, g, r = c[..., 0], c[..., 1], c[..., 2]
    red = (r > 140) & (r - g > 60) & (r - b > 60)
    return bool(red.size) and float(red.mean(axis=1).max()) > 0.35


def bar_fill(frame, box) -> float | None:
    """How full a green progress bar is: the share of `box`'s columns that are mostly green (the Treasury's bars,
    their bottom rows under the text; 2026-12-03, 4 bars on 3 frames: up to 2.6 % high, never low: 0.435 for
    0.424, 0.768 for 0.75, 0.996 for 0.97)."""
    if frame is None:
        return None
    hsv = cv2.cvtColor(box.crop(frame), cv2.COLOR_BGR2HSV)
    green = (hsv[..., 0] > 35) & (hsv[..., 0] < 85) & (hsv[..., 1] > 100) & (hsv[..., 2] > 120)
    return float((green.mean(axis=0) > 0.5).mean())
