from pathlib import Path

import numpy as np

from buddy_farmer.phone import Box, parse_battery, parse_dialog, parse_focus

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
