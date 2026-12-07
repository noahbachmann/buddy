from types import SimpleNamespace

from buddy_farmer.builder import in_village
from buddy_farmer.screens import Kind


class Fake:
    """A session whose screens come in the order given; back() and reopen() recorded."""

    def __init__(self, *kinds):
        self.kinds, self.did, self.sid = list(kinds), [], 1
        self.store = SimpleNamespace(add_event=lambda sid, kind, detail, ts: self.did.append((kind, detail)))

    def look(self):
        return SimpleNamespace(kind=self.kinds.pop(0) if len(self.kinds) > 1 else self.kinds[0])

    def back(self, screen):
        self.did.append("back")

    def reopen(self):
        self.did.append("reopen")

    def clock(self):
        return 0.0


def test_the_village_as_it_is():
    s = Fake(Kind.VILLAGE)
    assert in_village(s).kind == Kind.VILLAGE and s.did == []


def test_out_of_a_bar_by_back():
    s = Fake(Kind.BUILDING, Kind.VILLAGE)
    assert in_village(s).kind == Kind.VILLAGE and s.did == ["back"]


def test_a_bar_that_outlives_back_reopens_the_game():
    # 12-07: the Laboratory left selected in a row's zoomed view, three grass taps hit other pieces
    s = Fake(Kind.BUILDING, Kind.BUILDING, Kind.VILLAGE)
    assert in_village(s).kind == Kind.VILLAGE
    assert s.did == ["back", ("reopen", "not in the village: building"), "reopen"]


def test_nothing_reached_is_none():
    assert in_village(Fake(Kind.PLACE)) is None
