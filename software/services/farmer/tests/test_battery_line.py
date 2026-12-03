from buddy_farmer.main import battery_line


def test_the_day_line_counts_readings_near_and_at_the_pause():
    rows = [(0, 1, 80, t, 1) for t in (30.0, 38.5, 39.0, 40.2, 41.0)]
    assert battery_line(rows, 41) == ("  battery: 5 readings, median 39.0 °C, max 41.0 °C; "
                                      "≥ 39 °C 3×, ≥ 41 °C (pause) 1×")
    assert battery_line([], 41) is None
