import random
from dataclasses import dataclass

import pytest

from buddy_shared.android import Adb, AdbError, NotIdle, Stopped


class Runner:
    """Canned adb answers in call order."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls: list[list[str]] = []

    def __call__(self, cmd, stdin, timeout):
        self.calls.append(cmd)
        return self.answers.pop(0)


@dataclass
class Box:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def center(self):
        return (self.left + self.right) // 2, (self.top + self.bottom) // 2

    @property
    def width(self):
        return self.right - self.left

    @property
    def height(self):
        return self.bottom - self.top


def dev(runner, guard=lambda: None, seed=1) -> Adb:
    return Adb("SER", guard=guard, run=runner, rng=random.Random(seed), sleep=lambda s: None)


def test_uiautomator_dump_retries_idle_state_failures():
    r = Runner((0, b"ERROR: could not get idle state.", b""),
               (0, b"<hierarchy><node/></hierarchy>UI hierchary dumped to: /dev/tty", b""))
    assert dev(r).uiautomator_dump() == "<hierarchy><node/></hierarchy>"
    assert r.calls[0][:3] == ["adb", "-s", "SER"] and len(r.calls) == 2


def test_uiautomator_dump_gives_up_on_a_screen_that_never_idles():
    r = Runner(*[(0, b"ERROR: could not get idle state.", b"")] * 5)
    with pytest.raises(NotIdle):
        dev(r).uiautomator_dump()
    assert len(r.calls) == 2   # each try already waited ~10 s for idle: a video keeps playing


def test_uiautomator_dump_gives_up_on_other_failures():
    r = Runner(*[(0, b"ERROR: null root node returned by UiTestAutomationBridge.", b"")] * 5)
    with pytest.raises(AdbError) as e:
        dev(r).uiautomator_dump()
    assert not isinstance(e.value, NotIdle) and len(r.calls) == 5


def test_tap_stays_inside_the_middle_of_the_target():
    target = Box(846, 1582, 990, 1726)
    for seed in range(20):
        x, y = dev(Runner((0, b"", b"")), seed=seed).tap(target)
        assert 846 + 36 <= x <= 990 - 36 and 1582 + 36 <= y <= 1726 - 36


def test_guard_runs_before_any_input():
    r = Runner()

    def stop():
        raise Stopped("stopped")
    d = dev(r, stop)
    for act in (lambda: d.tap(Box(0, 0, 10, 10)), lambda: d.swipe(1, 2, 3, 4), lambda: d.swipe_h(1, 2, 3, 4),
                lambda: d.key(4), lambda: d.launch("x"), lambda: d.force_stop("x")):
        with pytest.raises(Stopped):
            act()
    assert r.calls == []


def test_state_and_foreground():
    r = Runner((1, b"", b"error: device unauthorized."),
               (0, b"  mCurrentFocus=Window{d4bda8f u0 app.example/app.example.ui.AppActivity}\n", b""))
    d = dev(r)
    assert d.state() == "unauthorized"
    assert d.foreground() == "app.example"


@pytest.mark.parametrize("out, size", [(b"Physical size: 1080x2280\n", (1080, 2280)),
                                       (b"Physical size: 1080x2280\nOverride size: 720x1520\n", (720, 1520))])
def test_size(out, size):
    assert dev(Runner((0, out, b""))).size() == size


def test_swipes_never_repeat_and_stay_in_bounds():
    seen = set()
    for seed in range(50):
        r = Runner((0, b"", b""), (0, b"", b""))
        d = dev(r, seed=seed)
        sx, sy, ex, ey, ms = d.swipe(1050, 1820, 1220, 900)
        assert abs(sx - 1050) <= 6 and abs(ex - 1050) <= 12        # inside a 30 px margin strip
        assert abs(sy - 1820) <= 15 and 0.92 * 600 - 1 <= sy - ey <= 600   # never longer: dumps keep overlapping
        assert 765 <= ms <= 1080
        assert r.calls[0][-5:] == [str(sx), str(sy), str(ex), str(ey), str(ms)]
        seen.add((sx, sy, ex, ey, ms))
        sx, sy, ex, ey, ms = d.swipe_h(1000, 900, 180, 150)
        assert abs(sy - 1000) <= 8 and abs(ey - sy) <= 6 and abs(sx - 900) <= 15 and abs(ex - 180) <= 15
    assert len(seen) == 50


def test_raw_screencap_size_from_its_header():
    px = bytes([10, 20, 30, 255]) * (4 * 2)
    for head in (b"", b"\x00\x00\x00\x00"):   # Android 9 builds write 12 or 16 header bytes
        raw = (4).to_bytes(4, "little") + (2).to_bytes(4, "little") + (1).to_bytes(4, "little") + head + px
        r = Runner((0, raw, b""))
        w, h, pixels = dev(r).screencap_raw()
        assert (w, h) == (4, 2) and bytes(pixels) == px
        assert r.calls[0][3:] == ["exec-out", "screencap"]
    for bad in (b"\x89PNG" + px, b"short"):
        with pytest.raises(AdbError):
            dev(Runner((0, bad, b""))).screencap_raw()
