"""Native paired risk days, including idle periods, on original registered stores."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction as F

import pytest
from test_continuous_report import _window
from test_fold_inference_report import _design_fold, _flat
from test_linked_forward import _prepare, _template
from test_research_input import H
from test_scenario_inference_report import _run

from grog.v2.account_chain import ChainLog
from grog.v2.evaluation import Stress
from grog.v2.fold_inference import InferenceDesign
from grog.v2.scenario_inference import ScenarioDesign, scenario_report
from grog.v2.strategy import Rule, Strategy

DAY = 24 * H
GENESIS = 100000
EXPECTED = {"BASE": F(-39, 5), "ADVERSE": F(-41, 5), "SEVERE": F(-41, 5)}


def _fold(name, prepared):
    return replace(_design_fold(name, prepared),
                   sessions=tuple(s.start for s in prepared[1]["sessions"]))


def _intervals(rows, difference):
    assert [r["block"] for r in rows] == [5, 10, 20]
    for row in rows:
        assert row["expected_sessions"] == row["paired_sessions"] == 40
        assert row["draws"] == 10000 and row["undefined"] == 0 and row["reason"] is None
        assert F(row["mean_difference"]) == difference / 40
        assert row["lower"] is not None and row["upper"] is not None
    assert F(rows[-1]["lower"]) == F(rows[-1]["upper"]) == difference / 40


def _check_path(path, net):
    assert path["continuity_verified"] and not path["incident"] and not path["qualified"]
    assert path["unscored_gap_ms"] == 0
    perf = path["performance"]
    assert F(perf["net"]) == net and F(perf["closing"]) == GENESIS + net
    assert perf["totals"]["trips"] == int(net != 0)
    days = []
    for i, window in enumerate(path["windows"]):
        report = window["report"]["performance"]
        assert report["period_coverage"] == "flat boundaries"
        assert len(report["sessions"]) == 21 and len(report["days"]) == 20
        assert report["days"][0]["sessions"] == 2
        assert report["idle_sessions"] == 21 - int(i == 0 and net != 0)
        assert window["eligibility"]["idle_coverage_complete"]
        start = (1 + i * 20) * DAY
        for j, day in enumerate(report["days"]):
            at = start + j * DAY
            expected = (at, at + 5 * H) if j < 19 else (at + 18 * H, at + DAY)
            assert (day["start"], day["end"]) == expected
            assert day["complete_scheduled_period"]
            days.append(day)
    balance = F(GENESIS)
    for i, day in enumerate(days):
        delta = net if i == 19 else F(0)
        assert F(day["opening"]) == balance and F(day["net"]) == delta
        assert F(day["return_fraction"]) == delta / balance
        balance += delta
        assert F(day["closing"]) == balance
        assert day["trips"] == int(i == 19 and net != 0)
    ratios = perf["risk_ratios"]
    assert ratios["days"] == 40 and F(ratios["mean_daily"]) == net / GENESIS / 40
    variance = (net / GENESIS) ** 2 / 40
    assert F(ratios["sample_variance"]) == F(ratios["downside_second_moment"]) == variance
    if net:
        assert F(perf["drawdown"]["loss"]) >= -net
        assert perf["drawdown"]["longest_underwater_ms"] >= 20 * DAY
        assert ratios["sharpe"] is not None and ratios["sortino"] is not None
    else:
        assert ratios["sharpe"] is ratios["sortino"] is None
        assert perf["drawdown"]["loss"] == "0"


def test_native_paired_risk_days_across_registered_contracts(tmp_path):
    first = dict(closeout=True, risk_days=True, origin=DAY, contract_id="C1",
                 contract_until=21 * DAY)
    second = dict(first, origin=21 * DAY, contract_id="C2", contract_until=41 * DAY,
                  breakout=False)
    initial = {case.value: _prepare(tmp_path, f"{case}-first", stress=case, **first)
               for case in Stress}
    shape = _prepare(tmp_path, "second-shape", **second)
    _, args, book, manifest, part = initial["BASE"]
    primary, flat = args["strategy"].key, Strategy(Rule.FLAT).key
    base = InferenceDesign(args["registry"].plan.protocol, primary, (flat,),
                           (_fold("first", initial["BASE"]), _fold("second", shape)))
    design = ScenarioDesign(base, *(initial[case.value][1]["friction"] for case in Stress))
    windows = (_window("first", part, "C1"), _window("second", shape[4], "C2"))
    template = _template(book.contract.account, primary, manifest.profile, windows)
    model = template["chains"][0]
    initial["FLAT"] = _flat(_prepare(tmp_path, "flat-first", **first))
    roster = {(primary, case.value): initial[case.value] for case in Stress}
    roster[flat, "BASE"] = initial["FLAT"]
    template.update(protocol=design.key, chains=tuple(
        dict(model, strategy=strategy, scenario=case, profile=prepared[3].profile)
        for (strategy, case), prepared in roster.items()))
    log = ChainLog.create(tmp_path / "risk-days.sqlite", template)
    evidence = {}
    for (strategy, case), prepared in roster.items():
        body, tip, original, carry = _run(log, prepared, "first")
        net = F(0) if strategy == flat else EXPECTED[case]
        balance = F(body.get("cash", str(GENESIS)))
        assert balance == GENESIS + net and body["outcome"] == "COMPLETE"
        following = _prepare(tmp_path, f"{strategy[:8]}-{case}-second", stress=Stress(case),
                             initial=Decimal(balance.numerator) / Decimal(balance.denominator),
                             carried_from=carry, **second)
        if strategy == flat:
            following = _flat(following)
        idle, _, later, _ = _run(log, following, "second", predecessor=tip,
                                 previous=prepared[2].contract,
                                 previous_evidence=original)
        assert idle["outcome"] == "COMPLETE" and idle["reason"] == "no signal"
        evidence[strategy, case] = {"first": original, "second": later}
    options = dict(expected_tip=log.tip(), design=design)
    result = scenario_report(log, **options, evidence=evidence)
    assert result["verdict"] == "INSUFFICIENT" and not result["qualified"]
    assert result["ranking"] is None
    main, control = result["base"]["paths"]
    _check_path(main["path"], EXPECTED["BASE"])
    _check_path(control["path"], F(0))
    zero = result["base_zero_risk_day"]
    assert zero["reason"] is None
    _intervals(zero["intervals"], EXPECTED["BASE"])
    comparison, = result["base_control_comparisons"]
    assert comparison["strategy"] == flat and comparison["risk_day_reason"] is None
    _intervals(comparison["risk_day_intervals"], EXPECTED["BASE"])
    assert all(r["expected_sessions"] == r["paired_sessions"] == 42
               for r in comparison["exit_session_intervals"])
    for row in result["stress"]:
        case = row["scenario"]
        _check_path(row["path"], EXPECTED[case])
        comparison = row["comparison"]
        assert comparison["risk_day_reason"] is None
        _intervals(comparison["risk_day_intervals"], EXPECTED["BASE"] - EXPECTED[case])
    severe = evidence[primary, "SEVERE"]
    incomplete = evidence | {(primary, "SEVERE"): {"first": severe["first"]}}
    prefix = scenario_report(log, **options, evidence=incomplete)["stress"][-1]
    assert not prefix["path"]["continuity_verified"]
    assert F(prefix["path"]["performance"]["net"]) == EXPECTED["SEVERE"]
    assert prefix["comparison"]["risk_day_intervals"] is None
    assert prefix["comparison"]["risk_day_reason"] == "incomplete or incident account path"
    item = severe["first"]
    first_session = item.sessions[0]
    altered = replace(first_session, end=first_session.end - H,
                      flatten_at=first_session.flatten_at - H)
    changed = replace(item, sessions=(altered, *item.sessions[1:]))
    with pytest.raises(ValueError, match="calendar differs from B1 contract"):
        scenario_report(log, **options, evidence=evidence | {
            (primary, "SEVERE"): severe | {"first": changed}})
