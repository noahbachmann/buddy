"""One play session (#103): open the game, collect, idle like a person, log off. In `scout` mode also sittings of
dry scouting (#104): Find a Match, read each offered base's loot, Next, …, End: never a troop dropped. In `farm`
mode raids instead (#104): search until an offer clears the threshold, check the farming army once per session
(fixed in My Army if it isn't 10 Dragons, 3 Rage + 1 Poison), drop the Dragons along the busiest side, the first
Rage where they meet the base, the others and the Poison further along their path, End Battle once the loot stalls
after a star, read the results into the raids table, Return Home.

Every decision rests on a screen read twice the same from two frames (`look`). Taps go only through
`screens.target()` (the allowlist) and `human` (where, how long, when). The session ends at its planned end, once
nothing is left to do (#136: no raid or scouting sitting to wait for; a short tail, then log off: a person closes the
game, a bot idles it with taps), on a safety limit (battery, heat), when the game says another device took over or
it's in maintenance, or on a hold for Dev (an unknown screen, an update). `Stopped` (the kill switch) ends it without
another input.

The game starts from the launcher's icon like a person's (#136), and a log-off leaves it with Home: only a view left
zoomed in by the builder menu closes it (`_dirty`), so the next game start shows the start view.
"""

import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import cv2

from buddy_shared.android import AdbError, Stopped

from . import army as armymod
from . import colours, deploy
from . import hub as hubmod
from . import digits
from .digits import Reader
from .human import Human
from .layout import (ARMY_HEROES_BANG, COLOURED, DEFENSE_STARS, HERO_NAMES, HERO_PICKS, HERO_TICKS, NUMBERS,
                     REWARD_PICK_FULL, STAR_BRIGHT, STARS)
from .loot import Need, Offer, best_threshold, raid_stats
from .screens import HEROES, LEAVE, Forbidden, Kind, Screen, actions, classify, pick_dx, shifted, stroke, target
from .rewards import Rewards
from .store import Store
from .templates import Templates

GEM_SOURCE_S = 600   # a gem change is put down to what the session did this long before it
PICK_TAPS = 3       # "Pick a Reward!" still there after this many taps in a row → hold (the screen after it unseen)
NO_ATTACK_HOLD = 2   # My Army without Attack! this often in a session → hold (12-04: a tutorial hid it 2 days)
RAID_ROOM = 300_000  # room a raid needs, gold-equivalents (offers ~530k, ~half won; dark by `Need.of_caps`)
MIN_PAN = 200       # full px: a shorter drag isn't worth a look (`pan_by`'s clip)
HUD_SETTLE = 10      # HUD read pairs tried until the numbers stop counting (0.3 s apart)
UNREAD_STREAK = 3    # offers unread in a row that end the session's searching
ATTACK_WAIT_S = 360  # an attack on us watched live (≤ 3 min of battle + its scouting) until its results, at most
ATTACK_POLL_S = 5
ABILITY_WAIT_S = (15, 60)   # a hero's ability this long after his own drop (Dev 12-10)
DROP_RETRIES = 10    # Dragons dropped again one by one while their card stays in the bar
RANKED_ATTACKS = 6   # a week's Ranked attacks while the card's count won't read (Skeleton League 3, #135)
RANKED_PHASE_S = 4 * 86400   # a battle phase's attacks are this recent: it runs ~3 d (Fri ~06:00 → Mon), 4 d apart
ATTACK_VIEWS = (Kind.SCOUT, Kind.RANKED_SCOUT, Kind.BATTLE)   # where the troops and spells go down
BUBBLE_TAPS = 6      # collector bubbles of one resource tapped a session at most (one tap takes them all)

# why a session ended
PLANNED, DONE, STOPPED, BATTERY, HOT, ANOTHER_DEVICE, MAINTENANCE, HOLD, FAILED = (
    "planned", "done", "stopped", "battery", "hot", "another_device", "maintenance", "hold", "failed")


@dataclass
class Limits:
    loading_s: float = 90         # a game start shows screens without marks (logo, loading bar) this long
    unknown_s: float = 20         # an unknown screen mid-session for this long → hold
    max_popups: int = 4           # popups closed in a row before a hold
    max_rewards: int = 16         # reward steps in a row (claim, chest taps, items) before a hold
    max_tutorial: int = 40        # a guide's steps in a row before a hold (the Blacksmith's: 12, #137)
    tutorial_point_s: float = 120   # a guide's arrow is followed only this soon after its last bubble
    max_dialogs: int = 3          # reconnect dialogs within `dialog_window_s` before a hold
    dialog_window_s: float = 900
    battery_check_s: float = 60
    quiet_s: tuple[float, float] = (70, 220)   # an input at least this often (the game drops idle players at ~8 min)
    reading_s: float = 300        # resources read at most this often
    battery_min: int = 30
    temp_pause_c: float = 43
    search_s: float = 25          # Find a Match / Next → the next base readable; longer → hold (clouds don't last)
    offer_s: float = 6            # a base on screen whose loot won't read this long: saved for glyphs, skipped
    sell_full: bool = False       # Storage Full's "Sell for gems" on a season reward (Dev 2026-12-03, #106)
    offer_max_s: float = 12       # looking at an offer at most this long (the game starts the battle at 30 s)
    sitting: tuple[int, int] = (6, 16)            # searches per sitting
    sitting_gap_s: tuple[float, float] = (180, 720)
    scout_day: int = 150          # searches in any 24 h
    scout_gold_min: int = 30_000
    raid_day: int = 200           # raids in any 24 h
    raid_gap_s: tuple[float, float] = (20, 90)    # home after a raid → the next search (troops train instantly)
    raid_searches: int = 30       # searches for one raid at most, then End and a break
    search_day_max: int = 1200    # searches in any 24 h, raids' included: a runaway guard
    min_offer: int = 350_000      # the threshold until enough is scouted to compute one
    stall_s: float = 30           # loot unchanged this long after a star → End Battle (Dev, 2026-11-30)
    battle_s: float = 200         # first drop → results at most (the battle clock is 3 min)
    # Ranked (#135): its week's attacks this far apart (6 in a ~3-day phase: 2–3 a day over the play hours); a look
    # at its card that had nothing to do (sign-up done, all attacks in, an unseen card) isn't repeated this soon
    ranked_gap_s: tuple[float, float] = (2.5 * 3600, 4.5 * 3600)
    ranked_look_s: float = 6 * 3600
    # nothing left to do → log off after this long (median, min, max s; #136); None: play to the planned end
    done_tail_s: tuple[float, float, float] | None = (75, 20, 240)


def _n(v: int | None) -> str:
    return "?" if v is None else f"{v:,}"


def _ratio(r: tuple[int, int] | None) -> str:
    return "unread" if r is None else f"{r[0]}/{r[1]}"


def _readable(offer: dict) -> bool:
    return "loot_gold" in offer and "loot_elixir" in offer


def _value(offer: dict, room: dict[str, int] | None = None, need: Need = Need()) -> float:
    return need.value(Offer(offer.get("loot_gold") or 0, offer.get("loot_elixir") or 0, offer.get("loot_dark")), room)


def _loot(offer: dict) -> dict:
    return {k: v for k, v in offer.items() if k.startswith("loot_")}


class End(Exception):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason, self.detail = reason, detail


@dataclass
class Status:
    """What the session is doing, for the service's state (counts and kinds only)."""
    phase: str = "opening"        # opening | playing | closing
    screen: str = ""
    inputs: int = 0
    collected: int = 0
    searches: int = 0
    raids: int = 0
    reading: dict = field(default_factory=dict)
    battery: dict = field(default_factory=dict)


