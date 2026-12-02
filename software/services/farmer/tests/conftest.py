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
