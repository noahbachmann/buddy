"""Synthetic frames for the screen model's tests: each mark is a seeded noise patch at its layout box (stand-ins
for the real templates, which stay on the host), digits drawn in an OpenCV font with a dark outline."""

import zlib

import cv2
import numpy as np

from buddy_farmer.layout import MARKS, NUMBERS
from buddy_farmer.phone import Box

W, H = 1140, 540   # the stream's frame size


def patch(name: str, w: int, h: int) -> np.ndarray:
    rng = np.random.default_rng(zlib.crc32(name.encode()))
    small = rng.integers(40, 220, size=(max(2, h // 4), max(2, w // 4), 3), dtype=np.uint8)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_NEAREST)


def frame(marks: list[str] = (), numbers: dict[str, str] | None = None, at: dict[str, Box] | None = None,
          seed: int = 0, advance: int = 13) -> np.ndarray:
    """A frame with the given marks drawn at their boxes (or at `at[name]`) and numbers in their boxes."""
    rng = np.random.default_rng(seed)
    img = np.full((H, W, 3), 90, np.uint8)
    img += rng.integers(0, 12, size=img.shape, dtype=np.uint8)   # some texture, like grass
    for name in marks:   # "mark#2": a second copy of a mark, at `at["mark#2"]`
        base = name.split("#")[0]
        box = (at or {}).get(name, MARKS[base].box)
        x, y, w, h = box.scaled(W)
        img[y:y + h, x:x + w] = patch(base, w, h)
    for name, text in (numbers or {}).items():
        draw_number(img, NUMBERS[name], text, advance, right=name in RIGHT)
    return img


RIGHT = {"gold", "elixir", "dark", "gems"}   # the HUD's numbers end at their icon


def draw_number(img: np.ndarray, box: Box, text: str, advance: int = 13, colour=(255, 255, 255),
                space: int | None = None, right: bool = False) -> None:
    """`colour` BGR (the 2x offers' yellow: (40, 230, 250)); `space`: a space's advance (default: a glyph's);
    `right`: the text ends at the box's right like the HUD's (one too long for the box still starts at its left)."""
    x, y, w, h = box.scaled(img.shape[1])
    img[y:y + h, x:x + w] = (40, 40, 40)
    cx = max(x + 3, x + w - 3 - advance * len(text)) if right else x + 3
    for ch in text:   # one glyph at a time, a fixed advance: 13 px, no two touch; less, they do
        org = (cx, y + h - 4)
        cv2.putText(img, ch, org, cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 4, cv2.LINE_8)
        cv2.putText(img, ch, org, cv2.FONT_HERSHEY_SIMPLEX, 0.5, colour, 2, cv2.LINE_8)
        cx += space if ch == " " and space is not None else advance
