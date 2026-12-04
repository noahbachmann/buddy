from pathlib import Path

from buddy_phone.main import Config, read
from buddy_phone.vitals import front_kind, parse
from buddy_shared.android import Adb

DUMP = (Path(__file__).parent / "dump-ane-lx1.txt").read_text()   # the P20 Lite, mid-raid, on USB (2026-12-04)
APPS = {"game": "com.supercell.clashofclans", "screener": "com.example.social"}


def test_real_dump():
    assert parse(DUMP, now=1_000_000.0, apps=APPS) == {
        "link": "ok", "model": "HUAWEI ANE-LX1", "android": "9",
        "battery": {"level": 74, "temp_c": 30.0, "charging": True, "plugged": "usb"},
        "screen": "on", "front": "game",
        "storage": {"free_gb": 40.2, "total_gb": 50.6},
        "ram": {"used_mb": (3874144 - 1390372) // 1024, "total_mb": 3874144 // 1024},
        "boot": round((1_000_000.0 - 397690.53) / 60) * 60,
        "wifi_dbm": -40,
    }


def test_screen_off_has_no_front():
    p = parse(DUMP.replace("mWakefulness=Awake", "mWakefulness=Asleep"), 0, APPS)
    assert p["screen"] == "off" and "front" not in p


def test_front_kinds():
    home = "com.huawei.android.launcher"
    assert front_kind("com.example.social", home, APPS) == "screener"
    assert front_kind(home, home, APPS) == "home"
    assert front_kind("StatusBar", home, APPS) == "lock"
    assert front_kind("com.android.chrome", home, APPS) == "other"
    assert front_kind("", home, APPS) == "none"
    assert front_kind("", home, {"screener": ""}) == "none"   # screener's app unset: never matches


def test_missing_sections_are_left_out():
    p = parse("@model\nHUAWEI\nANE-LX1\n@battery\nlevel: x\n@wifi\n wlan0: 0000   0.  -256.  -256\n", 0, APPS)
    assert p == {"link": "ok", "model": "HUAWEI ANE-LX1", "screen": "off"}


def fake_adb(state: tuple[int, bytes, bytes], shell: tuple[int, bytes, bytes]) -> Adb:
    return Adb(run=lambda cmd, _in, _t: state if cmd[1] == "get-state" else shell)


def test_read_link_states():
    cfg = Config(apps=APPS)
    assert read(fake_adb((1, b"", b"error: device unauthorized"), (0, b"", b"")), cfg) == {"link": "unauthorized"}
    assert read(fake_adb((1, b"", b"error: no devices/emulators found"), (0, b"", b"")), cfg) == {"link": "missing"}
    assert read(fake_adb((0, b"device\n", b""), (1, b"", b"closed")), cfg) == {"link": "error"}
    assert read(fake_adb((0, b"device\n", b""), (0, DUMP.encode(), b"")), cfg)["front"] == "game"
