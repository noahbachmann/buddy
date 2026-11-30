import json
import random

import cv2
import numpy as np
from synth import frame
from test_session import VILLAGE, Clock, FakeHub, FakePhone, _Reader, tpl  # noqa: F401  (fixture)

from buddy_farmer.bases import Bases, links, tray_cards
from buddy_farmer.human import Human
from buddy_farmer.layout import TRAY
from buddy_farmer.session import Limits, Session
from buddy_farmer.store import Store

COPY = ["editor_title", "copy_hint"]
EDIT = ["edit_title", "edit_cancel"]


def with_tray(img):
    x, y, w, h = TRAY.scaled(img.shape[1])
    blue = np.zeros((1, 1, 3), np.uint8)
    blue[0, 0] = cv2.cvtColor(np.uint8([[[105, 200, 220]]]), cv2.COLOR_HSV2BGR)[0, 0]
    img[y:y + h // 2 * 2, x:x + w // 2] = blue[0, 0]   # cards over half the tray
    return img


class Phone(FakePhone):
    def __init__(self, screens, tray=False):
        super().__init__(screens)
        self.tray, self.opened = tray, []

    def open_link(self, url):
        self.guard()
        self.opened.append(url)
        self.on_input([(0, {})])

    def frame(self, fresh_after=None):
        f = super().frame(fresh_after)
        return with_tray(f) if self.tray and self.current() == EDIT else f


def session(tpl, tmp_path, phone):  # noqa: F811
    clock = Clock()
    s = Session(phone, tpl, _Reader(phone), Human(random.Random(1)), Store(tmp_path / "f.db"), FakeHub(), Limits(),
                tmp_path / "unknown", clock=clock, sleep=clock.sleep, log=lambda m: None)
    s.sid = s.store.start_session(clock(), clock() + 60)
    return s


def test_a_layout_that_fits_stays_in_edit_mode(tpl, tmp_path):  # noqa: F811
    phone = Phone([VILLAGE, COPY, ["notice_title"], EDIT])
    s = session(tpl, tmp_path, phone)
    assert Bases(s).trial(7) is True
    assert phone.opened == links(7)[:1]


def test_pieces_left_in_the_tray_discard_the_edit(tpl, tmp_path):  # noqa: F811
    phone = Phone([VILLAGE, COPY, EDIT, ["discard_title"], ["editor_title", "editor_home"], VILLAGE], tray=True)
    s = session(tpl, tmp_path, phone)
    b = Bases(s)
    assert b.trial(7) is False
    acts = [r[0] for r in s.store.db.execute("SELECT action FROM actions")]
    assert acts == ["slot3", "cancel", "okay", "close"]
    assert b.trial(7) is None   # one link for TH7: none left this session


def test_tray_cards_by_colour():
    img = frame(EDIT)
    assert not tray_cards(img) and tray_cards(with_tray(img.copy()))


def test_every_link_is_a_home_village_layout_of_its_th():
    data = json.loads(links.__defaults__[0].read_text())
    for th, ls in data.items():
        if th.startswith("_"):
            continue
        for u in ls:
            assert u.startswith("https://link.clashofclans.com/") and f"id=TH{th}%3AHV%3A" in u
