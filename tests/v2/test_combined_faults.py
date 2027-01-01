"""Combined calendar cancellation, gap and liquidity faults in checked H1 replay."""

import json
from fractions import Fraction

import pytest
from test_calendar_execution import T, _calendar, _release, _reports
from test_trial_run import args_for

from grog.v2.depth_evidence import depth_report
from grog.v2.evaluation import Stress
from grog.v2.fault_evidence import fault_report
from grog.v2.lifecycle import Action
from grog.v2.research import Outcome
from grog.v2.trial_run import read_receipt, run_trial
from grog.v2.window_performance import performance_report


@pytest.mark.parametrize("stress", [Stress.BASE, Stress.ADVERSE])
@pytest.mark.parametrize("recovered", [True, False], ids=["delayed-stop", "no-exit-depth"])
def test_partial_calendar_cancel_gap_and_exit_depth(tmp_path, stress, recovered):
    # The first fill is one of two reserved steps at T+5 receipt time.
    # A newly published earlier cutoff requests cancellation and reduction at T+6.
    # The T+7 receipt touches the stop without executable bid depth, while the
    # remainder is still pending. Cancellation confirms at T+8, not at request.
    # Only the recovery branch supplies an executable bid again, at T+10 receipt.
    calendar = _calendar(_release(1000), _release(6, available=T + 6, revision=2))
    ticks = ((5, 110, 2, 0), (6, 50, 0, 0), (8, 50, 0, 0),
             (9, 55, 1 if recovered else 0, 0))
    args = args_for(tmp_path, partial=True, stress=stress, event_calendar=calendar,
                    event_ticks=ticks)
    receipt = run_trial(**args)
    gate = args["gate"]
    body = json.loads((args["artifacts"] / receipt.artifact).read_bytes())
    assert receipt.outcome is Outcome.FAILED and gate.status().halted
    assert gate.status().attempts == 1 and body["qualified"] is False
    assert body["event_calendar"] == calendar.key
    expected = [(Action.ACK, T + 3), (Action.ENTRY, T + 5),
                (Action.CANCEL_REQUEST, T + 6), (Action.REDUCE, T + 6),
                (Action.TRIGGER, T + 7), (Action.CANCELLED, T + 8)]
    if recovered:
        expected.append((Action.STOP, T + 10))
    reports = _reports(gate)
    assert [(r.action, r.at) for r in reports] == expected
    entry = reports[1].deal
    assert entry.steps == 1 and entry.ticks == (111 if stress is Stress.BASE else 112)
    assert body["pending"] == 0 and body["unknown"] is False
    assert body["position"] == (0 if recovered else 1)

    before = gate.path.read_bytes(), args["registry"].path.read_bytes()
    common = dict(expected_tip=receipt.tip, artifacts=args["artifacts"], gate=gate)
    scope = dict(source=args["source"], sessions=args["sessions"], event_calendar=calendar)
    registry, attempt = args["registry"], args["attempt"]
    fault = fault_report(registry, attempt, **common)
    depth = depth_report(registry, attempt, **common, **scope, root=args["root"],
                         max_bytes=args["max_bytes"])
    performance = performance_report(registry, attempt, **common, **scope)
    assert (gate.path.read_bytes(), registry.path.read_bytes()) == before
    assert all(r["artifact"] == receipt.artifact and not r["qualified"]
               for r in (fault, depth, performance))
    cycle, = fault["cycles"]
    cancellation = cycle["cancellation"]
    assert cancellation["request_at"] == T + 6 and cancellation["resolved_at"] == T + 8
    assert cancellation["wait_ms"] == 2 and cancellation["requested_steps"] == 1
    assert cancellation["cancellation_confirmed"] and not cancellation["censored"]
    assert cancellation["entry_steps_reported_while_pending"] == 0
    episode, = cycle["stop_episodes"]
    assert episode["request_at"] == T + 7 and episode["trigger_without_fill"]
    assert depth["coverage"] == "matched marked observations"
    observed, = depth["observations"]["cycles"]
    assert observed["confirmed_stop_touch"]["raw_zero"] >= 2
    assert observed["open_side"]["raw_zero"] >= 2
    assert not depth["observations"]["fill_inference"]
    assert not cycle["additional_cash_adjustment"]
    if recovered:
        assert receipt.reason == "halted" and fault["terminal_class"] == "protective_halt"
        assert fault["coverage"] == "reconciled" and fault["current_position"] == 0
        assert episode["first_fill_at"] == episode["resolved_at"] == T + 10
        assert episode["first_fill_wait_ms"] == episode["wait_ms"] == 3
        assert not episode["censored"] and cycle["reduction"]["wait_ms"] == 4
        exit_price = 55 if stress is Stress.BASE else 54
        stop, = cycle["stop_fills"]
        assert stop["fill_ticks"] == exit_price and stop["quantity"] == 1
        assert Fraction(cycle["beyond_configured_gap"]) > 0
        # Independent executable prices and the known four-dollar round-trip charge.
        gross = Fraction(exit_price - entry.ticks, 10)
        net = gross - 4
        assert Fraction(body["economics"]["gross"]) == gross
        assert body["economics"]["fees"] == "4"
        assert Fraction(body["cash"]) == 100000 + net
        assert Fraction(body["loss_over_initial_risk"][0]) > 0
        assert fault["net"] == str(net) and performance["coverage"] == "verified flat terminal"
        assert performance["performance"]["totals"]["net"] == str(net)
        assert performance["performance"]["trip_diagnostics"]["net_losses"] == str(-net)
        assert body["missed_execution"]["missed_steps"] == 1
        assert body["missed_execution"]["opportunity_net"] is None
    else:
        assert receipt.reason == "unresolved exposure"
        assert fault["terminal_class"] == "unresolved_exposure"
        assert fault["current_position"] == 1 and fault["current_pending"] == 0
        assert fault["net"] is None and fault["coverage"] == "observed reports"
        assert episode["censored"] and episode["first_fill_at"] is None
        assert episode["wait_ms"] is None and episode["observed_wait_ms"] > 0
        assert cycle["stop_fills"] == [] and cycle["reduction"]["censored"]
        assert cycle["watchdog"]["events"] > 0
        assert performance["performance"] is None and "economics" not in body
    assert read_receipt(registry, attempt, expected_tip=receipt.tip,
                        artifacts=args["artifacts"]) == receipt
    with pytest.raises(ValueError, match="terminal"):
        run_trial(**(args | {"expected_tip": receipt.tip}))
    assert gate.status().attempts == 1
