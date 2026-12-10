"""The farmer phone: adb (`buddy_shared.android`), the touch helper, the video stream, native dialogs, battery.

Screen coordinates everywhere are the game's landscape px at full size (2280 × 1080 on the P20 Lite); frames may
be smaller (the stream's 1140 × 540), `Box.scaled` maps between them. Input goes only through `Touch` (guarded);
`adb input` stays the fallback for keys. Reads never check the guard.
"""

import json
import re
import time
from pathlib import Path
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from buddy_shared.android import KEY_WAKEUP, Adb, AdbError, NotIdle

from .stream import Stream
from .touch import Touch

SCREEN_W, SCREEN_H = 2280, 1080   # the game's landscape px; the model's coordinates
KEY_HOME = 3        # the system takes it: the app only sees itself paused, like a person's Home
ICON_WAIT_S = 6.0   # the game in front this long after its icon's tap, or the tap missed


@dataclass(frozen=True)
class Box:
    """A rectangle in full-size screen px."""
    x: int
    y: int
    w: int
    h: int

    @property
    def center(self) -> tuple[int, int]:
        return self.x + self.w // 2, self.y + self.h // 2

    @property
    def width(self) -> int:
        return self.w

    @property
    def height(self) -> int:
        return self.h

    def scaled(self, frame_w: int) -> tuple[int, int, int, int]:
        """(x, y, w, h) in a frame `frame_w` px wide (the stream's half size: every value halved)."""
        f = frame_w / SCREEN_W
        return round(self.x * f), round(self.y * f), max(1, round(self.w * f)), max(1, round(self.h * f))

    def crop(self, img: np.ndarray) -> np.ndarray:
        x, y, w, h = self.scaled(img.shape[1])
        return img[y:y + h, x:x + w]

    def inset(self, frac: float) -> "Box":
        dx, dy = round(self.w * frac), round(self.h * frac)
        return Box(self.x + dx, self.y + dy, self.w - 2 * dx, self.h - 2 * dy)

    @classmethod
    def parse(cls, bounds: str) -> "Box":
        """uiautomator's "[x1,y1][x2,y2]"."""
        m = re.fullmatch(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", bounds)
        if not m:
            raise ValueError(f"bounds {bounds!r}")
        x1, y1, x2, y2 = map(int, m.groups())
        return cls(x1, y1, x2 - x1, y2 - y1)


@dataclass
class Dialog:
    """A native Android dialog over the game (#102: inactivity, connection lost): read from the UI tree."""
    title: str
    message: str
    buttons: dict[str, Box] = field(default_factory=dict)   # label → bounds


def parse_dialog(xml: str) -> Dialog | None:
    """None when the tree has no `android:id/alertTitle` (the game's own OpenGL screens have no UI tree)."""
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return None
    title = message = ""
    buttons: dict[str, Box] = {}
    for n in root.iter("node"):
        rid = n.get("resource-id", "")
        if rid == "android:id/alertTitle":
            title = n.get("text", "")
        elif rid == "android:id/message":
            message = n.get("text", "")
        elif re.fullmatch(r"android:id/button[123]", rid) and n.get("text"):
            buttons[n.get("text", "")] = Box.parse(n.get("bounds", ""))
    return Dialog(title, message, buttons) if title or buttons else None


def parse_icon(xml: str, label: str) -> Box | None:
    """The launcher's clickable node labelled `label` (content-desc or text: the app's icon), or None."""
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return None
    for n in root.iter("node"):
        if n.get("clickable") == "true" and label in (n.get("content-desc"), n.get("text")):
            try:
                return Box.parse(n.get("bounds", ""))
            except ValueError:
                return None
    return None


@dataclass
class Battery:
    level: int          # %
    temp_c: float       # battery temperature
    charging: bool      # status 2 (charging) or 5 (full)
    max_current_ma: int


def parse_battery(dumpsys: str) -> Battery:
    def num(key: str) -> int:
        m = re.search(rf"^\s*{key}: (-?\d+)", dumpsys, re.M)
        if not m:
            raise AdbError(f"dumpsys battery: no {key}")
        return int(m.group(1))
    status = num("status")
    current = re.search(r"Max charging current: (\d+)", dumpsys)
    return Battery(num("level"), num("temperature") / 10, status in (2, 5),
                   int(current.group(1)) // 1000 if current else 0)


def parse_focus(dumpsys_window: str) -> tuple[str, str]:
    """mCurrentFocus → (package, activity). A dialog's window has no activity part: ("pkg", "")."""
    m = re.search(r"mCurrentFocus=Window\{\S+ \S+ ([^ }]+)\}", dumpsys_window)
    if not m:
        return "", ""
    name = m.group(1)
    pkg, _, activity = name.partition("/")
    return pkg, activity


class Phone:
    def __init__(self, adb: Adb, package: str, touch: Touch, stream: Stream,
                 log: Callable[[str], None] = print, label: str = "", icon_file: Path | None = None,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic):
        self.adb, self.package, self.touch, self.stream, self._log = adb, package, touch, stream, log
        self.label, self.icon_file = label, icon_file   # the launcher's icon (#136): its label, its cached bounds
        self._sleep, self._clock = sleep, clock

    # --- state ---

    def battery(self) -> Battery:
        return parse_battery(self.adb.shell("dumpsys", "battery"))

    def focus(self) -> tuple[str, str]:
        return parse_focus(self.adb.shell("dumpsys", "window", "windows"))

    def game_in_front(self) -> bool:
        return self.focus()[0] == self.package

    def dialog(self, force: bool = False) -> Dialog | None:
        """The native dialog on screen, if any: checked only when the focused window is one (no activity in its
        name), so the slow UI dump runs only when it can find something. `force`: dump anyway (seen 2026-11-30:
        "Anyone there?" inside the game's own window, focus …/GameApp: the caller asks when a frame matched
        nothing)."""
        pkg, activity = self.focus()
        if not pkg or (activity and not force):
            return None
        try:
            return parse_dialog(self.adb.uiautomator_dump())
        except NotIdle:
            return None

    def version(self) -> str:
        return self.adb.app_version(self.package)

    # --- the screen ---

    def open_link(self, url: str) -> None:
        """A link the game handles (a layout's copy link, #108), as a VIEW intent: an input, so guarded."""
        self.adb.guard()
        self.adb.shell("am", "start", "-a", "android.intent.action.VIEW", "-d", "'" + url.replace("'", "") + "'")

    def clipboard(self) -> str:
        """The clipboard's text (Android 9: ClipboardManager.getPrimaryClip over `service call`; code 2 would
        *clear* it). The reply is a Parcel dump: UTF-16 text in hex words; the text is the longest run that
        decodes, here the game's Data Export (#105)."""
        return parse_clip_parcel(self.adb.shell("service", "call", "clipboard", "3", "s16", "com.android.shell"))

    def frame(self, fresh_after: float | None = None) -> np.ndarray:
        """The newest frame (BGR). `fresh_after`: one decoded after that moment if the screen changed since;
        else the newest. Falls back to `screencap` (0.9 s) when the stream isn't running."""
        if self.stream.running:
            f = self.stream.after(fresh_after, 1.5) if fresh_after is not None else None
            f = f or self.stream.latest()
            if f is not None:
                return f.image
        return self.screencap()

    def screencap(self) -> np.ndarray:
        w, h, px = self.adb.screencap_raw()
        rgba = np.frombuffer(px, dtype=np.uint8).reshape(h, w, 4)
        return np.ascontiguousarray(rgba[:, :, 2::-1])   # RGBA → BGR

    # --- the game ---

    def wake(self) -> None:
        self.adb.key(KEY_WAKEUP)

    def screen_off(self) -> None:
        self.adb.screen_off()

    def open_game(self, tap: Callable[[Box], None] | None = None) -> str:
        """Wakes the phone and brings the game to the front (the lock screen has no PIN: #66's phone): "front" (it
        was), "icon" (its launcher icon tapped by `tap`, #136: a start from the shell names the shell as its
        referrer, a person's names the launcher) or "intent" (`am start`: no icon found, or it didn't open)."""
        self.wake()
        self._sleep(0.5)
        self.adb.shell("wm", "dismiss-keyguard")
        if self.game_in_front():
            return "front"
        if tap is not None and self._from_icon(tap):
            return "icon"
        self.adb.launch(self.package)
        return "intent"

    def home(self) -> None:
        """Home: the launcher in front, the game paused in the background (a person's way out, #136)."""
        self.adb.key(KEY_HOME)

    def _from_icon(self, tap: Callable[[Box], None]) -> bool:
        """Home, then the icon tapped: the cached bounds first, then the launcher's UI tree (dumped only then: the
        game is in the background, the dump is the launcher's). True once the game is in front."""
        self.home()
        self._sleep(1.0)
        cached = self._cached_icon()
        for box in ([cached] if cached else []) + [None]:
            box = box or self._find_icon()
            if box is None:
                return False
            self.touch.start(SCREEN_W, SCREEN_H)   # the launcher's rotation (portrait): the helper maps to it
            try:
                tap(box)
            finally:
                self.touch.close()
            end = self._clock() + ICON_WAIT_S
            while self._clock() < end:
                if self.game_in_front():
                    self._save_icon(box)
                    return True
                self._sleep(0.5)
            self.home()   # missed (the icon moved?): the launcher's tree, once
            self._sleep(1.0)
        return False

    def _find_icon(self) -> Box | None:
        if not self.label:
            return None
        try:
            return parse_icon(self.adb.uiautomator_dump(), self.label)
        except NotIdle:
            return None

    def _cached_icon(self) -> Box | None:
        if self.icon_file is None:
            return None
        try:
            d = json.loads(self.icon_file.read_text())
            return Box(*d["box"]) if d.get("label") == self.label else None
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _save_icon(self, box: Box) -> None:
        if self.icon_file is None or box == self._cached_icon():
            return
        try:
            self.icon_file.write_text(json.dumps({"label": self.label, "box": [box.x, box.y, box.w, box.h]}))
        except OSError as e:
            self._log(f"icon cache: {e}")

    def start_input(self) -> None:
        """Touch helper with the game's rotation: call with the game in front, landscape."""
        self.touch.start(SCREEN_W, SCREEN_H)

    def close_game(self) -> None:
        self.adb.force_stop(self.package)

    def close(self) -> None:
        self.touch.close()
        self.stream.close()


def parse_clip_parcel(out: str) -> str:
    """`service call clipboard 3` output → the clip's text: the parcel's 32-bit words (little-endian) as UTF-16,
    from the first "{" to the end of the JSON object it opens (the game's export); "" without one."""
    words = re.findall(r"0x[0-9a-f]+: ((?:[0-9a-f]{8} ?)+)", out)
    raw = b"".join(int(w, 16).to_bytes(4, "little") for line in words for w in line.split())
    text = raw.decode("utf-16-le", errors="ignore")
    start = text.find("{")
    if start < 0:
        return ""
    try:
        _, end = json.JSONDecoder().raw_decode(text[start:])
    except ValueError:
        return ""
    return text[start:start + end]
