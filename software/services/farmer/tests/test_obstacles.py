import random

import pytest
from synth import frame
from test_session import VILLAGE, Clock, FakeHub, FakePhone, _Reader, tpl  # noqa: F401  (fixture)

from buddy_farmer import session as sess
from buddy_farmer.human import Human
from buddy_farmer.layout import OBSTACLES, on_playfield
from buddy_farmer.obstacles import Obstacles, candidates
from buddy_farmer.phone import Box
from buddy_farmer.screens import Forbidden, Kind, classify, target
from buddy_farmer.session import Limits, Session
from buddy_farmer.village import Village
from buddy_farmer.store import Store

BAR = VILLAGE + ["bar_remove"]


def run(tpl, tmp_path, screens, minutes=2):  # noqa: F811
    clock = Clock()
    phone = FakePhone(screens)
    s = Session(phone, tpl, _Reader(phone), Human(random.Random(1)), Store(tmp_path / "f.db"), FakeHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    s.village = Village(obstacles=Obstacles(s))
    return s, s.run(clock() + minutes * 60)


def acts(s):
    return [r for r in s.store.db.execute("SELECT kind, screen, action, x, y FROM actions").fetchall()]


def test_an_obstacle_is_tapped_removed_and_left_by_the_grass(tpl, tmp_path):  # noqa: F811
    s, reason = run(tpl, tmp_path, ["loading", VILLAGE + ["obs_bush"], VILLAGE + ["obs_bush"], BAR, VILLAGE])
    assert reason == sess.PLANNED and s.hub.holds == []
    a = acts(s)
    spot = next(r for r in a if r[2] == "spot")
    b = OBSTACLES["obs_bush"]
    assert b.x - 10 <= spot[3] <= b.x + b.w + 10 and b.y - 10 <= spot[4] <= b.y + b.h + 10
    i = a.index(spot)
    assert [r[2] for r in a[i + 1:i + 3]] == ["remove", "grass"]
    assert [r[0] for r in s.store.db.execute("SELECT kind FROM events")] == ["obstacle"]


def test_a_spot_that_opens_a_building_is_left_alone_for_the_session(tpl, tmp_path):  # noqa: F811
    s, _ = run(tpl, tmp_path, ["loading", VILLAGE + ["obs_rock"], VILLAGE + ["obs_rock"],
                               VILLAGE + ["bar_info"], VILLAGE + ["obs_rock"]], minutes=30)
    a = acts(s)
    assert [r[2] for r in a].count("spot") == 1 and "remove" not in [r[2] for r in a]
    assert len(s.village.obstacles._not) == 1


def test_obstacles_go_while_every_builder_is_busy(tpl, tmp_path):  # noqa: F811
    clock = Clock()
    phone = FakePhone(["loading", VILLAGE + ["obs_bush"], VILLAGE + ["obs_bush"], BAR, VILLAGE])
    reader = _Reader(phone)
    reader.read_ratio = lambda f, b: (0, 4)
    s = Session(phone, tpl, reader, Human(random.Random(1)), Store(tmp_path / "f.db"), FakeHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    s.village = Village(obstacles=Obstacles(s))
    s.run(clock() + 120)
    assert "remove" in [r[2] for r in acts(s)]


def test_candidates_are_one_per_obstacle_on_the_playfield_only(tpl):  # noqa: F811
    f = frame(VILLAGE + ["obs_bush", "obs_log"], at={"obs_log": Box(1300, 300, 72, 44)})
    pts = candidates(f, tpl)
    assert len(pts) == 2 and all(on_playfield(*p) for p in pts)
    hud = frame(VILLAGE + ["obs_bush"], at={"obs_bush": Box(60, 300, 64, 60)})   # under the left buttons
    assert candidates(hud, tpl) == []


def test_spot_and_remove_taps_are_guarded(tpl):  # noqa: F811
    v = classify(frame(VILLAGE), tpl)
    target(v, "spot", at=(800, 400))
    for at in ((100, 300), (2100, 500), (500, 1000), None):
        with pytest.raises(Forbidden):
            target(v, "spot", at=at)
    b = classify(frame(BAR), tpl)
    assert b.kind == Kind.OBSTACLE
    with pytest.raises(Forbidden):
        target(b, "remove")
    target(b, "remove", spend=True)


def test_graves_are_tapped_without_a_bar_and_first_in_the_session(tpl, tmp_path):  # noqa: F811
    s, _ = run(tpl, tmp_path, ["loading", VILLAGE + ["obs_grave", "bubble_gold"], VILLAGE + ["obs_grave", "bubble_gold"],
                               VILLAGE + ["bubble_gold"], VILLAGE])
    a = [r[2] for r in acts(s)]
    assert a[:3] == ["zoom_out", "spot", "collect_gold"]   # the grave before the collection
    assert s.village.obstacles._not == []
    assert [r[0] for r in s.store.db.execute("SELECT kind FROM events")] == ["graves"]
