"""The phone over adb: read the screen, act on it, drive the screener keyboard.

adb plumbing, jittered input and screenshots come from `buddy_shared.android` (shared with farmer). Every input
action (tap, swipe, key, text, launch) calls `guard()` first: the kill switch (stop file, pause, shutdown) raises
`Stopped` there, so no action can slip out after a stop. Reads don't check it.
"""

import atexit
import base64
import gzip
import random
import re
import socket
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass

from buddy_shared.android import KEY_BACK, KEY_SLEEP, KEY_WAKEUP, Adb, AdbError, NotIdle, Runner, Stopped, run
from PIL import Image

__all__ = ["KEY_BACK", "KEY_SLEEP", "KEY_WAKEUP", "AdbError", "NotIdle", "Stopped", "Device", "ImeResult"]

OUR_IME = "buddy.screener.ime/.ScreenerIme"
OUR_DUMPER = "buddy.screener.dump/.Dump"   # reads without waiting for idle (android/screener-dump)
SERVE_SOCKET = "buddy.screener.dump"   # the dumper's serve mode listens here (abstract)
SERVE_IDLE_MS = 500    # quiet this long = settled (the dumper's one-shot default)
SERVE_START_S = 8.0    # first answer of a fresh serve mode; an old APK without it never answers
_DUMPER_MISSING = ("Unable to find instrumentation", "INSTRUMENTATION_FAILED")
_DUMP_XML = re.compile(r"INSTRUMENTATION_RESULT: xml=(\S+)")
_IME_PKG = OUR_IME.split("/", 1)[0]


class _ServeDown(AdbError):
    """The serve mode's link broke (killed, force-stopped by another reader, phone gone)."""


class _ServeReply(AdbError):
    """The serve mode answered with an error (e.g. no_window right after a screen change): it still runs."""


class _Served:
    """The dumper's serve mode (`-e serve 1`): one UiAutomation connection for every read, through `adb forward` to
    its local socket. Started lazily, ended by `close()` (also at exit; the dumper ends itself 120 s after its last
    request in any case)."""

    def __init__(self, base: list[str], dumper: str, run: "Runner",
                 spawn: Callable[[list[str]], object] | None = None,
                 connect: Callable[[int], socket.socket] | None = None, sleep: Callable[[float], object] = time.sleep):
        self._base, self._dumper, self._run, self._sleep = base, dumper, run, sleep
        self._spawn = spawn or (lambda cmd: subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                                             stderr=subprocess.DEVNULL))
        self._connect = connect or (lambda port: socket.create_connection(("127.0.0.1", port), timeout=30))
        self._proc = None
        self._port = 0
        self._sock: socket.socket | None = None
        self._file = None
        self._head = b""   # the start's first answer line, taken by the next `_take`

    @property
    def running(self) -> bool:
        return self._sock is not None

    def read(self, idle_ms: int = SERVE_IDLE_MS) -> str:
        if self._sock is None:
            self._start(idle_ms)
            return self._take()
        try:
            self._sock.sendall(f"dump {idle_ms}\n".encode())
        except OSError as e:
            raise _ServeDown(f"serve mode: {e}") from None
        return self._take()

    def _forward(self, *args: str) -> str:
        code, out, err = self._run(self._base + ["forward", *args], None, 10)
        if code != 0:
            raise AdbError(f"adb forward failed: {err.decode(errors='replace').strip()[:120]}")
        return out.decode(errors="replace")

    def _start(self, idle_ms: int) -> None:
        """Spawns the serve mode and connects. adb accepts a forwarded connection before anything listens on the
        phone and then closes it: retried until the first request is answered."""
        for line in self._forward("--list").splitlines():   # left over by a killed caller
            if line.endswith(f"localabstract:{SERVE_SOCKET}"):
                self._forward("--remove", line.split()[1])
        self._proc = self._spawn(self._base + ["shell", "am", "instrument", "-w", "-e", "serve", "1", self._dumper])
        atexit.register(self.close)
        try:
            self._port = int(self._forward("tcp:0", f"localabstract:{SERVE_SOCKET}").strip())
        except ValueError:
            self.close()
            raise _ServeDown("adb forward gave no port") from None
        end = time.monotonic() + SERVE_START_S
        while True:
            try:
                sock = self._connect(self._port)
                sock.sendall(f"dump {idle_ms}\n".encode())
                f = sock.makefile("rb")
                head = f.readline()
                if head:
                    self._sock, self._file, self._head = sock, f, head
                    return
                sock.close()
            except OSError:
                pass
            if time.monotonic() >= end:
                self.close()
                raise _ServeDown("serve mode didn't start (dumper without it?)")
            self._sleep(0.1)

    def _take(self) -> str:
        assert self._file is not None
        try:
            head, self._head = (self._head or self._file.readline()), b""
            parts = head.decode(errors="replace").split(" ", 2)
            if parts[0] == "err":
                raise _ServeReply(f"dumper failed: {head.decode(errors='replace').strip()[4:][:120]}")
            if parts[0] != "ok" or len(parts) < 2:
                raise _ServeDown(f"serve mode: bad answer {head[:40]!r}")
            data = self._file.read(int(parts[1]))
            if len(data) != int(parts[1]):
                raise _ServeDown("serve mode: answer cut off")
        except (OSError, ValueError) as e:
            raise _ServeDown(f"serve mode: {e}") from None
        return gzip.decompress(data).decode()

    def close(self) -> None:
        if self._sock is not None:
            try:
                self._sock.sendall(b"quit\n")
            except OSError:
                pass
            self._sock.close()
            self._sock = self._file = None
        if self._proc is not None:
            try:
                self._proc.wait(timeout=3)   # quit ends the instrumentation and with it the adb shell
            except Exception:
                self._proc.kill()
            self._proc = None
        if self._port:
            try:
                self._forward("--remove", f"tcp:{self._port}")
            except AdbError:
                pass
            self._port = 0
        atexit.unregister(self.close)


