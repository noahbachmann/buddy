"""The screen as a live video: the scrcpy server (v5.0.1, no client app) on the phone, H.264 decoded with PyAV.

Measured in #102: 1140×540 at 15 fps costs 7 % of one Pi core, a tap shows up in a frame after 255–275 ms. The
newest frame is always in memory (`latest()`), so reading the screen costs nothing per read. The server jar comes
from `setup.sh farmer` (pinned, hashed) as `scrcpy-server-<version>.jar`: the version in its name is the one the
server must be told. Pushed when the phone's copy differs.
"""

import random
import re
import socket
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from buddy_shared.android import Adb, AdbError

SERVER = "/data/local/tmp/scrcpy-server.jar"
CONNECT_S = 6.0


def find_server(share_dir: Path) -> tuple[Path, str]:
    """The jar setup.sh installed and its version (the server refuses a client of another version)."""
    jars = sorted(share_dir.glob("scrcpy-server-*.jar"))
    m = re.fullmatch(r"scrcpy-server-(\d+\.\d+(?:\.\d+)?)\.jar", jars[-1].name) if jars else None
    if not m:
        raise AdbError(f"no scrcpy-server-<version>.jar in {share_dir} (setup.sh farmer)")
    return jars[-1], m.group(1)


@dataclass
class Frame:
    image: np.ndarray    # BGR, h × w × 3 (OpenCV's order)
    ts: float            # time.monotonic() when decoded
    n: int               # frame counter since the stream started


class Stream:
    def __init__(self, adb: Adb, share_dir: Path, size: int = 1140, fps: int = 15,
                 log: Callable[[str], None] = print):
        self._adb, self._share, self.size, self.fps, self._log = adb, share_dir, size, fps, log
        self._proc: subprocess.Popen | None = None
        self._sock: socket.socket | None = None
        self._port = 0
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._frame: Frame | None = None
        self._version = ""
        self._stop = False
        self.error = ""

    def install(self) -> None:
        import hashlib
        local, self._version = find_server(self._share)
        with open(local, "rb") as f:
            want = hashlib.sha256(f.read()).hexdigest()
        have = self._adb.shell(f"sha256sum {SERVER} 2>/dev/null; true").split(" ", 1)[0].strip()
        if have != want:
            self._adb.adb("push", str(local), SERVER, timeout=60)

    def start(self) -> None:
        """`install()` first (it finds the version)."""
        if not self._version:
            self.install()
        self.close()
        scid = f"{random.randrange(1, 1 << 31):08x}"
        out = self._adb.adb("forward", "tcp:0", f"localabstract:scrcpy_{scid}", timeout=10).decode().strip()
        try:
            self._port = int(out)
        except ValueError:
            raise AdbError(f"adb forward gave {out[:40]!r}") from None
        args = [f"scid={scid}", "log_level=warn", "tunnel_forward=true", "audio=false", "control=false",
                "cleanup=false", "raw_stream=true", f"max_size={self.size}", f"max_fps={self.fps}",
                "video_bit_rate=4000000", "power_on=false"]
        self._proc = subprocess.Popen(
            self._adb.base + ["shell", f"CLASSPATH={SERVER}", "app_process", "/", "com.genymobile.scrcpy.Server",
                              self._version, *args],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.monotonic() + CONNECT_S
        while True:   # adb accepts before the server listens and then closes: retry until data comes
            try:
                s = socket.create_connection(("127.0.0.1", self._port), timeout=2)
                first = s.recv(1 << 16)
                if first:
                    break
                s.close()
            except OSError:
                pass
            if time.monotonic() >= end or self._proc.poll() is not None:
                self.close()
                raise AdbError("scrcpy server didn't stream")
            time.sleep(0.2)
        s.settimeout(None)
        self._sock, self._stop, self.error = s, False, ""
        with self._lock:
            self._frame = None
        self._thread = threading.Thread(target=self._read, args=(first,), name="stream", daemon=True)
        self._thread.start()

    def _read(self, first: bytes) -> None:
        import av
        codec = av.CodecContext.create("h264", "r")
        n = 0
        data = first
        try:
            while not self._stop:
                for packet in codec.parse(data):
                    for fr in codec.decode(packet):
                        img = fr.to_ndarray(format="bgr24")
                        n += 1
                        with self._cond:
                            self._frame = Frame(img, time.monotonic(), n)
                            self._cond.notify_all()
                assert self._sock is not None
                data = self._sock.recv(1 << 16)
                if not data:
                    self.error = "stream ended"
                    break
        except (OSError, av.error.FFmpegError, AssertionError) as e:
            if not self._stop:
                self.error = f"stream: {type(e).__name__}"
        with self._cond:
            self._cond.notify_all()

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def latest(self) -> Frame | None:
        with self._lock:
            return self._frame

    def after(self, ts: float, timeout: float = 2.0) -> Frame | None:
        """The first frame decoded after `ts` (a moment after an input): None on timeout. The encoder sends frames
        only when the screen changes: a still screen gives none, the caller then takes `latest()`."""
        end = time.monotonic() + timeout
        with self._cond:
            while (self._frame is None or self._frame.ts <= ts) and self.running:
                left = end - time.monotonic()
                if left <= 0:
                    return None
                self._cond.wait(left)
            return self._frame if self._frame is not None and self._frame.ts > ts else None

    def close(self) -> None:
        self._stop = True
        if self._sock is not None:
            try:
                self._sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self._sock.close()
            self._sock = None
        if self._thread is not None:
            self._thread.join(timeout=3)
            self._thread = None
        if self._proc is not None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self._proc.kill()
            self._proc = None
        if self._port:
            try:
                self._adb.adb("forward", "--remove", f"tcp:{self._port}", timeout=10)
            except AdbError:
                pass
            self._port = 0
