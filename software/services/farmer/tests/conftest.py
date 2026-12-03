"""Fixtures shared by the farmer's tests."""

import pytest
from synth import frame

from buddy_farmer.layout import MARKS
from buddy_farmer.templates import Templates


@pytest.fixture(scope="session")
def tpl(tmp_path_factory):
    """Every mark's template, cut from a synthetic frame. Built once per run (per xdist worker): ~1.2 s, and no
    test changes it."""
    t = Templates(tmp_path_factory.mktemp("tpl"))
    for name in MARKS:   # one frame per mark: some share a place (End Battle / Surrender)
        t.cut(name, frame([name]))
    return t


class WindowTime:
    """The upgrade window's time as the tests' windows show it: the texts given, in order, then unread."""

    def __init__(self, texts=()):
        self.texts = list(texts)

    def read(self, frame, box):
        return self.texts.pop(0) if self.texts else None


@pytest.fixture(autouse=True)
def window_time(monkeypatch):
    """Fake readers have no glyph dir: the window's time reads as unread unless a test sets texts."""
    t = WindowTime()
    monkeypatch.setattr("buddy_farmer.builder.time_reader", lambda s: t)
    return t