@dataclass
class ImeResult:
    ok: bool
    text: str      # the field's full text after the command (ok) or the error code (no_field, …)


class Device(Adb):
    """`Adb` plus what only screener needs: UI reads through our dumper, the screener keyboard, notifications."""

    def __init__(self, serial: str = "", guard: Callable[[], None] = lambda: None, run: Runner = run,
                 rng: random.Random | None = None, sleep: Callable[[float], object] = time.sleep,
                 dumper: str = OUR_DUMPER, serve: bool = True, served: _Served | None = None):
        super().__init__(serial, guard, run, rng, sleep)
        self.dumper = dumper   # "" = uiautomator only (also after the dumper turned out missing)
        # the dumper's serve mode first; off for good once a fresh start never answers
        self._served = served or (_Served(self._base, dumper, run, sleep=sleep) if serve and dumper else None)

    # --- reading ---

    def dump(self, tries: int = 5) -> str:
        """The UI tree as XML, in `uiautomator dump`'s format. Read by our dumper (no idle wait: a playing video
        can't block it), else by uiautomator (`Adb.uiautomator_dump`: retries, `NotIdle`)."""
        if self._served is not None:
            xml = self._dump_served(tries)
            if xml is not None:
                return xml
        if self.dumper:
            xml = self._dump_own(tries)
            if xml is not None:
                return xml
        return self.uiautomator_dump(tries)

    def _dump_served(self, tries: int) -> str | None:
        """None = serve mode unusable: one-shot reads from now on. A link that broke after it worked restarts."""
        assert self._served is not None
        last = ""
        for i in range(tries):
            was_running = self._served.running
            try:
                return self._served.read()
            except _ServeReply as e:
                last = str(e)
                self._sleep(0.5 + 0.5 * i)
            except _ServeDown as e:
                self._served.close()
                if not was_running:
                    self._served = None   # a fresh start never answered
                    return None
                last = str(e)
        raise AdbError(last or "dumper failed")

    def close(self) -> None:
        """Ends the serve mode (frees the phone's one UiAutomation connection)."""
        if self._served is not None:
            self._served.close()

    def _dump_own(self, tries: int) -> str | None:
        """None = the dumper isn't installed (then uiautomator from now on)."""
        last = ""
        for i in range(tries):
            out = self.shell("am", "instrument", "-w", self.dumper, timeout=30)
            if m := _DUMP_XML.search(out):
                return gzip.decompress(base64.b64decode(m.group(1))).decode()
            if any(x in out for x in _DUMPER_MISSING):
                self.dumper = ""
                return None
            last = out.strip()[-120:]
            self._sleep(0.5 + 0.5 * i)
        raise AdbError(f"dumper failed: {last}")

    def screencap(self, half: bool = False) -> Image.Image:
        """The whole screen as an RGB image (`half`: at half size). The ~10 MB buffer is dropped here; callers keep
        crops, not frames."""
        w, h, px = self.screencap_raw()
        img = Image.frombuffer("RGBA", (w, h), px, "raw", "RGBA", 0, 1).convert("RGB")
        return img.reduce(2) if half else img

    def notifications(self, package: str) -> list[dict[str, str]]:
        """Posted notifications of one app: [{"title", "text"}]. ⚠️ The app's own format is unseen (step 0):
        parsed from the generic extras lines."""
        out = self.shell("dumpsys", "notification", "--noredact")
        items = []
        for block in re.split(r"\n\s+NotificationRecord\(", out)[1:]:
            if f"pkg={package}" not in block.split("\n", 1)[0]:
                continue
            title = re.search(r"android\.title=\S+ \((.*)\)", block)
            text = re.search(r"android\.text=\S+ \((.*)\)", block)
            items.append({"title": title.group(1) if title else "", "text": text.group(1) if text else ""})
        return items

    # --- keyboard ---

    def ime_current(self) -> str:
        return self.shell("settings", "get", "secure", "default_input_method").strip()

    def ime_list(self) -> list[str]:
        return [line.strip() for line in self.shell("ime", "list", "-s").splitlines() if line.strip()]

    def ime_set(self, ime: str) -> None:
        """Not guarded: `pause` switches to the stock keyboard while the kill switch is already on."""
        self.shell("ime", "set", ime)

    def _ime(self, action: str, *extra: str) -> ImeResult:
        out = self.shell("am", "broadcast", "-p", _IME_PKG, "-a", f"{_IME_PKG}.{action}", *extra)
        m = re.search(r'Broadcast completed: result=(-?\d+)(?:, data="(.*)")?', out)
        if not m:
            raise AdbError("keyboard didn't answer (not installed or not the active keyboard?)")
        data = m.group(2) or ""
        if m.group(1) != "1":
            return ImeResult(False, data or "no_answer")
        return ImeResult(True, base64.b64decode(data).decode())

    def ime_type(self, text: str) -> ImeResult:
        self.guard()
        return self._ime("TYPE", "--es", "b64", base64.b64encode(text.encode()).decode())

    def ime_clear(self) -> ImeResult:
        self.guard()
        return self._ime("CLEAR")

    def ime_read(self) -> ImeResult:
        """Answers ok/empty even without a focused field: only a read-back after a TYPE proves focus."""
        return self._ime("READ")
