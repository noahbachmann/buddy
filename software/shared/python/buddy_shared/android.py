"""An Android phone over adb: the part screener (#66) and farmer (#101) share.

`Adb` runs adb commands for one device, reads its state, size, foreground app and raw screenshots, and sends
jittered `input` taps and swipes, keys and app launches. Every input action calls `guard()` first: the caller's
kill switch (stop file, pause, shutdown) raises `Stopped` there, so no input can slip out after a stop. Reads
don't check it. No image library here: `screencap_raw` returns the pixel bytes, callers wrap them (PIL, numpy).
"""

import random
import re
import subprocess
import time
from collections.abc import Callable
from typing import Protocol

KEY_BACK = 4
KEY_WAKEUP = 224   # wakes the screen; no-op when it's on (unlike POWER, which toggles)
KEY_SLEEP = 223    # screen off; no-op when it's off
IDLE_ERROR = "could not get idle state"
IDLE_TRIES = 2     # a blinking cursor passes on the 2nd try; a playing video never does

Runner = Callable[[list[str], bytes | None, float], tuple[int, bytes, bytes]]


class AdbError(RuntimeError):
    """adb failed or the phone is gone (unplugged = stop, one of the kill switch layers)."""


class NotIdle(AdbError):
    """uiautomator never saw the screen idle: something on it keeps moving (an autoplaying video, a game)."""


class Stopped(RuntimeError):
    """The kill switch is on: no more input actions."""


class Box(Protocol):
    """A target on screen (screener's `uitree.Rect`, farmer's boxes): centre and size in px."""
    @property
    def center(self) -> tuple[int, int]: ...
    @property
    def width(self) -> int: ...
    @property
    def height(self) -> int: ...


