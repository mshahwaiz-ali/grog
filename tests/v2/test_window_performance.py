"""Exact flat boundary, exposure and sampled drawdown diagnostics."""

from fractions import Fraction as F

import pytest

from grog.v2.window_performance import Cycle, Session, summarize_window


def _fixture():
    sessions = (Session(0, 10, 0, 0, True), Session(10, 20, 1, 0, True),
                Session(30, 40, 2, 1, True), Session(40, 50, 3, 1, True))
    cycles = (Cycle(2, 8, F(108), ((3, 2, 100), (7, -2, 105))),
              Cycle(12, 18, F(104), ((13, -1, 100), (17, 1, 103))),
              Cycle(41, 45, F(104), ()))
    marks = tuple((at, F(value)) for at, value in (
        (3, 100), (3, 99), (6, 112), (7, 108), (13, 108), (13, 107), (15, 105), (17, 104)))
    return dict(start=0, end=50, opening=F(100), cash=F(104), tick=F(1), sessions=sessions,
                cycles=cycles, marks=marks, day_counts={0: 1, 1: 1, 2: 1, 3: 1},
                week_counts={0: 2, 1: 2})


def test_flat_periods_and_signed_exposure():
    found = summarize_window(**_fixture())
    assert found["period_coverage"] == "flat boundaries"
    assert found["totals"] == dict(gross="7", fees="3", net="4", turnover="613",
                                   exposure_ms=8, step_ms=12, largest_position=2,
                                   submitted=3, trips=2, unfilled=1, long_net="8", short_net="-4")
    assert found["exposure_fraction"] == "1/5" and found["scheduled_ms"] == 40
    rows = found["sessions"]
    assert [r["opening"] for r in rows] == ["100", "108", "104", "104"]
    assert [r["closing"] for r in rows] == ["108", "104", "104", "104"]
    assert [r["return_fraction"] for r in rows] == ["2/25", "-1/27", "0", "0"]
    assert [r["minimum"] for r in rows] == ["99", "104", "104", "104"]
    assert [r["maximum"] for r in rows] == ["112", "108", "104", "104"]
    assert found["idle_sessions"] == 1 and found["no_exposure_sessions"] == 2
    assert rows[2]["idle"] and not rows[3]["idle"] and rows[3]["unfilled"] == 1
    assert [r["net"] for r in found["weeks"]] == ["4", "0"]
    assert found["worst_session_net"] == found["worst_day_net"] == "-4"
    assert found["worst_week_net"] == "0"
    assert found["tail"]["mean_loss"] is None and found["tail"]["worst_loss"] == "4"
    assert found["tail"]["tail_count"] == 1 and found["tail"]["sessions"] == 4
    assert not found["qualified"] and not found["continuity_verified"]


def test_sampled_drawdown_and_recovery():
    draw = summarize_window(**_fixture())["drawdown"]
    assert draw == dict(scope="window-local", peak="112", loss="8", fraction="1/14",
                        longest_underwater_ms=43, recovered_episodes=1, longest_recovery_ms=3,
                        open_peak_at=6, open_underwater_ms=43, observed_through=49,
                        interpolated=False)


def test_no_week_mapping_does_not_invent_calendar():
    args = _fixture()
    args.update(sessions=tuple(Session(s.start, s.end, None, None, s.full)
                               for s in args["sessions"]), day_counts=None, week_counts=None)
    found = summarize_window(**args)
    assert found["days"] is found["weeks"] is found["worst_week_net"] is None
    assert len(found["sessions"]) == 4


def test_partial_and_incomplete_period_coverage():
    args = _fixture()
    args["sessions"] = (*args["sessions"][:3], Session(40, 50, 3, 1, False))
    args["week_counts"] = {0: 3, 1: 2}
    found = summarize_window(**args)
    assert all(not r["complete_scheduled_period"] for r in found["weeks"])
    assert found["worst_week_net"] is None
    assert found["tail"]["excluded_partial_sessions"] == 1


def test_cross_session_cycle_does_not_impute_boundary_equity():
    found = summarize_window(0, 20, F(100), F(108), F(1),
                             (Session(0, 10, None, None, True), Session(10, 20, None, None, True)),
                             (Cycle(2, 18, F(108), ((3, 2, 100), (17, -2, 105))),),
                             ((3, F(99)), (17, F(108))))
    assert found["totals"]["net"] == "8" and found["totals"]["exposure_ms"] == 14
    assert found["period_coverage"] == "cycle crosses a session boundary"
    assert found["sessions"] is found["days"] is found["weeks"] is found["tail"] is None


@pytest.mark.parametrize("n", [99, 100, 101])
def test_tail_includes_idle_and_requires_five_tail_observations(n):
    sessions = tuple(Session(i * 10, i * 10 + 10, None, None, True) for i in range(n))
    cycles = (Cycle(1, 8, F(90), ((2, 1, 100), (7, -1, 90))),)
    found = summarize_window(0, n * 10, F(100), F(90), F(1), sessions, cycles, ((7, F(90)),))
    tail = found["tail"]
    assert tail["sessions"] == n and tail["tail_count"] == (n + 19) // 20
    assert tail["mean_loss"] == (None if n < 100 else str(F(10, (n + 19) // 20)))
    assert found["idle_sessions"] == n - 1


def test_empty_ledger_is_flat_not_a_profitable_trade():
    found = summarize_window(0, 10, F(100), F(100), F(1),
                             (Session(0, 10, None, None, True),), (), ())
    assert found["totals"]["net"] == found["totals"]["fees"] == "0"
    assert found["idle_sessions"] == 1 and found["sessions"][0]["mark_count"] == 0
    assert found["drawdown"]["loss"] == "0" and found["tail"]["mean_loss"] is None


@pytest.mark.parametrize("patch,reason", [
    (dict(cash=F(105)), "closing mark"),
    (dict(marks=((3, F(100)), (2, F(104)))), "mark order"),
    (dict(marks=((50, F(104)),)), "mark order"),
    (dict(cycles=(Cycle(2, 8, F(104), ((3, 2, 100),)),)), "open cycle"),
    (dict(cycles=(Cycle(2, 8, F(104), ((3, 1, 100), (7, -1, 101))),)), "cash reconciliation"),
    (dict(cycles=(Cycle(2, 8, F(104), ((3, 1, 100), (7, -2, 105))),)), "inventory"),
    (dict(day_counts=None), "period calendar"),
])
def test_reject_inconsistent_evidence(patch, reason):
    args = _fixture() | patch
    with pytest.raises(ValueError, match=reason):
        summarize_window(**args)
