"""Actual checked fault fixtures; diagnostic reads must not mutate the original store."""

import json
import shutil
from fractions import Fraction

import pytest
from test_trial_entry import H
from test_trial_run import args_for

from grog.v2.fault_evidence import fault_report
from grog.v2.risk import Gate
from grog.v2.trial_run import run_trial


def _checked_report(args, receipt, *, gate=None):
    return fault_report(args["registry"], args["attempt"], expected_tip=receipt.tip,
                        artifacts=args["artifacts"], gate=args["gate"] if gate is None else gate)


@pytest.mark.parametrize("fault", ["gap", "stale", "liquidity"])
def test_fault_report_from_original_open_position_scenario(tmp_path, fault):
    args = args_for(tmp_path, time_stop=True, open_fault=fault)
    receipt = run_trial(**args)
    body = json.loads((args["artifacts"] / receipt.artifact).read_bytes())
    before = args["gate"].path.read_bytes()
    registry_before = args["registry"].path.read_bytes()
    report = _checked_report(args, receipt)
    assert report == _checked_report(args, receipt)
    assert args["gate"].path.read_bytes() == before
    assert args["registry"].path.read_bytes() == registry_before
    assert report["artifact"] == receipt.artifact and not report["qualified"]
    assert report["raw_depth_available"] is False
    cycle, = report["cycles"]
    if fault == "gap":
        assert report["coverage"] == "reconciled" and report["current_position"] == 0
        assert report["net"] == body["economics"]["net"]
        assert report["loss_over_initial_risk"] == body["loss_over_initial_risk"]
        stop, = cycle["stop_fills"]
        assert stop["fill_ticks"] == 50 and stop["receipt_at"] == 106 * H + 1
        assert stop["deviation_ticks"] == stop["confirmed_stop_ticks"] - 50 > 0
        assert Fraction(stop["signed_deviation"]) == Fraction(
            stop["deviation_ticks"] * stop["quantity"], 10)
        assert Fraction(cycle["beyond_configured_gap"]) > 0
        assert not cycle["additional_cash_adjustment"]
    elif fault == "stale":
        assert report["terminal_class"] == "integrity_failure"
        assert report["coverage"] == "observed reports" and report["net"] is None
        assert cycle["watchdog"]["events"] > 0
        assert cycle["watchdog"]["max_observed_age_ms"] > args["gate"].policy.max_age
        assert cycle["reduction"]["censored"]
    else:
        assert report["terminal_class"] == "unresolved_exposure"
        assert report["coverage"] == "observed reports" and report["net"] is None
        assert report["current_position"] == body["position"] != 0
        assert cycle["reduction"]["censored"] and cycle["reduction"]["wait_ms"] is None
        assert cycle["reduction"]["observed_wait_ms"] > 0


@pytest.mark.parametrize("changes,terminal", [
    (dict(silence=True, partial=True), "CANCELLED"),
    (dict(closeout=True, partial=True, tie=True), "EXPIRED"),
])
def test_confirmed_cancel_and_expiry_race(tmp_path, changes, terminal):
    args = args_for(tmp_path, **changes)
    receipt = run_trial(**args)
    report = _checked_report(args, receipt)
    cycle, = report["cycles"]
    cancel = cycle["cancellation"]
    assert cancel["resolution"] == terminal and cancel["requested_steps"] == 1
    assert cancel["wait_ms"] == args["friction"].latency_ms
    assert cancel["cancellation_confirmed"] == (terminal == "CANCELLED")
    assert not cancel["censored"] and cancel["entry_steps_reported_while_pending"] == 0
    assert cycle["reduction"]["resolved_at"] > cancel["request_at"]
    assert report["coverage"] == "reconciled" and report["current_position"] == 0


def test_idle_and_original_store_identity(tmp_path):
    args = args_for(tmp_path, breakout=False)
    receipt = run_trial(**args)
    report = _checked_report(args, receipt)
    assert report["coverage"] == "verified idle" and report["net"] == "0"
    assert report["cycles"] == [] and report["loss_over_initial_risk"] == []
    copy = tmp_path / "copy.grogrisk"
    shutil.copyfile(args["gate"].path, copy)
    with pytest.raises(ValueError, match="original store identity"):
        _checked_report(args, receipt, gate=Gate(copy, args["gate"].policy))
    with args["gate"]._transaction() as db:
        db.execute("UPDATE control SET clock=clock+1")
    with pytest.raises(ValueError, match="store mismatch"):
        _checked_report(args, receipt)
