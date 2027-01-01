"""Exact inference diagnostics, including missing or excluded economic evidence."""

from dataclasses import replace
from fractions import Fraction

import pytest

from grog.v2.evaluation import SessionNet
from grog.v2.fold_inference import ScoredFold, _expectancy, _paired, _score

PIN = "ab" * 32
FOLD = ScoredFold("one", 0, 30, "C1", PIN, PIN, (10, 20))


def _window():
    rows = [dict(start=0, end=10, full=True, submitted=0, trips=0, net="0"),
            dict(start=10, end=20, full=True, submitted=1, trips=1, net="-3/2"),
            dict(start=20, end=30, full=True, submitted=0, trips=0, net="0")]
    opportunities = [dict(start=r["start"], end=r["end"], eligible_bars=int(i > 0),
                          idle=not r["submitted"]) for i, r in enumerate(rows)]
    return dict(report=dict(outcome="COMPLETE", performance=dict(
        period_coverage="flat boundaries", sessions=rows, totals=dict(net="-3/2", trips=1))),
        eligibility=dict(coverage="observed opportunity coverage", idle_coverage_complete=True,
                         sessions=opportunities))


def test_scored_loss_and_idle_preserved():
    rows, reason, signature = _score(_window(), FOLD)
    assert rows == (SessionNet(10, Fraction(-3, 2), 1), SessionNet(20, 0, 0))
    assert reason is None and len(signature) == 64
    window = _window()
    window["eligibility"]["sessions"][1]["idle"] = True
    assert _score(window, FOLD)[2] == signature


@pytest.mark.parametrize("change", ["eligible", "submitted", "loss"])
def test_no_retrospective_activity_exclusion(change):
    window = _window()
    first = window["report"]["performance"]["sessions"][0]
    if change == "eligible":
        window["eligibility"]["sessions"][0]["eligible_bars"] = 1
    elif change == "submitted":
        first["submitted"] = 1
    else:
        first.update(trips=1, net="-10")
    with pytest.raises(ValueError, match="excluded scored activity"):
        _score(window, FOLD)


@pytest.mark.parametrize("change,reason", [
    ("failed", "noncomplete terminal"), ("missing", "noncomplete terminal"),
    ("crossing", "boundary equity"), ("eligibility", "eligibility observations"),
    ("clipped", "clipped scored session"), ("missing_day", "missing scored session"),
])
def test_missing_evidence_withholds_inference(change, reason):
    window = _window()
    if change == "failed":
        window["report"]["outcome"] = "FAILED"
    elif change == "missing":
        window["report"] = None
    elif change == "crossing":
        window["report"]["performance"]["period_coverage"] = "cycle crosses a session boundary"
    elif change == "eligibility":
        window["eligibility"]["coverage"] = "incomplete"
    elif change == "clipped":
        window["report"]["performance"]["sessions"][1]["full"] = False
    else:
        window["report"]["performance"]["sessions"].pop()
        window["eligibility"]["sessions"].pop()
    rows, why, signature = _score(window, FOLD)
    assert rows is signature is None and reason in why


def test_exact_pooled_expectancy_and_paired_unit_difference():
    dates = (tuple(range(20)), tuple(range(100, 120)))
    left = (tuple(SessionNet(d, 6, 2) for d in dates[0]),
            tuple(SessionNet(d, -2, 1) for d in dates[1]))
    right = tuple(tuple(SessionNet(d, 0, 0) for d in fold) for fold in dates)
    found = _expectancy(left)
    assert found["net"] == "80" and found["trips"] == 60
    assert found["expectancy"] == "4/3" and found["leave_one_fold_out"] == ["-40", "120"]
    assert found["positive_lower_all_blocks"]
    assert [i["block"] for i in found["intervals"]] == [5, 10, 20]
    assert all(i["lower"] == i["upper"] == "4/3" and i["undefined"] == 0
               and i["draws"] == 10000 for i in found["intervals"])
    paired = _paired(dates, left, right)
    assert all(i["mean_difference"] == i["lower"] == i["upper"] == "2" for i in paired)
    assert all(i["paired_sessions"] == i["expected_sessions"] == 40 for i in paired)


def test_short_fold_and_zero_trade_intervals_are_undefined():
    dates = ((0, 1), (100, 101))
    left = ((SessionNet(0, -2, 1), SessionNet(1, 0, 0)),
            (SessionNet(100, 0, 0), SessionNet(101, 0, 0)))
    flat = tuple(tuple(SessionNet(d, 0, 0) for d in fold) for fold in dates)
    found = _expectancy(left)
    assert found["expectancy"] == "-2" and found["zero_trip_sessions"] == 3
    assert all(i["undefined"] == 10000 and i["lower"] is None for i in found["intervals"])
    assert _expectancy(flat)["expectancy"] is None
    assert all(i["mean_difference"] == "-1/2" and i["reason"] == "short fold"
               and i["lower"] is None for i in _paired(dates, left, flat))
    missing = _paired(dates, left, (flat[0][1:], flat[1]))
    assert all(i["reason"] == "missing sessions" and i["mean_difference"] is None for i in missing)


@pytest.mark.parametrize("sessions", [(20, 10), (10, 10), (False,), (30,), ()])
def test_scored_session_roster_is_canonical(sessions):
    with pytest.raises(ValueError, match="scored session roster"):
        replace(FOLD, sessions=sessions)
