from test_session import VILLAGE, Clock, FakePhone, run, tpl  # noqa: F401  (fixture)

from buddy_farmer.gems import summarize
from buddy_farmer.store import Store

DAY = 86400.0


def test_the_ledger_stores_changes_only_with_their_source(tmp_path):
    clock = Clock()
    st = Store(tmp_path / "f.db")
    from buddy_farmer.session import Session   # the ledger alone, no phone
    sess = Session.__new__(Session)
    sess.store, sess.sid, sess.clock, sess._gem_sources = st, 1, clock, {}
    sess._ledger(300)
    sess._ledger(300)
    sess.note_gems("obstacle")
    sess.note_gems("obstacle")
    sess._ledger(303)
    sess._ledger(303)
    clock.sleep(300)
    sess._ledger(328)   # a Gem Box's 25: a reading later, still the obstacle's
    clock.sleep(400)
    sess._ledger(335)
    assert [r[1:] for r in st.gems()] == [(300, None, "unknown"), (303, 3, "obstacle"), (328, 25, "obstacle"),
                                          (335, 7, "unknown")]
    assert st.last_gems() == 335


def test_a_session_puts_its_gem_reading_into_the_ledger(tpl, tmp_path):  # noqa: F811
    s, _, _, _ = run(tpl, tmp_path, FakePhone(["loading", VILLAGE]))
    assert [r[1:] for r in s.store.gems()] == [(1000, None, "unknown")]


def test_summary_rate_sources_and_the_next_hut():
    now = 10 * DAY
    rows = [(0, 300, None, "unknown"), (DAY, 312, 12, "obstacle"), (2 * DAY, 320, 8, "obstacle+season"),
            (3 * DAY, 340, 20, "unknown")]
    s = summarize(rows, now, 0, builders_total=4, hut_price={5: 2000}.get)
    assert (s.income, s.spent, s.days, s.next_builder, s.price) == (40, 0, 10.0, 5, 2000)
    assert s.per_day == 4.0 and s.eta_days() == (2000 - 340) / 4.0
    assert s.by_source == {"obstacle": 12, "obstacle+season": 8, "unknown": 20}
    assert any("builder 5: 2000 gems, in ~415 days" in line for line in s.lines())
    paid = summarize(rows + [(4 * DAY, 2100, 1760, "unknown"), (5 * DAY, 100, -2000, "builder_hut")], now, 0, 4,
                     {5: 2000}.get)
    assert paid.spent == 2000 and paid.gems == 100
    assert summarize([], now, now - 30 * DAY, None).lines()[0].startswith("gems ?")
    assert summarize([(0, 2000, None, "")], now, 0, 4, {5: 2000}.get).eta_days() == 0.0
