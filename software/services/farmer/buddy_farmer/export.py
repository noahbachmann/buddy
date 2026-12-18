"""The village read from the game (#105): its Data Export through the clipboard.

Profile (the Town Hall icon) → Settings → More Settings → scrolled to Data Export → Copy; the clipboard read over
adb. The export's own `timestamp` must be now (an old clip is someone else's copy). Saved to `village.json` (host
only: it holds the player tag).
"""

import json
import os
from pathlib import Path

from .gamedata import GameData
from .inventory import Inventory, from_export
from .screens import Kind

SCROLLS = 8           # Data Export sits ~4 strokes down
MAX_AGE_S = 300


def read(s, gd: GameData, path: Path, why: str = "") -> Inventory | None:
    text = copy(s)
    if not text:
        return None
    try:
        data = json.loads(text)
        ts = float(data["timestamp"])
    except (ValueError, KeyError, TypeError):
        return _event(s, "clipboard isn't the export")
    if abs(s.clock() - ts) > MAX_AGE_S:
        return _event(s, f"stale: {s.clock() - ts:.0f} s old")
    save_private(path, text)
    inv = from_export(data, gd)
    if inv.unknown:
        _event(s, f"{len(inv.unknown)} unknown ids (newer game?)")
    _event(s, f"TH{inv.th}, {len(inv.running())} running" + (f" ({why})" if why else ""))
    return inv


def copy(s) -> str:
    """The export's text from the clipboard; "" if the way there didn't show; back in the village either way."""
    v = s.look()
    if v.kind != Kind.VILLAGE:
        return ""
    s.tap(v, "profile")
    w = s.look()
    for kind, action in ((Kind.PROFILE, "settings"), (Kind.SETTINGS, "more")):
        if w.kind == kind:   # the window may open on the tab it was left on
            s.tap(w, action)
            w = s.look()
    text = ""
    if w.kind == Kind.MORE_SETTINGS:
        for _ in range(SCROLLS):
            if "export_row" in w.hits:
                break
            s.scroll(w)
            w = s.look()
        if "export_row" in w.hits:
            s.tap(w, "copy")
            text = s.phone.clipboard()
    s.back(w)
    if not text:
        _event(s, f"no export (ended on {w.kind.value})")
    return text


def _event(s, detail: str) -> None:
    s.store.add_event(s.sid, "export", detail, ts=s.clock())
    return None


def save_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, path)
