"""The marks' pixels: cut once from a real frame at their `layout.MARKS` box, stored on the host, matched per frame.

`templates/<name>.png` holds the crop at the width of the frame it came from (`frame_w` in `templates/index.json`):
a frame of another width (the 2280 px screencap vs the 1140 px stream) is matched with the template rescaled, and
a mark with `scales` (shown at other zooms) at each of them too.
OpenCV's normalised correlation (TM_CCOEFF_NORMED) on colour: the game's buttons are told apart by colour too.
The correlation ignores brightness, so a dimmed screen behind a popup matches as well as the live one (0.96 seen):
a match whose mean brightness is off by more than its mark's `dim` counts half.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .layout import MARKS, Mark
from .phone import SCREEN_W, Box

@dataclass
class Hit:
    score: float
    box: Box          # where it matched, full-size screen px
    scale: float = 1.0   # the mark's zoom it matched at (`Mark.scales`)


class Templates:
    def __init__(self, directory: Path, marks: dict[str, Mark] = MARKS):
        self.dir = directory
        self.marks = marks
        self._images: dict[str, tuple[np.ndarray, int]] = {}   # name → (crop, frame_w)
        self.load()

    def load(self) -> None:
        self._images.clear()
        try:
            index = json.loads((self.dir / "index.json").read_text())
        except (OSError, ValueError):
            index = {}
        for name, meta in index.items():
            img = cv2.imread(str(self.dir / f"{name}.png"), cv2.IMREAD_COLOR)
            if img is not None and name in self.marks:
                self._images[name] = (img, int(meta["frame_w"]))

    def known(self) -> set[str]:
        return set(self._images)

    def missing(self) -> list[str]:
        return sorted(set(self.marks) - set(self._images))

    def cut(self, name: str, frame: np.ndarray, box: Box | None = None) -> np.ndarray:
        """Saves the mark's box (or `box`: a row name wherever it sits) from `frame` as its template (replacing an
        older one)."""
        crop = (box or self.marks[name].box).crop(frame)
        self.dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        cv2.imwrite(str(self.dir / f"{name}.png"), crop)
        try:
            index = json.loads((self.dir / "index.json").read_text())
        except (OSError, ValueError):
            index = {}
        index[name] = {"frame_w": int(frame.shape[1])}
        (self.dir / "index.json").write_text(json.dumps(index, indent=1, sort_keys=True))
        self._images[name] = (crop, int(frame.shape[1]))
        return crop

    def match(self, name: str, frame: np.ndarray) -> Hit | None:
        """Best match inside the mark's search area, over its scales; None without a template. Score in −1..1."""
        if name not in self._images:
            return None
        best = None
        for scale in self.marks[name].scales:
            hit = self._match(name, frame, scale)
            if hit is not None and (best is None or hit.score > best.score):
                best = hit
        return best

    def _match(self, name: str, frame: np.ndarray, scale: float) -> Hit | None:
        tpl = self._sized(name, frame.shape[1], scale)
        fw = frame.shape[1]
        mark = self.marks[name]
        area = mark.area()
        if mark.column:   # left-aligned text: only at the column's left edge, so "Bomb" never matches "Air Bomb"
            area = Box(area.x, area.y, round(tpl.shape[1] * SCREEN_W / fw) + 2 * mark.margin, area.h)
        ax, ay, _, _ = area.scaled(fw)
        region = area.crop(frame)
        if region.shape[0] < tpl.shape[0] or region.shape[1] < tpl.shape[1]:
            return None
        res = cv2.matchTemplate(region, tpl, cv2.TM_CCOEFF_NORMED)
        _, score, _, (mx, my) = cv2.minMaxLoc(res)
        patch = region[my:my + tpl.shape[0], mx:mx + tpl.shape[1]]
        ratio = (float(patch.mean()) + 1) / (float(tpl.mean()) + 1)
        if abs(ratio - 1) > mark.dim:
            score /= 2
        k = SCREEN_W / fw   # back to full-size px
        return Hit(float(score), Box(round((ax + mx) * k), round((ay + my) * k),
                                     round(tpl.shape[1] * k), round(tpl.shape[0] * k)), scale)

    def _sized(self, name: str, fw: int, scale: float = 1.0) -> np.ndarray:
        """The template for a frame `fw` px wide at the mark's zoom `scale`."""
        tpl, tpl_w = self._images[name]
        f = fw / tpl_w * scale
        if f == 1:
            return tpl
        return cv2.resize(tpl, (max(1, round(tpl.shape[1] * f)), max(1, round(tpl.shape[0] * f))),
                          interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_LINEAR)

    def find_all(self, name: str, frame: np.ndarray, limit: int = 40) -> list[Hit]:
        """Every place in the search area where the mark matches above its threshold (obstacles: many of one
        kind), best first; matches overlapping a better one by more than half its size are dropped."""
        if name not in self._images:
            return []
        fw = frame.shape[1]
        tpl = self._sized(name, fw)   # 1× only: many of a kind at one zoom (obstacles, rows)
        mark = self.marks[name]
        area = mark.area()
        if mark.column:
            area = Box(area.x, area.y, round(tpl.shape[1] * SCREEN_W / fw) + 2 * mark.margin, area.h)
        ax, ay, _, _ = area.scaled(fw)
        region = area.crop(frame)
        th, tw = tpl.shape[:2]
        if region.shape[0] < th or region.shape[1] < tw:
            return []
        res = cv2.matchTemplate(region, tpl, cv2.TM_CCOEFF_NORMED)
        ys, xs = np.nonzero(res >= mark.threshold)
        order = np.argsort(-res[ys, xs])
        k = SCREEN_W / fw
        out: list[Hit] = []
        taken: list[tuple[int, int]] = []
        for i in order:
            x, y = int(xs[i]), int(ys[i])
            if any(abs(x - tx) < tw / 2 and abs(y - ty) < th / 2 for tx, ty in taken):
                continue
            patch = region[y:y + th, x:x + tw]
            ratio = (float(patch.mean()) + 1) / (float(tpl.mean()) + 1)
            if abs(ratio - 1) > mark.dim:
                continue   # a dimmed copy (a popup over the village)
            taken.append((x, y))
            out.append(Hit(float(res[y, x]), Box(round((ax + x) * k), round((ay + y) * k), round(tw * k),
                                                 round(th * k))))
            if len(out) >= limit:
                break
        return out

    def found(self, name: str, frame: np.ndarray) -> Hit | None:
        """The match if it clears the mark's threshold."""
        hit = self.match(name, frame)
        return hit if hit is not None and hit.score >= self.marks[name].threshold else None
