"""Actual matched BASE/adverse/severe accounts across two registered forward windows."""

import json
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest
from test_continuous_report import _window
from test_fold_inference_report import _design_fold
from test_linked_forward import _prepare, _spec, _template
from test_research_input import H

from grog.v2.account_chain import ChainLog
from grog.v2.continuous_performance import WindowEvidence
from grog.v2.evaluation import Stress
from grog.v2.fold_inference import InferenceDesign
from grog.v2.scenario_inference import ScenarioDesign, scenario_report
from grog.v2.study_criteria import study_criteria_report
from grog.v2.trial_run import run_linked_forward


def _run(log, prepared, name, *, predecessor=None, previous=None, previous_evidence=None):
    quote, args, book, manifest, part = prepared
    spec = _spec(args, book, manifest, part, scenario=args["friction"].case.value, window=name)
    spec["predecessor"] = predecessor
    if previous is not None:
        spec["previous"] = previous
    receipt, tip = run_linked_forward(log, spec, book=book, quote=quote,
                                     now=quote.stamp.received_time_ms,
                                     chain_tip=log.tip(), previous_evidence=previous_evidence,
                                     **args)
    body = json.loads((args["artifacts"] / receipt.artifact).read_bytes())
    evidence = WindowEvidence(args["registry"], args["attempt"], receipt.tip, args["artifacts"],
                              args["gate"], args["source"], args["sessions"],
                              event_calendar=args.get("event_calendar"),
                              segments=args.get("segments"), root=args["root"],
                              max_bytes=args["max_bytes"])
    carry = dict(registry=args["registry"], attempt=args["attempt"], receipt=receipt,
                 artifacts=args["artifacts"], gate=args["gate"], now=part.window.end)
    return body, tip, evidence, carry


def test_registered_continuous_stress_keeps_each_accounts_actual_cash(tmp_path):
    first = dict(closeout=True, origin=3 * H, contract_id="C1", contract_until=104 * H)
    second = dict(closeout=True, origin=104 * H, contract_id="C2", contract_until=205 * H)
    initial = {case: _prepare(tmp_path, f"{case}-first", stress=case, **first)
               for case in Stress}
    shape = _prepare(tmp_path, "second-shape", **second)
    _, args, book, manifest, part = initial[Stress.BASE]
    strategy = args["strategy"].key
    base = InferenceDesign(args["registry"].plan.protocol, strategy, (),
                           (_design_fold("first", initial[Stress.BASE]),
                            _design_fold("second", shape)))
    design = ScenarioDesign(base, *(initial[case][1]["friction"] for case in Stress))
    windows = (_window("first", part, "C1"), _window("second", shape[4], "C2"))
    template = _template(book.contract.account, strategy, manifest.profile, windows)
    model = template["chains"][0]
    template.update(protocol=design.key, chains=tuple(dict(
        model, scenario=case.value, profile=initial[case][3].profile) for case in Stress))
    log = ChainLog.create(tmp_path / "stress.sqlite", template)
    evidence = {}
    for case in Stress:
        prepared = initial[case]
        body, tip, original, carry = _run(log, prepared, "first")
        balance = Fraction(body["cash"])
        following = _prepare(tmp_path, f"{case}-second", stress=case, **second,
                             initial=Decimal(balance.numerator) / Decimal(balance.denominator),
                             carried_from=carry)
        _, _, later, _ = _run(log, following, "second", predecessor=tip,
                              previous=prepared[2].contract, previous_evidence=original)
        evidence[strategy, case.value] = {"first": original, "second": later}
    options = dict(expected_tip=log.tip(), design=design)
    assessment = study_criteria_report(log, **options, evidence=evidence)
    result = assessment["scenario"]
    primary = result["base"]["paths"][0]["path"]
    criteria = {row["criterion"]: row for row in assessment["criteria"]}
    assert assessment["verdict"] == "REJECT" and not assessment["qualified"]
    assert not assessment["holdout_access_authorized"]
    assert assessment["first_failed"] == "positive_expectancy"
    assert criteria["minimum_trips"]["status"] == "insufficient"
    assert criteria["positive_lower_bounds"]["status"] == "insufficient"
    assert criteria["net_profit_factor"]["status"] == "not_met"
    assert criteria["h1_stress_roster"]["observed"]["scored"] == 3
    assert criteria["h1_stress_roster"]["observed"]["expected"] == 36
    metrics = assessment["observed_paths"][0]["metrics"]
    assert metrics["trips"] == 2 and metrics["net"] == primary["performance"]["net"]
    assert metrics["profit_factor"] == "0" and metrics["hit_rate"] == "0"

    assert primary["performance"]["totals"]["trips"] == 2
    assert result["verdict"] == "INSUFFICIENT" and not result["qualified"]
    assert result["ranking"] is None and not result["adjacent_grid"]["complete"]
    for row in result["stress"]:
        path, comparison = row["path"], row["comparison"]
        assert path["continuity_verified"] and not path["incident"]
        assert path["performance"]["totals"]["trips"] == 2
        net = Fraction(primary["performance"]["net"]) - Fraction(path["performance"]["net"])
        assert comparison["net_difference"] == str(net)
        assert all(i["mean_difference"] == str(net / 2) and i["reason"] == "short fold"
                   for i in comparison["exit_session_intervals"])
        assert comparison["risk_day_intervals"] is None
        assert comparison["opportunity_net"] is None
    assert result["base_zero_risk_day"]["intervals"] is None
    missing = evidence | {(strategy, "SEVERE"): {"first": evidence[strategy, "SEVERE"]["first"]}}
    prefix = study_criteria_report(log, **options, evidence=missing)
    partial = prefix["scenario"]["stress"][-1]
    assert prefix["observed_paths"][-1]["metrics"]["scope"] == "verified prefix"
    assert prefix["observed_paths"][-1]["metrics"]["trips"] == 1
    assert not partial["path"]["continuity_verified"]
    assert partial["comparison"]["net_difference"] is None
    assert partial["path"]["performance"]["totals"]["trips"] == 1
    with pytest.raises(ValueError, match="uncommitted scenario design"):
        scenario_report(log, expected_tip=log.tip(), design=replace(design, short_allowed=True),
                        evidence=evidence)
