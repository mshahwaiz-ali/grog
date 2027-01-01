"""Exact multi-cycle path comparisons, with distinct session and risk-day units."""

from dataclasses import replace
from fractions import Fraction

import pytest

from grog.v2.evaluation import Friction, Stress
from grog.v2.fold_inference import InferenceDesign, ScoredFold
from grog.v2.scenario_inference import (
    ScenarioDesign,
    _compare,
    _daily_series,
    _fees,
    _matching_openings,
    _neighbors,
    _zero_daily,
)
from grog.v2.strategy import Rule, Strategy

DAY = 86_400_000
PIN = "ab" * 32
FOLDS = tuple(ScoredFold(f"w{i}", i * 2 * DAY, (i * 2 + 2) * DAY, f"C{i}",
                        str(i + 1) * 64, PIN, (i * 2 * DAY, i * 2 * DAY + 10,
                                               (i * 2 + 1) * DAY)) for i in range(2))


def _path(nets, counts):
    windows, balance = [], Fraction(1000)
    for fold, amounts, trips in zip(FOLDS, nets, counts, strict=True):
        rows, days, coverage = [], [], []
        for i, (start, net, n) in enumerate(zip(fold.sessions, amounts, trips, strict=True)):
            opening = balance
            balance += net
            rows.append(dict(start=start, end=start + 5, day=i // 2, full=True,
                             submitted=n, trips=n, net=str(net), opening=str(opening),
                             closing=str(balance)))
            coverage.append(dict(start=start, end=start + 5, eligible_bars=1, idle=n == 0))
        for label in (0, 1):
            members = [r for r in rows if r["day"] == label]
            opening, closing = Fraction(members[0]["opening"]), Fraction(members[-1]["closing"])
            days.append(dict(period=label, start=members[0]["start"], end=members[-1]["end"],
                             opening=str(opening), closing=str(closing),
                             return_fraction=str((closing - opening) / opening),
                             net=str(closing - opening), trips=sum(r["trips"] for r in members),
                             sessions=len(members), complete_scheduled_period=True))
        perf = dict(period_coverage="flat boundaries", sessions=rows, days=days,
                    totals=dict(net=str(sum(amounts)), trips=sum(trips)))
        windows.append(dict(report=dict(outcome="COMPLETE", performance=perf), eligibility=dict(
            coverage="observed opportunity coverage", idle_coverage_complete=True,
            sessions=coverage)))
    net = balance - 1000
    return dict(continuity_verified=True, incident=False, windows=windows,
                performance=dict(net=str(net), totals=dict(gross=str(net + 4), fees="4",
                                                           net=str(net))))


def test_multi_cycle_comparison_separate_session_and_day_means():
    left = _path(((6, -3, 0), (4, -1, 0)), ((2, 1, 0), (2, 1, 0)))
    right = _path(((0, 0, 0), (-4, 0, 0)), ((0, 0, 0), (3, 0, 0)))
    found = _compare(left, right, FOLDS)
    assert found["net_difference"] == "10" and found["reason"] is None
    assert found["opportunity_net"] is None and not found["opportunity_in_cash"]
    assert all(i["mean_difference"] == "5/3" and i["expected_sessions"] == 6
               and i["reason"] == "short fold" for i in found["exit_session_intervals"])
    assert all(i["mean_difference"] == "5/2" and i["expected_sessions"] == 4
               and i["reason"] == "short fold" for i in found["risk_day_intervals"])
    assert _compare(right, left, FOLDS)["net_difference"] == "-10"


@pytest.mark.parametrize("problem,reason", [
    ("missing", "missing risk-day calendar"),
    ("incomplete", "incomplete scheduled risk day"),
    ("boundaries", "different scored risk-day boundaries"),
])
def test_daily_comparison_withholds_without_matching_complete_days(problem, reason):
    left = _path(((0, 0, 0), (0, 0, 0)), ((0, 0, 0), (0, 0, 0)))
    right = _path(((0, 0, 0), (0, 0, 0)), ((0, 0, 0), (0, 0, 0)))
    perf = right["windows"][0]["report"]["performance"]
    if problem == "missing":
        perf["days"] = None
    elif problem == "incomplete":
        perf["days"][0]["complete_scheduled_period"] = False
    else:
        perf["days"][0]["end"] += 1
    found = _compare(left, right, FOLDS)
    assert found["net_difference"] == "0" and found["exit_session_intervals"] is not None
    assert found["risk_day_intervals"] is None and reason in found["risk_day_reason"]


