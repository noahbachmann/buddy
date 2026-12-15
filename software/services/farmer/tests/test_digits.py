import os
from pathlib import Path

import cv2
import pytest
from synth import draw_number, frame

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
    img = frame(numbers={"gold": "9876543", "dark": "10520", "elixir": "1/4"}).copy()
    assert r.read_int(img, NUMBERS["gold"]) == 9876543
    assert r.read_int(img, NUMBERS["dark"]) == 10520
    assert r.read_ratio(img, NUMBERS["elixir"]) == (1, 4)
    assert r.read_int(img, NUMBERS["elixir"]) is None and r.read_ratio(img, NUMBERS["gold"]) is None


def test_a_hud_number_that_stops_short_of_its_icon_lost_its_end(tmp_path):
    # 12-08: our 1,7xx,xxx gold read "1" twice (the rest lost), no raid for 6 min under the 30k floor
    r = learned(tmp_path)
    img = frame(numbers={"gold": "9876543"}).copy()
    assert r.read_int(img, NUMBERS["gold"], right=True) == 9876543
    img = frame().copy()
    draw_number(img, NUMBERS["gold"], "1")   # at the box's left, the rest gone
    assert r.read_int(img, NUMBERS["gold"]) == 1 and r.read_int(img, NUMBERS["gold"], right=True) is None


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


def test_touching_digits_are_cut_apart(tmp_path):
    from buddy_farmer.digits import components
    r = learned(tmp_path)
    img = frame(numbers={"gold": "2402"}, advance=9).copy()
    region = NUMBERS["gold"].crop(img)   # a view: drawn into img
    blobs = components(region)
    for a, b in zip(blobs, blobs[1:]):   # the game's "02": neighbours joined by a pixel or two, one blob
        region[a[1] + 7:a[1] + 8, a[0] + a[2] - 1:b[0] + 1] = 255
    import cv2
    n = cv2.connectedComponents((region.min(axis=2) > 170).astype("uint8"), connectivity=8)[0] - 1
    assert n == 1 and len(components(region)) == 4
    assert r.read_int(img, NUMBERS["gold"]) == 2402


YELLOW = (40, 230, 250)   # BGR: the 2x offers' digits


