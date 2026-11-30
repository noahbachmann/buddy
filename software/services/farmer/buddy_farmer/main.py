"""buddy-farmer: the service and its offline commands (#103).

Offline (no MQTT; on the Pi with buddy.env: `deploy/run.sh farmer --cmd …`):
    --cmd phone                   adb state, battery, focused window, a native dialog if one is up
    --cmd shot [name]             the screen from the stream → <data>/shots/<name>.png (taps nothing)
    --cmd look [png…]             screen kind, marks and numbers: of the live screen, or of saved frames
    --cmd template <mark> [png]   cut a mark (layout.MARKS) from the live screen or a saved frame
    --cmd glyphs <number> <text> [png]   learn the digits of one number (layout.NUMBERS) showing <text>
    --cmd open                    wake the phone, bring the game to the front
    --cmd tap <x> <y>             one human tap at screen px (landscape, full size)
    --cmd pinch                   one pinch-out (zooms the village fully out)
    --cmd close                   close the game, screen off
"""

import argparse
import random
import sys
import time
from pathlib import Path

import cv2

from buddy_shared import lifecycle
from buddy_shared.android import Adb, AdbError, Stopped

from .config import Config
from .digits import Reader
from .human import Human
from .layout import MARKS, NUMBERS
from .phone import Box, Phone
from .screens import actions, classify
from .stream import Stream
from .templates import Templates
from .touch import Touch


def make_phone(cfg: Config, dev_ok: bool = True, log=print) -> Phone:
    """`dev_ok`: Dev's commands work during a hold (that's how Dev looks at what held); the loop's don't."""
    adb = Adb(cfg.serial, guard=lambda: cfg.guard(lifecycle.running, dev_ok))
    touch = Touch(adb, str(cfg.share_dir / "buddy-farmer-touch"), adb.guard)
    stream = Stream(adb, cfg.share_dir, cfg.stream_size, cfg.stream_fps, log=log)
    return Phone(adb, cfg.package, touch, stream, log=log)


# --- offline commands ---

def cmd_phone(phone: Phone) -> None:
    print(f"adb: {phone.adb.state()}")
    b = phone.battery()
    print(f"battery: {b.level} %, {b.temp_c:.1f} °C, {'charging' if b.charging else 'not charging'}, "
          f"max {b.max_current_ma} mA")
    pkg, activity = phone.focus()
    print(f"focus: {pkg or '-'}{'/' + activity if activity else ''}; screen {'on' if phone.adb.screen_on() else 'off'}")
    if d := phone.dialog():
        print(f"dialog: {d.title!r} {d.message!r} buttons {list(d.buttons)}")


def live_frame(phone: Phone):
    phone.stream.start()
    try:
        f = phone.stream.after(time.monotonic(), 3.0) or phone.stream.latest()
        if f is None:
            raise AdbError(f"no frame ({phone.stream.error or 'still screen?'})")
        return f.image
    finally:
        phone.stream.close()


def frames_from(paths: list[str], phone: Phone | None):
    """(name, frame) for saved PNGs, else one live frame."""
    if paths:
        for p in paths:
            img = cv2.imread(p)
            if img is None:
                raise AdbError(f"{p}: not an image")
            yield Path(p).stem, img
    else:
        assert phone is not None
        yield "live", live_frame(phone)


def describe(cfg: Config, name: str, frame, dialog=None, in_front=True) -> list[str]:
    tpl = Templates(cfg.templates_dir)
    reader = Reader(cfg.templates_dir / "glyphs")
    s = classify(frame, tpl, dialog, in_front)
    out = [f"{name}: {s.kind.value}" + (f" (dialog {s.dialog.title!r})" if s.dialog else "")
           + f"; taps: {', '.join(actions(s)) or '-'}"]
    if frame is not None:
        marks = " ".join(f"{k} {v:.2f}" for k, v in sorted(s.scores.items(), key=lambda kv: -kv[1]))
        out.append(f"  marks: {marks or '-'}")
        nums = {k: reader.read(frame, b) for k, b in NUMBERS.items()}
        out.append("  numbers: " + " ".join(f"{k}={v if v is not None else '?'}" for k, v in nums.items()))
    if missing := tpl.missing():
        out.append(f"  no template yet: {' '.join(missing)}")
    if not reader.glyphs:
        out.append("  no glyphs yet: --cmd glyphs <number> <text>")
    return out


def cmd_look(cfg: Config, phone: Phone, paths: list[str]) -> None:
    if paths:
        for name, frame in frames_from(paths, None):
            print("\n".join(describe(cfg, name, frame)))
        return
    in_front = phone.game_in_front()
    dialog = phone.dialog() if in_front else None
    frame = live_frame(phone) if in_front and dialog is None else None
    print("\n".join(describe(cfg, "live", frame, dialog, in_front)))


def cmd_template(cfg: Config, phone: Phone, args: list[str]) -> None:
    name = args[0]
    if name not in MARKS:
        raise SystemExit(f"unknown mark {name!r}; layout.MARKS: {' '.join(MARKS)}")
    _, frame = next(frames_from(args[1:2], phone))
    crop = Templates(cfg.templates_dir).cut(name, frame)
    print(f"{name}: {crop.shape[1]}x{crop.shape[0]} px from a {frame.shape[1]} px frame → {cfg.templates_dir}")


def cmd_glyphs(cfg: Config, phone: Phone, args: list[str]) -> None:
    number, text = args[0], args[1]
    if number not in NUMBERS:
        raise SystemExit(f"unknown number {number!r}; layout.NUMBERS: {' '.join(NUMBERS)}")
    _, frame = next(frames_from(args[2:3], phone))
    reader = Reader(cfg.templates_dir / "glyphs")
    added = reader.learn(frame, NUMBERS[number], text)
    print(f"{number} {text!r}: {added} new glyphs, {len(reader.glyphs)} in all; reads back "
          f"{reader.read(frame, NUMBERS[number])!r}")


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
            out = cfg.data_dir / "shots"
            out.mkdir(parents=True, exist_ok=True, mode=0o700)
            path = out / f"{args.args[0] if args.args else time.strftime('%Y%m%d-%H%M%S')}.png"
            frame = live_frame(phone)
            cv2.imwrite(str(path), frame)
            print(f"{frame.shape[1]}x{frame.shape[0]} → {path}")
        elif args.cmd == "look":
            cmd_look(cfg, phone, args.args)
        elif args.cmd == "template":
            cmd_template(cfg, phone, args.args)
        elif args.cmd == "glyphs":
            cmd_glyphs(cfg, phone, args.args)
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
    p.add_argument("--cmd", help="phone | shot [name] | look [png…] | template <mark> [png] | glyphs <number> <text> "
                                 "[png] | open | tap <x> <y> | pinch | close")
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
