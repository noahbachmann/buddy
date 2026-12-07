from buddy_farmer.builder import fits
from buddy_farmer.gamedata import Item
from buddy_farmer.pace import Pace
from buddy_farmer.planner import Step


def test_the_pace_is_kept_and_a_misread_is_not_one(tmp_path):
    f = tmp_path / "pace.json"
    p = Pace(f)
    assert p.of("builder") == 1.0                      # nothing learned: the data's times
    assert p.learn("builder", 43_200, 86_400) and not p.learn("builder", 43_200, 86_400)
    assert not p.learn("lab", 60, 86_400)              # 0.0007: a misread
    assert Pace(f).of("builder") == 0.5 and Pace(f).of("lab") == 1.0
    f.write_text("not json")
    assert Pace(f).of("builder") == 1.0


def test_fits_scales_the_data_by_the_pace_and_a_sale_may_halve_it_again():
    step = Step("builder", Item("building", "Laboratory", 1000007, []), 7, 800_000, "elixir", 86_400, 1)
    assert not fits(43_200, step, False) and fits(43_200, step, False, pace=0.5)
    assert fits(21_600, step, True, pace=0.5) and fits(43_200, step, True, pace=0.5)
    assert not fits(10_800, step, True, pace=0.5)