def yellow_offer(text: str, cupcake: bool = True, snow_at: int | None = None):
    """The loot_gold box as on a 2x offer: yellow digits by threes, the cupcake right of them spanning the box."""
    from synth import draw_number
    img = frame().copy()
    box = NUMBERS["loot_gold"]
    draw_number(img, box, text, advance=11, colour=YELLOW, space=6)
    x, y, w, h = box.scaled(img.shape[1])
    end = x + 3 + 11 * len(text.replace(" ", "")) + 6 * text.count(" ")
    if cupcake:
        img[y:y + h, end + 4:end + 18] = (230, 240, 245)          # cream: top to bottom of the box
        cv2.putText(img, "2", (end + 26, y + h - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, YELLOW, 2, cv2.LINE_8)
    if snow_at is not None:                                          # snow through the band, in a gap
        img[y + 7:y + h - 5, x + snow_at:x + snow_at + 2] = 255
    return img


def test_a_yellow_2x_offer_reads_only_as_coloured(tmp_path):
    r = learned(tmp_path)
    img = yellow_offer("646 630")
    assert r.read_int(img, NUMBERS["loot_gold"]) is None              # white text only: nothing
    assert r.read_int(img, NUMBERS["loot_gold"], coloured=True) == 646630
    assert r.read_int(yellow_offer("1 367 362"), NUMBERS["loot_gold"], coloured=True) == 1367362
    assert r.read_int(yellow_offer("516"), NUMBERS["loot_gold"], coloured=True) == 516   # not 5162: "2x"


def test_a_coloured_number_must_be_grouped_by_threes(tmp_path):
    from buddy_farmer.digits import _grouped
    blob = lambda x: (x, 0, 8, 10, None)
    assert _grouped([blob(0), blob(10), blob(20), blob(34), blob(44), blob(54)])      # 646 630
    assert _grouped([blob(0), blob(14), blob(24), blob(34)])                          # 5 004
    assert not _grouped([blob(0), blob(10), blob(20), blob(34), blob(44)])            # 878 03: last one lost
    assert not _grouped([blob(i * 10) for i in range(7)])                             # 2551602: snow in the gap
    r = learned(tmp_path)
    assert r.read_int(yellow_offer("255 602"), NUMBERS["loot_gold"], coloured=True) == 255602
    assert r.read_int(yellow_offer("255 602", snow_at=3 + 33 + 2), NUMBERS["loot_gold"], coloured=True) is None


def test_an_amount_is_the_digits_before_the_x(tmp_path):
    # Storage Full: "150000x Elixir"; what follows the x is never read
    r = learned(tmp_path)
    r.learn(frame(numbers={"elixir": "8x"}), NUMBERS["elixir"], "8x")
    assert r.read_amount(frame(numbers={"gold": "2500xA"}), NUMBERS["gold"]) == 2500
    assert r.read_amount(frame(numbers={"gold": "2500"}), NUMBERS["gold"]) is None    # no x: not an amount
    assert r.read_amount(frame(numbers={"gold": "x25"}), NUMBERS["gold"]) is None     # nothing before it
    assert r.read_amount(frame(numbers={"gold": "2A5x"}), NUMBERS["gold"]) is None    # unreadable before it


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


@pytest.mark.skipif(not (DATA / "fixtures/storage-full.png").exists(), reason="no host fixtures")
@pytest.mark.parametrize("name,resource,amount", [("storage-full", "elixir", 150000),
                                                  ("storage-full-dim", "dark", 2500)])
def test_storage_full_names_its_reward(name, resource, amount):
    from buddy_farmer import colours
    from buddy_farmer.layout import FULL_AMOUNT, FULL_ICON
    img = cv2.imread(str(DATA / f"fixtures/{name}.png"))
    assert Reader(DATA / "templates/glyphs").read_amount(img, FULL_AMOUNT) == amount
    assert colours.reward(img, FULL_ICON) == resource


@pytest.mark.parametrize("text, secs", [("12H", 43200), ("1d", 86400), ("1D4H", 100800), ("15MM", 900),
                                        ("1H30MM", 5400), ("30S", 30), ("2H", 7200)])
def test_the_upgrade_window_s_time_in_seconds(text, secs):
    from buddy_farmer.digits import duration
    assert duration(text) == secs


@pytest.mark.parametrize("text", [None, "", "None", "12", "H", "1H2D"])
def test_anything_else_is_no_time(text):
    from buddy_farmer.digits import duration
    assert duration(text) is None


def test_own_glyphs_first_the_fallback_s_only_for_the_rest(tmp_path):
    hud, own = tmp_path / "glyphs", tmp_path / "glyphs-time"
    Reader(hud).learn(frame(numbers={"gold": "1234567"}), NUMBERS["gold"], "1234567")
    Reader(own, fallback=hud).learn(frame(numbers={"window_time": "12H"}), NUMBERS["window_time"], "12H")
    r = Reader(own, fallback=hud)
    assert {g.char for g in r.glyphs if g.char in "12"} and not list(own.glob("3_*.png"))
    assert r.read(frame(numbers={"window_time": "13H"}), NUMBERS["window_time"]) == "13H"   # 3: the HUD's
    assert {g.char for g in Reader(hud).glyphs} == set("1234567")   # the HUD's set untouched


def test_a_struck_price_is_a_sale():
    from buddy_farmer import colours
    from buddy_farmer.layout import SALE_STRIKE
    img = frame().copy()
    assert not colours.struck(img, SALE_STRIKE)
    x, y, w, h = SALE_STRIKE.scaled(img.shape[1])
    cv2.line(img, (x + 10, y + h // 2), (x + w - 15, y + h // 2), (40, 40, 230), 2)   # BGR red
    assert colours.struck(img, SALE_STRIKE)
