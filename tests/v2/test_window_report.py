"""Original-store window results, not estimates from exit-session summaries."""

import json
import shutil
from dataclasses import replace
from fractions import Fraction

import pytest
from test_trial_entry import H
from test_trial_run import args_for

from grog.v2.research import Outcome
from grog.v2.risk import Gate
from grog.v2.trial_run import run_trial
from grog.v2.window_performance import performance_report


def _report(args, receipt, **overrides):
    options = {k: args[k] for k in ("artifacts", "gate", "source", "sessions")}
    options.update(overrides)
    return performance_report(args["registry"], args["attempt"], expected_tip=receipt.tip,
                              **options)


@pytest.mark.parametrize("partial", [False, True])
@pytest.mark.parametrize("close", [112, 200])
def test_window_reconciles_actual_fills_marks_and_periods(tmp_path, partial, close):
    args = args_for(tmp_path, closeout=True, partial=partial, closeout_bid=close,
                    periods=((0, 0),))
    receipt = run_trial(**args)
    body = json.loads((args["artifacts"] / receipt.artifact).read_bytes())
    before = args["gate"].path.read_bytes()
    registry_before = args["registry"].path.read_bytes()
    found = _report(args, receipt)
    assert found == _report(args, receipt)
    assert args["gate"].path.read_bytes() == before
    assert args["registry"].path.read_bytes() == registry_before
    assert found["coverage"] == "verified flat terminal" and not found["qualified"]
    result = found["performance"]
    assert result["period_coverage"] == "flat boundaries"
    trip, = body["trips"]
    observed = result["trip_diagnostics"]
    net = Fraction(trip["gross"]) - Fraction(trip["costs"])
    assert observed["trips"] == 1 and observed["winning_trips"] == int(net > 0)
    assert Fraction(observed["net_wins"]) == max(net, 0)
    assert Fraction(observed["net_losses"]) == max(-net, 0)
    assert Fraction(observed["sum_r"]) == net / Fraction(trip["initial_risk"])
    assert observed["observed_marks"] == body["marks"]["count"]
    assert {k: v for k, v in observed["observed_breaches"].items() if v} == (
        body["breached_mark_counts"])
    session, = result["sessions"]
    for key in ("gross", "fees", "net", "turnover"):
        assert session[key] == result["totals"][key] == body["economics"][key]
    assert session["closing"] == body["cash"] == body["marks"]["last"]
    expected_return = Fraction(session["net"]) / Fraction(session["opening"])
    assert session["return_fraction"] == str(expected_return)
    assert session["mark_count"] == body["marks"]["count"]
    assert session["exposure_ms"] == trip["exit_ms"] - trip["entry_ms"]
    assert session["step_ms"] == session["exposure_ms"] * (1 if partial else 2)
    assert result["drawdown"]["loss"] == body["marks"]["loss"]
    for group in (result["days"], result["weeks"]):
        row, = group
        assert row["complete_scheduled_period"] and row["net"] == session["net"]
    assert result["tail"]["mean_loss"] is None and result["tail"]["sessions"] == 1
    assert (Fraction(session["net"]) > 0) == (close == 200)


def test_multi_session_idle_with_explicit_risk_calendar(tmp_path):
    args = args_for(tmp_path, quiet="holiday", periods=((0, 0), (1, 0)))
    receipt = run_trial(**args)
    assert receipt.reason == "no signal"
    result = _report(args, receipt)["performance"]
    assert result["period_coverage"] == "flat boundaries"
    assert result["idle_sessions"] == result["no_exposure_sessions"] == 2
    assert result["scheduled_ms"] == 102 * H and result["exposure_fraction"] == "0"
    assert [row["net"] for row in result["days"]] == ["0", "0"]
    week, = result["weeks"]
    assert week["net"] == "0" and week["sessions"] == 2 and week["complete_scheduled_period"]
    assert all(row["opening"] == row["closing"] == "100000" and row["mark_count"] == 0
               for row in result["sessions"])
    assert result["tail"]["sessions"] == 2 and result["tail"]["mean_loss"] is None
    observed = result["trip_diagnostics"]
    assert observed["trips"] == observed["observed_marks"] == 0
    assert observed["net_wins"] == observed["net_losses"] == observed["sum_r"] == "0"
    assert not any(observed["observed_breaches"].values())


@pytest.mark.parametrize("changes,outcome,reason", [
    (dict(time_stop=True, open_fault="gap"), Outcome.COMPLETE, "reconciled synthetic replay"),
    (dict(silence=True), Outcome.FAILED, "halted"),
], ids=["completed-gap-loss", "halted-watchdog-loss"])
def test_flat_loss_is_not_discarded(tmp_path, changes, outcome, reason):
    args = args_for(tmp_path, **changes)
    receipt = run_trial(**args)
    body = json.loads((args["artifacts"] / receipt.artifact).read_bytes())
    assert receipt.outcome is outcome and receipt.reason == reason
    assert body["position"] == 0 and body["halted"] is (outcome is Outcome.FAILED)
    result = _report(args, receipt)
    assert result["coverage"] == "verified flat terminal"
    assert result["outcome"] is outcome and result["reason"] == reason
    assert result["performance"]["totals"]["net"] == body["economics"]["net"]
    assert Fraction(result["performance"]["totals"]["net"]) < 0
    observed = result["performance"]["trip_diagnostics"]
    assert observed["trips"] == len(body["trips"])
    assert Fraction(observed["net_losses"]) > Fraction(observed["net_wins"])
    assert observed["loss_excess_total"] == str(sum(
        (Fraction(x) for x in body["loss_over_initial_risk"]), Fraction(0)))
    assert result["performance"]["days"] is result["performance"]["weeks"] is None


def test_open_failure_has_no_period_returns(tmp_path):
    args = args_for(tmp_path)
    receipt = run_trial(**args)
    found = _report(args, receipt)
    assert found["reason"] == "unresolved exposure"
    assert found["coverage"] == "unavailable" and found["performance"] is None


def test_original_store_calendar_and_input_binding(tmp_path):
    args = args_for(tmp_path, closeout=True)
    receipt = run_trial(**args)
    wrong = replace(args["source"], input_sha256=args["registry"].plan.holdout.digest)
    with pytest.raises(ValueError, match="calendar or input binding"):
        _report(args, receipt, source=wrong)
    with pytest.raises(ValueError, match="calendar or input binding"):
        _report(args, receipt, source=replace(args["source"], adapter_version="different"))
    copy = tmp_path / "copy.grogrisk"
    shutil.copyfile(args["gate"].path, copy)
    with pytest.raises(ValueError, match="original store identity"):
        _report(args, receipt, gate=Gate(copy, args["gate"].policy))
    with args["gate"]._transaction() as db:
        db.execute("UPDATE control SET clock=clock+1")
    with pytest.raises(ValueError, match="store mismatch"):
        _report(args, receipt)
