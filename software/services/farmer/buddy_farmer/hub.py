"""Farmer ↔ Dev through `messenger` (D22): holds with Resume/Stop buttons, info notices, Dev's answers.

The other asks: the Builder's Hut (#106, Buy / Not now into `huts.json`) and the next Town Hall (#105, Upgrade /
Not now into `townhall.json`). A hold writes the hold file (the loop's input stops) and asks on Telegram. Texts are fixed per kind, filled only
with times and counts: never a screenshot, the player name or anything read off the screen (bot chats aren't
end-to-end encrypted). `resume` (Telegram or MQTT) removes the file and withdraws the question.
"""

import json
import time
from collections.abc import Callable
from typing import Any

from buddy_shared import topics

from .config import Config

OPTIONS = ["Resume", "Stop"]
HUT_OPTIONS = ["Buy", "Not now"]
TH_OPTIONS = ["Upgrade", "Not now"]
UNKNOWN = "unknown"
DIALOG = "dialog"
UPDATE = "update"
LOOP = "loop"           # the same recoverable screen keeps coming back (popups, dialogs)
FAILED = "failed"       # the session loop raised

HOLD_TEXT = {
    UNKNOWN: "Farmer stopped at {time}: a screen it doesn't know ({why}). The screen is above, also saved on "
             "the Pi.\n"
             "To do: tell Claude (a new screen gets a template). Resume goes on from whatever the phone shows; it "
             "holds again if the screen is still unknown.",
    DIALOG: "Farmer stopped at {time}: a phone dialog it doesn't know.\n"
            "To do: look at the phone, close it, then Resume. Tell Claude what it said.",
    UPDATE: "Farmer stopped at {time}: the game wants an update.\n"
            "To do: update it in the Play Store (Claude checks the new version's screens), then Resume.",
    LOOP: "Farmer stopped at {time}: {why} kept coming back.\n"
          "To do: look at the screen above. Resume tries again.",
    FAILED: "Farmer's session failed at {time} ({why}).\n"
            "To do: tell Claude. Resume tries again.",
}
WHY_MAX = 120


class Hub:
    def __init__(self, cfg: Config, publish: Callable[[str, dict], None], clock: Callable[[], float] = time.time):
        self.cfg, self.publish, self.clock = cfg, publish, clock

    def hold(self, kind: str, why: str = "", image: str | None = None) -> None:
        """Dev hears of it on Telegram with Resume / Stop; `image`: the screen it held on (a PNG on this host, in
        the data dir: the messenger sends it just before the question)."""
        ask = f"farmer-{int(self.clock() * 1000)}"
        self.cfg.data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.cfg.hold_file.write_text(json.dumps({"kind": kind, "ask": ask, "since": self.clock()}))
        text = HOLD_TEXT[kind].format(why=" ".join(why.split())[:WHY_MAX] or "no reason given",
                                      time=time.strftime("%H:%M", time.localtime(self.clock())))
        msg = {"action": "ask", "id": ask, "from": "farmer", "ttl_s": 0, "text": text, "options": OPTIONS}
        if image:
            msg["image"] = image
        self.publish(topics.messenger_cmd, msg)

    def notify(self, text: str) -> None:
        """Info, no sound: built from counts and times by the caller."""
        self.publish(topics.messenger_cmd, {"action": "notify", "level": "info", "text": f"Farmer: {text}"})

    def ask_hut(self, builder: int, gems: int, price: int) -> str:
        """The one gem question (#106): buy the next Builder's Hut? Returns the question's id (`huts.json`)."""
        ask = f"farmer-hut-{int(self.clock() * 1000)}"
        text = (f"Farmer: {gems} gems, enough for builder {builder} (the Builder's Hut costs {price} gems). "
                "Buy it? Not now asks again in a week.")
        self.publish(topics.messenger_cmd, {"action": "ask", "id": ask, "from": "farmer", "ttl_s": 0, "text": text,
                                            "options": HUT_OPTIONS})
        return ask

    def ask_th(self, th: int, cost: int, resource: str, seconds: int) -> str:
        """Rule 3 (#105): upgrade to Town Hall `th`? Asked once rule 1 is done for the one below. Returns the
        question's id (`townhall.json`)."""
        ask = f"farmer-th-{int(self.clock() * 1000)}"
        text = (f"Farmer: troops, spells, heroes and their buildings are maxed at Town Hall {th - 1}. Upgrade to "
                f"Town Hall {th} ({cost:,} {resource}, {seconds / 86400:.1f} days by the game data; half at a "
                "sale)? Not now asks again in a week.")
        self.publish(topics.messenger_cmd, {"action": "ask", "id": ask, "from": "farmer", "ttl_s": 0, "text": text,
                                            "options": TH_OPTIONS})
        return ask

    def held(self) -> dict[str, Any] | None:
        try:
            d = json.loads(self.cfg.hold_file.read_text())
        except (OSError, ValueError):
            return None
        return d if isinstance(d, dict) else None

    def answer(self, payload: dict[str, Any]) -> str | None:
        """A messenger event → `resume` / `stop` when it answers the open hold, `noted` for the hut and Town Hall
        questions (written to `huts.json`, `townhall.json`), else None."""
        if payload.get("event") == "answered" and str(payload.get("id", "")).startswith("farmer-th-"):
            from . import townhall
            ok = townhall.answer(self.cfg.data_dir / "townhall.json", payload["id"], payload.get("option") == 0,
                                 self.clock())
            return "noted" if ok else None
        if payload.get("event") == "answered" and str(payload.get("id", "")).startswith("farmer-hut-"):
            from . import huts
            ok = huts.answer(self.cfg.data_dir / "huts.json", payload["id"], payload.get("option") == 0, self.clock())
            return "noted" if ok else None
        h = self.held()
        if not h or payload.get("event") != "answered" or payload.get("id") != h.get("ask"):
            return None
        return {0: "resume", 1: "stop"}.get(payload.get("option"))

    def resumed(self, how: str) -> None:
        h = self.held()
        self.cfg.hold_file.unlink(missing_ok=True)
        if h and h.get("ask"):
            self.publish(topics.messenger_cmd, {"action": "cancel", "id": h["ask"], "note": f"▶ resumed {how}"})
