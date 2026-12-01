"""The next Town Hall (#105, rule 3): Dev's yes per TH, asked on Telegram once rule 1 is done for this one.

`planner.plan` reports `th_question` when the Laboratory, the heroes and the buildings that raise troops are maxed
for the TH (walls and traps don't block it). The upgrade round then asks Dev (Upgrade / Not now); the answer lands
in `townhall.json` (written by the service's main thread, `Hub.answer`). A yes for TH n lets the planner queue it,
like `BUDDY_FARMER_TH_YES` (kept: Dev's yes ahead of the question). "Not now" isn't asked again for `NO_AGAIN_S`,
an unanswered question is asked again after `ASK_AGAIN_S`.
"""

import time
from pathlib import Path

from .huts import load, save   # the same small JSON state file

NO_AGAIN_S = 7 * 86400
ASK_AGAIN_S = 3 * 86400


def yes(path: Path) -> int:
    """The highest Town Hall Dev said yes to on Telegram (0: none)."""
    v = load(path).get("yes", 0)
    return v if isinstance(v, int) else 0


def due(path: Path, th: int, now: float) -> bool:
    """Town Hall `th` may be asked about now: no yes for it, no recent "Not now", no recent question."""
    st = load(path)
    if yes(path) >= th:
        return False
    no = st.get("no") or {}
    if no.get("th") == th and now - no.get("ts", 0) < NO_AGAIN_S:
        return False
    asked = st.get("asked") or {}
    return not (asked.get("th") == th and now - asked.get("ts", 0) < ASK_AGAIN_S)


def asked(path: Path, th: int, ask: str, now: float) -> None:
    st = load(path)
    st["asked"] = {"th": th, "ask": ask, "ts": now}
    save(path, st)


def answer(path: Path, ask_id: str, ok: bool, now: float | None = None) -> bool:
    """Dev's answer to the open Town Hall question (`id`); False if it isn't the open one."""
    st = load(path)
    a = st.get("asked") or {}
    if a.get("ask") != ask_id:
        return False
    th = a["th"]
    st.pop("asked", None)
    if ok:
        st["yes"] = max(th, yes(path))
        st.pop("no", None)
    else:
        st["no"] = {"th": th, "ts": now if now is not None else time.time()}
    save(path, st)
    return True
