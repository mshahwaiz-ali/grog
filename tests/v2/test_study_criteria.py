"""Draft criterion diagnostics, including insufficient and observed failed paths."""

from fractions import Fraction

import pytest

from grog.v2.evaluation import RoundTrip
from grog.v2.strategy import Rule, Strategy
from grog.v2.study_criteria import _assessment, _intervals_positive, _observed
from grog.v2.trip_diagnostics import pool_trip_diagnostics, trip_diagnostics

PRIMARY = Strategy(Rule.S2).key
FLAT = Strategy(Rule.FLAT).key


def _trip(net, risk=4, duration=10):
    return RoundTrip(net + 2, 2, risk, 200, 1, 10, 10 + duration)


def test_pooled_ratios_use_original_trip_denominators():
    left = trip_diagnostics((_trip(10, 4),), 5, {})
    right = trip_diagnostics((_trip(-3, 1, 20), _trip(-2, 4), _trip(0)), 7,
                             {"daily": 2, "stressed-floor": 1})
    result = pool_trip_diagnostics((left, right))
    assert result["trips"] == 4 and result["winning_trips"] == 1
    assert result["net"] == "5" and result["profit_factor"] == "2"
    assert result["expectancy"] == "5/4" and result["hit_rate"] == "1/4"
    assert result["mean_r"] == "-1/4"
    assert result["loss_excess_trips"] == 1
    assert result["max_loss_excess"] == result["loss_excess_total"] == "2"
    assert result["holding_ms"] == 50 and result["longest_holding_ms"] == 20
    assert result["observed_marks"] == 12 and result["observed_breaches"]["daily"] == 2
    assert result["observed_breaches"]["stressed-floor"] == 1


def test_undefined_ratios_and_verified_idle():
    result = pool_trip_diagnostics((trip_diagnostics((), 0, {}),))
    assert result["net"] == "0" and result["trips"] == 0
    assert result["profit_factor"] is result["expectancy"] is result["mean_r"] is None
    assert result["hit_rate"] is None and result["profit_factor_reason"] == "no completed trips"
    result = pool_trip_diagnostics((trip_diagnostics((_trip(4),), 1, {}),))
    assert result["profit_factor"] is None
    assert result["profit_factor_reason"] == "no net losing trips"


@pytest.mark.parametrize("count,breaches", [(0, {"hard": 1}), (1, {"invented": 1}),
                                             (1, {"daily": True}), (-1, {})])
def test_reject_impossible_observed_mark_counts(count, breaches):
    with pytest.raises(ValueError, match="observed mark counts"):
        trip_diagnostics((), count, breaches)


def _path(nets=((10, -2), (6, -1)), *, drawdown="1/100", incident=False, complete=True,
          breaches=None):
    rows, total, count = [], Fraction(0), 0
    for i, net in enumerate(nets):
        trips = tuple(_trip(n) for n in net)
        observed = trip_diagnostics(trips, 4 if trips else 0, breaches or {} if i == 0 else {})
        rows.append(dict(report=dict(performance=dict(trip_diagnostics=observed))))
        total += sum((t.net for t in trips), Fraction(0))
        count += len(trips)
    return dict(continuity_verified=complete, incident=incident, currency="USD", windows=rows,
                performance=dict(net=str(total), totals=dict(trips=count),
                                 drawdown=dict(fraction=drawdown)))


def _intervals(lower="1"):
    return [dict(block=b, lower=lower, upper="2" if lower is not None else None,
                 undefined=0 if lower is not None else 10000) for b in (5, 10, 20)]


def _report(primary=None, *, scored=True, lower="1", control=False, adverse=None):
    path = primary if primary is not None else _path()
    m = _observed(path)
    inference = None if not scored else dict(
        expectancy=m["expectancy"], intervals=_intervals(lower), leave_one_fold_out=["5", "8"])
    rows = [dict(strategy=PRIMARY, path=path, inference=inference)]
    comparisons = []
    if control:
        flat = _path(((), ()), drawdown="0")
        rows.append(dict(strategy=FLAT, path=flat, inference=dict(net="0")))
        comparisons.append(dict(strategy=FLAT, net_difference=path["performance"]["net"],
                                risk_day_intervals=None))
    stress = [dict(scenario=case, path=(adverse if adverse is not None and case == "ADVERSE"
                                       else _path(((1,), (2,)))),
                   comparison=dict(net_difference="1" if scored else None,
                                   risk_day_intervals=None)) for case in ("ADVERSE", "SEVERE")]
    return dict(base=dict(primary=PRIMARY, paths=rows,
                          folds=[dict(start=0, end=10), dict(start=10, end=20)]), stress=stress,
                adjacent_grid=dict(three_of_four=None), base_zero_risk_day=dict(intervals=None),
                base_control_comparisons=comparisons)


