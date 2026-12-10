from pathlib import Path

import pytest

from buddy_farmer.touch import Contact, Mapping, Panel, Touch, find_panel, read_rotation, script
from buddy_shared.android import Adb, AdbError, Stopped

DATA = Path(__file__).parent / "data"
P20 = Panel("/dev/input/event4", 1079, 2279)


def test_finds_the_touchscreen_in_getevent():
    p = find_panel((DATA / "getevent.txt").read_text())
    assert p == Panel("/dev/input/event4", 1079, 2279, 255, 255)


def test_protocol_b_is_refused():
    text = ("add device 1: /dev/input/event2\n  name: \"ts\"\n  events:\n"
            "    ABS (0003): ABS_MT_SLOT           : value 0, min 0, max 9, fuzz 0, flat 0, resolution 0\n"
            "                ABS_MT_POSITION_X     : value 0, min 0, max 1079, fuzz 0, flat 0, resolution 0\n")
    with pytest.raises(AdbError, match="protocol B"):
        find_panel(text)
    with pytest.raises(AdbError):
        find_panel("add device 1: /dev/input/event0\n  name: \"keys\"\n")


def test_landscape_maps_as_measured_on_the_p20():
    m = Mapping(P20, 1, 2280, 1080)
    assert m.raw(0, 0) == (1079, 0)
    assert m.raw(2279, 1079) == (0, 2279)
    assert m.raw(940, 278) == (1079 - 278, 940)
    assert m.raw(-5, 5000) == (0, 0)   # clamped onto the screen
    assert Mapping(P20, 3, 2280, 1080).raw(0, 0) == (0, 2279)
    assert Mapping(P20, 0, 1080, 2280).raw(10, 20) == (10, 20)


def test_rotation_from_dumpsys_input():
    assert read_rotation("      SurfaceOrientation: 1\n") == 1
    with pytest.raises(AdbError):
        read_rotation("nothing")


def test_script_lifts_every_finger_at_the_end():
    m = Mapping(P20, 1, 2280, 1080)
    lines = script([(30, {0: Contact(100, 100), 1: Contact(200, 100)}), (20, {1: Contact(210, 100)})], m, 255, 255)
    assert lines == ["m 0 979 100 51 13", "m 1 979 200 51 13", "c", "w 30",
                     "u 0", "m 1 979 210 51 13", "c", "w 20", "u 1", "c"]


class FakeHelper:
    """The helper's side of the pipe: answers ready and syncs, records the lines."""

    def __init__(self, sync=True):
        self.sync = sync
        self.lines: list[str] = []
        self.stdin = self
        self.stdout = self
        self._out = ["ready\n"]

    def write(self, text):
        for line in text.splitlines():
            self.lines.append(line)
            if line.startswith("s ") and self.sync:
                self._out.append(line + "\n")

    def flush(self):
        pass

    def readline(self):
        if self._out:
            return self._out.pop(0)
        import time
        time.sleep(10)   # nothing comes: the caller's timeout fires
        return ""

    def poll(self):
        return None

    def close(self):
        pass

    def wait(self, timeout=None):
        return 0


def touch_with(helper, guard=lambda: None):
    answers = {"getevent": (DATA / "getevent.txt").read_bytes(), "dumpsys": b"  SurfaceOrientation: 1\n"}

    def run(cmd, stdin, timeout):
        return 0, answers[cmd[cmd.index("shell") + 1]], b""
    adb = Adb("SER", run=run)
    spawned = []
    t = Touch(adb, "/nowhere", guard, spawn=lambda cmd: spawned.append(cmd) or helper)
    t.start(2280, 1080)
    return t, spawned


def test_a_gesture_waits_for_the_helpers_sync():
    h = FakeHelper()
    t, spawned = touch_with(h)
    assert spawned == [["adb", "-s", "SER", "shell", "/data/local/tmp/buddy-farmer-touch", "/dev/input/event4"]]
    t.run([(10, {0: Contact(940, 278)})])
    assert h.lines[:2] == ["m 0 801 940 51 13", "c"] and h.lines[-1].startswith("s ")


def test_no_sync_answer_is_an_error_and_stops_the_helper(monkeypatch):
    t, _ = touch_with(FakeHelper(sync=False))
    monkeypatch.setattr(t, "_readline", lambda timeout: "")
    with pytest.raises(AdbError):
        t.run([(10, {0: Contact(1, 1)})])
    assert not t.running


def test_guard_before_every_gesture():
    stopped = [False]

    def guard():
        if stopped[0]:
            raise Stopped("stopped")
    h = FakeHelper()
    t, _ = touch_with(h, guard)
    stopped[0] = True
    n = len(h.lines)
    with pytest.raises(Stopped):
        t.run([(10, {0: Contact(1, 1)})])
    assert len(h.lines) == n



def test_the_launcher_s_portrait_maps_with_the_short_side_across():
    answers = {"getevent": (DATA / "getevent.txt").read_bytes(), "dumpsys": b"  SurfaceOrientation: 0\n"}
    adb = Adb("SER", run=lambda cmd, stdin, timeout: (0, answers[cmd[cmd.index("shell") + 1]], b""))
    t = Touch(adb, "/nowhere", lambda: None, spawn=lambda cmd: FakeHelper())
    t.start(2280, 1080)
    assert (t.mapping.rotation, t.mapping.w, t.mapping.h) == (0, 1080, 2280)
    assert t.mapping.raw(1079, 2279) == (t.mapping.panel.max_x, t.mapping.panel.max_y)