class Session:
    def __init__(self, phone, tpl: Templates, reader: Reader, human: Human, store: Store, hub: hubmod.Hub,
                 limits: Limits, unknown_dir: Path, clock: Callable[[], float] = time.time,
                 sleep: Callable[[float], None] = time.sleep, log: Callable[[str], None] = print,
                 on_status: Callable[[], None] = lambda: None, mode: str = "idle"):
        self.phone, self.tpl, self.reader, self.human = phone, tpl, reader, human
        self.store, self.hub, self.lim, self.unknown_dir = store, hub, limits, unknown_dir
        self.clock, self._sleep, self.log, self.on_status = clock, sleep, log, on_status
        self.mode = mode
        self.status = Status()
        self.sid: int | None = None
        self._last_input = 0.0
        self._next_quiet = 0.0
        self._pinch_due = True
        self._dirty = False             # the view left zoomed in (a builder row): restarted before it's needed
        self._done_at: float | None = None   # nothing to do: the session ends then (#136)
        self._done_inputs = 0           # inputs when the tail began: any input since = work, a new tail
        self.window_seconds: int | None = None   # the last upgrade window's time (`builder.window_seconds`, #117)
        self.window_read: int | None = None   # that window's time as read, None if unread
        self._loops = {"popups": 0, "rewards": 0, "tutorial": 0}   # a recoverable screen coming back in a row
        self._picks = (0, -1e9)   # "Pick a Reward!" taps in a row, the last one's time
        self._tutorial_at: float | None = None   # a guide's last bubble or Continue tapped (#137): its arrow followed
        self._dialogs: list[float] = []
        self._next_battery = 0.0
        self._next_reading = 0.0
        self._frame = None
        self._bubbles: dict[str, int] = {}   # collector bubbles tapped this session, per resource
        self._saved: tuple[float, Path] | None = None   # (when, where) the last frame went to disk
        self.misread: tuple[str, list] = ("", [])   # the last HUD read that failed: its reads, its two live frames
        self._next_sitting = 0.0
        self._army_ok = False           # the farming army checked this session (#104: once, at the first battle)
        self.army = armymod.DEFAULT     # what My Army held at that check (#140): the attack drops and casts it
        self._ranked_done = False       # Ranked's card looked at this session (#135: sign-up, attack, its frame)
        self._ranked_gap: float | None = None   # this session's gap after the last Ranked attack (drawn when needed)
        self._ranked_reader: Reader | None = None   # the card's "0/6" in its own font (`digits.FONTS`)
        self._gold_saved = False        # a frame whose gold didn't read was saved this session
        self._blind = False             # offers stopped reading this session: no more searches (each costs gold)
        self._full_noted = False        # "storages full" stored once a session
        self._no_attack = 0             # My Army opened without Attack! this session
        self._gold: int | None = None   # our gold, last two agreeing reads (HUD: village and scout view)
        self._builders: tuple[int, int] | None = None   # free/total, last reading
        self._lab: tuple[int, int] | None = None        # the lab's free/1, last reading
        self._gems: int | None = None   # last reading
        self.village = None             # `village.Village` when BUDDY_FARMER_UPGRADES is on (#105, #108)
        self._gem_sources: dict[str, float] = {}   # what could change the gems, when (#106)
        self.rewards = Rewards(self)    # the Loot Cart, the season's free track (#106)

    # --- plumbing ---

    def sleep(self, s: float) -> None:
        if s > 0:
            self._sleep(s)

    def look(self, tries: int = 4) -> Screen:
        """A screen read twice the same, from two frames ≥ 0.3 s apart; after `tries` disagreements the last read
        (a screen still moving counts as whatever it shows now: the caller's unknown timer covers it)."""
        prev = None
        for _ in range(tries):
            s = self._read()
            if prev is not None and s.same(prev):
                self.status.screen = s.kind.value
                return s
            prev = s
            self.sleep(0.35)
        assert prev is not None
        self.status.screen = prev.kind.value
        return prev

    def _read(self) -> Screen:
        in_front = self.phone.game_in_front()
        dialog = self.phone.dialog() if in_front else None
        frame = self.phone.frame() if in_front and dialog is None else None
        self._frame = frame
        s = classify(frame, self.tpl, dialog, in_front)
        if s.kind == Kind.UNKNOWN and in_front:   # a dialog inside the game's window hides from the focus check
            d = self.phone.dialog(force=True)
            if d is not None:
                return classify(None, self.tpl, d, in_front)
        return s

    def tap(self, screen: Screen, action: str, farm: bool = False, at: tuple[int, int] | None = None,
            wait: str = "result", spend: bool = False, gems: bool = False) -> None:
        box = target(screen, action, farm, at, spend, gems)   # raises Forbidden before anything moves
        frames, (x, y) = self.human.tap(box)
        self.phone.touch.run(frames)
        self._input("tap", screen, action, x, y, sum(w for w, _ in frames))
        if wait:
            self.sleep(self.human.delay(wait))

    def scroll(self, screen: Screen) -> None:
        """One stroke down the list this screen allows (`screens.stroke`); rests at the end: no fling."""
        (x0, y0), (x1, y1) = stroke(screen)
        r = self.human.rng
        x0, x1 = x0 + round(r.gauss(0, 12)), x1 + round(r.gauss(0, 12))
        frames = self.human.path((x0, y0 + round(r.gauss(0, 10))), (x1, y1 + round(r.gauss(0, 10))), 450,
                                 hold_end_ms=round(r.uniform(180, 320)))
        self.phone.touch.run(frames)
        self._input("scroll", screen, "down", x0, y0)
        self.sleep(self.human.delay("result"))

    def pinch(self, screen: Screen) -> None:
        self.phone.touch.run(self.human.pinch_out((1140, 560), self.human.rng.uniform(560, 760)))
        self._input("pinch", screen, "zoom_out")
        self.sleep(self.human.delay("result"))

    def move_ghost(self, screen: Screen, frm: tuple[int, int], to: tuple[int, int]) -> None:
        """Drags a new piece's ghost (PLACE only, both ends on the village's playfield)."""
        from .layout import on_playfield
        if screen.kind != Kind.PLACE or not (on_playfield(*frm) and on_playfield(*to)):
            raise Forbidden(f"{screen.kind}: no ghost move {frm} → {to}")
        self.phone.touch.run(self.human.path(frm, to, 520, hold_end_ms=round(self.human.rng.uniform(200, 350))))
        self._input("drag", screen, "ghost", frm[0], frm[1])
        self.sleep(self.human.delay("result"))

    def pan(self, screen: Screen, frm: tuple[int, int], to: tuple[int, int]) -> None:
        """The village's map dragged from open grass (VILLAGE only, both ends on the playfield): a piece out of the
        start view brought in (12-07: TH9's layout put the Clan Castle under the bottom HUD)."""
        from .layout import on_playfield
        if screen.kind != Kind.VILLAGE or not (on_playfield(*frm) and on_playfield(*to)):
            raise Forbidden(f"{screen.kind}: no pan {frm} → {to}")
        self.phone.touch.run(self.human.path(frm, to, 520, hold_end_ms=round(self.human.rng.uniform(250, 400))))
        self._input("drag", screen, "pan", frm[0], frm[1])
        self.sleep(self.human.delay("result"))

    def pan_by(self, screen: Screen, dy: int, clip: bool = False) -> int:
        """The map dragged by `dy` (full px, up < 0) from open grass whose drag end stays on the playfield; returns
        the drag made, 0 if there's no such grass or this isn't the village (the Treasury's castle, the obstacles
        out of the start view). `clip`: without grass for the whole drag, as far as the grass furthest against it
        allows (≥ `MIN_PAN`; 12-09: no grass low enough in the start view for a 600 px drag up)."""
        from .layout import PLAYFIELD, on_playfield
        if screen.kind != Kind.VILLAGE or self._frame is None:
            return 0
        grass = colours.grass_spots(self._frame, ring=(0, 10**4))
        spots = [(x, y) for x, y in grass if on_playfield(x, y + dy)]
        if spots:
            x, y = spots[len(spots) // 2]
        elif clip and grass:
            x, y = max(grass, key=lambda p: p[1] if dy < 0 else -p[1])
            end = PLAYFIELD.y + 20 if dy < 0 else PLAYFIELD.y + PLAYFIELD.h - 20
            dy = end - y
            while abs(dy) >= MIN_PAN and not on_playfield(x, y + dy):
                dy += 20 if dy < 0 else -20
            if abs(dy) < MIN_PAN:
                return 0
        else:
            return 0
        self.pan(screen, (x, y), (x, y + dy))
        return dy

    def drag_wall(self, screen: Screen, frm: tuple[int, int], to: tuple[int, int]) -> None:
        """A selected wall's arrow dragged out: a row of new walls (BUILDING only, both ends on the playfield)."""
        from .layout import on_playfield
        if screen.kind != Kind.BUILDING or not (on_playfield(*frm) and on_playfield(*to)):
            raise Forbidden(f"{screen.kind}: no wall row {frm} → {to}")
        ms = 400 + 2 * math.hypot(to[0] - frm[0], to[1] - frm[1])
        self.phone.touch.run(self.human.path(frm, to, ms, hold_end_ms=round(self.human.rng.uniform(250, 400))))
        self._input("drag", screen, "wall_row", frm[0], frm[1])
        self.sleep(self.human.delay("result"))

    def move_piece(self, screen: Screen, frm: tuple[int, int], to: tuple[int, int]) -> None:
        """Edit mode only: a tray card or a held piece dragged onto the playfield (never the side buttons)."""
        from .layout import TRAY_FIRST, edit_ground
        if screen.kind != Kind.EDIT_MODE or not edit_ground(*to) or not (frm == TRAY_FIRST or edit_ground(*frm)):
            raise Forbidden(f"{screen.kind}: no piece move {frm} → {to}")
        self.phone.touch.run(self.human.path(frm, to, 600, hold_end_ms=round(self.human.rng.uniform(250, 400))))
        self._input("drag", screen, "piece", frm[0], frm[1])
        self.sleep(self.human.delay("result"))

    def back(self, screen: Screen) -> None:
        """Closes menus and windows back to the village, a few steps at most; a screen without a way out is left
        to `_step`."""
        for _ in range(4):
            if screen.kind == Kind.VILLAGE:
                return
            act = "grass" if screen.kind in (Kind.BUILDING, Kind.OBSTACLE, Kind.CART, Kind.CC_BAR) else "close"
            if act not in actions(screen):
                return
            self.sleep(self.human.delay("tap"))
            self.tap(screen, act)
            screen = self.look()

    def free_builders(self) -> int | None:
        """The HUD's free builders, read the same from two frames."""
        fa = self.phone.frame()
        a = self.reader.read_ratio(fa, NUMBERS["builders"])
        self.sleep(0.3)
        fb = self.phone.frame()
        b = self.reader.read_ratio(fb, NUMBERS["builders"])
        if a is not None and a == b:
            return a[0]
        self.misread = (f"builders {_ratio(a)} then {_ratio(b)}", [fa, fb])
        return None

    def lab_free(self) -> int | None:
        """The HUD's lab counter: 1 free, 0 researching; read the same from two frames."""
        a = self.reader.read_ratio(self.phone.frame(), NUMBERS["lab"])
        self.sleep(0.3)
        b = self.reader.read_ratio(self.phone.frame(), NUMBERS["lab"])
        return a[0] if a is not None and a == b else None

    def reopen(self, lazy: bool = False) -> None:
        """Closes and opens the game: the view is back at its start (opening a builder menu row zooms in and pans,
        and a pinch from there ends further out than the start view). `lazy` (#136: every restart is a login the
        server counts): only marks the view; the village step restarts the game once something needs it, a
        log-off before that closes the game instead."""
        if lazy:
            self._dirty = True
            return
        self._dirty = False
        self.phone.close_game()
        self.sleep(self.human.delay("read"))
        self.phone.open_game(tap=self._tap_icon)
        self._input_ts_reset()
        self._wait_known(self.lim.loading_s)
        self.phone.start_input()
        self._pinch_due = True

    def _input(self, kind: str, screen: Screen, action: str, x=None, y=None, ms=None) -> None:
        self.store.add_action(self.sid, kind, screen.kind.value, action, x, y, ms, ts=self.clock())
        self.status.inputs += 1
        self._last_input = self.clock()
        self._next_quiet = self._last_input + self.human.rng.uniform(*self.lim.quiet_s)
        self.on_status()

    # --- the session ---

    def run(self, until: float, manual: bool = False) -> str:
        """`manual`: Dev's `--cmd session`, not the day plan's (the day review keeps it apart)."""
        now = self.clock()
        self.sid = self.store.start_session(now, until)
        if manual:
            self.store.add_event(self.sid, "manual", ts=now)
        reason, detail = PLANNED, ""
        try:
            self._open()
            while self.clock() < until:
                self._check_battery()
                self._step(until)
        except Stopped as e:
            reason, detail = STOPPED, str(e)
        except End as e:
            reason, detail = e.reason, e.detail
        except AdbError as e:
            reason, detail = FAILED, f"phone: {str(e)[:100]}"
        except Forbidden as e:   # a bug: no tap went out, Dev hears of it
            reason, detail = HOLD, f"refused tap: {e}"
            self._hold(hubmod.FAILED, "a tap the allowlist refused")
        if reason not in (STOPPED, HOLD, FAILED):
            try:
                self._log_off()
            except Stopped:
                reason = STOPPED
            except (AdbError, End) as e:
                self.log(f"log off: {e}")
        elif reason == HOLD:   # game left where it stopped, screen off (12-08: on for 3 h in a hold)
            try:
                self.phone.screen_off()
            except AdbError as e:
                self.log(f"screen off: {e}")
        self.phone.close()
        self.store.end_session(self.sid, self.clock(), reason)
        if detail:   # code-written texts only: the day review's why (`--cmd day`)
            self.store.add_event(self.sid, "end", f"{reason}: {detail}", ts=self.clock())
        self.log(f"session {self.sid} ended: {reason}{' (' + detail + ')' if detail else ''}, "
                 f"{self.status.inputs} inputs")
        return reason

    def _open(self) -> None:
        self.status.phase = "opening"
        self.on_status()
        self.phone.stream.install()
        self.phone.touch.install()
        how = self.phone.open_game(tap=self._tap_icon)
        if how == "intent":   # the launcher's icon wasn't found or didn't open it (#136)
            self.store.add_event(self.sid, "launch", "intent, not the icon", ts=self.clock())
        self._input_ts_reset()
        self.phone.stream.start()
        self._wait_known(self.lim.loading_s)
        self.phone.start_input()
        self.status.phase = "playing"
        self.on_status()

    def _tap_icon(self, box) -> None:
        """The game's icon on the launcher (portrait): a finger's tap like any other (#136)."""
        self.phone.touch.run(self.human.tap(box)[0])

    def _input_ts_reset(self) -> None:
        self._last_input = self.clock()
        self._next_quiet = self._last_input + self.human.rng.uniform(*self.lim.quiet_s)

    def _wait_known(self, seconds: float) -> Screen:
        """Until the game shows a screen with marks or a dialog; unknown longer than `seconds` → hold."""
        end = self.clock() + seconds
        while True:
            s = self.look()
            if s.kind not in (Kind.UNKNOWN, Kind.OTHER_APP):
                return s
            if self.clock() >= end:
                self._unknown(s)
            self.sleep(1.5)

    def _unknown(self, s: Screen) -> None:
        """Saves the frame for a template (host only) and holds for Dev."""
        name = self._save_frame()
        if s.kind == Kind.OTHER_APP:   # what took the front, for the log only (12-01: another app, by a touch)
            detail = f"{name} in front: {self.phone.focus()[0] or 'nothing'}"
        else:
            best = max(s.scores.items(), key=lambda kv: kv[1], default=("none", 0))
            detail = f"{name} best {best[0]} {best[1]:.2f}"
        self.store.add_event(self.sid, "unknown", detail, ts=self.clock())
        why = "the game isn't in front" if s.kind == Kind.OTHER_APP else "no known marks"
        # another app's screen never goes to Telegram (bot chats aren't end-to-end encrypted, D22)
        self._hold(hubmod.UNKNOWN, why, image=s.kind != Kind.OTHER_APP)
        raise End(HOLD, "unknown screen")

    def _save_frame(self, tag: str = "", frame=None) -> str:
        """The last frame read (or `frame`: a full-size screenshot) → the unknown dir (host only; the newest 50
        kept). Returns its name."""
        name = time.strftime("%Y%m%d-%H%M%S", time.localtime(self.clock())) + (f"-{tag}" if tag else "")
        frame = self._frame if frame is None else frame
        if frame is not None:
            self.unknown_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            path = self.unknown_dir / f"{name}.png"
            cv2.imwrite(str(path), frame)
            self._saved = (self.clock(), path)
            files = sorted(self.unknown_dir.glob("*.png"))
            for old in files[:-50]:
                old.unlink()
        return name

    def _hold(self, kind: str, why: str = "", image: bool = True) -> None:
        """A hold for Dev with the screen it happened on: the frame saved just before, else the last one now; none
        when there's no fresh one (never an older screen)."""
        if self._saved is None or self.clock() - self._saved[0] > 5:
            self._save_frame("hold")
        fresh = self._saved is not None and self.clock() - self._saved[0] <= 5 and self._saved[1].exists()
        self.hub.hold(kind, why, image=str(self._saved[1]) if image and fresh else None)

    def _check_battery(self) -> None:
        if self.clock() < self._next_battery:
            return
        self._next_battery = self.clock() + self.lim.battery_check_s
        b = self.phone.battery()
        self.status.battery = {"level": b.level, "temp_c": b.temp_c, "charging": b.charging}
        self.on_status()
        self.store.add_battery(self.sid, b.level, b.temp_c, b.charging, ts=self.clock())
        if b.level <= self.lim.battery_min:
            self.store.add_event(self.sid, "battery_low", f"{b.level} %", ts=self.clock())
            raise End(BATTERY, f"{b.level} %")
        if b.temp_c >= self.lim.temp_pause_c:
            self.store.add_event(self.sid, "hot", f"{b.temp_c:.1f} °C", ts=self.clock())
            raise End(HOT, f"{b.temp_c:.1f} °C")

    def _step(self, until: float) -> None:
        s = self.look()
        if self.sid is not None:
            self.store.count_screen(self.sid)
        k = s.kind
        for name in self._loops:
            if LEAVE.get(k, ((), "", None))[2] != name and not (name == "tutorial" and "tut_arrow" in s.hits):
                self._loops[name] = 0
        if k == Kind.VILLAGE:
            self._village(s, until)
        elif k == Kind.REWARD_PICK:
            self._reward_pick(s)
        elif k == Kind.BATTLE and "battle_surrender" in s.hits:
            self.sleep(5)   # troops down (Dev's raid by hand): never touched, its results come
        elif k == Kind.ATTACKED:
            self._attacked()
        elif k == Kind.DEFENSE:
            self._defense(s)
        elif k in LEAVE:
            self._leave(s)
        elif k in (Kind.INACTIVITY, Kind.CONNECTION_LOST):
            self._reconnect(s)
        elif k == Kind.ANOTHER_DEVICE:
            raise End(ANOTHER_DEVICE)
        elif k == Kind.MAINTENANCE:
            raise End(MAINTENANCE)
        elif k == Kind.UPDATE:
            self._hold(hubmod.UPDATE)
            raise End(HOLD, "update")
        elif k == Kind.DIALOG:
            self._hold(hubmod.DIALOG)
            raise End(HOLD, "dialog")
        else:   # unknown or the game left the front: a transition, else a hold
            self._wait_known(self.lim.unknown_s)

    def _leave(self, s: Screen) -> None:
        ways, delay, loop = LEAVE[s.kind]
        if loop is not None:
            self._loops[loop] += 1
            limit = {"popups": self.lim.max_popups, "rewards": self.lim.max_rewards,
                     "tutorial": self.lim.max_tutorial}[loop]
            if self._loops[loop] > limit:
                self._hold(hubmod.LOOP, s.kind.value.replace("_", " "))
                raise End(HOLD, loop)
        way = next((a for a in ways if a in actions(s)), None)
        if way is None:
            self._hold(hubmod.UNKNOWN, f"no way out of {s.kind.value}")
            raise End(HOLD, s.kind.value)
        if s.kind == Kind.TUTORIAL:
            self._tutorial_step(s)
        self.sleep(self.human.delay(delay))
        self.tap(s, way)

    def _tutorial_step(self, s: Screen) -> None:
        """A guide's run (#137): its first screen stored with its frame, so Dev sees which guide the bot went
        through; its arrow is followed while the bubbles are fresh."""
        if self._loops["tutorial"] == 1 and (self._tutorial_at is None
                                             or self.clock() - self._tutorial_at > self.lim.tutorial_point_s):
            name = self._save_frame("tutorial")
            self.store.add_event(self.sid, "tutorial", f"a guide tapped through, frame unknown/{name}.png",
                                 ts=self.clock())
            self.log("a tutorial: tapping through")
        self._tutorial_at = self.clock()

    def _point(self, s: Screen) -> bool:
        """A guide's arrow over the village right after its bubbles (#137: the camera pans to the piece, the
        arrow over it): the piece under its tip tapped. An arrow without fresh bubbles, or over the HUD, is left."""
        if ("tut_arrow" not in s.hits or self._tutorial_at is None
                or self.clock() - self._tutorial_at > self.lim.tutorial_point_s or "point" not in actions(s)):
            return False
        self._loops["tutorial"] += 1
        if self._loops["tutorial"] > self.lim.max_tutorial:
            self._hold(hubmod.LOOP, "tutorial")
            raise End(HOLD, "tutorial")
        name = self._save_frame("tutorial-arrow")
        x, y = target(s, "point").center
        self.store.add_event(self.sid, "tutorial", f"the arrow followed at {x},{y}, frame unknown/{name}.png",
                             ts=self.clock())
        self.sleep(self.human.delay("read"))
        self.tap(s, "point")
        self._tutorial_at = self.clock()
        return True

    def _attacked(self) -> None:
        """Our village is under attack right now (a game start shows it live, 12-03 13:08: held as unknown). Nothing
        to tap: watched until its results (DEFENSE: read, Return Home) or anything else shows; still running after
        `ATTACK_WAIT_S` → a hold."""
        self.store.add_event(self.sid, "attacked", "watched live", ts=self.clock())
        self.log("our village is under attack: waiting for its end")
        end = self.clock() + ATTACK_WAIT_S
        while self.clock() < end:
            self.sleep(ATTACK_POLL_S)
            if self.look().kind != Kind.ATTACKED:
                return   # its results, or whatever came: the next step takes it
        self._hold(hubmod.UNKNOWN, "an attack on our village that doesn't end")
        raise End(HOLD, "attacked")

    def _defense(self, s: Screen) -> None:
        """We were attacked (shown at a game start): stars and the loot the attacker took, read twice the same
        (they may still count up) → a `defense` event and a notice to Dev; Return Home."""
        prev = got = None
        for _ in range(4):
            f = self.phone.frame()
            got = {k: self.reader.read_int(f, NUMBERS[f"lost_{k}"]) for k in ("gold", "elixir", "dark")}
            got["stars"] = sum(1 for b in DEFENSE_STARS if float(b.crop(f).mean()) > STAR_BRIGHT)
            if got == prev:
                break
            prev = got
            self.sleep(0.8)
        lost = ", ".join(f"{_n(got[k])} {k}" for k in ("gold", "elixir", "dark"))
        self.store.add_event(self.sid, "defense", f"{got['stars']} stars, lost {lost}", ts=self.clock())
        self.hub.notify(f"we were raided: {got['stars']} stars, they took {lost}.")
        self.log(f"defense: {got['stars']} stars, lost {lost}")
        self._leave(s)

    def _reconnect(self, s: Screen) -> None:
        now = self.clock()
        self._dialogs = [t for t in self._dialogs if now - t < self.lim.dialog_window_s] + [now]
        if len(self._dialogs) > self.lim.max_dialogs:
            self._hold(hubmod.LOOP, s.kind.value.replace("_", " "))
            raise End(HOLD, s.kind.value)
        self.store.add_event(self.sid, s.kind.value, ts=now)
        self.sleep(self.human.delay("read"))
        self.tap(s, actions(s)[0])
        self._pinch_due = True   # a reload is a new game start
        self._wait_known(self.lim.loading_s)

    def _village(self, s: Screen, until: float) -> None:
        if self._point(s):   # a guide mid-way: before the pinch moves the view it panned to
            return
        if self._pinch_due:
            self.pinch(s)
            self._pinch_due = False
            return
        if self._dirty and self._work_due(s):   # the view a builder row left: fresh before work needs it
            self.reopen()
            return
        if self.clock() >= self._next_reading:   # before anything changes the HUD: the gem ledger's before (#106)
            self._read_numbers()
        if self.village is not None and self.village.clean():   # graves and obstacles first (Dev, #108)
            self._next_reading = 0.0
            return
        space = self._space()
        for res in ("gold", "elixir", "dark"):
            # a full storage leaves its bubbles up: not tapped then, and never more than BUBBLE_TAPS a session
            if (f"bubble_{res}" in s.hits and self._bubbles.get(res, 0) < BUBBLE_TAPS
                    and (space is None or space.get(res, 1) > 0)):
                self.sleep(self.human.delay("tap"))
                self.tap(s, f"collect_{res}")
                self._bubbles[res] = self._bubbles.get(res, 0) + 1
                self.status.collected += 1
                return   # look again: the bubbles are gone, the numbers changed
        if self.village is not None and self.village.huts_due(self._gems, self._builders):
            self.village.huts.run(self._gems, self._builders)
            self._next_reading = 0.0
            return
        # spending before the rewards: full storages take nothing, the round makes room (seen 2026-12-01: the
        # track ate a short session, 23 tiles didn't fit, TH8's round never came)
        if self.village is not None and self.village.spend_due(self._builders, self._lab):
            self.village.spend()
            self.rewards.after_spend()   # spending made room: the cart, the season's resource tiles
            self._next_reading = 0.0   # loot and builders changed
            return
        if self.rewards.due(s) and self.rewards.run():
            self._next_reading = 0.0   # loot and gems changed
            return
        if self._scout_due():
            self._sitting(s, until)
            return
        if self._ranked_due():
            self._ranked_visit(s, until)
            return
        if self._raid_due():
            self._sitting(s, until, raid=True)
            return
        self._idle(s, until)

    def _work_due(self, s: Screen) -> bool:
        """Anything the village step would do now or wait for (not the bubbles: the next session takes them)."""
        v = self.village
        return bool((v is not None and v.obstacles is not None and v.obstacles.due())
                    or (v is not None and v.spend_due(self._builders, self._lab))
                    or self.rewards.due(s, cart=False) or self._sitting_pending())

    def _read_numbers(self) -> None:
        """Every number twice from two frames; kept only where both reads agree."""
        fa = self.phone.frame()
        a = self._numbers(fa)
        self.sleep(0.4)
        b = self._numbers(self.phone.frame())
        vals = {k: v for k, v in a.items() if v is not None and b.get(k) == v}
        self._next_reading = self.clock() + self.lim.reading_s
        if vals.get("gold") is None and not self._gold_saved:   # what hides our gold (12-08: read "1"), once a session
            self._gold_saved = True
            self._save_frame("gold", fa)
        if vals.get("gold") is not None:
            self._gold = vals["gold"]
        if vals.get("builders") is not None:
            self._builders = vals["builders"]
        if vals.get("lab") is not None:
            self._lab = vals["lab"]
        if vals.get("gems") is not None:
            self._gems = vals["gems"]
            self._ledger(vals["gems"])
        if vals:
            self.store.add_reading(self.sid, vals, ts=self.clock())
            # merged: a number the two frames disagree on keeps its last value (12-02 10:31: gold unread → the
            # room check saw "unknown", assumed room and raided with 120k left)
            self.status.reading = {**self.status.reading,
                                   **{k: (list(v) if isinstance(v, tuple) else v) for k, v in vals.items()}}
            self.on_status()

    def note_gems(self, source: str) -> None:
        """Something that can change the gems happened (an obstacle removed, a reward claimed, a hut bought): changes
        read in the next `GEM_SOURCE_S` are put down to it (a Gem Box's 25 came a reading after its Remove)."""
        self._gem_sources[source] = self.clock()

    def _ledger(self, gems: int) -> None:
        """The gem ledger (#106): a reading that differs from the last one stored, with its recent sources."""
        last = self.store.last_gems()
        if last != gems:
            now = self.clock()
            src = [k for k, t in self._gem_sources.items() if now - t <= GEM_SOURCE_S]
            self.store.add_gems(self.sid, gems, None if last is None else gems - last, "+".join(src) or "unknown",
                                ts=now)

    # --- dry scouting (#104) ---

    def _sitting_pending(self) -> bool:
        """A scouting or raid sitting due now or once its gap ends: worth staying for."""
        return self._scout_due(later=True) or self._raid_due(later=True) or self._ranked_due()

    def _scout_due(self, later: bool = False) -> bool:
        """`later`: due once the gap after the last sitting ends."""
        lim = self.lim
        if self.mode != "scout" or (not later and self.clock() < self._next_sitting) or self._blind:
            return False
        if self._gold is None or self._gold < lim.scout_gold_min:
            return False
        return self.store.searches_since(self.clock() - 86400) < lim.scout_day

    def _raid_due(self, later: bool = False) -> bool:
        lim, now = self.lim, self.clock()
        if self.mode != "farm" or (not later and now < self._next_sitting) or self._blind:
            return False
        if self._gold is None or self._gold < lim.scout_gold_min:
            return False
        if not self._room():
            return False
        return (len(self.store.raids(now - 86400)) < lim.raid_day
                and self.store.searches_since(now - 86400) < lim.search_day_max)

    def _space(self) -> dict[str, int] | None:
        """Room per resource in the storages (the export's caps − the HUD's last agreed reading, never below 0);
        None while either is unknown. Rewards can overfill a storage (12-01: 4.75M gold of 4.5M): room 0, not
        negative."""
        inv = self.village.upgrades.inv if self.village is not None and self.village.upgrades is not None else None
        r = self.status.reading
        if inv is None or r.get("gold") is None or r.get("elixir") is None:
            return None
        caps = inv.caps()
        return {k: max(0, caps[k] - r[k]) for k in ("gold", "elixir", "dark") if r.get(k) is not None}

    def _need(self) -> Need:
        """The offers' weights: dark by the storages' caps (`Need.of_caps`); no export yet: gold + elixir only."""
        inv = self.village.upgrades.inv if self.village is not None and self.village.upgrades is not None else None
        return Need() if inv is None else Need.of_caps(inv.caps())

    def _room(self) -> bool:
        """Room in the storages for a raid's loot, dark included by its weight (Dev, 2026-12-01: no raids into full
        storages; 12-06: full gold and elixir still raid for dark). Unknown caps (no export yet) or a HUD not read
        yet this session: room assumed."""
        space = self._space()
        if space is None:
            return True
        need = self._need()
        room = need.value(Offer(space["gold"], space["elixir"], space.get("dark")))
        if room >= RAID_ROOM:
            return True
        if not self._full_noted:
            self._full_noted = True
            self.store.add_event(self.sid, "raid_skip", f"storages full: room {space['gold']:,} gold "
                                 f"{space['elixir']:,} elixir {space.get('dark', 0):,} dark", ts=self.clock())
        return False

    def _sitting(self, village: Screen, until: float, raid: bool = False, menu: Screen | None = None) -> None:
        """Battle → Find a Match → My Army's Attack!, then base after base: read the offer, store it with the gold
        the search took, Next; End after the sitting's last one. A raid sitting attacks the first offer that
        clears the threshold instead (and checks the army first, once per session). Any other screen on the way
        ends the sitting: `_step` deals with it (a popup closed, a dialog, an unknown screen held). `menu`: the
        Battle menu is open already (Ranked's visit, #135)."""
        lim, rng = self.lim, self.human.rng
        if raid:
            self._next_sitting = self.clock() + rng.uniform(*lim.raid_gap_s)
            left = lim.raid_searches
            room = self._space()   # offers count only what fits: the threshold too, so per sitting (raids fill)
            need = self._need()
            threshold = self._attack_threshold(room, need)
        else:
            room, threshold, need = None, 0.0, Need()
            self._next_sitting = self.clock() + rng.uniform(*lim.sitting_gap_s)
            left = min(rng.randint(*lim.sitting), lim.scout_day - self.store.searches_since(self.clock() - 86400))
        if menu is None:
            self.sleep(self.human.delay("read"))
            self.tap(village, "battle")
            menu = self.look()
            if menu.kind != Kind.BATTLE_MENU:
                return
        self._gold = self._read_gold() or self._gold   # the menu shows the HUD: gold now, not at the last reading
        self.sleep(self.human.delay("read"))
        self.tap(menu, "find", farm=True)
        army = self.look()   # Find a Match opens My Army first: the search starts at its Attack! (seen 2026-11-30)
        if army.kind != Kind.ARMY:
            return
        if "army_attack" not in army.hits:
            self._missing_attack()
            return
        if raid and not self._army_ok:
            army = self._ensure_army(army)
            self._army_ok = True
        self.sleep(self.human.delay("read"))
        t0 = self.clock()
        self.tap(army, "attack", farm=True)
        prev: dict | None = None
        unread = 0   # unreadable offers in a row
        unpaid = 0   # searches since our gold last read: one cost spread over them (seen: 700 after an unread one)
        while True:
            got = self._next_base(prev, t0, self._gold)
            if got is None:
                return
            scout, offer = got
            gold = offer.get("gold")
            unpaid += 1
            cost = None
            if self._gold is not None and gold is not None:
                cost, unpaid = round((self._gold - gold) / unpaid), 0
                if cost < 0:   # a search never pays: our gold was stale (loot in since it was read)
                    cost = None
            search = self.store.add_search(self.sid, offer.get("loot_gold"), offer.get("loot_elixir"),
                                           offer.get("loot_dark"), cost, round(self.clock() - t0, 2), ts=self.clock())
            self.status.searches += 1
            self.on_status()
            if gold is not None:
                self._gold = gold
            prev, left = offer, left - 1
            unread = 0 if _readable(offer) else unread + 1
            if unread >= UNREAD_STREAK:   # the reader is blind here (new digits, a new layout): stop paying for Nexts
                self._blind = True
                self.store.add_event(self.sid, "blind", f"{unread} offers unread in a row: no more searches",
                                     ts=self.clock())
                self.log(f"searches: {unread} offers unread in a row, none more this session")
                self.tap(scout, "end")
                return
            if raid and _readable(offer) and _value(offer, room, need) >= threshold:
                self._attack(scout, offer, search)
                return
            self.sleep(min(self.human.delay("offer"), lim.offer_max_s))
            last = (left <= 0 or self.clock() >= until or self._gold is None or self._gold < lim.scout_gold_min)
            if last:
                self.tap(scout, "end")
                return
            t0 = self.clock()
            self.tap(scout, "next", farm=True)

    def _ranked_due(self) -> bool:
        """Ranked's card worth a look (#135, farm mode, once a session): not after a look that found nothing to do
        within `ranked_look_s`, and `ranked_gap_s` after the last Ranked attack. Storages and gold don't matter: it
        costs nothing."""
        if self.mode != "farm" or self._ranked_done:
            return False
        now = self.clock()
        if any(not d.startswith("attack") for _, _, d in self.store.events(now - self.lim.ranked_look_s, "ranked")):
            return False
        last = self.store.raids(now - RANKED_PHASE_S, mode="ranked")
        if not last:
            return True
        if self._ranked_gap is None:
            self._ranked_gap = self.human.rng.uniform(*self.lim.ranked_gap_s)
        return now - last[-1][0] >= self._ranked_gap

    def _ranked_visit(self, village: Screen, until: float) -> None:
        """Battle → Ranked's card (#135). Join Tournament: signed up (12-14: "Stay signed up" didn't carry over).
        "Signed up!": nothing to do. Find a Match (the battle phase, 12-18): an attack while the week's count is short
        (`_ranked_attack`). Neither: the card unseen, its frame saved. A `ranked` event each time; without an attack
        the menu goes on to a raid sitting if one is due, else closes."""
        self._ranked_done = True
        self.sleep(self.human.delay("read"))
        self.tap(village, "battle")
        menu = self.look()
        if menu.kind != Kind.BATTLE_MENU:
            return
        if "ranked_join" in menu.hits:
            self.sleep(self.human.delay("read"))
            self.tap(menu, "ranked_join", farm=True)
            join = self.look()
            if join.kind != Kind.RANKED_JOIN:
                return
            self.sleep(self.human.delay("read"))
            self.tap(join, "join", farm=True)
            menu = self.look()
            if menu.kind != Kind.BATTLE_MENU:
                return
            detail = "signed up" if "ranked_signed" in menu.hits else f"joined, card unread: {self._save_frame('ranked')}"
        elif "ranked_signed" in menu.hits:
            detail = "waiting: signed up"
        elif "ranked_find" in menu.hits:
            detail = self._ranked_attack(menu)
            if detail is None:
                return
        else:
            detail = f"card unseen: {self._save_frame('ranked')}"
        self.store.add_event(self.sid, "ranked", detail, ts=self.clock())
        self.log(f"ranked: {detail}")
        if self._raid_due():
            self._sitting(village, until, raid=True, menu=menu)
        else:
            self.sleep(self.human.delay("read"))
            self.tap(menu, "close")

    def _ranked_count(self) -> tuple[int, int]:
        """The week's Ranked attacks (done, of): the card's "0/6" read twice the same; unread → our own ranked raids
        of this phase against `RANKED_ATTACKS`, the frame saved for its glyphs."""
        if self._ranked_reader is None:   # a test's stand-in for the reader reads every font
            r = self.reader
            self._ranked_reader = digits.reader_for(r.dir, "ranked_attacks") if isinstance(r, Reader) else r
        reader = self._ranked_reader
        a = reader.read_ratio(self._frame, NUMBERS["ranked_attacks"])
        self.sleep(0.3)
        b = reader.read_ratio(self.phone.frame(), NUMBERS["ranked_attacks"])
        if a is not None and a == b and a[0] <= a[1]:
            return a
        name = self._save_frame("ranked-count")
        done = len(self.store.raids(self.clock() - RANKED_PHASE_S, mode="ranked"))
        self.store.add_event(self.sid, "ranked_count", f"unread ({a}, {b}): {done} of {RANKED_ATTACKS} by our raids, "
                             f"frame {name}", ts=self.clock())
        return done, RANKED_ATTACKS

    def _ranked_attack(self, menu: Screen) -> str | None:
        """The battle phase's Find a Match (#135, 12-18): the week's count read; all in → what to note, nothing
        tapped. Else Find a Match → My Army (12-18: as Battle's, "Ranked Battle" over the heroes) → Attack! (the
        farming army checked as for a raid) → "Confirm Attack" → its Attack! → Ranked's one base (`RANKED_SCOUT`:
        Surrender, no Next; its loot read as an offer; missed, the battle once it starts at 30 s) → `_attack` to the
        end (no End Battle on a stall: stars and percent are the trophies), its results stored as a `ranked` raid.
        None once the Find a Match was tapped: whatever came after is the attack's or `_step`'s; nothing known
        within `search_s` holds with its frame."""
        done, of = self._ranked_count()
        if done >= of:
            return f"all {done} of {of} attacks in"
        self.store.add_event(self.sid, "ranked", f"attack {done + 1} of {of}", ts=self.clock())
        self.log(f"ranked: attack {done + 1} of {of}")
        self.sleep(self.human.delay("read"))
        self.tap(menu, "ranked_find", farm=True)
        t0, attacked = self.clock(), False
        while True:
            s = self.look()
            if s.kind in ATTACK_VIEWS:
                break
            if s.kind == Kind.ARMY and not attacked:
                if "army_attack" not in s.hits:
                    self._missing_attack()
                    return None
                if not self._army_ok:
                    s = self._ensure_army(s)
                    self._army_ok = True
                self.sleep(self.human.delay("read"))
                self.tap(s, "attack", farm=True)
                t0, attacked = self.clock(), True
            elif s.kind == Kind.RANKED_CONFIRM and attacked:
                self.sleep(self.human.delay("read"))
                self.tap(s, "attack", farm=True)
                t0 = self.clock()
            elif s.kind in (Kind.UNKNOWN, Kind.OTHER_APP, Kind.ARMY):   # clouds; My Army still fading out
                if self.clock() - t0 >= self.lim.search_s:
                    self._unknown(s)
            else:
                return None   # a popup, a dialog: `_step`
            self.sleep(0.4)
        self._attack(s, self._offer(), None, mode="ranked")   # its Available Loot: the scout view's place
        return None

    def _missing_attack(self) -> None:
        """My Army from Find a Match without Attack!: something covers it (12-02 → 12-04: the Hero Hall's tutorial,
        its guide over the button, every sitting closed quietly for two days). Stored with its frame; the second
        time in a session holds for Dev."""
        self._no_attack += 1
        name = self._save_frame("no-attack")
        self.store.add_event(self.sid, "no_attack", f"My Army without Attack!, frame unknown/{name}.png",
                             ts=self.clock())
        self.log("My Army without Attack!")
        if self._no_attack >= NO_ATTACK_HOLD:
            self._hold(hubmod.UNKNOWN, "My Army without Attack! (a tutorial over it?)")
            raise End(HOLD, "no attack")

    # --- raids (#104) ---

    def _attack_threshold(self, room: dict[str, int] | None = None, need: Need = Need()) -> float:
        """Per raid sitting: the offer value with the most net loot per hour over the last 14 days' searches,
        each valued by `need` and what fits in `room` now, with the raids' own length and win share (assumed 180 s /
        80 % until raids are stored); `min_offer` until there's enough scouted. Searching stays ≤ 90 s per raid."""
        since = self.clock() - 14 * 86400
        rows = [r for r in self.store.searches(since) if r[1] is not None and r[2] is not None]
        costs = [r[4] for r in self.store.searches(since) if r[4]]
        secs = [r[5] for r in self.store.searches(since) if r[5]]
        rs = raid_stats(self.store.raids(since), need)
        raid_s, win = rs.raid_s, rs.win
        t = None
        if rows and costs and secs:
            values = [_value({"loot_gold": r[1], "loot_elixir": r[2], "loot_dark": r[3]}, room, need) for r in rows]
            t = best_threshold(values,
                               sorted(costs)[len(costs) // 2], sum(secs) / len(secs) + 2.2, raid_s, win,
                               max_search_s=90)
        value = t.value if t is not None else float(self.lim.min_offer)
        fits = "" if room is None else (f", room {room.get('gold', 0):,} gold {room.get('elixir', 0):,} elixir "
                                        f"{room.get('dark', 0):,} dark × {need.dark:.0f}")
        self.store.add_event(self.sid, "threshold", f"{value:.0f} ({len(rows)} offers, "
                             f"raid {raid_s:.0f} s, win {win:.2f}{fits})", ts=self.clock())
        self.log(f"attack threshold {value:,.0f} from {len(rows)} offers{fits}")
        return value

    def _army_space(self) -> tuple[tuple[int, int], tuple[int, int]] | None:
        """My Army's troops and spells as (used, cap), read the same on two frames; None if they don't read."""
        def once(f):
            got = tuple(self.reader.read_ratio(f, NUMBERS[k]) for k in ("army_space", "spell_space"))
            return got if None not in got else None
        a = once(self._frame)
        self.sleep(0.3)
        b = once(self.phone.frame())
        return a if a is not None and a == b else None

    def _ensure_army(self, army: Screen) -> Screen:
        """My Army must hold the farming army for the space it has now (#140, Dev 12-15: the camps' and the spell
        factories' upgrades show by themselves): its counters ("200/220", "9/9") say what fits (`army.farming`).
        A part with room left: binned first if its cards aren't the farming army's (Okay; the spells' bin takes
        every spell), then refilled from its panel (each card tapped until it greys: Dragons; Rage, then the
        Poison in what the Rages leave), the panel closed. Counters that don't read: the cards decide and the
        attack plans TH8's army (an event, the frame saved). A hold if it still isn't full."""
        space = self._army_space()
        if space is None:
            self._save_frame("army_space")
            self.store.add_event(self.sid, "army", "space unread: the cards only", ts=self.clock())
            if not {"army_dragon", "army_rage", "army_poison"} <= set(army.hits):
                self._hold_army("space unread, not the farming army")
            self.army = armymod.DEFAULT
        else:
            want = self.army = armymod.farming(space[0][1], space[1][1])
            troops, spells = space
            parts = ((troops[1] - troops[0] >= armymod.DRAGON, troops[0] and "army_dragon" not in army.hits,
                      "bin_troops", "edit_troops", Kind.TRAIN, (("dragon", want.dragons),)),
                     (spells[0] < spells[1], spells[0] and "army_rage" not in army.hits and want.rages,
                      "bin_spells", "edit_spells", Kind.SPELLS, (("rage", want.rages), ("poison", want.poisons))))
            for room, foreign, bin_, edit, panel_kind, cards in parts:
                if not (room or foreign):
                    continue
                if foreign and bin_ in actions(army, farm=True):
                    self.tap(army, bin_, farm=True)
                    q = self.look()
                    if q.kind == Kind.CONFIRM:
                        self.tap(q, "okay", farm=True)   # Forbidden unless it's the Remove troops / Spells question
                    army = self.look()
                self.tap(army, edit, farm=True)
                panel = self.look()
                if panel.kind != panel_kind:
                    self._hold_army(f"no {panel_kind.value} panel")
                for card, n in cards:
                    for _ in range(n + 2):
                        if card not in actions(panel, farm=True):
                            break
                        self.tap(panel, card, farm=True, wait="tap")
                        panel = self.look()
                self.tap(panel, "close")
                army = self.look()
                if army.kind != Kind.ARMY:
                    self._hold_army("My Army didn't come back")
                space = self._army_space()
                if space is None:
                    self._hold_army("space unread after the refill")
            if not armymod.full(*space):
                self._hold_army(f"still not full: troops {space[0][0]}/{space[0][1]}, "
                                f"spells {space[1][0]}/{space[1][1]}")
        army, heroes = self._ensure_heroes(army)
        got = "" if space is None else f" ({space[0][0]}/{space[0][1]}, {space[1][0]}/{space[1][1]})"
        self.store.add_event(self.sid, "army", f"farming army checked: {self.army}{got}{heroes}", ts=self.clock())
        return army

    def _ensure_heroes(self, army: Screen) -> tuple[Screen, str]:
        """Dev 2026-12-09: the heroes fight when they can. An upgrading hero stays in his slot, greyed, and the hero
        count shows a red "!": Select Hero, the first free hero (in colour, not ticked) ticked in his place, the
        popup closed. None free (all upgrading): the slot opens Select Equipment instead, closed, the raid goes
        without. Returns My Army and a note for the event."""
        if not colours.has_badge(self._frame, ARMY_HEROES_BANG):
            return army, ""
        self.tap(army, "heroes", farm=True)
        pick = self.look()
        note = ""
        if pick.kind == Kind.HERO_PICK:
            f, dx = self._frame, pick_dx(pick)
            free = [i for i, (b, tick) in enumerate(zip(HERO_PICKS, HERO_TICKS))
                    if colours.is_colourful(f, shifted(b, dx)) and not colours.is_green(f, shifted(tick, dx))]
            if free:
                self.sleep(self.human.delay("read"))
                self.tap(pick, f"pick{free[0]}", farm=True, wait="tap")
                pick = self.look()
                note = f"; {HERO_NAMES[free[0]]} in"
            else:
                note = "; no hero free"
            if pick.kind == Kind.HERO_PICK:
                self.tap(pick, "close")
        elif pick.kind == Kind.EQUIP_PICK:   # no other hero to swap in: the game skips Select Hero
            note = "; no hero free"
            self.tap(pick, "close")
        else:
            self._save_frame("heroes")
            note = f"; Select Hero didn't open ({pick.kind.value})"
        army = self.look()
        if army.kind != Kind.ARMY:
            self._hold_army("My Army didn't come back from Select Hero")
        self.log(f"heroes{note}")
        return army, note

    def _hold_army(self, why: str) -> None:
        self._save_frame("army")
        self._hold(hubmod.UNKNOWN, f"the army edit: {why}")
        raise End(HOLD, "army")

    def _attack(self, scout: Screen, offer: dict, search: int | None, mode: str = "battle") -> None:
        """Dragons along the busiest side; the first Rage where they meet the base as they get there, the second and
        third further along their path (short of the centre) a bit later and later still; End Battle once a star is in
        and the loot counter stalls (not in Ranked: its stars and percent count, #135); the results into the raids
        table with `mode`; Return Home."""
        lim, rng = self.lim, self.human.rng
        # the scout view takes the village's zoom; the drop geometry (layout.DIAMOND) is full zoom-out: from the
        # game's start view the busy side's drops landed in the forest (2026-11-30 15:34)
        self.pinch(scout)
        scout = self.look()
        if scout.kind not in ATTACK_VIEWS:
            return
        frame = self._frame
        hud = self._hud()   # what we hold before: the gain is read off the HUD back home (results dim it)
        side = deploy.busy_side(frame)
        centre = deploy.base_centre(frame)
        edge, fly = deploy.side_rage(frame, side, centre)
        army = self.army
        self.tap(scout, "dragons", farm=True, wait="tap")
        for p in deploy.drop_points(side, army.dragons, rng, frame):
            self.tap(scout, "drop", farm=True, at=p, wait="")
            self.sleep(rng.uniform(0.12, 0.45))
        t_drop = self.clock()
        self._drop_rest(side, frame)
        # the heroes in the bar (Dev 12-09: when they're there) behind the Dragons, on their side; each one's
        # ability once he's in the fight (his card tapped again)
        heroes = [h for h in HEROES if h in actions(scout, farm=True)]
        abilities = []
        for h in heroes:
            self.sleep(rng.uniform(0.3, 1.2))
            self.tap(scout, h, farm=True, wait="tap")
            self.tap(scout, "drop", farm=True, at=deploy.drop_points(side, 1, rng, frame)[0], wait="")
            # Dev 12-10: the game fires it by itself anyway; ours only looks like a player's, never at once:
            # 15–60 s after his own drop
            abilities.append((self.clock() + rng.uniform(*ABILITY_WAIT_S), h))
        abilities.sort()
        # Dev 12-04: one Rage on the core missed most Dragons. The first where they meet the base, cast as they get
        # there (a second early: the spell takes ~1 s to land, then holds 18 s); the core's once they're through
        first = t_drop + min(8.0, max(1.0, fly - 1)) + rng.uniform(0, 1)
        second = first + rng.uniform(9, 12)
        # Dev 12-09: the later ones on the centre were mostly wasted: on the Dragons' path past the first, short of it.
        # #140: every Rage the army holds (4 since Spell Factory 4), each further on and 9–12 s after the last
        later = deploy.path_spells(edge, centre, army.rages)
        rages = [(first, edge, 20)][:army.rages]
        for i in range(2, army.rages + 1):
            due = rages[-1][0] + rng.uniform(9, 12)
            if i == 3:
                due = max(rages[-1][0] + 6, t_drop + rng.uniform(24, 32))
            rages.append((due, later[f"rage{i}"], 20))
        # Poison where the Dragons fight: defending troops (CC, heroes) come out at them there; a second 8–12 s on
        poisons = [t_drop + rng.uniform(17, 22)][:army.poisons]
        while len(poisons) < army.poisons:
            poisons.append(poisons[-1] + rng.uniform(8, 12))
        last_loot, last_change, ended = None, t_drop, "all"
        while True:
            s = self.look()
            now = self.clock()
            if s.kind == Kind.RESULTS:
                break
            if s.kind == Kind.REWARD_PICK:   # 3 stars in an event: before the clock's limit (it comes at the end)
                self._reward_pick(s)
                continue
            if now - t_drop >= lim.battle_s:
                self._save_frame("battle")
                self._hold(hubmod.LOOP, "a battle that never ended")
                raise End(HOLD, "battle")
            if s.kind in ATTACK_VIEWS:
                if rages and now >= rages[0][0] and "rage" in actions(s, farm=True):
                    _, at, sd = rages.pop(0)
                    self.tap(s, "rage", farm=True, wait="tap")
                    q = (at[0] + round(rng.gauss(0, sd)), at[1] + round(rng.gauss(0, sd * 0.75)))
                    self.tap(s, "drop", farm=True, at=at if deploy.in_hud(*q) else q, wait="")
                    continue
                if abilities and now >= abilities[0][0]:
                    due, h = abilities.pop(0)
                    acts = actions(s, farm=True)
                    if f"{h}_ability" in acts or h in acts:   # his card once he's down, or as it was
                        self.tap(s, f"{h}_ability" if f"{h}_ability" in acts else h, farm=True, wait="")
                        continue
                    if now - due < 10:   # his card not seen this frame: again on the next look (dead: gone)
                        abilities.insert(0, (due, h))
                if poisons and now >= poisons[0] and "poison" in actions(s, farm=True):
                    poisons.pop(0)
                    self.tap(s, "poison", farm=True, wait="tap")
                    x, y = later["poison"]
                    q = (x + round(rng.gauss(0, 20)), y + round(rng.gauss(0, 15)))
                    self.tap(s, "drop", farm=True, at=later["poison"] if deploy.in_hud(*q) else q, wait="")
                    continue
                loot = tuple(self._number(self._frame, k) for k in ("loot_gold", "loot_elixir"))
                if None not in loot and loot != last_loot:
                    last_loot, last_change = loot, now
                if mode != "ranked" and "scout_end" in s.hits and not rages and now - last_change >= lim.stall_s:
                    self.tap(s, "end")   # End Battle (not Surrender): a star is in, the loot stalled
                    ended = "stall"
            elif s.kind == Kind.CONFIRM and ended == "stall" and "end_okay" in actions(s):
                self.tap(s, "end_okay")   # "End Battle?" after our End Battle (12-02: held, never seen before)
            elif s.kind == Kind.CONFIRM:   # any other question: Dev looks first
                self._save_frame("battle")
                self._hold(hubmod.UNKNOWN, "a question during a raid")
                raise End(HOLD, "battle question")
            elif s.kind not in (Kind.UNKNOWN, Kind.OTHER_APP):
                return   # a dialog, a popup: `_step` deals with it
            self.sleep(1.5)
        if now - t_drop >= lim.battle_s - 30:
            ended = "timer"
        self._results(s, offer, search, side, now - t_drop, ended, hud, mode)

    def _reward_pick(self, s: Screen) -> None:
        """An event's "Pick a Reward!" after 3 stars (12-18: held twice as a battle that never ended): the first card
        without a red "Full!", all full → the middle one (nothing goes in either way). The event's currency is
        free: no question for Dev. Still there after `PICK_TAPS` taps in a row → a hold (a confirm after the tap is
        unseen ⚠️)."""
        n, last = self._picks
        n = n + 1 if self.clock() - last < 60 else 1
        self._picks = (n, self.clock())
        if n > PICK_TAPS:
            self._save_frame("reward-pick")
            self._hold(hubmod.LOOP, "Pick a Reward!")
            raise End(HOLD, "reward pick")
        full = [colours.is_red_text(self._frame, b) for b in REWARD_PICK_FULL]
        card = full.index(False) if False in full else 1
        if n == 1:
            self.store.add_event(self.sid, "reward_pick",
                                 f"card {card + 1} of 3, full: {''.join('x' if f else '-' for f in full)}",
                                 ts=self.clock())
        self.sleep(self.human.delay("read"))
        self.tap(s, f"card{card}")

    def _drop_rest(self, side: str, frame) -> None:
        """Dragons still in the bar after the sweep (12-10 18:33: 5 of 10 on the red zone of a building on the map's
        edge) go down one by one, further out, until their card is gone; none at all going in holds."""
        rng = self.human.rng
        s = self.look()
        for n in range(DROP_RETRIES + 1):
            if s.kind not in ATTACK_VIEWS or "slot_dragon" not in s.hits:
                if n:
                    self.log(f"drops: {n} more after the red zone")
                return
            if n == DROP_RETRIES:
                break
            self.tap(s, "dragons", farm=True, wait="")
            p = deploy.drop_points(side, 1, rng, frame, out=deploy.OUT + deploy.TILE)[0]
            self.tap(s, "drop", farm=True, at=p, wait="tap")
            s = self.look()
        if s.kind in ATTACK_VIEWS and "slot_dragon" in s.hits:
            self._save_frame("drops")
            self._hold(hubmod.UNKNOWN, "the drops didn't go in")
            raise End(HOLD, "drops")

    def _hud(self) -> dict:
        """Our gold, elixir and dark from two frames: where both agree. Right after a spend the numbers count down
        for a moment (12-01: the walls' round ended as "HUD unread"): read again until they settle, ≤ HUD_SETTLE."""
        keys = ("gold", "elixir", "dark")
        fa = self.phone.frame()
        a = {k: self.reader.read_int(fa, NUMBERS[k], right=True) for k in keys}
        got: dict = {}
        for _ in range(HUD_SETTLE):
            self.sleep(0.3)
            f = self.phone.frame()
            b = {k: self.reader.read_int(f, NUMBERS[k], right=True) for k in keys}
            got = {k: v for k, v in a.items() if v is not None and b[k] == v}
            if len(got) == len(keys):
                break
            if _ == HUD_SETTLE - 1:   # unsettled: the last pair's reads and frames (12-14: daily, cause unseen)
                self.misread = (" ".join(f"{k} {a[k]} then {b[k]}" for k in keys if k not in got), [fa, f])
            a, fa = b, f
        return got

    def _results(self, s: Screen, offer: dict, search: int | None, side: str, secs: float, ended: str,
                 hud: dict, mode: str = "battle") -> None:
        """Stars (by brightness) and the loot won, read twice the same (the numbers count up for a moment);
        Return Home. What's stored as won is our HUD's gain, read back in the village (star bonus included; the
        results panel's rows move with how many resources there are, its numbers are the fallback)."""
        self.sleep(2.5)
        prev = None
        got: dict = {}
        for _ in range(6):
            f = self.phone.frame()
            got = {k: self.reader.read_int(f, NUMBERS[k]) for k in ("won_gold", "won_elixir", "won_dark")}
            got["stars"] = sum(1 for b in STARS if float(b.crop(f).mean()) > STAR_BRIGHT)
            if got == prev:
                break
            prev = got
            self.sleep(0.8)
        if all(got[f"won_{k}"] is None for k in ("gold", "elixir", "dark")):   # 12-19 Ranked: nothing read, unseen
            self._save_frame(f"results-{mode}", f)
        self.sleep(self.human.delay("read"))
        self.tap(s, "home")
        home = self._wait_known(self.lim.loading_s)
        after = self._hud() if home.kind == Kind.VILLAGE else {}
        if home.kind != Kind.VILLAGE:
            self._save_frame(f"home-{home.kind.value}")
        for k in ("gold", "elixir", "dark"):
            if k in hud and k in after and after[k] >= hud[k]:   # 12-08: "won -16,608,191 gold", a HUD misread
                got[f"won_{k}"] = after[k] - hud[k]
        self._gold = after.get("gold")   # the loot came in: a stale gold made the next search "cost" minus it
        self.store.add_raid(self.sid, search, side, offer, got, got.get("stars"), round(secs, 1), ended,
                            ts=self.clock(), mode=mode)
        self.status.raids += 1
        self.on_status()
        self.log(f"{'ranked ' if mode == 'ranked' else ''}raid: {got.get('stars')} stars, won {got.get('won_gold')} gold {got.get('won_elixir')} elixir "
                 f"{got.get('won_dark')} dark of {offer.get('loot_gold')}/{offer.get('loot_elixir')}, {secs:.0f} s, "
                 f"{side}, {ended}")

    def _next_base(self, prev: dict | None, t0: float, gold_before: int | None) -> tuple[Screen, dict] | None:
        """Waits for the next base after Attack! / Next: a scout view that is a new base (the first one; clouds
        seen in between; our gold below `gold_before`, i.e. the search was paid; or other loot than `prev`) and
        whose loot reads. None when another screen shows up; a hold when only clouds (unknown) show for
        `search_s`, or the old base stays that long. A new base whose loot won't read for `offer_s` is stored
        unread (our gold still counts for the cost), its frame saved for glyphs.

        Clouds alone don't prove a new base: they pass between two of our reads (seen 2026-11-30: a Next took, no
        clouds seen, both bases unread → a wrong hold). The paid gold does."""
        gap = prev is None
        first_seen: float | None = None
        while True:
            s = self.look()
            now = self.clock()
            if s.kind == Kind.SCOUT:
                offer = self._offer()
                paid = gold_before is not None and offer.get("gold") is not None and offer["gold"] < gold_before
                other = _readable(offer) and prev is not None and _readable(prev) and _loot(offer) != _loot(prev)
                if gap or paid or other:
                    if _readable(offer):
                        return s, offer
                    first_seen = first_seen if first_seen is not None else now
                    if now - first_seen >= self.lim.offer_s:
                        self._save_frame("unread")
                        self.store.add_event(self.sid, "unread_offer", ts=now)
                        return s, offer
                elif now - t0 >= self.lim.search_s:   # still the old base: Next didn't take
                    self._hold(hubmod.LOOP, "the same scouted base")
                    raise End(HOLD, "next")
            elif s.kind in (Kind.UNKNOWN, Kind.OTHER_APP):
                gap = True
                if now - t0 >= self.lim.search_s:
                    self._unknown(s)
            else:
                return None
            self.sleep(0.4)

    def _offer(self) -> dict:
        """The base's loot and our gold from two frames: what both agree on (dark is often missing: TH ≤ 6 bases
        have none)."""
        keys = ("loot_gold", "loot_elixir", "loot_dark", "gold")
        f = self.phone.frame()
        a = {k: self._number(f, k) for k in keys}
        self.sleep(0.3)
        f = self.phone.frame()
        b = {k: self._number(f, k) for k in keys}
        return {k: v for k, v in a.items() if v is not None and b[k] == v}

    def _number(self, frame, key: str) -> int | None:
        return self.reader.read_int(frame, NUMBERS[key], coloured=key in COLOURED)

    def _read_gold(self) -> int | None:
        a = self.reader.read_int(self.phone.frame(), NUMBERS["gold"], right=True)
        self.sleep(0.3)
        b = self.reader.read_int(self.phone.frame(), NUMBERS["gold"], right=True)
        return a if a is not None and a == b else None

    def _numbers(self, frame) -> dict:
        out: dict = {k: self.reader.read_int(frame, NUMBERS[k], right=True) for k in ("gold", "elixir", "dark", "gems")}
        out["builders"] = self.reader.read_ratio(frame, NUMBERS["builders"])
        out["lab"] = self.reader.read_ratio(frame, NUMBERS["lab"])
        return out

    def _idle(self, s: Screen, until: float) -> None:
        """Nothing to do now. A sitting still to come: wait like a person, now and then a look at something harmless
        so the game never drops us as idle (~8 min). Nothing to come (#136): a short tail without such looks, then
        `End(DONE)`; an input in between (work came up) starts the tail again."""
        now = self.clock()
        tail = self.lim.done_tail_s
        if tail is not None and not self._sitting_pending():
            if self._done_at is None or self._done_inputs != self.status.inputs:
                median, lo, hi = tail
                self._done_at = now + min(hi, max(lo, math.exp(self.human.rng.gauss(math.log(median), 0.6))))
                self._done_inputs = self.status.inputs
            if now >= self._done_at:
                raise End(DONE)   # no event: the usual end, not a fault
            self.sleep(max(0.0, min(self.human.delay("idle"), self._done_at - now, until - now) + 0.05))
            return
        self._done_at = None
        if now >= self._next_quiet:
            self._detour(s)
            return
        self.sleep(max(0.0, min(self.human.delay("idle"), self._next_quiet - now, until - now) + 0.05))

    def _detour(self, s: Screen) -> None:
        r = self.human.rng.random()
        if r < 0.45:
            self.tap(s, "grass")
        elif r < 0.75:
            self.tap(s, "builders")     # the builder menu: a look, closed on the next step
        else:
            self.tap(s, "battle")       # the battle menu: a look at it, closed on the next step

    def _log_off(self) -> None:
        """Back to the village (menus and popups closed), then the game left with Home (closed if the view is
        zoomed in) and the screen off."""
        self.status.phase = "closing"
        self.on_status()
        for _ in range(6):
            s = self.look()
            if s.kind in (Kind.VILLAGE, Kind.OTHER_APP, Kind.UNKNOWN) or s.dialog is not None:
                break
            self.sleep(self.human.delay("tap"))
            act = actions(s)
            way = "grass" if s.kind in (Kind.BUILDING, Kind.CART) else next((a for a in ("close", "home", "end") if a in act), None)
            if way is None:   # no way back allowed here: close the game as it is (a refused tap ends nothing well)
                break
            self.tap(s, way)
        self.sleep(self.human.delay("read"))
        if self._dirty:   # zoomed in: the next start must show the start view
            self.phone.close_game()
        else:   # #136: left like a person leaves it; the next start resumes it from the icon
            self.phone.home()
        self.phone.screen_off()
