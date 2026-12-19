"""The game's numbers as text (#103): its own font's glyphs as templates, no OCR engine.

The HUD's numbers are white with a dark outline. A region → a mask of near-white pixels → connected components →
each component's grey levels (its box, darkest channel), scaled to a fixed cell, compared with every learned glyph
(mean absolute difference). A component near no glyph, or as near to two characters, → `None`: the caller reads
again or holds. Callers act only on two equal reads. Grey beat the bare mask on real frames (2026-11-30: the
nearest other character 0.054 away at worst vs 0.034).

Glyphs are learned from a region showing a known text (`learn`, `--cmd glyphs <number> <text>`) and kept on the
host as small PNG masks, several per character.
"""

import re
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .phone import Box

CELL = (12, 16)          # glyph cell w × h
WHITE = 170              # a text pixel: every channel above this
GREY_FLOOR = 90          # grey levels below this are 0 in a cell (the outline, the bar)
MAX_DIST = 0.16          # a glyph further than this from every known one is unreadable (seen: ≤ 0.13)
MIN_MARGIN = 0.03        # … and the nearest other character must be this much further
MIN_H_FRAC = 0.65        # a component lower than this × the tallest one is noise (a coin's rim, a spark)
WIDE = 1.2               # a blob wider than this × its height is digits that touch (one digit: ≤ 0.95)
DIGIT_W = 0.85           # a digit's width ÷ its height, for how many a wide blob holds
NUMBER_GAP = 1.5         # a gap wider than this × the height ends a coloured number (thousands space: ~0.5)
RIGHT_END = 0.85         # a right-aligned number (the HUD's) ends past this × its box (seen: 0.94–0.96)
GROUP_GAP = 0.3          # … and one wider than this splits its groups (measured ×height: in a group ≤ 0.18, between ≥ 0.42)


@dataclass
class Glyph:
    char: str
    mask: np.ndarray     # CELL, float32 0..1


def components(region: np.ndarray, coloured: bool = False,
               white: int = WHITE) -> list[tuple[int, int, int, int, np.ndarray]]:
    """Text-like blobs left to right: (x, y, w, h, cell) in region px, the cell already scaled. Blobs touching the
    left or right edge are cut-off neighbours (an icon, the bar's end): dropped. `coloured`: white or yellow text
    (a 2x loot event's digits, 2026-12-01): min of red and green, and blobs touching the top or bottom edge are
    dropped too (the event's icon right of the number, a cupcake, spans the box; digits
    never touch it). `white`: a text pixel's floor (the Journey's light grey times: 140)."""
    grey = region[..., 1:].min(axis=2) if coloured else region.min(axis=2)
    mask = (grey > white).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    blobs = []
    for i in range(1, n):
        x, y, w, h, area = (int(v) for v in stats[i])
        if area < 6 or x == 0 or x + w >= mask.shape[1]:
            continue
        if coloured and (y == 0 or y + h >= mask.shape[0]):
            continue
        for sx, sw in _split(labels[y:y + h, x:x + w] == i, w, h):
            g = np.clip((grey[y:y + h, x + sx:x + sx + sw].astype(np.float32) - GREY_FLOOR) / (255 - GREY_FLOOR),
                        0, 1)
            blobs.append((x + sx, y, sw, h, cv2.resize(g, CELL, interpolation=cv2.INTER_AREA)))
    if not blobs:
        return []
    tallest = max(b[3] for b in blobs)
    out = sorted((b for b in blobs if b[3] >= MIN_H_FRAC * tallest), key=lambda b: b[0])
    if coloured:   # the number ends at the first wide gap: what follows the cupcake ("2x") isn't part of it
        for i in range(1, len(out)):
            if out[i][0] - (out[i - 1][0] + out[i - 1][2]) > NUMBER_GAP * tallest:
                return out[:i]
    return out