def _criteria(report):
    found = _assessment(report)
    return found, {r["criterion"]: r for r in found["criteria"]}


def test_positive_synthetic_metrics_never_qualify_or_open_seal():
    result, rows = _criteria(_report())
    assert result["verdict"] == "INSUFFICIENT" and result["first_failed"] is None
    assert not result["qualified"] and not result["holdout_access_authorized"]
    assert rows["positive_expectancy"]["status"] == "met"
    assert rows["positive_lower_bounds"]["status"] == "met"
    assert rows["net_profit_factor"]["observed"] == "16/3"
    assert rows["minimum_trips"]["status"] == "insufficient"
    assert rows["historical_oos_duration"]["status"] == "insufficient"
    assert rows["base_h1_roster"]["observed"]["expected"] == 12
    assert rows["h1_stress_roster"]["observed"]["scored"] == 3
    assert rows["h1_stress_roster"]["observed"]["expected"] == 36
    assert rows["s1_comparability"]["status"] == "insufficient"
    assert rows["sealed_sample"]["status"] == "insufficient"


def test_negative_expectancy_and_dominating_flat_control_reject():
    report = _report(_path(((-5,), (-3,))), lower="-1", control=True,
                     adverse=_path(((-1,), (-2,))))
    report["base"]["paths"][0]["inference"]["leave_one_fold_out"] = ["-3", "-5"]
    result, rows = _criteria(report)
    assert result["verdict"] == "REJECT" and result["first_failed"] == "positive_expectancy"
    for key in ("positive_lower_bounds", "net_profit_factor", "positive_adverse_net",
                "leave_one_fold_out", "simpler_control_dominance"):
        assert rows[key]["status"] == "not_met"
    assert rows["simpler_control_dominance"]["observed"][0]["dominates"] is True


def test_missing_or_incident_prefix_preserves_observed_losses_without_scoring():
    prefix = _path(((-5,),), drawdown="1/20", incident=True, complete=False,
                   breaches={"hard": 1})
    result, rows = _criteria(_report(prefix, scored=False))
    assert result["verdict"] == "REJECT" and result["first_failed"] == "declared_path_completion"
    metrics = result["observed_paths"][0]["metrics"]
    assert metrics["net"] == "-5" and metrics["scope"] == "verified prefix"
    assert rows[f"BASE:{PRIMARY}:drawdown"]["status"] == "not_met"
    assert rows[f"BASE:{PRIMARY}:mark_latches"]["status"] == "not_met"
    assert rows["net_profit_factor"]["status"] == "insufficient"
    assert rows["positive_expectancy"]["status"] == "insufficient"
    missing = _path((), complete=False)
    missing["performance"] = None
    report = _report(scored=False)
    report["base"]["paths"][0]["path"] = missing
    result, rows = _criteria(report)
    assert result["observed_paths"][0]["metrics"] is None
    assert rows[f"BASE:{PRIMARY}:drawdown"]["status"] == "insufficient"


def test_undefined_profit_factor_or_lower_bound_remains_insufficient():
    _, rows = _criteria(_report(_path(((2,), (3,))), lower=None))
    assert rows["net_profit_factor"]["status"] == "insufficient"
    assert rows["positive_lower_bounds"]["status"] == "insufficient"
    assert _intervals_positive([dict(lower="1"), dict(lower=None)]) is None
    assert _intervals_positive([dict(lower="0"), dict(lower=None)]) is False


def test_no_rank_or_retroactive_control_claim_when_incomparable():
    report = _report(control=True)
    report["base_control_comparisons"][0]["net_difference"] = None
    _, rows = _criteria(report)
    assert rows["simpler_control_dominance"]["status"] == "insufficient"
    assert all(r["dominates"] is None for r in rows["simpler_control_dominance"]["observed"])
    assert rows["paired_risk_day_coverage"]["status"] == "insufficient"
    report["base_zero_risk_day"]["intervals"] = _intervals()
    report["base_control_comparisons"][0]["risk_day_intervals"] = _intervals()
    for stress in report["stress"]:
        stress["comparison"]["risk_day_intervals"] = _intervals()
    _, rows = _criteria(report)
    assert rows["paired_risk_day_coverage"]["status"] == "met"


def test_pooled_economics_must_reconcile_to_authenticated_path():
    path = _path()
    path["performance"]["net"] = "999"
    with pytest.raises(ValueError, match="study trip reconciliation"):
        _observed(path)
