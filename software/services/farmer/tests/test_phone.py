from pathlib import Path

import numpy as np

import json

from buddy_farmer.phone import Box, Phone, parse_battery, parse_dialog, parse_focus, parse_icon

DATA = Path(__file__).parent / "data"


def test_native_dialogs_read_from_the_ui_tree():
    d = parse_dialog((DATA / "dialog-inactivity.xml").read_text())
    assert d.title == "Anyone there?" and "inactivity" in d.message
    assert d.buttons == {"RELOAD GAME": Box(489, 620, 356, 144)}
    d = parse_dialog((DATA / "dialog-connection.xml").read_text())
    assert d.title == "Connection lost" and list(d.buttons) == ["TRY AGAIN"]
    assert parse_dialog((DATA / "game-tree.xml").read_text()) is None
    assert parse_dialog("not xml") is None


def test_battery():
    b = parse_battery((DATA / "battery.txt").read_text())
    assert (b.level, b.temp_c, b.charging, b.max_current_ma) == (81, 27.0, False, 500)


def test_focus_tells_a_dialog_from_the_game():
    game = "  mCurrentFocus=Window{47ae99c u0 com.supercell.clashofclans/com.supercell.titan.GameApp}\n"
    assert parse_focus(game) == ("com.supercell.clashofclans", "com.supercell.titan.GameApp")
    assert parse_focus("  mCurrentFocus=Window{1 u0 com.supercell.clashofclans}\n") == ("com.supercell.clashofclans", "")
    assert parse_focus("mCurrentFocus=null") == ("", "")


def test_box_crops_frames_of_any_size():
    full = np.zeros((1080, 2280, 3), np.uint8)
    half = np.zeros((540, 1140, 3), np.uint8)
    b = Box(100, 50, 40, 20)
    assert b.crop(full).shape == (20, 40, 3) and b.crop(half).shape == (10, 20, 3)
    assert b.scaled(1140) == (50, 25, 20, 10)
    assert Box.parse("[489,620][845,764]") == Box(489, 620, 356, 144)


LAUNCHER = ('<hierarchy><node content-desc="Gallery" clickable="true" bounds="[36,1700][288,1844]" />'
            '<node text="" content-desc="Clash of Clans" clickable="true" bounds="[36,1916][288,2060]" /></hierarchy>')


def test_the_game_s_icon_is_found_on_the_launcher():
    assert parse_icon(LAUNCHER, "Clash of Clans") == Box(36, 1916, 252, 144)
    assert parse_icon(LAUNCHER, "Other") is None and parse_icon("<broken", "Clash of Clans") is None


class LaunchAdb:
    """The phone for a game start: the game comes to the front once a tap hits `icon` (or after `am start`)."""

    def __init__(self, icon=Box(36, 1916, 252, 144), front=False):
        self.icon, self.front = icon, front
        self.calls = []

    def guard(self):
        pass

    def key(self, code):
        self.calls.append(("key", code))

    def shell(self, *args):
        self.calls.append(("shell",) + args)
        if args[:2] == ("dumpsys", "window"):
            pkg = "com.supercell.clashofclans/GameApp" if self.front else "com.huawei.android.launcher/Home"
            return f"  mCurrentFocus=Window{{1 u0 {pkg}}}"
        return ""

    def uiautomator_dump(self):
        self.calls.append(("dump",))
        return LAUNCHER

    def launch(self, package):
        self.calls.append(("launch", package))
        self.front = True


class LaunchTouch:
    def __init__(self):
        self.starts = 0

    def start(self, w, h):
        self.starts += 1

    def close(self):
        pass


def launch_phone(adb, tmp_path):
    return Phone(adb, "com.supercell.clashofclans", LaunchTouch(), None, log=lambda m: None, label="Clash of Clans",
                 icon_file=tmp_path / "icon.json", sleep=lambda s: None, clock=iter(range(0, 10_000)).__next__)


def test_the_game_starts_from_its_icon_and_the_place_is_kept(tmp_path):
    adb = LaunchAdb()
    phone = launch_phone(adb, tmp_path)
    taps = []

    def tap(box):
        taps.append(box)
        adb.front = box == adb.icon
    assert phone.open_game(tap) == "icon" and taps == [adb.icon] and ("key", 3) in adb.calls
    assert json.loads((tmp_path / "icon.json").read_text())["box"] == [36, 1916, 252, 144]
    adb.front, adb.calls = False, []
    assert phone.open_game(tap) == "icon" and ("dump",) not in adb.calls   # the cached place: no launcher dump
    assert not any(c[0] == "launch" for c in adb.calls)


def test_a_moved_icon_is_looked_up_again_and_a_missing_one_falls_back_to_am_start(tmp_path):
    (tmp_path / "icon.json").write_text(json.dumps({"label": "Clash of Clans", "box": [500, 500, 100, 100]}))
    adb = LaunchAdb()
    phone = launch_phone(adb, tmp_path)

    def tap(box):
        adb.front = box == adb.icon
    assert phone.open_game(tap) == "icon" and ("dump",) in adb.calls
    adb2 = LaunchAdb(icon=Box(0, 0, 1, 1))
    phone = launch_phone(adb2, tmp_path / "x")
    (tmp_path / "x").mkdir()

    def miss(box):
        pass
    assert phone.open_game(miss) == "intent" and adb2.calls[-1] == ("launch", "com.supercell.clashofclans")
    assert launch_phone(LaunchAdb(front=True), tmp_path).open_game(miss) == "front"
