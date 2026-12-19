"""BUDDY_FARMER_* settings, the data paths and the kill switch files."""

import os
from dataclasses import dataclass
from pathlib import Path

from buddy_shared.android import Stopped
from buddy_shared.config import env_float, env_int, env_string

GAME = "com.supercell.clashofclans"
GAME_LABEL = "Clash of Clans"   # its launcher icon's label (#136)
MODES = ("off", "idle", "scout", "farm")


@dataclass
class Config:
    serial: str = ""             # adb serial; empty = the only device
    package: str = GAME
    data_dir: Path = Path.home() / "buddy/data/farmer"
    share_dir: Path = Path.home() / "buddy/share/farmer"   # the touch helper (deploy) and the scrcpy server (setup)
    mode: str = "off"            # off (state only, never touches the phone) | idle (sessions: open, look, idle, log off)
                                 # | scout (idle + dry scouting: Find a Match and Next only, never an attack, #104)
                                 # | farm (idle + raids: search to the threshold, mass Dragons, results stored)
    day_h: str = "3-8"           # a normal day's play hours (#103; #136, Dev 12-10: lower, plus rest and light days)
    sleep: str = "22:00-06:00"   # night, each end shifted by up to JITTER_MIN
    jitter_min: float = 90
    yield_min: float = 30        # "another device" → back off this long (Dev plays himself)
    battery_min: int = 30        # % → end the session (safety net: smart charging holds ~80 %, #102)
    battery_resume: int = 60     # % → sessions may start again after a low-battery end
    temp_pause_c: float = 43     # battery °C → pause (#102; 41 cut 9 of 21 sessions on 12-03, chargers stop at 45)
    temp_resume_c: float = 36
    stream_size: int = 1140      # scrcpy: long side of the frames (#102: half size, 7 % of a core)
    stream_fps: int = 15
    check_s: int = 30            # phone check interval while no session runs
    seed: int = 0                # day plan seed; 0 = from the date and the machine's own secret
    scout_day: int = 150         # searches in any 24 h at most (350 gold each at TH7: 52,500)
    # no search while the HUD shows less gold; the upgrade round leaves it unspent (12-07: walls and new pieces spent
    # gold to 123k under a 200k floor: no raid all evening). A search ~550 gold at TH9, ~3.5 a raid, ≤ 48 a session
    scout_gold_min: int = 30_000
    raid_day: int = 200          # raids in any 24 h at most (Dev 12-08: 60 stopped the farming mid-afternoon)
    min_offer: int = 350_000     # attack threshold (gold + elixir offered) until enough is scouted to compute it
    upgrades: str = "off"        # on: sessions spend the loot by Dev's rules (#105: builder menu, the Data Export)
    th_yes: int = 0              # the highest Town Hall Dev said yes to (#105: rule 3 asks per TH)
    sell_full: str = "off"       # on: a resource reward that doesn't fit is sold for gems (Dev 2026-12-03, #106)
    keep_days: int = 30          # saved frames, shots, walks, the DB's taps: older ones go (#144, Dev 12-19)

    @classmethod
    def from_env(cls) -> "Config":
        d = cls()
        c = cls(
            serial=env_string("BUDDY_FARMER_SERIAL", d.serial),
            package=env_string("BUDDY_FARMER_GAME", d.package),
            data_dir=Path(env_string("BUDDY_FARMER_DATA", str(d.data_dir))),
            share_dir=Path(env_string("BUDDY_FARMER_SHARE", str(d.share_dir))),
            mode=env_string("BUDDY_FARMER_MODE", d.mode),
            day_h=env_string("BUDDY_FARMER_DAY_H", d.day_h),
            sleep=env_string("BUDDY_FARMER_SLEEP", d.sleep),
            jitter_min=env_float("BUDDY_FARMER_JITTER_MIN", d.jitter_min),
            yield_min=env_float("BUDDY_FARMER_YIELD_MIN", d.yield_min),
            battery_min=env_int("BUDDY_FARMER_BATTERY_MIN", d.battery_min),
            battery_resume=env_int("BUDDY_FARMER_BATTERY_RESUME", d.battery_resume),
            temp_pause_c=env_float("BUDDY_FARMER_TEMP_PAUSE_C", d.temp_pause_c),
            temp_resume_c=env_float("BUDDY_FARMER_TEMP_RESUME_C", d.temp_resume_c),
            stream_size=env_int("BUDDY_FARMER_STREAM_SIZE", d.stream_size),
            stream_fps=env_int("BUDDY_FARMER_STREAM_FPS", d.stream_fps),
            check_s=env_int("BUDDY_FARMER_CHECK_S", d.check_s),
            seed=env_int("BUDDY_FARMER_SEED", d.seed),
            scout_day=env_int("BUDDY_FARMER_SCOUT_DAY", d.scout_day),
            scout_gold_min=env_int("BUDDY_FARMER_SCOUT_GOLD_MIN", d.scout_gold_min),
            raid_day=env_int("BUDDY_FARMER_RAID_DAY", d.raid_day),
            min_offer=env_int("BUDDY_FARMER_MIN_OFFER", d.min_offer),
            upgrades=env_string("BUDDY_FARMER_UPGRADES", d.upgrades),
            th_yes=env_int("BUDDY_FARMER_TH_YES", d.th_yes),
            sell_full=env_string("BUDDY_FARMER_SELL_FULL", d.sell_full),
            keep_days=env_int("BUDDY_FARMER_KEEP_DAYS", d.keep_days),
        )
        c.validate()
        return c

    def validate(self) -> None:
        if self.upgrades not in ("on", "off") or not 0 <= self.th_yes <= 20:
            raise ValueError("BUDDY_FARMER_UPGRADES on|off, BUDDY_FARMER_TH_YES 0..20")
        if self.sell_full not in ("on", "off"):
            raise ValueError(f"BUDDY_FARMER_SELL_FULL={self.sell_full!r}: on|off")
        if not 1 <= self.keep_days <= 3650:
            raise ValueError(f"BUDDY_FARMER_KEEP_DAYS={self.keep_days}: 1..3650")
        from .dayplan import parse_clock_range, parse_hours
        if self.mode not in MODES:
            raise ValueError(f"BUDDY_FARMER_MODE={self.mode!r}: {'|'.join(MODES)}")
        if not 0 <= self.scout_day <= 1000 or self.scout_gold_min < 0:
            raise ValueError("BUDDY_FARMER_SCOUT_DAY 0..1000, BUDDY_FARMER_SCOUT_GOLD_MIN ≥ 0")
        if not 0 <= self.raid_day <= 300 or self.min_offer < 0:
            raise ValueError("BUDDY_FARMER_RAID_DAY 0..300, BUDDY_FARMER_MIN_OFFER ≥ 0")
        parse_hours(self.day_h)
        parse_clock_range(self.sleep)
        if not 0 <= self.jitter_min <= 180:
            raise ValueError(f"BUDDY_FARMER_JITTER_MIN={self.jitter_min}: 0..180")
        if not 0 <= self.battery_min < self.battery_resume <= 100:
            raise ValueError("BUDDY_FARMER_BATTERY_MIN < BUDDY_FARMER_BATTERY_RESUME, both 0..100")
        if not 20 <= self.temp_resume_c < self.temp_pause_c <= 45:
            raise ValueError("BUDDY_FARMER_TEMP_RESUME_C < BUDDY_FARMER_TEMP_PAUSE_C ≤ 45")
        if self.stream_size not in (1140, 2280) or not 5 <= self.stream_fps <= 30:
            raise ValueError("BUDDY_FARMER_STREAM_SIZE 1140|2280, BUDDY_FARMER_STREAM_FPS 5..30")

    # --- files ---

    @property
    def stop_file(self) -> Path:
        """Kill switch without MQTT: `touch` it and the next input action stops; survives restarts."""
        return self.data_dir / "stop"

    @property
    def pause_file(self) -> Path:
        """Dev uses the phone: no input until resume."""
        return self.data_dir / "paused"

    @property
    def hold_file(self) -> Path:
        """Holds for Dev (unknown screen, update required): JSON {kind, ask}; `resume` removes it."""
        return self.data_dir / "hold"

    @property
    def templates_dir(self) -> Path:
        """Screen and digit templates cut from real screenshots (they show the player name: host only)."""
        return self.data_dir / "templates"

    @property
    def fixtures_dir(self) -> Path:
        """Real screenshots with their expected reading, for the host-only tests."""
        return self.data_dir / "fixtures"

    @property
    def gamedata_dir(self) -> Path:
        """The game's CSVs per version (`<version>/logic/*.csv`, Supercell's files: host only, #105)."""
        return self.data_dir / "gamedata"

    @property
    def village_file(self) -> Path:
        """The last Data Export read from the game (holds the player tag: host only)."""
        return self.data_dir / "village.json"

    @property
    def model_file(self) -> Path:
        """The village as the bot keeps it between exports (`Inventory.to_json`, Dev 12-18: an export ~every 3 days)."""
        return self.data_dir / "inventory.json"

    @property
    def finishes_file(self) -> Path:
        """When the running upgrades and research end (`upgrades` writes, `day` moves sessions to them, #117)."""
        return self.data_dir / "finishes.json"

    @property
    def icon_file(self) -> Path:
        """Where the launcher shows the game's icon (#136): cached, the launcher dumped only when a tap misses."""
        return self.data_dir / "icon.json"

    @property
    def pace_file(self) -> Path:
        """The game's upgrade times against the data's (`pace.Pace`, learned from the upgrade windows)."""
        return self.data_dir / "pace.json"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "farmer.db"

    @property
    def plan_file(self) -> Path:
        return self.data_dir / "dayplan.json"

    @property
    def tmp_dir(self) -> Path:
        """Unknown screens and shots for Dev: tmpfs, gone at reboot."""
        run = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/farmer-{os.getuid()}"
        return Path(run) / "farmer"

    def mode_now(self) -> str:
        """stopped > hold > paused > active."""
        if self.stop_file.exists():
            return "stopped"
        if self.hold_file.exists():
            return "hold"
        return "paused" if self.pause_file.exists() else "active"

    def guard(self, running=lambda: True, dev_ok: bool = False) -> None:
        """Before every input action. `dev_ok`: Dev's own offline commands work during a hold (that's how Dev
        looks at the screen that held), never while stopped or paused."""
        if not running():
            raise Stopped("shutting down")
        mode = self.mode_now()
        if mode != "active" and not (dev_ok and mode == "hold"):
            raise Stopped(mode)
