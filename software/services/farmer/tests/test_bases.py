import json
import random

import pytest
from test_session import VILLAGE, Clock, FakeHub, FakePhone, _Reader, tpl  # noqa: F401  (fixture)

from buddy_farmer.bases import Bases, links
from buddy_farmer.human import Human
from buddy_farmer.screens import Forbidden, Kind
from buddy_farmer.session import Limits, Session
from buddy_farmer.store import Store

COPY = ["editor_title", "copy_hint"]
EDIT_LATER = ["edit_title", "edit_cancel"]           # "Finish later": a building in the tray
EDIT_SAVE = ["edit_title", "edit_cancel", "edit_save"]
EDITOR = ["editor_title", "editor_home"]


class Phone(FakePhone):
    def __init__(self, screens):
        super().__init__(screens)
        self.opened = []

    def open_link(self, url):
        self.guard()
        self.opened.append(url)
        self.on_input([(0, {})])


@pytest.fixture
def green(monkeypatch):
    monkeypatch.setattr("buddy_farmer.colours.is_green", lambda f, b: True)
    monkeypatch.setattr("buddy_farmer.colours.grass_spots", lambda f: [(600, 500), (1500, 640), (700, 800)])


def session(tpl, tmp_path, phone):  # noqa: F811
    clock = Clock()
    s = Session(phone, tpl, _Reader(phone), Human(random.Random(1)), Store(tmp_path / "f.db"), FakeHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    s.sid = s.store.start_session(clock(), clock() + 60)
    return s


def acts(s):
    return [r[0] for r in s.store.db.execute("SELECT action FROM actions")]


def test_a_layout_is_placed_saved_and_set_active(tpl, tmp_path, green):  # noqa: F811
    phone = Phone([VILLAGE, COPY, ["notice_title"], EDIT_LATER, EDIT_SAVE, EDITOR, EDITOR, VILLAGE])
    s = session(tpl, tmp_path, phone)
    b = Bases(s, tmp_path / "state.json")
    assert b.due(7) and b.apply(7)
    assert phone.opened == links(7)[:1]
    assert acts(s) == ["slot3", "okay", "piece", "save", "activate", "close"]
    st = json.loads((tmp_path / "state.json").read_text())
    assert st["th"] == 7 and st["slot"] == 3 and not b.due(7)
    assert b.due(8)


def test_the_next_layout_goes_into_the_other_slot(tpl, tmp_path, green):  # noqa: F811
    (tmp_path / "state.json").write_text(json.dumps({"th": 7, "slot": 3}))
    phone = Phone([VILLAGE, COPY, EDIT_SAVE, EDITOR, EDITOR, VILLAGE])
    s = session(tpl, tmp_path, phone)
    assert Bases(s, tmp_path / "state.json").apply(8)
    assert acts(s)[0] == "slot2"


def test_buildings_that_never_fit_discard_the_edit(tpl, tmp_path, green):  # noqa: F811
    phone = Phone([VILLAGE, COPY, EDIT_LATER, EDIT_LATER, EDIT_LATER, ["discard_title"], EDITOR, VILLAGE])   # 2 spots tried
    s = session(tpl, tmp_path, phone)
    b = Bases(s, tmp_path / "state.json")
    assert not b.apply(7)
    a = acts(s)
    assert "save" not in a and "activate" not in a and a[-3:] == ["cancel", "okay", "close"]
    assert not (tmp_path / "state.json").exists()
    assert not b.due(7)   # one link for TH7, tried this session


def test_a_piece_moves_only_in_edit_mode_onto_the_playfield(tpl, tmp_path):  # noqa: F811
    from synth import frame
    from buddy_farmer.screens import classify
    s = session(tpl, tmp_path, Phone([EDIT_LATER]))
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
