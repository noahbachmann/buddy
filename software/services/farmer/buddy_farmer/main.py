"""buddy-farmer: the service and its offline commands (#103).

Offline (no MQTT; on the Pi with buddy.env: `deploy/run.sh farmer --cmd …`):
    --cmd phone                   adb state, battery, focused window, a native dialog if one is up
    --cmd shot [name]             the screen from the stream → <data>/shots/<name>.png (taps nothing)
    --cmd look [png…]             screen kind, marks and numbers: of the live screen, or of saved frames
    --cmd template <mark> [png] [x y w h]   cut a mark (layout.MARKS) from the live screen or a saved frame; a box
                                  (full px) for marks without a fixed place (builder menu rows: row_<name>)
    --cmd glyphs <number> <text> [png]   learn the digits of one number (layout.NUMBERS) showing <text>
                                  (run_time#N: the builder menu's Nth running row, #143)
    --cmd fixtures                score the screen model on the host's checked screenshots (fixtures.py)
    --cmd fixture <name> <kind> [number=text …] [png]   add the live frame (or a png) with values checked by eye
    --cmd plan [date]             today's (or that day's) plan
    --cmd open                    wake the phone, bring the game to the front
    --cmd tap <x> <y>             one human tap at screen px (landscape, full size)
    --cmd pinch                   one pinch-out (zooms the village fully out)
    --cmd swipe <x0> <y0> <x1> <y1>   one curved stroke (scrolls a list; rests at the end: no fling)
    --cmd close                   close the game, screen off
    --cmd session <minutes> [idle|scout|farm]   one session now, like the service would run it (default idle,
                                  BUDDY_FARMER_MODE ignored)
    --cmd base <th>               apply TH's first layout link (the game in front, the village shown): inactive slot,
                                  tray buildings placed, saved, set active
    --cmd upgrades [g e d free]   the upgrade plan for the last Data Export read (village.json) and that loot
    --cmd gamedata                the installed game version's CSVs out of its APKs on the phone (#144), older dropped
    --cmd cleanup                 drop saved frames, shots, walks and DB rows older than BUDDY_FARMER_KEEP_DAYS
    --cmd gems [days]             the gem ledger: changes by source, gems a day, when the next builder's hut is paid
    --cmd loot [days] [g e d]     the scouted offers: percentiles, search cost and time, the threshold that pays
                                  most per hour (value weights per gold, elixir, dark; default 1 1 0)

Service (no flags): retained state, `stop|pause|resume` on buddy/farmer/cmd, Dev's Telegram answers; the day loop
(day.py) on a worker thread when BUDDY_FARMER_MODE is idle, scout or farm.
"""

import argparse
import datetime as dt
import json
import queue
import random
import subprocess
import sys
import threading
import time
from pathlib import Path

import cv2

from buddy_shared import lifecycle, systemd, topics
from buddy_shared.android import Adb, AdbError, Stopped
from buddy_shared.mqtt import Mqtt

from .config import GAME, GAME_LABEL, Config
from .day import Day, read_finishes
from .dayplan import day_seed, make_plan, parse_clock_range, parse_hours
from . import digits
from .digits import Reader
from .human import DELAYS, Human
from .hub import Hub
from .layout import MARKS, NUMBERS, RUN_PITCH
from .loot import MIN_SAMPLE, Need, Offer, best_threshold, percentiles, raid_stats
from .phone import Box, Phone
from .screens import actions, classify
from .session import Limits, Session
from .store import Store
from .stream import Stream
from .templates import Templates
from .touch import Touch
from .bases import Bases
from .upgrades import load_gamedata
from .upkeep import Upkeep
from .village import Village


def make_phone(cfg: Config, dev_ok: bool = True, log=print) -> Phone:
    """`dev_ok`: Dev's commands work during a hold (that's how Dev looks at what held); the loop's don't."""
    adb = Adb(cfg.serial, guard=lambda: cfg.guard(lifecycle.running, dev_ok))
    touch = Touch(adb, str(cfg.share_dir / "buddy-farmer-touch"), adb.guard)
    stream = Stream(adb, cfg.share_dir, cfg.stream_size, cfg.stream_fps, log=log)
    label = GAME_LABEL if cfg.package == GAME else ""   # another package: no label known, `am start`
    return Phone(adb, cfg.package, touch, stream, log=log, label=label, icon_file=cfg.icon_file)


