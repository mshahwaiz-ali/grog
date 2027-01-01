"""Native causal fee replay; isolate fees and retain each path's own account."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction as F

import pytest
import test_trial_entry as fixture
from test_continuous_report import _window
from test_fold_inference import FOLD
from test_fold_inference import _window as _score_window
from test_fold_inference_report import _design_fold
from test_linked_forward import _prepare, _template
from test_research_input import H
from test_scenario_inference_report import _run

from grog.v2.account_chain import ChainLog
from grog.v2.fee_replay import FeeReplayDesign, _check_fee_eligibility, fee_replay_report
from grog.v2.fold_inference import InferenceDesign

# At 6500 USD the 0.25% budget is 16.25 USD. At 2x fees two steps
# already cost 16 USD before price/gap risk. The other paths retain two steps.
GENESIS = 6500
EXPECTED = {
    400: (2, F(-196, 5), F(32)),
    600: (2, F(-276, 5), F(48)),
    800: (1, F(-178, 5), F(32)),
}


def _cell(tmp_path, monkeypatch, fee, name, **options):
    with monkeypatch.context() as patch:
        patch.setattr(fixture, "P", replace(fixture.P, round_trip_fee=fee))
        return _prepare(tmp_path, name, repeated=True, second_flat=True, **options)


def _terminal(body, fee, opening):
    quantity, total, _ = EXPECTED[fee]
    assert body["outcome"] == "COMPLETE" and not body["halted"]
    assert body["position"] == body["pending"] == 0
    assert body["execution"]["submitted"] == body["execution"]["closed"] == 2
    assert body["execution"]["full"] == 2
    assert body["missed_execution"]["filled_steps"] == quantity * 2
    assert body["missed_execution"]["missed_steps"] == 0
    trips = body["trips"]
    assert tuple(F(t["gross"]) for t in trips) == (F(-11 * quantity, 10), F(-7 * quantity, 10))
    assert all(F(t["costs"]) == F(fee * quantity, 100) for t in trips)
    assert F(body["economics"]["opening"]) == opening
    assert F(body["economics"]["net"]) == total / 2
    assert F(body["cash"]) == opening + total / 2
    assert body["mark_evidence"]["bound"] is True
    return F(body["cash"])


def test_native_fee_replay_changes_size_and_carries_actual_cash(tmp_path, monkeypatch):
    first = dict(origin=3 * H, contract_id="C1", contract_until=105 * H)
    second = dict(origin=105 * H, contract_id="C2", contract_until=207 * H)
    initial = {fee: _cell(tmp_path, monkeypatch, fee, f"{fee}-first", **first,
                          initial=Decimal(GENESIS)) for fee in EXPECTED}
    shape = _cell(tmp_path, monkeypatch, 400, "second-shape", **second,
                  initial=Decimal(GENESIS))
    _, args, book, manifest, part = initial[400]
    strategy = args["strategy"].key
    base = InferenceDesign(args["registry"].plan.protocol, strategy, (),
                           (_design_fold("first", initial[400]), _design_fold("second", shape)))
    design = FeeReplayDesign(base, 400, str(GENESIS))
    assert design.levels == tuple(EXPECTED)
    for bad in (0, 401, True, 1 << 62):
        with pytest.raises(ValueError, match="fee grid"):
            replace(design, reference_fee=bad)
    windows = (_window("first", part, "C1"), _window("second", shape[4], "C2"))
    template = _template(book.contract.account, strategy, manifest.profile, windows)
    model = template["chains"][0]
    template.update(protocol=design.key, genesis_equity=str(GENESIS))
    chains = {fee: ChainLog.create(tmp_path / f"fees-{fee}.sqlite", template | {
        "chains": (dict(model, profile=initial[fee][3].profile),)}) for fee in design.levels}
    evidence, tips = {}, {}
    for fee in design.levels:
        chain, prepared = chains[fee], initial[fee]
        body, tip, original, carry = _run(chain, prepared, "first")
        balance = _terminal(body, fee, F(GENESIS))
        following = _cell(tmp_path, monkeypatch, fee, f"{fee}-second", **second,
                          initial=Decimal(balance.numerator) / Decimal(balance.denominator),
                          carried_from=carry)
        later_body, tips[fee], later, _ = _run(chain, following, "second", predecessor=tip,
                                             previous=prepared[2].contract,
                                             previous_evidence=original)
        _terminal(later_body, fee, balance)
        evidence[fee] = {"first": original, "second": later}
    options = dict(chains=chains, expected_tips=tips)
    report = fee_replay_report(design, **options, evidence=evidence)
    assert report["verdict"] == "INSUFFICIENT" and report["ranking"] is None
    assert not report["qualified"] and not report["holdout_access_authorized"]
    for row in report["rows"]:
        fee = row["fee_quanta"]
        quantity, net, charges = EXPECTED[fee]
        path = row["path"]
        assert path["continuity_verified"] and not path["incident"]
        perf = path["performance"]
        assert F(perf["net"]) == net and F(perf["closing"]) == GENESIS + net
        assert perf["totals"]["trips"] == 4 and perf["totals"]["largest_position"] == quantity
        assert F(perf["totals"]["fees"]) == charges
        assert row["comparison"]["net_difference"] == str(EXPECTED[400][1] - net)
        assert all(i["reason"] == "short fold" for i in row["comparison"]["exit_session_intervals"])
        assert row["comparison"]["opportunity_net"] is None
    assert [row["fixed_fill_net"] for row in report["rows"]] == ["-196/5", "-276/5", "-356/5"]
    assert [row["causal_minus_fixed"] for row in report["rows"]] == ["0", "0", "178/5"]
    missing = evidence | {800: {"first": evidence[800]["first"]}}
    prefix = fee_replay_report(design, **options, evidence=missing)["rows"][-1]
    assert not prefix["path"]["continuity_verified"]
    assert prefix["path"]["performance"]["net"] == "-89/5"
    assert prefix["comparison"]["net_difference"] is prefix["causal_minus_fixed"] is None
    with pytest.raises(ValueError, match="uncommitted fee design"):
        fee_replay_report(replace(design, genesis="6501"), **options, evidence=evidence)
    with pytest.raises(ValueError, match="fee policy"):
        fee_replay_report(design, **options, evidence=evidence | {600: evidence[400]})
    with pytest.raises(ValueError, match="reused fee store"):
        fee_replay_report(design, chains=chains | {600: chains[400]},
                          expected_tips=tips, evidence=evidence)


def test_fee_only_eligibility_matches_despite_idle_changes_and_refuses_confound():
    signatures = {}
    first = _score_window()
    _check_fee_eligibility(dict(windows=[first]), (FOLD,), signatures)
    assert set(signatures) == {FOLD.window}
    other = _score_window()
    other["eligibility"]["sessions"][1]["idle"] = True
    _check_fee_eligibility(dict(windows=[other]), (FOLD,), signatures)
    other["eligibility"]["sessions"][1]["eligible_bars"] += 1
    with pytest.raises(ValueError, match="fee eligibility confound"):
        _check_fee_eligibility(dict(windows=[other]), (FOLD,), signatures)
    # Missing source evidence remains missing, not an implicit matched idle window.
    _check_fee_eligibility(dict(windows=[dict(report=None)]), (FOLD,), signatures)
    assert set(signatures) == {FOLD.window}
