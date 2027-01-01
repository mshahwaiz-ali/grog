"""Actual multi-cycle matched stress paths with independently calculated cash."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import test_trial_entry as fixture
from test_continuous_report import _window
from test_fold_inference_report import _design_fold
from test_linked_forward import _prepare, _template
from test_research_input import H
from test_scenario_inference_report import _run

from grog.v2.account_chain import ChainLog
from grog.v2.evaluation import Stress
from grog.v2.fold_inference import InferenceDesign
from grog.v2.scenario_inference import ScenarioDesign
from grog.v2.study_criteria import study_criteria_report

# Raw executable pairs are 111 -> 100 and 121 -> 114. Each tick is 0.10 USD
# per step and round-trip fees are 4 USD per step. Widening moves each side
# out one tick; severe additionally halves the available two-step depth.
EXPECTED = {
    Stress.BASE: (2, (Fraction(-51, 5), Fraction(-47, 5))),
    Stress.ADVERSE: (2, (Fraction(-53, 5), Fraction(-49, 5))),
    Stress.SEVERE: (1, (Fraction(-53, 10), Fraction(-49, 10))),
}


def _cell(tmp_path, monkeypatch, case, name, **options):
    with monkeypatch.context() as patch:
        if case is Stress.SEVERE:
            patch.setattr(fixture, "F", replace(fixture.F, depth_den=2))
        return _prepare(tmp_path, name, stress=case, repeated=True, second_flat=True, **options)


def _assert_terminal(body, case, opening):
    quantity, nets = EXPECTED[case]
    assert body["outcome"] == "COMPLETE" and body["reason"] == "reconciled synthetic replay"
    assert body["position"] == body["pending"] == 0 and not body["halted"]
    assert body["execution"]["submitted"] == body["execution"]["closed"] == 2
    assert body["execution"]["full"] == 2
    trips = body["trips"]
    assert tuple(Fraction(t["gross"]) - Fraction(t["costs"]) for t in trips) == nets
    assert all(Fraction(t["costs"]) == quantity * 4 for t in trips)
    assert trips[0]["exit_ms"] < trips[1]["entry_ms"]
    missed = body["missed_execution"]
    assert missed["requested_steps"] == missed["filled_steps"] == quantity * 2
    assert missed["missed_steps"] == 0
    assert Fraction(body["economics"]["opening"]) == opening
    assert Fraction(body["economics"]["net"]) == sum(nets)
    assert Fraction(body["cash"]) == opening + sum(nets)
    assert body["mark_evidence"]["bound"] is True
    assert body["cost_explanation"]["reconciliation_residual"] == "0"
    return Fraction(body["cash"])


def test_registered_multicycle_stress_preserves_each_path(tmp_path, monkeypatch):
    first = dict(origin=3 * H, contract_id="C1", contract_until=105 * H)
    second = dict(origin=105 * H, contract_id="C2", contract_until=207 * H)
    initial = {case: _cell(tmp_path, monkeypatch, case, f"{case}-first", **first)
               for case in Stress}
    shape = _cell(tmp_path, monkeypatch, Stress.BASE, "second-shape", **second)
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
    log = ChainLog.create(tmp_path / "multicycle.sqlite", template)
    evidence, bodies = {}, {}
    for case in Stress:
        prepared = initial[case]
        body, tip, original, carry = _run(log, prepared, "first")
        balance = _assert_terminal(body, case, Fraction(100000))
        following = _cell(tmp_path, monkeypatch, case, f"{case}-second", **second,
                          initial=Decimal(balance.numerator) / Decimal(balance.denominator),
                          carried_from=carry)
        later_body, _, later, _ = _run(log, following, "second", predecessor=tip,
                                      previous=prepared[2].contract,
                                      previous_evidence=original)
        _assert_terminal(later_body, case, balance)
        evidence[strategy, case.value] = {"first": original, "second": later}
        bodies[case] = body, later_body

    options = dict(expected_tip=log.tip(), design=design)
    assessment = study_criteria_report(log, **options, evidence=evidence)
    report = assessment["scenario"]
    paths = {Stress.BASE: report["base"]["paths"][0]["path"]}
    paths.update({Stress(row["scenario"]): row["path"] for row in report["stress"]})
    assert assessment["verdict"] == "REJECT" and not assessment["qualified"]
    assert not assessment["holdout_access_authorized"]
    assert report["verdict"] == "INSUFFICIENT" and report["ranking"] is None
    for case, path in paths.items():
        expected = 2 * sum(EXPECTED[case][1])
        assert path["continuity_verified"] and not path["incident"]
        assert path["linked_windows"] == path["authenticated_windows"] == 2
        perf = path["performance"]
        assert perf["totals"]["trips"] == 4 and Fraction(perf["net"]) == expected
        assert perf["closing"] == bodies[case][1]["cash"]
        assert perf["opening"] == "100000"
        metrics, = (row["metrics"] for row in assessment["observed_paths"]
                    if row["scenario"] == case.value)
        assert metrics["trips"] == 4 and Fraction(metrics["net_losses"]) == -expected
        assert metrics["profit_factor"] == metrics["hit_rate"] == "0"
        assert metrics["net"] == perf["net"] and not any(metrics["observed_breaches"].values())

    for row in report["stress"]:
        case = Stress(row["scenario"])
        comparison = row["comparison"]
        delta = 2 * (sum(EXPECTED[Stress.BASE][1]) - sum(EXPECTED[case][1]))
        assert comparison["net_difference"] == str(delta)
        assert all(i["mean_difference"] == str(delta / 2) and i["reason"] == "short fold"
                   for i in comparison["exit_session_intervals"])
        assert comparison["opportunity_net"] is None and not comparison["opportunity_in_cash"]
        assert comparison["risk_day_intervals"] is None
    assert report["stress"][0]["dimensions"] == ["spread"]
    assert report["stress"][1]["dimensions"] == ["spread", "depth"]

    # A withheld suffix keeps the authenticated first two trips, never a fabricated zero.
    missing = evidence | {(strategy, "SEVERE"): {"first": evidence[strategy, "SEVERE"]["first"]}}
    prefix = study_criteria_report(log, **options, evidence=missing)
    partial = prefix["scenario"]["stress"][-1]
    metrics = prefix["observed_paths"][-1]["metrics"]
    assert not partial["path"]["continuity_verified"]
    assert partial["comparison"]["net_difference"] is None
    assert metrics["scope"] == "verified prefix" and metrics["trips"] == 2
    assert metrics["net"] == str(sum(EXPECTED[Stress.SEVERE][1]))
    assert partial["path"]["performance"]["closing"] == bodies[Stress.SEVERE][0]["cash"]
