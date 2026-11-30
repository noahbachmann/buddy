"""How a person touches and waits (#103): every tap, swipe, pinch and pause is drawn, none is exact.

- Tap points: a 2-D Gaussian around the element's centre (σ = a sixth of the safe box), redrawn outside the safe
  box, never the same point twice in a row on one element. Hold time, pressure and contact size drawn per tap.
- Delays: log-normal per kind of action, times the session's tempo; now and then a long "thinking" pause.
- Tempo: drawn per session (some sessions brisk, some slow) and drifting a little with every action.
- Swipes: a quadratic Bézier with a random bend, eased speed with noise, ~60 Hz samples, pressure varying.
- Pinch: two fingers that don't move in perfect symmetry.

Pure: a seeded `random.Random` in, gestures (`touch.Frame` lists) and seconds out. `detour_due` says when to look
at something harmless; what to look at is the session's business.
"""

import math
import random
from dataclasses import dataclass

from .phone import Box
from .touch import Contact, Frame

# Median seconds and spread (σ of ln) per kind of wait. "read": looking at a new screen before acting; "tap": between
# two taps on one screen; "result": waiting for an answer the game shows quickly; "idle": doing nothing in the village;
# "offer": a scouted base's loot read before Next or End.
DELAYS: dict[str, tuple[float, float]] = {
    "tap": (0.55, 0.35),
    "read": (1.3, 0.45),
    "result": (0.9, 0.3),
    "idle": (25.0, 0.8),
    "offer": (2.2, 0.45),   # looking at a scouted base's loot before Next (the game starts the battle at 30 s)
}
THINK_P = 0.04             # chance a wait becomes a "thinking" pause
THINK = (6.0, 0.6)         # its median seconds and spread
SAMPLE_MS = 16             # a gesture's frame interval (~60 Hz, like a panel)


@dataclass
class Tempo:
    """The session's pace: < 1 brisk, > 1 slow. Drifts a little with every action, pulled back to `base`."""
    base: float = 1.0
    level: float = 1.0
    drift: float = 0.04

    @classmethod
    def draw(cls, rng: random.Random) -> "Tempo":
        base = math.exp(rng.gauss(0, 0.2))
        return cls(base, base)

    def step(self, rng: random.Random) -> float:
        ln = 0.9 * math.log(self.level) + 0.1 * math.log(self.base) + rng.gauss(0, self.drift)
        self.level = min(2.0, max(0.5, math.exp(ln)))
        return self.level


