"""buddy-farmer: the service and its offline commands (#103).

Offline (no MQTT; on the Pi with buddy.env: `deploy/run.sh farmer --cmd …`):
    --cmd phone                   adb state, battery, focused window, a native dialog if one is up
    --cmd shot [name]             the screen from the stream → <data>/shots/<name>.png (taps nothing)
    --cmd open                    wake the phone, bring the game to the front
    --cmd tap <x> <y>             one human tap at screen px (landscape, full size)
    --cmd pinch                   one pinch-out (zooms the village fully out)
    --cmd close                   close the game, screen off
"""

import argparse
import random
import sys
import time

import cv2

from buddy_shared import lifecycle
from buddy_shared.android import Adb, AdbError, Stopped

from .config import Config
from .human import Human
from .phone import Box, Phone
from .stream import Stream
from .touch import Touch


def make_phone(cfg: Config, dev_ok: bool = True) -> Phone:
    adb = Adb(cfg.serial, guard=lambda: cfg.guard(lifecycle.running, dev_ok))
    touch = Touch(adb, str(cfg.share_dir / "buddy-farmer-touch"), adb.guard)
    stream = Stream(adb, cfg.share_dir, cfg.stream_size, cfg.stream_fps)
    return Phone(adb, cfg.package, touch, stream)


def cmd_phone(phone: Phone) -> None:
    print(f"adb: {phone.adb.state()}")
    b = phone.battery()
    print(f"battery: {b.level} %, {b.temp_c:.1f} °C, {'charging' if b.charging else 'not charging'}, "
          f"max {b.max_current_ma} mA")
    pkg, activity = phone.focus()
    print(f"focus: {pkg or '-'}{'/' + activity if activity else ''}; screen {'on' if phone.adb.screen_on() else 'off'}")
    if d := phone.dialog():
        print(f"dialog: {d.title!r} {d.message!r} buttons {list(d.buttons)}")


def cmd_shot(cfg: Config, phone: Phone, name: str) -> None:
    phone.stream.start()
    try:
        f = phone.stream.after(time.monotonic(), 3.0) or phone.stream.latest()
        if f is None:
            raise AdbError(f"no frame ({phone.stream.error or 'still screen?'})")
        out = cfg.data_dir / "shots"
        out.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = out / f"{name}.png"
        cv2.imwrite(str(path), f.image)
        print(f"{f.image.shape[1]}x{f.image.shape[0]} → {path}")
    finally:
        phone.stream.close()


def cmd_input(phone: Phone, args: list[str], what: str) -> None:
    """Dev's one-off gestures (the game must be in front: the helper reads its rotation)."""
    if not phone.game_in_front():
        raise AdbError("the game isn't in front (--cmd open)")
    phone.touch.install()
    phone.start_input()
    human = Human(random.Random())
    if what == "tap":
        x, y = int(args[0]), int(args[1])
        frames, at = human.tap(Box(x - 10, y - 10, 21, 21))
        phone.touch.run(frames)
        print(f"tapped {at[0]},{at[1]}")
    else:
        phone.touch.run(human.pinch_out((1140, 560), 650))
        print("pinched out")


def offline(cfg: Config, args: argparse.Namespace) -> int:
    phone = make_phone(cfg)
    try:
        if args.cmd == "phone":
            cmd_phone(phone)
        elif args.cmd == "shot":
            cmd_shot(cfg, phone, args.args[0] if args.args else time.strftime("%Y%m%d-%H%M%S"))
        elif args.cmd == "open":
            phone.open_game()
            print("game opened" if phone.game_in_front() else "launched; not in front yet")
        elif args.cmd in ("tap", "pinch"):
            cmd_input(phone, args.args, args.cmd)
        elif args.cmd == "close":
            phone.close_game()
            phone.screen_off()
            print("game closed, screen off")
        else:
            print(f"unknown --cmd {args.cmd}", file=sys.stderr)
            return 2
    except Stopped as e:
        print(f"stopped: {e}", file=sys.stderr)
        return 4
    except AdbError as e:
        print(f"phone: {e}", file=sys.stderr)
        return 5
    finally:
        phone.close()
    return 0


def main() -> int:
    lifecycle.install_signal_handlers()
    p = argparse.ArgumentParser(prog="buddy-farmer")
    p.add_argument("--cmd", help="phone | shot [name] | open | tap <x> <y> | pinch | close")
    p.add_argument("args", nargs="*")
    args = p.parse_args()
    try:
        cfg = Config.from_env()
    except ValueError as e:
        print(f"[farmer] config: {e}", file=sys.stderr)
        return 1
    if args.cmd:
        return offline(cfg, args)
    print("[farmer] service: not yet", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