def make_session(cfg: Config, phone: Phone, store: Store, hub: Hub, log=print, on_status=lambda: None,
                 mode: str | None = None) -> Session:
    s = Session(phone, Templates(cfg.templates_dir), Reader(cfg.templates_dir / "glyphs"),
                Human(random.Random()), store, hub,
                Limits(battery_min=cfg.battery_min, temp_pause_c=cfg.temp_pause_c, scout_day=cfg.scout_day,
                       scout_gold_min=cfg.scout_gold_min, raid_day=cfg.raid_day, min_offer=cfg.min_offer,
                       sell_full=cfg.sell_full == "on"),
                cfg.data_dir / "unknown", log=log, on_status=on_status, mode=mode or cfg.mode)
    s.village = Village.from_config(s, cfg, log)
    return s


def screener_active() -> bool:
    """screener drives the same phone (#101): never both."""
    try:
        r = subprocess.run(["systemctl", "--user", "is-active", "buddy@screener"], capture_output=True, text=True,
                           timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.stdout.strip() in ("active", "activating", "reloading")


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


def reader_for(cfg: Config, number: str) -> Reader:
    """Numbers in their own font (`digits.FONTS`) read with their glyphs."""
    return digits.reader_for(cfg.templates_dir / "glyphs", number)


def describe(cfg: Config, name: str, frame, dialog=None, in_front=True) -> list[str]:
    tpl = Templates(cfg.templates_dir)
    reader = Reader(cfg.templates_dir / "glyphs")
    s = classify(frame, tpl, dialog, in_front)
    out = [f"{name}: {s.kind.value}" + (f" (dialog {s.dialog.title!r})" if s.dialog else "")
           + f"; taps: {', '.join(actions(s)) or '-'}"]
    if frame is not None:
        marks = " ".join(f"{k} {v:.2f}" for k, v in sorted(s.scores.items(), key=lambda kv: -kv[1]))
        out.append(f"  marks: {marks or '-'}")
        nums = {k: reader_for(cfg, k).read(frame, b) for k, b in NUMBERS.items()}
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
    pngs = [a for a in args[1:] if a.endswith(".png")]
    nums = [int(a) for a in args[1:] if not a.endswith(".png")]
    if nums and len(nums) != 4:
        raise SystemExit("--cmd template <mark> [png] [x y w h]")
    _, frame = next(frames_from(pngs, phone))
    crop = Templates(cfg.templates_dir).cut(name, frame, Box(*nums) if nums else None)
    print(f"{name}: {crop.shape[1]}x{crop.shape[0]} px from a {frame.shape[1]} px frame → {cfg.templates_dir}")


def cmd_glyphs(cfg: Config, phone: Phone, args: list[str]) -> None:
    number, text = args[0], args[1]
    number, _, row = number.partition("#")   # run_time#2: the builder menu's second running row (#143)
    if number not in NUMBERS:
        raise SystemExit(f"unknown number {number!r}; layout.NUMBERS: {' '.join(NUMBERS)}")
    _, frame = next(frames_from(args[2:3], phone))
    reader = reader_for(cfg, number)
    b = NUMBERS[number]
    box = Box(b.x, b.y + (int(row) - 1) * RUN_PITCH, b.w, b.h) if row else b
    added = reader.learn(frame, box, text)
    print(f"{number} {text!r}: {added} new glyphs, {len(reader.glyphs)} in all; reads back "
          f"{reader.read(frame, box)!r}")


def cmd_plan(cfg: Config, args: list[str]) -> None:
    store = Store(cfg.db_path)
    day = Day(cfg, store, lambda until: "", lambda: (100, 25.0), lambda: False, lambda k, w: None)
    if args:
        d = dt.date.fromisoformat(args[0])
        p = make_plan(d, day_seed(d, day._secret(), cfg.seed), parse_hours(cfg.day_h), parse_clock_range(cfg.sleep),
                      cfg.jitter_min)
    else:
        p = day.plan(time.time())
    f = lambda t: time.strftime("%H:%M", time.localtime(t))   # noqa: E731
    print(f"{p.day} ({p.kind} day): awake {f(p.wake)}–{f(p.bed)}, drawn {p.play_h:.1f} h, planned "
          f"{p.planned_min / 60:.1f} h in {len(p.sessions)} sessions")
    print("  " + "  ".join(f"{f(s.start)}–{f(s.end)}" + (f" (from {f(s.moved)})" if s.moved else "")
                           + (" (drop-in)" if s.drop else "") for s in p.sessions))


def cmd_day(cfg: Config, args: list[str]) -> int:
    """A day's sessions against its plan: #103's "done when" (inside the hours, holds only for new screens)."""
    from .day import review
    store = Store(cfg.db_path)
    day = Day(cfg, store, lambda until: "", lambda: (100, 25.0), lambda: False, lambda k, w: None)
    p = day.stored_plan(args[0]) if args else day.plan(time.time())
    if p is None:
        raise SystemExit(f"no stored plan for {args[0]} (the last 8 days are kept)")
    since, until = p.wake - 3600, p.bed + 6 * 3600
    r = review(p, store.sessions(since), store.session_events(since, until))
    print("\n".join(r.lines()))
    if line := battery_line(store.battery(since, until), cfg.temp_pause_c):
        print(line)
    return 0 if not (r.holds or r.outside) else 1


def battery_line(rows: list[tuple], pause_c: float) -> str | None:
    """The day's battery heat in sessions: median, highest, readings at the pause limit and 2 °C under it."""
    if not rows:
        return None
    temps = sorted(r[3] for r in rows)
    near = sum(t >= pause_c - 2 for t in temps)
    at = sum(t >= pause_c for t in temps)
    return (f"  battery: {len(temps)} readings, median {temps[len(temps) // 2]:.1f} °C, max {temps[-1]:.1f} °C; "
            f"≥ {pause_c - 2:g} °C {near}×, ≥ {pause_c:g} °C (pause) {at}×")




def cmd_loot(cfg: Config, args: list[str]) -> None:
    days = float(args[0]) if args else 30
    need = Need(*(float(a) for a in args[1:4])) if len(args) >= 4 else Need()
    rows = Store(cfg.db_path).searches(time.time() - days * 86400)
    read = [r for r in rows if r[1] is not None and r[2] is not None]
    costs = [r[4] for r in rows if r[4] is not None]
    secs = [r[5] for r in rows if r[5] is not None]
    print(f"{len(rows)} searches in {days:g} days, {len(rows) - len(read)} unread")
    if costs:
        print(f"gold per search: median {percentiles(costs, (50,))[50]}, {sum(costs)} in all")
    if secs:
        print(f"seconds per search (tap → offer read): {percentiles(secs, (10, 50, 90))}")
    for name, vals in (("gold", [r[1] for r in read]), ("elixir", [r[2] for r in read]),
                       ("dark", [r[3] for r in read if r[3] is not None]),
                       (f"value {need}", [need.value(Offer(r[1], r[2], r[3])) for r in read])):
        if vals:
            print(f"{name} ({len(vals)}): " + " ".join(f"p{p} {v:,.0f}" for p, v in percentiles(vals).items()))
    if not (read and costs and secs):
        return
    # a search in a farming loop: the measured tap → offer read, then the look at the offer
    # median like the service's threshold: one stale gold reading made a search "cost" −400k (12-02, 12-04)
    cost, search_s = percentiles(costs, (50,))[50], sum(secs) / len(secs) + DELAYS["offer"][0]
    rs = raid_stats(Store(cfg.db_path).raids(time.time() - days * 86400), need)
    for cap in (None, 60):
        t = best_threshold([need.value(Offer(r[1], r[2], r[3])) for r in read], cost, search_s, rs.raid_s, rs.win,
                           cost_weight=need.gold, max_search_s=cap)
        if t is None:
            print(f"no threshold (needs ≥ {MIN_SAMPLE} read offers, and one that pays)")
            return
        print(f"threshold{f' (search ≤ {cap} s)' if cap else ''}: value ≥ {t.value:,.0f} (top {t.share:.0%}), "
              f"{t.searches:.1f} searches = {t.search_s:.0f} s per raid, net {t.net:,.0f} per raid, "
              f"{t.per_hour:,.0f} per hour (raid {rs.raid_s:.0f} s, win {rs.win:.0%}"
              f"{f' over {rs.raids} raids' if rs.raids else ' ⚠️ assumed: no raid stored'})")


def cmd_gems(cfg: Config, args: list[str]) -> None:
    from .gems import summarize
    days = float(args[0]) if args else 30
    store, now = Store(cfg.db_path), time.time()
    since = now - days * 86400
    rows = store.gems(since)
    for ts, g, d, src in rows[-20:]:
        print(f"  {time.strftime('%m-%d %H:%M', time.localtime(ts))}  {g:>6}  {'' if d is None else f'{d:+d}':>6}  {src}")
    r = store.last_reading() or {}
    gd = load_gamedata(cfg.gamedata_dir)
    print("\n".join(summarize(rows, now, since, r.get("builders_total"),
                              gd.hut_price if gd else lambda n: None).lines()))


def cmd_upgrades(cfg: Config, args: list[str]) -> None:
    from .inventory import load
    from .planner import WALL_FREE_TOP, plan, progress
    gd = load_gamedata(cfg.gamedata_dir)
    if gd is None:
        raise SystemExit(f"no game data in {cfg.gamedata_dir}")
    inv = load(cfg.model_file, cfg.village_file, gd)
    if inv is None:
        raise SystemExit(f"no {cfg.village_file}: a session with BUDDY_FARMER_UPGRADES=on reads it")
    if len(args) >= 4:
        have, free = dict(zip(("gold", "elixir", "dark"), (int(a) for a in args[:3]))), int(args[3])
    else:
        r = Store(cfg.db_path).last_reading() or {}
        have, free = {k: int(r.get(k) or 0) for k in ("gold", "elixir", "dark")}, int(r.get("builders_free") or 0)
    from .questions import TOWN_HALL, Question
    th_yes = max(cfg.th_yes, Question.of(cfg.data_dir, TOWN_HALL).yes())
    inv.settle(time.time())
    researching = any(x.item.kind in ("unit", "spell") for x in inv.running())   # the model's view of the lab
    from .upgrades import timing
    from .pace import Pace
    tm = timing(cfg.plan_file, time.time(), Pace(cfg.pace_file).of("builder"))
    p = plan(inv, gd, have, free, lab_free=not researching, th_yes=inv.th + 1 <= th_yes, timing=tm)
    now = time.time()
    age = (now - inv.ts) / 3600 if inv.ts else float("nan")
    print(f"TH{inv.th}, export {age:.1f} h old; {have}, {free} free builders")
    if inv.due is not None:
        print(f"  next export {time.strftime('%m-%d %H:%M', time.localtime(inv.due))}"
              + (f", the model off: {inv.dirty}" if inv.dirty else ""))
    pr = progress(inv, gd)
    print(f"  done at TH{inv.th}: builders {pr['builders']} %, lab {pr['lab']} %, walls {pr['walls']} %")
    if tm is not None:
        last = time.strftime("%H:%M", time.localtime(tm.last)) if tm.last else "now"
        print(f"  timing: the day's last session {last}")
    for x in inv.running():
        end = inv.end_of(x)
        print(f"  running: {x.item.name} {x.level} "
              + (f"({(end - now) / 3600:.1f} h left)" if end is not None else "(end unknown)"))
    if p.lab:
        print(f"  research: {p.lab}")
    for st in p.builder:
        print(f"  start: {st}")
    for st in p.later:
        print(f"  at the last session: {st}")
    for r_, st in p.waiting.items():
        print(f"  waits for {'a builder' if have.get(r_, 0) >= st.cost else r_}: {st}")
    if p.walls:
        print(f"  walls: {len(p.walls)} pieces")
    if p.th_question:
        print(f"  ask Dev (rule 3): {p.th_question}")
    if p.walls_wait:
        print(f"  walls past {WALL_FREE_TOP} wait for: {', '.join(p.walls_wait)}")
    if p.th_waits:
        print(f"  TH{inv.th + 1} waits for: {', '.join(p.th_waits)}")
    if p.place:
        print(f"  new pieces to place: {p.place}")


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
    elif what == "swipe":
        x0, y0, x1, y1 = (int(a) for a in args[:4])
        phone.touch.run(human.path((x0, y0), (x1, y1), 450, hold_end_ms=250))
        print(f"swiped {x0},{y0} → {x1},{y1}")
    else:
        phone.touch.run(human.pinch_out((1140, 560), 650))
        print("pinched out")


def offline(cfg: Config, args: argparse.Namespace) -> int:
    if args.cmd == "plan":
        cmd_plan(cfg, args.args)
        return 0
    if args.cmd == "day":
        return cmd_day(cfg, args.args)
    if args.cmd == "loot":
        cmd_loot(cfg, args.args)
        return 0
    if args.cmd == "gems":
        cmd_gems(cfg, args.args)
        return 0
    if args.cmd == "upgrades":
        cmd_upgrades(cfg, args.args)
        return 0
    if args.cmd == "cleanup":
        print(Upkeep(cfg, Store(cfg.db_path), None).prune())
        return 0
    if args.cmd == "gamedata":
        print(Upkeep(cfg, Store(cfg.db_path), Adb(cfg.serial), log=lambda m: None).gamedata() or "game data up to date")
        return 0
    if args.cmd == "fixtures":
        from .fixtures import check
        n, wrong = check(cfg.fixtures_dir, cfg.templates_dir)
        print("\n".join(wrong + [f"{n - len({w.split(':')[0] for w in wrong})} of {n} screens right"]))
        return 0 if not wrong else 1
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
        elif args.cmd == "fixture":
            from .fixtures import add
            pngs = [a for a in args.args[2:] if a.endswith(".png")]
            nums = dict(a.split("=", 1) for a in args.args[2:] if "=" in a)
            _, frame = next(frames_from(pngs, phone))
            print(add(cfg.fixtures_dir, args.args[0], frame, args.args[1], nums))
        elif args.cmd == "base":
            store = Store(cfg.db_path)
            hub = Hub(cfg, lambda topic, msg: print(f"(would send to Dev) {msg.get('text', msg)}"))
            s = make_session(cfg, phone, store, hub, mode="idle")
            phone.stream.start()
            phone.start_input()
            ok = Bases(s, cfg.data_dir / "bases-state.json").apply(int(args.args[0]))
            print("active" if ok else "not applied (see events)")
        elif args.cmd == "open":
            phone.open_game()
            print("game opened" if phone.game_in_front() else "launched; not in front yet")
        elif args.cmd in ("tap", "pinch", "swipe"):
            cmd_input(phone, args.args, args.cmd)
        elif args.cmd == "close":
            phone.close_game()
            phone.screen_off()
            print("game closed, screen off")
        elif args.cmd == "session":
            if screener_active():
                print("screener is running: it owns the phone", file=sys.stderr)
                return 2
            store = Store(cfg.db_path)
            hub = Hub(cfg, lambda topic, msg: print(f"(would send to Dev) {msg.get('text', msg)}"))
            mode = args.args[1] if len(args.args) > 1 else "idle"
            if mode not in ("idle", "scout", "farm"):
                raise SystemExit("--cmd session <minutes> [idle|scout|farm]")
            s = make_session(cfg, make_phone(cfg, dev_ok=False), store, hub, mode=mode)
            reason = s.run(time.time() + float(args.args[0]) * 60, manual=True)
            print(f"ended: {reason}; {s.status.inputs} inputs, {s.status.collected} collections, "
                  f"{s.status.searches} searches, {s.status.raids} raids, last reading {s.status.reading}")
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


# --- the service ---

def service(cfg: Config) -> int:
    events: queue.Queue = queue.Queue()
    mqtt = Mqtt("farmer")
    mqtt.subscribe(topics.farmer_cmd, lambda _t, payload: events.put(("cmd", payload)))
    mqtt.subscribe(topics.messenger_event, lambda _t, payload: events.put(("answer", payload)))
    if not mqtt.start():
        return 0
    hub = Hub(cfg, lambda topic, msg: events.put(("publish", (topic, msg))))
    store = Store(cfg.db_path)
    shown = Shown(cfg, store)
    closed = store.close_open(time.time())
    if closed:
        mqtt.log(f"{closed} session(s) left open by a restart, closed")
    adb = Adb(cfg.serial)
    wake = threading.Event()
    worker_state: dict = {"day": None, "session": None, "died": False}

    def worker() -> None:
        wstore = Store(cfg.db_path)   # sqlite: one connection per thread

        upkeep = Upkeep(cfg, wstore, adb, log=mqtt.log)

        def run_session(until: float, drop: bool = False) -> str:
            """`drop`: a drop-in after an upgrade's finish (#136): upgrades and rewards, no raids or scouting."""
            upkeep.run()   # the game data for the installed version, the daily cleanup (#144)
            phone = make_phone(cfg, dev_ok=False, log=mqtt.log)
            s = make_session(cfg, phone, wstore, hub, log=mqtt.log, on_status=lambda: events.put(("state", None)),
                             mode="idle" if drop else None)
            worker_state["session"] = s
            try:
                return s.run(until)
            finally:
                worker_state["session"] = None

        def battery() -> tuple[int, float]:
            b = make_phone(cfg).battery()
            return b.level, b.temp_c
        def tidy() -> None:
            """A break or night starts: the game left on screen (a resumed hold, a restart mid-session, Dev's
            walk) goes dark. Only the game: another app in front is Dev's."""
            if cfg.mode_now() == "active" and adb.screen_on() and adb.foreground() == cfg.package:
                adb.screen_off()
                mqtt.log("break: the game was on screen, screen off")
        day = Day(cfg, wstore, run_session, battery, screener_active, hub.hold, log=mqtt.log,
                  finishes=lambda: read_finishes(cfg.finishes_file), tidy=tidy)
        worker_state["day"] = day
        while lifecycle.running():
            try:
                wait = day.step()
            except AdbError as e:
                mqtt.log(f"phone: {e}")
                wait = cfg.check_s
            except Exception as e:   # noqa: BLE001: the service stays up (state, stop/resume); Dev looks
                mqtt.log(f"day loop died: {type(e).__name__}: {e}")
                worker_state["died"] = True
                events.put(("state", None))
                return
            events.put(("state", None))
            wake.wait(wait)
            wake.clear()
    threading.Thread(target=worker, name="day", daemon=True).start()

    published = None
    reason = ""
    phone_state = "?"
    next_check = 0.0
    while lifecycle.running():
        systemd.notify_watchdog()
        if time.monotonic() >= next_check and worker_state["session"] is None:
            st = adb.state()
            phone_state = "ok" if st == "device" else st
            next_check = time.monotonic() + cfg.check_s
        state = state_payload(cfg, worker_state, phone_state, hub, shown)
        if reason:
            state["reason"] = reason
        if state != published:
            mqtt.publish(topics.farmer_state, json.dumps(state), qos=1, retain=True)
            if published is None or state["state"] != published.get("state"):
                mqtt.log(f"state {state['state']}, phone {phone_state}")
            published = state
        try:
            kind, payload = events.get(timeout=5)
        except queue.Empty:
            continue
        if kind == "publish":
            mqtt.publish(payload[0], json.dumps(payload[1]), qos=1)
            continue
        if kind == "state":
            continue
        try:
            msg = json.loads(payload)
        except ValueError:
            msg = {}
        if not isinstance(msg, dict):
            msg = {}
        action = msg.get("action", "") if kind == "cmd" else hub.answer(msg)
        if action is None:
            continue
        reason = handle(cfg, action, hub, "on Telegram" if kind == "answer" else "over MQTT") or ""
        wake.set()
    mqtt.publish(topics.farmer_state, json.dumps({"state": "offline", "mode": cfg.mode, "phone": phone_state}),
                 qos=1, retain=True)
    mqtt.stop()
    return 0


class Shown:
    """What the panel keeps between sessions (#122): the last HUD reading (the store's at start, then each
    session's) and the village's progress and caps from the last Data Export (worked out again when it changes)."""

    def __init__(self, cfg: Config, store: Store):
        self.cfg = cfg
        r = store.last_reading() or {}
        self.reading: dict = {k: r[k] for k in ("gold", "elixir", "dark", "gems") if r.get(k) is not None}
        if r.get("builders_total"):
            self.reading["builders"] = [r["builders_free"], r["builders_total"]]
        self._mtime: float | None = None
        self._village: dict | None = None

    def update(self, reading: dict) -> None:
        if reading:
            self.reading = {k: reading[k] for k in ("gold", "elixir", "dark", "gems", "builders") if k in reading}

    def village(self) -> dict | None:
        """{th, builders, lab, walls (% done), caps: {gold, elixir, dark}}; None without an export or game data."""
        mtimes = []
        for f in (self.cfg.model_file, self.cfg.village_file):
            try:
                mtimes.append(f.stat().st_mtime)
            except OSError:
                pass
        if not mtimes:
            return None
        mtime = max(mtimes)
        if mtime != self._mtime:
            from .inventory import load
            from .planner import progress
            self._mtime, self._village = mtime, None
            gd = load_gamedata(self.cfg.gamedata_dir)
            inv = load(self.cfg.model_file, self.cfg.village_file, gd) if gd is not None else None
            if inv is not None:
                self._village = {**progress(inv, gd), "caps": inv.caps()}
        return self._village


def state_payload(cfg: Config, w: dict, phone: str, hub: Hub, shown: Shown) -> dict:
    """buddy/farmer/state: counts and kinds only, never a name or a screenshot (the panel has no login, D19)."""
    day: Day | None = w["day"]
    out: dict = {"state": "failed" if w["died"] else (day.state.state if day else "idle"), "mode": cfg.mode,
                 "phone": phone}
    if day is not None:
        if day.state.until:
            out["until"] = round(day.state.until)
        if day.state.plan:
            out["plan"] = day.state.plan
        if day.state.last_end:
            out["last_end"] = day.state.last_end
    if (h := hub.held()) and out["state"] == "hold":
        out["hold"] = h.get("kind", "")
    s: Session | None = w["session"]
    if s is not None:
        st = s.status
        out["session"] = {"phase": st.phase, "screen": st.screen, "inputs": st.inputs, "collected": st.collected,
                          "searches": st.searches, "raids": st.raids}
        if st.battery:
            out["battery"] = st.battery
        shown.update(st.reading)
    if shown.reading:
        out["reading"] = shown.reading
    if (v := shown.village()) is not None:
        out["village"] = v
    return out


def handle(cfg: Config, action: str, hub: Hub, how: str) -> str | None:
    """stop: the stop file (survives restarts; the session ends before its next input); pause: Dev uses the phone;
    resume: both off, and a hold for Dev."""
    cfg.data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    if action == "stop":
        cfg.stop_file.touch()
    elif action == "pause":
        cfg.pause_file.touch()
    elif action == "noted":   # an answer stored by the hub (the hut or Town Hall question)
        pass
    elif action == "resume":
        cfg.stop_file.unlink(missing_ok=True)
        cfg.pause_file.unlink(missing_ok=True)
        hub.resumed(how)
    else:
        return f"unknown action {action[:20]!r}"
    return None


def main() -> int:
    lifecycle.install_signal_handlers()
    p = argparse.ArgumentParser(prog="buddy-farmer")
    p.add_argument("--cmd", help="phone | shot [name] | look [png…] | template <mark> [png] | glyphs <number> <text> "
                                 "[png] | fixtures | fixture <name> <kind> [n=t…] [png] | plan [date] | day [date] | open | tap <x> <y> | pinch "
                                 "| close | session <minutes> [idle|scout|farm] | gems [days] | loot [days] [g e d]")
    p.add_argument("args", nargs="*")
    args = p.parse_args()
    try:
        cfg = Config.from_env()
    except ValueError as e:
        print(f"[farmer] config: {e}", file=sys.stderr)
        return 1
    if args.cmd:
        return offline(cfg, args)
    return service(cfg)


if __name__ == "__main__":
    sys.exit(main())
