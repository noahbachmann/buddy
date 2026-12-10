"""The phone's real touchscreen through our helper (`touch/`, #102): taps, paths and pinches in screen px.

The helper runs on the phone under one long-lived `adb shell` and writes multi-touch protocol A frames to the
touchscreen node: the game sees its own device, pressure and contact size, not injected events. This side maps
screen px (the game's landscape) to the panel's raw axes, writes a whole gesture as script lines and waits for the
helper's sync answer, so a gesture is done when `run()` returns. `guard()` before every gesture.
"""

import re
import secrets
import subprocess
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from buddy_shared.android import Adb, AdbError

HELPER = "/data/local/tmp/buddy-farmer-touch"
READY_S = 5.0


@dataclass(frozen=True)
class Panel:
    """The touchscreen node and its axes (portrait raw coordinates)."""
    node: str
    max_x: int
    max_y: int
    max_pressure: int = 255
    max_major: int = 255


def find_panel(getevent: str) -> Panel:
    """`getevent -pl` → the multi-touch device. Protocol B (ABS_MT_SLOT) is refused: the helper speaks A only."""
    for block in re.split(r"\n(?=add device \d+: )", getevent):
        m = re.match(r"add device \d+: (\S+)", block)
        if not m or "ABS_MT_POSITION_X" not in block:
            continue
        if "ABS_MT_SLOT" in block:
            raise AdbError(f"{m.group(1)}: multi-touch protocol B, the helper speaks A")

        def axis(name: str, default: int | None = None) -> int:
            a = re.search(rf"{name}\s*: value -?\d+, min -?\d+, max (\d+)", block)
            if a:
                return int(a.group(1))
            if default is None:
                raise AdbError(f"{m.group(1)}: no {name} range")
            return default
        return Panel(m.group(1), axis("ABS_MT_POSITION_X"), axis("ABS_MT_POSITION_Y"),
                     axis("ABS_MT_PRESSURE", 255), axis("ABS_MT_TOUCH_MAJOR", 255))
    raise AdbError("no multi-touch screen in getevent")


@dataclass(frozen=True)
class Mapping:
    """Screen px (as the app draws: w × h in the current rotation) → the panel's raw axes."""
    panel: Panel
    rotation: int        # SurfaceOrientation: 0 portrait, 1 = 90°, 3 = 270°
    w: int               # screen px in that rotation (landscape: 2280 × 1080)
    h: int

    def raw(self, x: float, y: float) -> tuple[int, int]:
        x = min(max(x, 0), self.w - 1)
        y = min(max(y, 0), self.h - 1)
        if self.rotation == 0:
            px, py, pw, ph = x, y, self.w, self.h
        elif self.rotation == 1:      # measured on the P20 Lite (#102): landscape (x, y) → raw (1079 − y, x)
            px, py, pw, ph = self.h - 1 - y, x, self.h, self.w
        elif self.rotation == 3:
            px, py, pw, ph = y, self.w - 1 - x, self.h, self.w
        else:
            raise AdbError(f"rotation {self.rotation} not supported")
        return (round(px * self.panel.max_x / (pw - 1)), round(py * self.panel.max_y / (ph - 1)))


def read_rotation(dumpsys_input: str) -> int:
    m = re.search(r"SurfaceOrientation: (\d)", dumpsys_input)
    if not m:
        raise AdbError("dumpsys input: no SurfaceOrientation")
    return int(m.group(1))


@dataclass(frozen=True)
class Contact:
    """One finger at one moment of a gesture: where, how hard, how wide (0..1 of the panel's range)."""
    x: float
    y: float
    pressure: float = 0.2
    major: float = 0.05


# A gesture: frames, each = (ms to wait after it, {finger id: contact}); a finger missing from a frame is up.
Frame = tuple[int, dict[int, Contact]]


