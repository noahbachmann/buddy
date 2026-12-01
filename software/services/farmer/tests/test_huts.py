import json
import random

import pytest
from flowphone import FlowPhone
from synth import frame
from test_session import VILLAGE, Clock, FakeHub, tpl  # noqa: F401  (fixture)

from buddy_farmer import session as sess
from buddy_farmer.config import Config
from buddy_farmer.human import Human
from buddy_farmer.hub import Hub
from buddy_farmer.huts import Huts
from buddy_farmer.layout import MARKS, NEW_NAME_DY, NUMBERS
from buddy_farmer.questions import HUT, Question
from buddy_farmer.screens import Forbidden, classify, target
from buddy_farmer.session import Limits, Session
from buddy_farmer.store import Store
from buddy_farmer.village import Village

PRICE = {3: 500, 4: 1000, 5: 2000}.get
MENU = ["builder_title", "builder_close", "new_builders_hut"]


class AskHub(FakeHub):
    def __init__(self):
        super().__init__()
        self.asks = []

    def ask_hut(self, n, gems, price):
        self.asks.append((n, gems, price))
        return f"farmer-hut-{len(self.asks)}"


class Reader:
    glyphs = []

    def __init__(self, phone):
        self.phone = phone

    def read_int(self, f, box):
        return self.phone.gems if box == NUMBERS["gems"] else 1000

    def read_ratio(self, f, box):
        return (1, self.phone.total)


def run(tpl, tmp_path, gems=2100, total=4, state=None, screens=None, edges=None, effects=None):  # noqa: F811
    path = tmp_path / "huts.json"
    if state is not None:
        path.write_text(json.dumps(state))
    clock = Clock()
    sc = {"home": VILLAGE, "menu": MENU, "ghost": ["place_cancel", "place_ok"], **(screens or {})}
    ed = {("home", "builders"): "menu", ("menu", "close"): "home", ("menu", "tap"): "ghost",
          ("ghost", "ok"): "home", **(edges or {})}
    phone = FlowPhone(tpl, sc, ed, "home", {("ghost", "ok"): lambda p: setattr(p, "total", p.total + 1),
                                           **(effects or {})})
    phone.gems, phone.total = gems, total
    s = Session(phone, tpl, Reader(phone), Human(random.Random(1)), Store(tmp_path / "f.db"), AskHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    s.village = Village(huts=Huts(s, PRICE, path))
    return s, phone, s.run(clock() + 180), path


def events(s, kind):
    return [r[0] for r in s.store.db.execute("SELECT detail FROM events WHERE kind = ?", (kind,))]


def test_enough_gems_asks_dev_once_and_buys_nothing(tpl, tmp_path):  # noqa: F811
    s, phone, reason, path = run(tpl, tmp_path)
    assert reason == sess.PLANNED and s.hub.asks == [(5, 2100, 2000)]
    assert json.loads(path.read_text())["asked"]["builder"] == 5
    assert not [x for x in phone.trail if x[1] == "tap"]


@pytest.mark.parametrize("gems,total", [(1999, 4), (5000, 5), (None, 4)])
def test_no_question_below_the_price_at_five_builders_or_unread(tpl, tmp_path, gems, total):  # noqa: F811
    s, _, _, _ = run(tpl, tmp_path, gems=gems, total=total)
    assert s.hub.asks == []


def test_a_yes_buys_the_hut_places_it_and_checks_the_builders(tpl, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)
    s, phone, reason, path = run(tpl, tmp_path, state={"yes": 5})
    assert reason == sess.PLANNED and s.hub.holds == [] and s.hub.asks == []
    assert ("menu", "tap") in phone.trail and ("ghost", "ok") in phone.trail
    assert events(s, "hut") == ["builder 5: HUD (1, 5)"]
    assert "yes" not in json.loads(path.read_text())


def test_a_hut_row_that_opens_anything_else_holds(tpl, tmp_path):  # noqa: F811
    s, phone, reason, _ = run(tpl, tmp_path, state={"yes": 5}, screens={"offer": ["confirm_okay", "confirm_cancel"]},
                              edges={("menu", "tap"): "offer"})
    assert reason == sess.HOLD and s.hub.holds == ["unknown"]
    assert ("offer", "okay") not in phone.trail


def test_not_now_waits_a_week_and_an_unanswered_question_three_days(tpl, tmp_path):  # noqa: F811
    now = Clock()()
    s, _, _, _ = run(tpl, tmp_path, state={"no": {"builder": 5, "ts": now - 86400}})
    assert s.hub.asks == []
    s, _, _, _ = run(tpl, tmp_path, state={"no": {"builder": 5, "ts": now - 8 * 86400}})
    assert len(s.hub.asks) == 1
    s, _, _, _ = run(tpl, tmp_path, state={"asked": {"builder": 5, "ask": "x", "ts": now - 86400}})
    assert s.hub.asks == []


def test_the_answer_lands_in_the_state_file(tmp_path):
    path = tmp_path / "huts.json"
    path.write_text(json.dumps({"asked": {"builder": 5, "ask": "farmer-hut-1", "ts": 0}}))
    q = Question(path, HUT)
    assert not q.answer("farmer-hut-other", True)
    assert q.answer("farmer-hut-1", True) and json.loads(path.read_text()) == {"yes": 5}
    path.write_text(json.dumps({"asked": {"builder": 5, "ask": "farmer-hut-2", "ts": 0}}))
    hub = Hub(Config(data_dir=tmp_path), lambda t, m: None, clock=lambda: 100.0)
    assert hub.answer({"event": "answered", "id": "farmer-hut-2", "option": 1}) == "noted"
    assert json.loads(path.read_text()) == {"no": {"builder": 5, "ts": 100.0}}


def test_buy_hut_needs_the_gems_flag_and_the_hut_row(tpl):  # noqa: F811
    m = classify(frame(MENU), tpl)
    c = m.hits["new_builders_hut"].box.center
    at = (c[0], c[1] + NEW_NAME_DY // 2)
    target(m, "buy_hut", at=at, gems=True)
    for kw in ({"at": at, "spend": True}, {"at": (c[0], c[1] + 200), "gems": True}, {"gems": True}):
        with pytest.raises(Forbidden):
            target(m, "buy_hut", **kw)
    with pytest.raises(Forbidden):
        target(classify(frame(["builder_title", "builder_close"]), tpl), "buy_hut", at=at, gems=True)
    assert MARKS["new_builders_hut"]   # still never a "New" tap