def test_partial_scored_day_refused_and_incident_not_zero():
    path = _path(((0, 0, 0), (0, 0, 0)), ((0, 0, 0), (0, 0, 0)))
    folds = (replace(FOLDS[0], sessions=FOLDS[0].sessions[1:]), FOLDS[1])
    path["windows"][0]["eligibility"]["sessions"][0]["eligible_bars"] = 0
    assert _daily_series(path, folds) == (None, None, "partially scored risk day")
    stopped = dict(path, incident=True)
    found = _compare(path, stopped, FOLDS)
    # The primary must be compared on the same original scoring roster, not a suffix.
    assert found["net_difference"] is None and found["exit_session_intervals"] is None
    assert _fees(stopped) is None


def test_fee_sensitivity_is_fixed_fill_not_replacement():
    path = _path(((6, -3, 0), (4, -1, 0)), ((2, 1, 0), (2, 1, 0)))
    found = _fees(path)
    assert found["rows"] == [dict(multiplier="1", fees="4", net="6"),
                             dict(multiplier="3/2", fees="6", net="4"),
                             dict(multiplier="2", fees="8", net="2")]
    assert not found["replaces_primary"] and "not a replay" in found["scope"]
    assert path["performance"]["net"] == "6"


def test_preregistered_neighbor_coverage_is_not_winner_selection():
    rows = [dict(strategy=Strategy(Rule.S2, c, a).key, inference=dict(net=n))
            for (c, a), n in zip(((12, 4), (36, 4), (20, 3), (20, 5)),
                                 ("5", "2", "1", "-1"), strict=True)]
    found = _neighbors(dict(paths=rows))
    assert found["complete"] and found["three_of_four"] and found["positive_count"] == 3
    missing = _neighbors(dict(paths=rows[:3]))
    assert not missing["complete"] and missing["three_of_four"] is None
    assert missing["rows"][-1]["positive"] is None


def test_scenario_roster_and_worsening_are_pinned():
    primary = Strategy(Rule.S2).key
    flat = Strategy(Rule.FLAT).key
    base = InferenceDesign(PIN, primary, (flat,), FOLDS)
    reference = Friction(Stress.BASE, 2, 10, 0, 1, 1)
    adverse = replace(reference, case=Stress.ADVERSE, latency_ms=3)
    severe = replace(adverse, case=Stress.SEVERE, depth_den=2)
    design = ScenarioDesign(base, reference, adverse, severe)
    assert design.paths == ((primary, "BASE"), (flat, "BASE"), (primary, "ADVERSE"),
                            (primary, "SEVERE"))
    assert design.key != base.key and design.key != replace(design, short_allowed=True).key
    with pytest.raises(ValueError, match="scenario roster"):
        replace(design, severe=adverse)
    with pytest.raises(ValueError, match="nonadverse stress change"):
        replace(design, severe=replace(severe, latency_ms=2))


def test_zero_daily_has_exact_same_day_denominator():
    path = _path(((6, -3, 0), (4, -1, 0)), ((2, 1, 0), (2, 1, 0)))
    found = _zero_daily(path, FOLDS)
    assert found["reason"] is None
    assert all(r["mean_difference"] == "3/2" and r["expected_sessions"] == 4
               for r in found["intervals"])
    assert _zero_daily(dict(path, incident=True), FOLDS)["intervals"] is None


def test_matching_opening_quotes_allow_divergent_cash():
    def event(case, cash, quote=PIN):
        return dict(schema="study-child-v1", chain=[PIN, case, "A"], window="w0",
                    opening_quote=quote, observed=4,
                    snapshot=dict(at=4, bid=100, ask=101, cash=cash))

    evidence = {(PIN, "BASE"): {"w0": object()}, (PIN, "ADVERSE"): {"w0": object()}}
    first, second = event("BASE", "100"), event("ADVERSE", "98")
    trace = ((PIN, first), (PIN, second))
    _matching_openings(trace, evidence, "A")
    with pytest.raises(ValueError, match="scenario opening quote confound"):
        _matching_openings(((PIN, first), (PIN, event("ADVERSE", "98", "cd" * 32))),
                           evidence, "A")
    with pytest.raises(ValueError, match="missing scenario opening"):
        _matching_openings(trace[:1], evidence, "A")
