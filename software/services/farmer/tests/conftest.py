"""Fixtures shared by the farmer's tests."""

import pytest
from synth import frame, memo

from buddy_farmer.layout import MARKS
from buddy_farmer.builder import fits as REAL_FITS
from buddy_farmer.templates import Templates


@pytest.fixture(scope="session")
def tpl(tmp_path_factory):
    """Every mark's template, cut from a synthetic frame. Built once per run (per xdist worker): ~1.2 s, and no
    test changes it."""
    t = Templates(tmp_path_factory.mktemp("tpl"))
    for name in MARKS:   # one frame per mark: some share a place (End Battle / Surrender)
        t.cut(name, frame([name]))
    match, find_all = t.match, t.find_all

    def memo_match(name, img):   # a synthetic frame's matches once (`synth.memo`): the same screen is looked at often
        m = memo(img)
        if m is None:
            return match(name, img)
        if ("match", name) not in m:
            m[("match", name)] = match(name, img)
        return m[("match", name)]

    def memo_find_all(name, img, limit=40):
        m = memo(img)
        if m is None:
            return find_all(name, img, limit)
        if ("all", name, limit) not in m:
            m[("all", name, limit)] = find_all(name, img, limit)
        return list(m[("all", name, limit)])
    t.match, t.find_all = memo_match, memo_find_all
    return t


class WindowTime:
    """The upgrade window's time as the tests' windows show it: the texts given, in order, then unread."""

    def __init__(self, texts=()):
        self.texts = list(texts)

    def read(self, frame, box):
        return self.texts.pop(0) if self.texts else None


@pytest.fixture(autouse=True)
def window_time(monkeypatch):
    """Fake readers have no glyph dir: the window's time reads "1M" and fits any step, unless a test sets texts
    (then unread once they run out) and puts `builder.fits` back (`real_fits`)."""
    t = WindowTime(["1M"] * 1000)
    monkeypatch.setattr("buddy_farmer.builder.time_reader", lambda s: t)
    monkeypatch.setattr("buddy_farmer.builder.fits", lambda seconds, step, sale, pace=1.0: True)
    return t


@pytest.fixture
def real_fits(monkeypatch, window_time):
    monkeypatch.setattr("buddy_farmer.builder.fits", REAL_FITS)
    window_time.texts = []
    return window_time