def _grouped(blobs: list) -> bool:
    """The game groups digits by three ("1 367 362"): 1–3 in the first group, exactly 3 in every later one. On a
    coloured number this catches snow seen through the band as an extra "1" in a gap (one group too long) and a last
    digit lost with the cupcake it touches (a short group), 2026-12-01."""
    h = max(b[3] for b in blobs)
    sizes = [1]
    for a, b in zip(blobs, blobs[1:]):
        if b[0] - (a[0] + a[2]) > GROUP_GAP * h:
            sizes.append(1)
        else:
            sizes[-1] += 1
    return 1 <= sizes[0] <= 3 and all(s == 3 for s in sizes[1:])


def _split(own: np.ndarray, w: int, h: int) -> list[tuple[int, int]]:
    """(x, w) parts of a blob: itself, or for touching digits (seen: "02" of our gold in the scout view, one 19 px
    blob) cut at the thinnest column near each expected boundary. A wrong cut reads as no glyph: None, no guess."""
    if w <= WIDE * h:
        return [(0, w)]
    k = max(2, round(w / (DIGIT_W * h)))
    cols = own.sum(axis=0)
    cuts = [0]
    for j in range(1, k):
        c = round(j * w / k)
        lo, hi = max(cuts[-1] + 2, c - w // (4 * k)), min(w - 2, c + w // (4 * k) + 1)
        if lo >= hi:
            return [(0, w)]
        cuts.append(lo + int(np.argmin(cols[lo:hi])))
    cuts.append(w)
    parts = []
    thin = max(1, int(0.15 * h))
    for a, b in zip(cuts, cuts[1:]):
        used = np.nonzero(cols[a:b] > thin)[0]   # the joint's thin columns aren't part of either digit
        if len(used):
            parts.append((a + int(used[0]), int(used[-1] - used[0] + 1)))
    return parts


class Reader:
    def __init__(self, directory: Path, fallback: Path | None = None, white: int = WHITE):
        """`fallback`: another font's glyphs, used only for characters `directory` has none of (the upgrade
        window's time: its own digits where learned, the HUD's for the rest, #117). `white`: see `components`."""
        self.dir, self.fallback, self.white = directory, fallback, white
        self.glyphs: list[Glyph] = []
        self.load()

    def load(self) -> None:
        self.glyphs = _glyphs(self.dir)
        own = {g.char for g in self.glyphs}
        if self.fallback is not None:
            self.glyphs += [g for g in _glyphs(self.fallback) if g.char not in own]

    def read(self, frame: np.ndarray, box: Box, coloured: bool = False, right: bool = False) -> str | None:
        """The text in `box` (digits and '/'), or None when a blob is unreadable or there is none. `coloured`: see
        `components` (never on a yellow bar: the HUD's gold would be one blob). `right`: the text ends at the box's
        right (the HUD's numbers): one that stops short lost its end (12-08: our 1,7xx,xxx gold read "1" twice, no
        raid for 6 min under the 30k floor) → None."""
        if not self.glyphs:
            return None
        region = box.crop(frame)
        blobs = components(region, coloured, self.white)
        if not blobs:
            return None
        if right and blobs[-1][0] + blobs[-1][2] < RIGHT_END * region.shape[1]:
            return None
        if coloured and not _grouped(blobs):
            return None
        out = []
        for _, _, _, _, c in blobs:
            char = self._char(c)
            if char is None:
                return None
            out.append(char)
        return "".join(out)

    def _char(self, c: np.ndarray) -> str | None:
        """The nearest glyph's character; None when too far or another character is about as near."""
        dists = sorted((float(np.abs(c - g.mask).mean()), g.char) for g in self.glyphs)
        dist, char = dists[0]
        other = next((d for d, ch in dists if ch != char), 1.0)
        return None if dist > MAX_DIST or other - dist < MIN_MARGIN else char

    def read_amount(self, frame: np.ndarray, box: Box) -> int | None:
        """"<n>x <name>" (Storage Full's line, 2026-12-03): the digits before the first 'x', the name after it never
        read; None unless every blob before it reads as a digit and the 'x' follows."""
        if not self.glyphs:
            return None
        digits = ""
        for _, _, _, _, c in components(box.crop(frame), white=self.white):
            char = self._char(c)
            if char == "x" and digits:
                return int(digits)
            if char is None or not char.isdigit():
                return None
            digits += char
        return None

    def read_int(self, frame: np.ndarray, box: Box, coloured: bool = False, right: bool = False) -> int | None:
        text = self.read(frame, box, coloured, right)
        return int(text) if text and text.isdigit() else None

    def read_ratio(self, frame: np.ndarray, box: Box) -> tuple[int, int] | None:
        """"free/total" (builders) → (free, total)."""
        text = self.read(frame, box)
        if not text or text.count("/") != 1:
            return None
        a, b = text.split("/")
        return (int(a), int(b)) if a.isdigit() and b.isdigit() else None

    def learn(self, frame: np.ndarray, box: Box, text: str) -> int:
        """Saves every blob in `box` as a glyph of `text`'s characters in order (spaces in `text` ignored), unless
        a glyph of that character already looks the same. Returns how many were saved; raises if the blob count
        doesn't match the text."""
        chars = [c for c in text if not c.isspace()]
        blobs = components(box.crop(frame), white=self.white)
        if len(blobs) != len(chars):
            raise ValueError(f"{len(blobs)} blobs in the box, {len(chars)} characters in {text!r}")
        self.dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        saved = 0
        for ch, (_, _, _, _, c) in zip(chars, blobs):
            if any(g.char == ch and float(np.abs(c - g.mask).mean()) < 0.03 for g in self.glyphs):
                continue   # already known as good as this
            stem = _encode_char(ch)
            n = len(list(self.dir.glob(f"{stem}_*.png")))
            cv2.imwrite(str(self.dir / f"{stem}_{n}.png"), (c * 255).round().astype(np.uint8))
            self.glyphs.append(Glyph(ch, c))
            saved += 1
        return saved


# Numbers in another font than the HUD's: their glyph dir beside `glyphs/`, whether the HUD's fill in the characters
# it lacks, and a text pixel's floor. The upgrade window's time (#117); Ranked's attack count (#135: pale yellow,
# blue channel ~155, so a lower floor; the HUD's fill in digits not seen yet, the '/' is its own)
FONTS: dict[str, tuple[str, bool, int]] = {
    "window_time": ("glyphs-time", True, WHITE),
    "ranked_attacks": ("glyphs-ranked", True, 140),
    "run_time": ("glyphs-run", False, WHITE),   # the builder menu's running rows (#143): smaller than the window's
}


def reader_for(hud: Path, number: str) -> Reader:
    """The reader for `number`: the HUD's glyphs (`hud`, the `glyphs/` dir) or its own font's (`FONTS`)."""
    if number not in FONTS:
        return Reader(hud)
    name, fallback, white = FONTS[number]
    return Reader(hud.with_name(name), fallback=hud if fallback else None, white=white)


def _glyphs(directory: Path) -> list[Glyph]:
    out = []
    for p in sorted(directory.glob("*.png")) if directory.is_dir() else []:
        char = _decode_char(p.stem.rsplit("_", 1)[0])
        img = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
        if img is not None and img.shape == (CELL[1], CELL[0]):
            out.append(Glyph(char, img.astype(np.float32) / 255))
    return out


_DURATION = re.compile(r"(?:(\d+)d)?(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?")


def duration(text: str | None) -> int | None:
    """"12H", "1d", "1H30M", "30S" (the upgrade window's time, read without spaces) → seconds; None if it isn't
    one. The reader splits a wide M into two blobs, each learned as M: "MM" is one."""
    if not text:
        return None
    t = re.sub(r"([a-z])\1+", r"\1", text.lower())
    m = _DURATION.fullmatch(t)
    if m is None or not any(m.groups()):
        return None
    d, h, mi, sec = (int(g) if g else 0 for g in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + sec


def _encode_char(ch: str) -> str:
    return "slash" if ch == "/" else ch


def _decode_char(stem: str) -> str:
    return "/" if stem == "slash" else stem
