import random

import pytest
from synth import frame
from test_session import VILLAGE, Clock, FakeHub, FakePhone, _Reader

from buddy_farmer import session as sess
from buddy_farmer.human import Human
from buddy_farmer.layout import OBSTACLES, on_playfield
from buddy_farmer.obstacles import PAN, Obstacles, candidates, export_left
from buddy_farmer.phone import Box
from buddy_farmer.screens import Forbidden, Kind, classify, target
from buddy_farmer.session import Limits, Session
from buddy_farmer.village import Village
from buddy_farmer.store import Store

ENDED = (sess.PLANNED, sess.DONE)   # a flow then its end: the time ran out, or nothing was left (#136)

BAR = VILLAGE + ["bar_remove"]


def run(tpl, tmp_path, screens, minutes=2):
    clock = Clock()
    phone = FakePhone(screens)
    s = Session(phone, tpl, _Reader(phone), Human(random.Random(1)), Store(tmp_path / "f.db"), FakeHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    s.village = Village(obstacles=Obstacles(s))
    return s, s.run(clock() + minutes * 60)


def acts(s):
    return [r for r in s.store.db.execute("SELECT kind, screen, action, x, y FROM actions").fetchall()]


def test_an_obstacle_is_tapped_removed_and_left_by_the_grass(tpl, tmp_path):
    s, reason = run(tpl, tmp_path, ["loading", VILLAGE + ["obs_bush"], VILLAGE + ["obs_bush"], BAR, VILLAGE])
    assert reason in ENDED and s.hub.holds == []
    a = acts(s)
    spot = next(r for r in a if r[2] == "spot")
    b = OBSTACLES["obs_bush"]
    assert b.x - 10 <= spot[3] <= b.x + b.w + 10 and b.y - 10 <= spot[4] <= b.y + b.h + 10
    i = a.index(spot)
    assert [r[2] for r in a[i + 1:i + 3]] == ["remove", "grass"]
    assert [r[0] for r in s.store.db.execute("SELECT kind FROM events")] == ["obstacle"]


def test_a_spot_that_opens_a_building_is_left_alone_for_the_session(tpl, tmp_path):
    s, _ = run(tpl, tmp_path, ["loading", VILLAGE + ["obs_rock"], VILLAGE + ["obs_rock"],
                               VILLAGE + ["bar_info"], VILLAGE + ["obs_rock"]], minutes=30)
    a = acts(s)
    assert [r[2] for r in a].count("spot") == 1 and "remove" not in [r[2] for r in a]
    assert [len(v) for v in s.village.obstacles._not.values()] == [1]


def test_obstacles_go_while_every_builder_is_busy(tpl, tmp_path):
    clock = Clock()
    phone = FakePhone(["loading", VILLAGE + ["obs_bush"], VILLAGE + ["obs_bush"], BAR, VILLAGE])
    reader = _Reader(phone)
    reader.read_ratio = lambda f, b: (0, 4)
    s = Session(phone, tpl, reader, Human(random.Random(1)), Store(tmp_path / "f.db"), FakeHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    s.village = Village(obstacles=Obstacles(s))
    s.run(clock() + 120)
    assert "remove" in [r[2] for r in acts(s)]


def test_candidates_are_one_per_obstacle_on_the_playfield_only(tpl):
    f = frame(VILLAGE + ["obs_bush", "obs_log"], at={"obs_log": Box(1300, 300, 72, 44)})
    pts = candidates(f, tpl)
    assert len(pts) == 2 and all(on_playfield(*p) for p in pts)
    hud = frame(VILLAGE + ["obs_bush"], at={"obs_bush": Box(60, 300, 64, 60)})   # under the left buttons
    assert candidates(hud, tpl) == []


def test_spot_and_remove_taps_are_guarded(tpl):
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


def test_graves_are_tapped_without_a_bar_and_first_in_the_session(tpl, tmp_path):
    s, _ = run(tpl, tmp_path, ["loading", VILLAGE + ["obs_grave", "bubble_gold"], VILLAGE + ["obs_grave", "bubble_gold"],
                               VILLAGE + ["bubble_gold"], VILLAGE])
    a = [r[2] for r in acts(s)]
    assert a[:3] == ["zoom_out", "spot", "collect_gold"]   # the grave before the collection
    assert s.village.obstacles._not == {}
    assert [r[0] for r in s.store.db.execute("SELECT kind FROM events")] == ["graves"]


def edge_run(tpl, tmp_path, screens, left):
    """A session whose pans are recorded (each one input on the scripted phone)."""
    clock = Clock()
    phone = FakePhone(screens)
    s = Session(phone, tpl, _Reader(phone), Human(random.Random(1)), Store(tmp_path / "f.db"), FakeHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    pans = []

    def pan_by(v, dy, clip=False):
        pans.append(dy)
        phone.on_input(None)
        return dy
    s.pan_by = pan_by
    s.village = Village(obstacles=Obstacles(s, left=lambda: left))
    s.run(clock() + 120)
    return s, pans


def test_obstacles_the_start_view_misses_are_looked_for_at_the_top_and_bottom(tpl, tmp_path):
    s, pans = edge_run(tpl, tmp_path, ["loading", VILLAGE, VILLAGE, VILLAGE + ["obs_xmas"], BAR, BAR, VILLAGE,
                                       VILLAGE, VILLAGE, VILLAGE], left=3)
    assert pans == [PAN, -PAN, -PAN, PAN]   # top, past the start view to the bottom, back
    assert "remove" in [r[2] for r in acts(s)]
    ev = [r[0] for r in s.store.db.execute("SELECT detail FROM events WHERE kind = 'obstacle'")]
    assert len(ev) == 1 and ev[0].endswith(f"(pan {PAN})")


def test_no_pans_while_the_start_view_shows_every_obstacle_or_the_count_is_unknown(tpl, tmp_path):
    for left in (1, None):
        _, pans = edge_run(tpl, tmp_path / str(left), ["loading", VILLAGE + ["obs_bush"], VILLAGE + ["obs_bush"], BAR,
                                                       VILLAGE], left=left)
        assert pans == []


def test_open_grass_closes_a_bar_on_the_playfield_only(tpl):
    b = classify(frame(BAR), tpl)
    target(b, "open_grass", at=(800, 400))
    for at in ((100, 300), None):
        with pytest.raises(Forbidden):
            target(b, "open_grass", at=at)
    target(classify(frame(VILLAGE), tpl), "open_grass", at=(800, 400))   # Remove's Cancel reads as the village


def test_export_left_counts_the_home_villages_obstacles(tmp_path):
    f = tmp_path / "village.json"
    assert export_left(f) is None
    f.write_text('{"obstacles": [{"data": 8000000, "cnt": 2}, {"data": 8000140, "cnt": 3}], '
                 '"obstacles2": [{"data": 8000041, "cnt": 12}]}')
    assert export_left(f) == 5
    f.write_text('{"buildings": []}')
    assert export_left(f) is None


def test_export_left_less_those_removed_since(tmp_path):
    # Dev 12-18: the export only every few days; the bot's removals since count against it
    f = tmp_path / "village.json"
    f.write_text('{"timestamp": 1000, "obstacles": [{"data": 8000000, "cnt": 3}]}')
    store = Store(tmp_path / "f.db")
    store.add_event(1, "obstacle", "removed at 1,2", ts=900)          # before the export: in its count
    store.add_event(1, "obstacle", "removed at 3,4 (pan 600)", ts=1100)
    store.add_event(1, "obstacle", "not removed: a building", ts=1200)
    assert export_left(f, store) == 2


def test_pan_by_clips_a_drag_to_the_grass_it_has(tpl, tmp_path, monkeypatch):
    clock = Clock()
    phone = FakePhone([VILLAGE])
    s = Session(phone, tpl, _Reader(phone), Human(random.Random(1)), Store(tmp_path / "f.db"), FakeHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    v = s.look()
    monkeypatch.setattr(sess.colours, "grass_spots", lambda f, ring=None: [(800, 300), (900, 500)])
    drags = []
    monkeypatch.setattr(s, "pan", lambda screen, frm, to: drags.append((frm, to)))
    assert s.pan_by(v, -600) == 0 and drags == []           # no grass low enough for the whole drag
    assert s.pan_by(v, -600, clip=True) == -480             # from the lowest grass to the playfield's top
    assert drags == [((900, 500), (900, 20))]
    monkeypatch.setattr(sess.colours, "grass_spots", lambda f, ring=None: [(800, 100)])
    assert s.pan_by(v, -600, clip=True) == 0                # under MIN_PAN: not worth it
