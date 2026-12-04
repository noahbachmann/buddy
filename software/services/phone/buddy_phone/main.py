"""buddy-phone: the Android phone's vitals on the bus for the panel's Phone tab (#122).

Every BUDDY_PHONE_CHECK_S one read-only `adb shell` run (vitals.SCRIPT) → retained `buddy/phone/state`, published
only on change. Never sends input, never wakes the screen: safe beside farmer and screener on the same phone.

Offline: `--once` prints one payload (on the Pi: `deploy/run.sh phone --once`).
"""

import argparse
import json
import sys
import time
from dataclasses import dataclass

from buddy_shared import lifecycle, systemd, topics
from buddy_shared.android import Adb, AdbError
from buddy_shared.config import env_int, env_string
from buddy_shared.mqtt import Mqtt

from .vitals import SCRIPT, parse


@dataclass
class Config:
    serial: str = ""
    check_s: int = 60
    apps: dict[str, str] | None = None   # front kind → package

    @classmethod
    def from_env(cls) -> "Config":
        d = cls()
        cfg = cls(serial=env_string("BUDDY_PHONE_SERIAL", d.serial), check_s=env_int("BUDDY_PHONE_CHECK_S", d.check_s),
                  # the phone services' own keys (one source); farmer's default package repeated: buddy_farmer
                  # isn't a dependency here (OpenCV, PyAV)
                  apps={"game": env_string("BUDDY_FARMER_GAME", "com.supercell.clashofclans"),
                        "screener": env_string("BUDDY_SCREENER_APP", "")})
        if cfg.check_s < 5:
            raise ValueError(f"BUDDY_PHONE_CHECK_S={cfg.check_s}: at least 5")
        return cfg


def read(adb: Adb, cfg: Config) -> dict:
    """link ok → the vitals; else just the link (offline | unauthorized | missing | error: adb up, the read failed)."""
    st = adb.state()
    if st != "device":
        return {"link": st}
    try:
        return parse(adb.shell(SCRIPT, timeout=20), time.time(), cfg.apps or {})
    except AdbError:
        return {"link": "error"}


def service(cfg: Config) -> int:
    mqtt = Mqtt("phone")
    if not mqtt.start():
        return 0
    adb = Adb(cfg.serial)
    published: dict | None = None
    next_read = 0.0
    while lifecycle.running():
        systemd.notify_watchdog()
        if time.monotonic() >= next_read:
            next_read = time.monotonic() + cfg.check_s
            state = read(adb, cfg)
            if state != published:
                mqtt.publish(topics.phone_state, json.dumps(state), qos=1, retain=True)
                if published is None or state["link"] != published["link"]:
                    mqtt.log(f"link {state['link']}")
                published = state
        lifecycle.sleep(5)
    mqtt.stop()
    return 0


def main() -> int:
    lifecycle.install_signal_handlers()
    p = argparse.ArgumentParser(prog="buddy-phone")
    p.add_argument("--once", action="store_true", help="print one payload, no MQTT")
    args = p.parse_args()
    try:
        cfg = Config.from_env()
    except ValueError as e:
        print(f"[phone] config: {e}", file=sys.stderr)
        return 1
    if args.once:
        print(json.dumps(read(Adb(cfg.serial), cfg), indent=1))
        return 0
    return service(cfg)


if __name__ == "__main__":
    sys.exit(main())
