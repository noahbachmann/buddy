import json
from types import SimpleNamespace

from test_gamedata import gd  # noqa: F401  (fixture: the synthetic game data)

from buddy_farmer.config import Config
from buddy_farmer.hub import Hub
from buddy_farmer.planner import Plan, Step
from buddy_farmer.questions import TOWN_HALL, Question
from buddy_farmer.upgrades import UpgradeConfig, Upgrades

DAY = 86400


def test_a_question_waits_after_not_now_and_while_unanswered(tmp_path):
    q = Question.of(tmp_path, TOWN_HALL)
    assert q.may_ask(9, 0) and q.yes() == 0
    q.asked(9, "farmer-th-1", 0)
    assert not q.may_ask(9, DAY) and q.may_ask(9, 4 * DAY)
    assert q.answer("farmer-th-1", False, 10)
    assert not q.may_ask(9, 6 * DAY) and q.may_ask(9, 8 * DAY)
    q.asked(9, "farmer-th-2", 8 * DAY)
    assert not q.answer("farmer-th-other", True)
    assert q.answer("farmer-th-2", True) and q.yes() == 9
    assert not q.may_ask(9, 9 * DAY) and q.may_ask(10, 9 * DAY)
    q.used()
    assert q.yes() == 0


def test_the_hub_stores_dev_s_answer(tmp_path):
    sent = []
    hub = Hub(Config(data_dir=tmp_path), lambda t, m: sent.append(m), clock=lambda: 100.0)
    ask = hub.ask_th(9, 2_500_000, "gold", 2 * DAY)
    assert sent[0]["options"] == ["Upgrade", "Not now"] and "Town Hall 9 (2,500,000 gold, 2.0 days" in sent[0]["text"]
    Question.of(tmp_path, TOWN_HALL).asked(9, ask, 100.0)
    assert hub.answer({"event": "answered", "id": ask, "option": 0}) == "noted"
    assert json.loads((tmp_path / "townhall.json").read_text()) == {"yes": 9}


class AskHub:
    def __init__(self):
        self.asks = []

    def ask_th(self, th, cost, resource, seconds):
        self.asks.append(th)
        return f"farmer-th-{th}"


def test_the_round_asks_once_and_a_yes_lets_the_plan_queue_it(tmp_path, gd):  # noqa: F811
    q = Question.of(tmp_path, TOWN_HALL)
    events = []
    s = SimpleNamespace(clock=lambda: 1000.0, hub=AskHub(), sid=1,
                        store=SimpleNamespace(add_event=lambda *a, **k: events.append(a[1:3])))
    up = Upgrades(s, UpgradeConfig(gd, tmp_path / "village.json", th_yes=3, th_question=q))
    th = gd.get("building", "Town Hall")
    up.plan = Plan(th_question=Step("builder", th, 4, 2_000_000, "gold", DAY, 3))
    up._ask_th()
    up._ask_th()   # asked: not again for three days
    assert s.hub.asks == [4] and events == [("th_asked", "Town Hall 4: 2,000,000 gold")]
    assert up.th_yes() == 3
    q.answer("farmer-th-4", True)
    assert up.th_yes() == 4
