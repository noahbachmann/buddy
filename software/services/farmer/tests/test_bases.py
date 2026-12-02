import json
import random

import pytest
from flowphone import FlowPhone
from test_session import VILLAGE, Clock, FakeHub, _Reader, tpl  # noqa: F401  (fixture)

from buddy_farmer.bases import Bases, links
from buddy_farmer.human import Human
from buddy_farmer.screens import Forbidden, Kind
from buddy_farmer.session import Limits, Session
from buddy_farmer.store import Store

COPY = ["editor_title", "copy_hint"]
EDIT_LATER = ["edit_title", "edit_cancel"]           # "Finish later": a building in the tray
EDIT_SAVE = ["edit_title", "edit_cancel", "edit_save"]
EDITOR = ["editor_title", "editor_home"]


# A copy link's way through the editor: copy dialog → slot → notice → edit mode ("Finish later" while a building is
# in the tray, "Save" once placed) → the editor → Set as active → closed.
SCREENS = {"home": VILLAGE, "copy": COPY, "notice": ["notice_title"], "later": EDIT_LATER, "save": EDIT_SAVE,
           "editor": EDITOR, "discard": ["discard_title"]}
EDGES = {("home", "link"): "copy", ("copy", "slot3"): "notice", ("copy", "slot2"): "notice",
         ("notice", "okay"): "later", ("later", "drag"): "save", ("save", "save"): "editor",
         ("editor", "close"): "home", ("later", "cancel"): "discard", ("discard", "okay"): "editor"}


def phone(tpl):  # noqa: F811
    return FlowPhone(tpl, SCREENS, dict(EDGES), "home", loading_reads=0)


@pytest.fixture
def green(monkeypatch):
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)
    monkeypatch.setattr("buddy_farmer.colours.grass_spots", lambda f, **k: [(600, 500), (1500, 640), (700, 800)])


def session(tpl, tmp_path, phone):  # noqa: F811
    clock = Clock()
    s = Session(phone, tpl, _Reader(phone), Human(random.Random(1)), Store(tmp_path / "f.db"), FakeHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    s.sid = s.store.start_session(clock(), clock() + 60)
    return s


def test_a_layout_is_placed_saved_and_set_active(tpl, tmp_path, green):  # noqa: F811
    p = phone(tpl)
    s = session(tpl, tmp_path, p)
    b = Bases(s, tmp_path / "state.json")
    assert b.due(7) and b.apply(7)
    assert p.trail == [("home", "link"), ("copy", "slot3"), ("notice", "okay"), ("later", "drag"), ("save", "save"),
                       ("editor", "activate"), ("editor", "close")]
    st = json.loads((tmp_path / "state.json").read_text())
    assert st["th"] == 7 and st["slot"] == 3 and not b.due(7)
    assert b.due(8)


def test_the_next_layout_goes_into_the_other_slot(tpl, tmp_path, green):  # noqa: F811
    (tmp_path / "state.json").write_text(json.dumps({"th": 7, "slot": 3}))
    p = phone(tpl)
    s = session(tpl, tmp_path, p)
    assert Bases(s, tmp_path / "state.json").apply(8)
    assert p.trail[1] == ("copy", "slot2")


def test_buildings_that_never_fit_discard_the_edit(tpl, tmp_path, green):  # noqa: F811
    p = phone(tpl)
    del p.edges[("later", "drag")]   # the held building never fits
    s = session(tpl, tmp_path, p)
    b = Bases(s, tmp_path / "state.json")
    assert not b.apply(7)
    assert p.trail.count(("later", "drag")) == 3                    # every grass spot tried
    assert p.trail[-3:] == [("later", "cancel"), ("discard", "okay"), ("editor", "close")]
    assert not (tmp_path / "state.json").exists()
    assert not b.due(7)   # one link for TH7, tried this session


def test_a_piece_moves_only_in_edit_mode_onto_the_playfield(tpl, tmp_path):  # noqa: F811
    from synth import frame
    from buddy_farmer.screens import classify
    s = session(tpl, tmp_path, phone(tpl))
    e = classify(frame(EDIT_LATER), tpl)
    assert e.kind == Kind.EDIT_MODE
    for frm, to in (((230, 960), (2000, 200)), ((230, 960), (100, 500)), ((1000, 1000), (600, 500))):
        with pytest.raises(Forbidden):
            s.move_piece(e, frm, to)
    with pytest.raises(Forbidden):
        s.move_piece(classify(frame(VILLAGE), tpl), (230, 960), (600, 500))


def test_every_link_is_a_home_village_layout_of_its_th():
    data = json.loads(links.__defaults__[0].read_text())
    for th, ls in data.items():
        if th.startswith("_"):
            continue
        for u in ls:
            assert u.startswith("https://link.clashofclans.com/") and f"id=TH{th}%3AHV%3A" in u


def test_pieces_placed_after_the_layout_make_it_due_again(tpl, tmp_path, green):  # noqa: F811
    p = phone(tpl)
    s = session(tpl, tmp_path, p)
    b = Bases(s, tmp_path / "state.json")
    assert b.apply(8) and not b.due(8)
    s.clock.t += 60
    s.store.add_event(s.sid, "new", "1 new pieces placed", ts=s.clock())
    assert b.due(8)
    assert b.apply(8)
    assert p.trail.count(("home", "link")) == 2 and p.trail[-6] == ("copy", "slot2")   # the other slot again
    assert not b.due(8)


def test_a_tray_card_is_let_go_off_the_spot_and_a_held_piece_grabbed_on_it(tpl, tmp_path, green,  # noqa: F811
                                                                             monkeypatch):
    # 12-02: a card lands up and right of the finger; a red piece is grabbed where it sits
    from buddy_farmer.bases import DROP_OFFSET
    monkeypatch.setattr("buddy_farmer.bases._green", lambda *a: False)   # every drop red
    p = phone(tpl)
    s = session(tpl, tmp_path, p)
    drags = []
    s.move_piece = lambda e, frm, to: drags.append((frm, to))
    Bases(s, tmp_path / "state.json").apply(7)
    (f0, t0), (f1, t1) = drags[:2]
    assert t0 == (600 - DROP_OFFSET[0], 500 - DROP_OFFSET[1])   # the first grass spot, the finger off it
    assert f1 == (600, 500) and t1 == (1500, 640)                # the piece from its spot to the next, 1:1
