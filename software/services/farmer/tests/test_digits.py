import os
from pathlib import Path

import pytest
from synth import frame

from buddy_farmer.digits import Reader
from buddy_farmer.layout import NUMBERS


def learned(tmp_path) -> Reader:
    r = Reader(tmp_path)
    r.learn(frame(numbers={"gold": "1234567"}), NUMBERS["gold"], "1 234 567")
    r.learn(frame(numbers={"elixir": "8901"}), NUMBERS["elixir"], "8901")
    r.learn(frame(numbers={"gold": "3/5"}), NUMBERS["gold"], "3/5")   # the real builders box is narrower
    return r


def test_reads_numbers_in_the_learned_font(tmp_path):
    r = learned(tmp_path)
    img = frame(numbers={"gold": "9876543", "dark": "10520", "elixir": "1/4"})
    assert r.read_int(img, NUMBERS["gold"]) == 9876543
    assert r.read_int(img, NUMBERS["dark"]) == 10520
    assert r.read_ratio(img, NUMBERS["elixir"]) == (1, 4)
    assert r.read_int(img, NUMBERS["elixir"]) is None and r.read_ratio(img, NUMBERS["gold"]) is None


def test_glyphs_survive_a_reload_and_aren_t_saved_twice(tmp_path):
    r = learned(tmp_path)
    n = len(list(tmp_path.glob("*.png")))
    assert len(Reader(tmp_path).glyphs) == n
    assert r.learn(frame(numbers={"gold": "1234567"}), NUMBERS["gold"], "1234567") == 0
    assert (tmp_path / "slash_0.png").exists()


def test_an_unknown_glyph_is_unreadable_not_a_guess(tmp_path):
    r = Reader(tmp_path)
    r.learn(frame(numbers={"gold": "1111"}), NUMBERS["gold"], "1111")
    assert r.read(frame(numbers={"gold": "1181"}), NUMBERS["gold"]) is None
    assert r.read(frame(), NUMBERS["gold"]) is None            # nothing there
    assert Reader(tmp_path / "none").read(frame(numbers={"gold": "1"}), NUMBERS["gold"]) is None


def test_learning_needs_one_blob_per_character(tmp_path):
    with pytest.raises(ValueError):
        Reader(tmp_path).learn(frame(numbers={"gold": "123"}), NUMBERS["gold"], "1234")


# --- real screenshots: host only (they show the player name), skipped elsewhere ---

DATA = Path(os.environ.get("BUDDY_FARMER_DATA", Path.home() / "buddy/data/farmer"))


@pytest.mark.skipif(not (DATA / "fixtures/expected.json").exists(), reason="no host fixtures")
def test_real_screenshots():
    from buddy_farmer.fixtures import check
    n, wrong = check(DATA / "fixtures", DATA / "templates")
    assert not wrong, f"{len(wrong)} of {n}:\n" + "\n".join(wrong)