def script(frames: Sequence[Frame], mapping: Mapping, max_pressure: int, max_major: int) -> list[str]:
    """Helper lines for a gesture; every finger is up at the end."""
    lines: list[str] = []
    down: set[int] = set()
    for wait_ms, contacts in frames:
        for fid in sorted(down - set(contacts)):
            lines.append(f"u {fid}")
        for fid, c in sorted(contacts.items()):
            x, y = mapping.raw(c.x, c.y)
            p = max(1, min(max_pressure, round(c.pressure * max_pressure)))
            m = max(1, min(max_major, round(c.major * max_major)))
            lines.append(f"m {fid} {x} {y} {p} {m}")
        down = set(contacts)
        lines.append("c")
        if wait_ms > 0:
            lines.append(f"w {int(wait_ms)}")
    if down:
        lines += [f"u {fid}" for fid in sorted(down)] + ["c"]
    return lines


class Touch:
    def __init__(self, adb: Adb, helper_local: str, guard: Callable[[], None],
                 spawn: Callable[[list[str]], subprocess.Popen] | None = None):
        self._adb, self._local, self.guard = adb, helper_local, guard
        self._spawn = spawn or (lambda cmd: subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                             stderr=subprocess.DEVNULL, text=True, bufsize=1))
        self._proc: subprocess.Popen | None = None
        self.mapping: Mapping | None = None
        self._lock = threading.Lock()

    def install(self) -> None:
        """Pushes the helper when the phone's copy differs (size check: cheap, and a new build changes it)."""
        import os
        size = os.path.getsize(self._local)
        out = self._adb.shell(f"stat -c %s {HELPER} 2>/dev/null; true").strip()
        if out != str(size):
            self._adb.adb("push", self._local, HELPER, timeout=60)
            self._adb.shell("chmod", "755", HELPER)

    def start(self, w: int, h: int) -> None:
        """Finds the panel, reads the rotation (the app's in front: the game's landscape, the launcher's portrait)
        and starts the helper. `w` × `h`: the screen in landscape."""
        self.close()
        panel = find_panel(self._adb.shell("getevent", "-pl"))
        rotation = read_rotation(self._adb.shell("dumpsys", "input"))
        if rotation == 0:   # portrait (the launcher, #136): the same screen, its short side across
            w, h = min(w, h), max(w, h)
        self.mapping = Mapping(panel, rotation, w, h)
        self._proc = self._spawn(self._adb.base + ["shell", HELPER, panel.node])
        if not self._readline(READY_S).startswith("ready"):
            self.close()
            raise AdbError("touch helper didn't start")

    def _readline(self, timeout: float) -> str:
        """One line from the helper, or "" on timeout / EOF (a reader thread: pipes have no timeout)."""
        assert self._proc is not None and self._proc.stdout is not None
        out: list[str] = []
        t = threading.Thread(target=lambda: out.append(self._proc.stdout.readline()), daemon=True)
        t.start()
        t.join(timeout)
        return out[0] if out else ""

    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def run(self, frames: Sequence[Frame]) -> None:
        """One gesture, guarded; returns once the helper has written every frame."""
        self.guard()
        if not self.running or self.mapping is None:
            raise AdbError("touch helper not running")
        p = self.mapping.panel
        planned = sum(w for w, _ in frames) / 1000
        token = secrets.token_hex(4)
        lines = script(frames, self.mapping, p.max_pressure, p.max_major) + [f"s {token}"]
        with self._lock:
            assert self._proc is not None and self._proc.stdin is not None
            try:
                self._proc.stdin.write("\n".join(lines) + "\n")
                self._proc.stdin.flush()
            except OSError as e:
                self.close()
                raise AdbError(f"touch helper: {e}") from None
            answer = self._readline(planned + 3.0)
        if answer.strip() != f"s {token}":
            self.close()
            raise AdbError("touch helper didn't finish the gesture")

    def close(self) -> None:
        """EOF lifts every finger (the helper does it), then the adb shell ends."""
        if self._proc is None:
            return
        try:
            if self._proc.stdin:
                self._proc.stdin.close()
            self._proc.wait(timeout=3)
        except Exception:   # noqa: BLE001: closing is best effort, the process dies either way
            self._proc.kill()
        self._proc = None