class Human:
    def __init__(self, rng: random.Random, tempo: Tempo | None = None):
        self.rng = rng
        self.tempo = tempo or Tempo.draw(rng)
        self._last: dict[Box, tuple[int, int]] = {}

    # --- where ---

    def point(self, box: Box, safe: float = 0.15) -> tuple[int, int]:
        """A point in `box` shrunk by `safe` on each side: Gaussian around the centre, never the last one again."""
        inner = box.inset(safe)
        cx, cy = inner.x + inner.w / 2, inner.y + inner.h / 2
        for _ in range(50):
            x = round(self.rng.gauss(cx, max(inner.w / 6, 0.5)))
            y = round(self.rng.gauss(cy, max(inner.h / 6, 0.5)))
            if inner.x <= x < inner.x + max(inner.w, 1) and inner.y <= y < inner.y + max(inner.h, 1) \
                    and self._last.get(box) != (x, y):
                break
        else:   # a 1 px box: its only point
            x, y = round(cx), round(cy)
        self._last[box] = (x, y)
        return x, y

    # --- when ---

    def delay(self, kind: str) -> float:
        median, sigma = DELAYS[kind]
        s = math.exp(self.rng.gauss(math.log(median), sigma)) * self.tempo.step(self.rng)
        if kind != "idle" and self.rng.random() < THINK_P:
            s += math.exp(self.rng.gauss(math.log(THINK[0]), THINK[1]))
        return s

    def detour_due(self, p: float = 0.08) -> bool:
        """Whether to look at something harmless now (a building, the army): about one in `1/p` idle moments."""
        return self.rng.random() < p

    # --- gestures ---

    def _press(self) -> tuple[float, float]:
        """(pressure, contact size), 0..1 of the panel's range: a fingertip, varying per touch."""
        return min(0.5, max(0.08, self.rng.gauss(0.22, 0.05))), min(0.12, max(0.02, self.rng.gauss(0.05, 0.012)))

    def tap(self, box: Box) -> tuple[list[Frame], tuple[int, int]]:
        """Down, a tiny wobble, up: 45–140 ms held."""
        x, y = self.point(box)
        p, m = self._press()
        hold = min(140, max(45, round(self.rng.lognormvariate(math.log(75), 0.25))))
        frames: list[Frame] = [(hold // 2, {0: Contact(x, y, p * 0.8, m)})]
        wx, wy = x + self.rng.choice((-1, 0, 0, 1)), y + self.rng.choice((-1, 0, 0, 1))
        frames.append((hold - hold // 2, {0: Contact(wx, wy, p, m * 1.1)}))
        frames.append((0, {}))
        return frames, (x, y)

    def path(self, start: tuple[float, float], end: tuple[float, float], ms: float,
             finger: int = 0, hold_end_ms: int = 0) -> list[Frame]:
        """A curved stroke from `start` to `end` in about `ms`: ease-in-out, bend up to 8 % of its length to one
        side, ±2 px jitter per sample. `hold_end_ms`: rest at the end before lifting (stops a fling)."""
        stroke = self._stroke(start, end, ms)
        frames: list[Frame] = [(w, {finger: c}) for w, c in stroke]
        if hold_end_ms:
            frames.append((hold_end_ms, {finger: stroke[-1][1]}))
        frames.append((0, {}))
        return frames

    def _stroke(self, start: tuple[float, float], end: tuple[float, float], ms: float) -> list[tuple[int, Contact]]:
        r = self.rng
        (x0, y0), (x1, y1) = start, end
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy) or 1.0
        bend = r.uniform(-0.08, 0.08) * length
        cx, cy = (x0 + x1) / 2 - dy / length * bend, (y0 + y1) / 2 + dx / length * bend
        ms = max(60.0, ms * r.uniform(0.85, 1.2) * self.tempo.level ** 0.5)
        n = max(4, round(ms / SAMPLE_MS))
        p, m = self._press()
        out = []
        for i in range(n + 1):
            t = i / n
            t = t * t * (3 - 2 * t)   # smoothstep: slow start and end
            bx = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t * t * x1
            by = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t * t * y1
            if 0 < i < n:
                bx, by = bx + r.uniform(-2, 2), by + r.uniform(-2, 2)
            c = Contact(bx, by, min(0.5, max(0.05, p + r.gauss(0, 0.02))), m)
            out.append((round(ms / n * r.uniform(0.8, 1.2)), c))
        return out

    def pinch_out(self, center: tuple[float, float], spread: float, ms: float = 420) -> list[Frame]:
        """Two fingers from `spread` px apart to close together (zooms out): asymmetric, not quite on one line."""
        r = self.rng
        cx, cy = center
        a0 = (cx - spread / 2 + r.uniform(-20, 20), cy + r.uniform(-25, 25))
        b0 = (cx + spread / 2 + r.uniform(-20, 20), cy + r.uniform(-25, 25))
        a1 = (cx - r.uniform(30, 70), cy + r.uniform(-15, 15))
        b1 = (cx + r.uniform(30, 70), cy + r.uniform(-15, 15))
        sa, sb = self._stroke(a0, a1, ms), self._stroke(b0, b1, ms)
        n = min(len(sa), len(sb))
        frames: list[Frame] = [(sa[i][0], {0: sa[i][1], 1: sb[i][1]}) for i in range(n)]
        frames.append((40, {1: sb[n - 1][1]}))   # one finger lifts a moment before the other
        frames.append((0, {}))
        return frames