def run(cmd: list[str], stdin: bytes | None, timeout: float) -> tuple[int, bytes, bytes]:
    try:
        p = subprocess.run(cmd, input=stdin, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise AdbError(f"timeout: {' '.join(cmd[:4])}") from None
    except FileNotFoundError:
        raise AdbError("adb not installed") from None
    return p.returncode, p.stdout, p.stderr


def raw_pixels(raw: bytes, w: int, h: int) -> memoryview:
    """`screencap`'s raw output without its header (12 or 16 bytes by Android version: w, h, format[, colour
    space]): RGBA_8888 rows, w × h × 4 bytes."""
    head = len(raw) - w * h * 4
    if head not in (12, 16) or int.from_bytes(raw[0:4], "little") != w or int.from_bytes(raw[8:12], "little") != 1:
        raise AdbError(f"screencap: not {w}x{h} RGBA ({len(raw)} bytes)")
    return memoryview(raw)[head:]


class Adb:
    def __init__(self, serial: str = "", guard: Callable[[], None] = lambda: None, run: Runner = run,
                 rng: random.Random | None = None, sleep: Callable[[float], object] = time.sleep):
        self._base = ["adb"] + (["-s", serial] if serial else [])
        self._screen: tuple[int, int] | None = None   # size, for raw screenshots
        self.guard = guard
        self._run = run
        self._rng = rng or random.Random()
        self._sleep = sleep

    @property
    def base(self) -> list[str]:
        """`adb [-s serial]`: for callers that spawn long-lived adb processes themselves."""
        return list(self._base)

    # --- plumbing ---

    def adb(self, *args: str, timeout: float = 20, stdin: bytes | None = None) -> bytes:
        code, out, err = self._run(self._base + list(args), stdin, timeout)
        if code != 0:
            raise AdbError(f"adb {args[0]} failed ({code}): {err.decode(errors='replace').strip()[:200]}")
        return out

    def shell(self, *args: str, timeout: float = 20) -> str:
        return self.adb("shell", *args, timeout=timeout).decode(errors="replace").replace("\r", "")

    def state(self) -> str:
        """"device" when usable; "offline", "unauthorized", "missing" otherwise. Never raises."""
        try:
            code, out, err = self._run(self._base + ["get-state"], None, 10)
        except AdbError:
            return "missing"
        if code == 0:
            return out.decode().strip()
        msg = err.decode(errors="replace")
        return "unauthorized" if "unauthorized" in msg else "offline" if "offline" in msg else "missing"

    # --- reading ---

    def uiautomator_dump(self, tries: int = 5) -> str:
        """The UI tree as XML (`uiautomator dump`), which fails now and then ("could not get idle state", e.g. a
        blinking cursor): retried with a short pause. Idle failures give up after IDLE_TRIES (each one already
        waited ~10 s) → `NotIdle`."""
        last, idle = "", 0
        for i in range(tries):
            out = self.adb("exec-out", "uiautomator", "dump", "/dev/tty", timeout=30).decode(errors="replace")
            end = out.rfind("</hierarchy>")
            if end >= 0:
                return out[: end + len("</hierarchy>")]   # drop "UI hierchary dumped to: /dev/tty"
            last = out.strip()[-120:]
            if IDLE_ERROR in out:
                idle += 1
                if idle == IDLE_TRIES:
                    raise NotIdle(f"uiautomator dump failed: {last}")
            self._sleep(0.5 + 0.5 * i)
        raise (NotIdle if IDLE_ERROR in last else AdbError)(f"uiautomator dump failed: {last}")

    def size(self) -> tuple[int, int]:
        """Screen width and height in px as `wm size` reports them (portrait on a phone; an override wins)."""
        out = self.shell("wm", "size")
        sizes = re.findall(r"(\w+) size: (\d+)x(\d+)", out)
        if not sizes:
            raise AdbError(f"wm size: {out.strip()[:80]}")
        _, w, h = next((x for x in sizes if x[0] == "Override"), sizes[0])
        return int(w), int(h)

    def screencap_raw(self) -> tuple[int, int, memoryview]:
        """The whole screen as RGBA bytes: (width, height, pixels). Raw, not `-p`: the phone's PNG encoding takes
        2–4 s (raw: ~0.9). The size follows the header, so a landscape app gives a landscape image."""
        raw = self.adb("exec-out", "screencap", timeout=30)
        if len(raw) < 16:
            raise AdbError(f"screencap: {len(raw)} bytes")
        w, h = int.from_bytes(raw[0:4], "little"), int.from_bytes(raw[4:8], "little")
        return w, h, raw_pixels(raw, w, h)

    def foreground(self) -> str:
        """Package of the focused window ("" if none)."""
        m = re.search(r"mCurrentFocus=Window\{\S+ \S+ ([^/ }]+)", self.shell("dumpsys", "window", "windows"))
        return m.group(1) if m else ""

    def app_version(self, package: str) -> str:
        m = re.search(r"versionName=(\S+)", self.shell("dumpsys", "package", package))
        return m.group(1) if m else ""

    def screen_on(self) -> bool:
        return "mWakefulness=Awake" in self.shell("dumpsys", "power")

    # --- input (guarded) ---

    def tap(self, target: Box) -> tuple[int, int]:
        """A point near the target's centre (jitter within its middle half), never on its edge."""
        self.guard()
        cx, cy = target.center
        x = cx + round(self._rng.uniform(-0.25, 0.25) * target.width)
        y = cy + round(self._rng.uniform(-0.25, 0.25) * target.height)
        self.shell("input", "tap", str(x), str(y))
        return x, y

    def swipe(self, x: int, y1: int, y2: int, ms: int) -> tuple[int, int, int, int, int]:
        """Slow swipes scroll by about their length; fast ones fling. Never the same twice, like a finger: start
        jittered, a slight sideways drift, speed ±, length only ever shorter (callers' maxima keep dumps
        overlapping; scroll distances are measured, not assumed). x stays within ±12 (a 30 px margin strip)."""
        self.guard()
        r = self._rng
        sx = x + round(r.uniform(-6, 6))
        ex = sx + round(r.uniform(-6, 6))
        sy = y1 + round(r.uniform(-15, 15))
        ey = sy + round((y2 - y1) * r.uniform(0.92, 1.0))
        ms = round(ms * r.uniform(0.85, 1.2))
        self.shell("input", "swipe", str(sx), str(sy), str(ex), str(ey), str(ms))
        return sx, sy, ex, ey, ms

    def swipe_h(self, y: int, x1: int, x2: int, ms: int) -> tuple[int, int, int, int, int]:
        """Sideways, jittered like `swipe` (rows are explored until they stop moving: length needn't be exact)."""
        self.guard()
        r = self._rng
        sy = y + round(r.uniform(-8, 8))
        ey = sy + round(r.uniform(-6, 6))
        sx, ex = x1 + round(r.uniform(-15, 15)), x2 + round(r.uniform(-15, 15))
        ms = round(ms * r.uniform(0.85, 1.2))
        self.shell("input", "swipe", str(sx), str(sy), str(ex), str(ey), str(ms))
        return sx, sy, ex, ey, ms

    def key(self, code: int) -> None:
        self.guard()
        self.shell("input", "keyevent", str(code))

    def screen_off(self) -> None:
        """KEYCODE_SLEEP without the guard: no input to the app, so allowed while a loop holds for Dev. Callers
        never send it while Dev uses the phone (paused)."""
        self.shell("input", "keyevent", str(KEY_SLEEP))

    def launch(self, package: str) -> None:
        self.guard()
        activity = self.shell("cmd", "package", "resolve-activity", "--brief", package).strip().splitlines()
        if not activity or "/" not in activity[-1]:
            raise AdbError("app not installed or has no launcher activity")
        self.shell("am", "start", "-n", activity[-1])

    def force_stop(self, package: str) -> None:
        """Closes the app (guarded: it ends whatever the app was doing)."""
        self.guard()
        self.shell("am", "force-stop", package)
