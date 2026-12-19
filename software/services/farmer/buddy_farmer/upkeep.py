"""Housekeeping between sessions (#144): the game's data for the installed version (`gamefiles.refresh`) and,
once a day, what the farmer keeps on the Pi cut to `BUDDY_FARMER_KEEP_DAYS` (Dev 12-19: keep plenty while things
change, drop old data once they work).

Cut by age: saved frames (`unknown/`, still ≤ 50: `Session._save_frame`), `--cmd shot` screenshots (`shots/`), the
walks' folders (`walks/<name>/`, by their newest file), the DB's tap log and battery checks; events and readings
after 3× as long. Never: templates, fixtures, the game data's current version, the village files, sessions,
searches, raids, gems."""

import shutil
import time
from pathlib import Path

from buddy_shared.android import AdbError

DAY = 86400
EVENTS_X = 3   # events and readings live this many times as long


def prune_files(data: Path, before: float) -> int:
    """Files and walk folders under `data` older than `before`; how many went."""
    n = 0
    for sub in ("unknown", "shots"):
        d = data / sub
        for p in d.glob("*.png") if d.is_dir() else []:
            if p.stat().st_mtime < before:
                p.unlink()
                n += 1
    walks = data / "walks"
    for w in walks.iterdir() if walks.is_dir() else []:
        if w.is_dir() and _newest(w) < before:
            shutil.rmtree(w)
            n += 1
    return n


def _newest(d: Path) -> float:
    return max((p.stat().st_mtime for p in d.rglob("*")), default=d.stat().st_mtime)


class Upkeep:
    """Run before each session (`run`): the game data every time (a version check: one dumpsys), the cleanup
    once per day."""

    def __init__(self, cfg, store, adb, log=print, clock=time.time):
        self.cfg, self.store, self.adb, self.log, self.clock = cfg, store, adb, log, clock
        self._pruned = ""   # the date of the last cleanup (a restart cleans again: harmless)

    def run(self) -> None:
        self.gamedata()
        today = time.strftime("%Y-%m-%d", time.localtime(self.clock()))
        if self._pruned != today:
            self._pruned = today
            self.prune()

    def gamedata(self) -> str | None:
        from . import gamefiles
        try:
            got = gamefiles.refresh(self.adb, self.cfg.package, self.cfg.gamedata_dir)
        except (OSError, AdbError) as e:   # adb or the files: the old data stays, the next session tries again
            self.log(f"game data: {e}")
            self.store.add_event(None, "gamedata", f"failed: {e}", ts=self.clock())
            return None
        if got:
            self.log(got)
            self.store.add_event(None, "gamedata", got, ts=self.clock())
        return got

    def prune(self) -> str:
        now, keep = self.clock(), self.cfg.keep_days * DAY
        files = prune_files(self.cfg.data_dir, now - keep)
        rows = self.store.prune(now - keep, now - EVENTS_X * keep)
        out = f"older than {self.cfg.keep_days} d: {files} files, {rows} rows"
        if files or rows:
            self.log(f"cleanup: {out}")
        return out
