"""Dev's yes on Telegram about one numbered thing (#105, #106): the state both questions keep.

The Builder's Hut (builder n: buy it with gems?) and the Town Hall (TH n: upgrade?) are asked the same way: the hub
asks (its id starts with the spec's prefix), the service's main thread stores Dev's answer (`Hub.answer`), the
session's flow reads it. "Not now" isn't asked again for `NO_AGAIN_S`, an unanswered question is asked again after
`ASK_AGAIN_S`. One small JSON file per question:
`{"yes": n, "no": {<key>: n, "ts": …}, "asked": {<key>: n, "ask": <id>, "ts": …}}`.
"""

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

NO_AGAIN_S = 7 * 86400
ASK_AGAIN_S = 3 * 86400


@dataclass(frozen=True)
class Spec:
    prefix: str    # the question's id starts with it (the hub's dispatch)
    file: str      # in the data dir
    key: str       # what n is, in the file


HUT = Spec("farmer-hut-", "huts.json", "builder")
TOWN_HALL = Spec("farmer-th-", "townhall.json", "th")
SPECS = (HUT, TOWN_HALL)


class Question:
    def __init__(self, path: Path, spec: Spec):
        self.path, self.spec = path, spec

    @classmethod
    def of(cls, data_dir: Path, spec: Spec) -> "Question":
        return cls(data_dir / spec.file, spec)

    def load(self) -> dict:
        try:
            d = json.loads(self.path.read_text())
        except (OSError, ValueError):
            return {}
        return d if isinstance(d, dict) else {}

    def save(self, d: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(d))
        os.replace(tmp, self.path)

    def yes(self) -> int:
        """The highest n Dev said yes to (0: none)."""
        v = self.load().get("yes", 0)
        return v if isinstance(v, int) else 0

    def may_ask(self, n: int, now: float) -> bool:
        """n may be asked about now: no yes for it, no recent "Not now", no recent unanswered question."""
        st, k = self.load(), self.spec.key
        if self.yes() >= n:
            return False
        no, asked = st.get("no") or {}, st.get("asked") or {}
        if no.get(k) == n and now - no.get("ts", 0) < NO_AGAIN_S:
            return False
        return not (asked.get(k) == n and now - asked.get("ts", 0) < ASK_AGAIN_S)

    def asked(self, n: int, ask: str, now: float) -> None:
        st = self.load()
        st["asked"] = {self.spec.key: n, "ask": ask, "ts": now}
        self.save(st)

    def answer(self, ask_id: str, ok: bool, now: float | None = None) -> bool:
        """Dev's answer to the open question (`ask_id`); False if it isn't the open one."""
        st = self.load()
        a = st.get("asked") or {}
        if a.get("ask") != ask_id:
            return False
        n = a[self.spec.key]
        st.pop("asked", None)
        if ok:
            st["yes"] = max(n, self.yes())
            st.pop("no", None)
        else:
            st["no"] = {self.spec.key: n, "ts": now if now is not None else time.time()}
        self.save(st)
        return True

    def used(self) -> None:
        """A yes acted on (the hut bought): not again."""
        st = self.load()
        st.pop("yes", None)
        self.save(st)
