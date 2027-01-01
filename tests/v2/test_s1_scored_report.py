"""Checked execution starts flat at the jointly ready observation, not at a prior signal."""

import json
from dataclasses import replace
from fractions import Fraction

import pytest
from test_s1_comparison_report import _pair
from test_s1_repeat import _filled_cycles, _quotes, _rotation_accounts
from test_s1_replay import T10, H, tick
from test_s1_warmup_report import _options, _run_idle

from grog.v2.domain import _digest
from grog.v2.research import Outcome
from grog.v2.s1_scored import common_scored_report
from grog.v2.trial_run import commit_trial, prepare_s1_trial, run_trial
from grog.v2.window_performance import _performance_evidence


def test_short_scored_window_never_dispatches(tmp_path):
    events = [replace(tick(n, T10 + (n - 1) * H), bid_size_steps=2, ask_size_steps=2)
              for n in range(1, 4)]
    design, options = _pair(tmp_path, events, alignment=True, scored=True)
    h1 = options["H1"]
    missing = {k: v for k, v in h1.items() if k != "scoring_design"}
    with pytest.raises(ValueError, match="missing common scoring design"):
        run_trial(**missing, causal_rotations=True)
    assert h1["gate"].status().attempts == 0
    receipts = _run_idle(options)
    report = common_scored_report(design, **_options(options, receipts))
    assert report["status"] == "insufficient warmup"
    assert report["first_entries"] == {"H1": None, "S1": None}
    assert report["common_scored_start"] is report["observed_scored_h1_minus_s1_net"] is None
    assert report["scored_entries"] == {"H1": (), "S1": ()}
    coverage = report["scored_coverage"]
    only, = coverage["sessions"]
    assert only["status"] == "warmup" and coverage["complete_scored_sessions"] == 0
    assert only["observed_net"] == {"H1": "0", "S1": "0"}
    assert only["observed_scored_net_difference"] is None


def test_early_h1_signal_suppressed_and_actual_joint_boundary_fill(tmp_path):
    # The 101st completed hour has a genuine breakout during S1 warm-up.
    # The 250th has another, followed by an executable fill and a stop gap.
    minutes = 250 * 60
    events = []
    for i in range(minutes + 5):
        bid = 400000 + 20 * (i % 2)
        if i == 101 * 60 - 1 or minutes - 1 <= i <= minutes + 1:
            bid = 400100
        events.append(replace(tick(i + 1, T10 + i * 60000, bid=bid, ask=bid + 20),
                              bid_size_steps=2, ask_size_steps=2))
    design, options = _pair(tmp_path, events, alignment=True, scored=True)
    h1, s1 = options["H1"], options["S1"]
    opening = events[minutes]
    h1["snapshot"] = replace(h1["snapshot"], observed=opening.stamp.received_time_ms,
                             quote_observed=opening.stamp.event_time_ms,
                             bid=opening.bid_ticks, ask=opening.ask_ticks)
    primary = run_trial(**h1, causal_rotations=True)
    diagnostic = commit_trial(s1["registry"], prepare_s1_trial(**s1), artifacts=s1["artifacts"])
    assert primary.outcome is Outcome.COMPLETE
    assert diagnostic.outcome is Outcome.COMPLETE and diagnostic.reason == "no signal"
    body = json.loads((h1["artifacts"] / primary.artifact).read_bytes())
    assert h1["gate"].status().attempts == body["execution"]["closed"] == 1
    assert Fraction(body["economics"]["net"]) == Fraction(-52, 5)
    before = [(a["gate"].path.read_bytes(), a["registry"].path.read_bytes())
              for a in options.values()]
    report = common_scored_report(design, **_options(
        options, dict(H1=primary, S1=diagnostic)))
    assert before == [(a["gate"].path.read_bytes(), a["registry"].path.read_bytes())
                      for a in options.values()]
    boundary = dict(sequence=minutes + 1, available_ms=T10 + 250 * H)
    assert report["status"] == "verified common-boundary replay"
    assert report["common_scored_start"] == boundary
    assert report["first_entries"] == {"H1": boundary, "S1": None}
    aligned = report["readiness"]["alignment"]
    assert aligned["before"]["h1_signals"] >= 1 and aligned["after"]["h1_signals"] == 1
    assert report["observed_scored_h1_minus_s1_net"] == "-52/5"
    assert report["scored_entries"] == {
        "H1": (boundary | {"quote_digest": _digest(opening.canonical_record())},),
        "S1": (),
    }
    coverage = report["scored_coverage"]
    only, = coverage["sessions"]
    assert only["status"] == "partial warmup"
    assert only["observed_net"] == {"H1": "-52/5", "S1": "0"}
    assert only["observed_scored_net_difference"] is None
    assert only["entries"] == {"H1": 1, "S1": 0}
    assert only["finalized_bars"] == 250 and only["scheduled_bars"] == 251
    assert coverage["complete_scored_sessions"] == 0 and coverage["risk_days"] is None
    assert report["paired_net_difference"] is report["ranking"] is None
    assert not report["qualified"] and not report["holdout_access_authorized"]


def test_scored_s1_preserves_actual_frozen_fill(tmp_path):
    events, opening = _filled_cycles(_quotes(15586), partial=False)
    events = events[:opening.stamp.arrival_sequence + 3]
    _, options = _pair(tmp_path, events, opening, alignment=True, scored=True)
    args = options["S1"]
    receipt = commit_trial(args["registry"], prepare_s1_trial(**args), artifacts=args["artifacts"])
    assert receipt.outcome is Outcome.COMPLETE
    report, proof = _performance_evidence(
        args["registry"], args["attempt"], expected_tip=receipt.tip, artifacts=args["artifacts"],
        gate=args["gate"], source=args["source"], sessions=args["sessions"])
    boundary = proof["body"]["scored_alignment"]["boundary"]
    first = proof["first_entry"]
    assert boundary is not None and first["sequence"] >= boundary["sequence"]
    assert first["available_ms"] >= boundary["available_ms"]
    assert first["available_ms"] == opening.stamp.received_time_ms
    assert report["performance"]["totals"]["trips"] == 1


def test_scored_repeated_s1_retains_every_original_trigger(tmp_path):
    events, opening = _filled_cycles(_quotes(15586), partial=False)
    probe_dir = tmp_path / "probe"
    probe_dir.mkdir()
    _, probe_options = _pair(probe_dir, events, opening, alignment=True, scored=True)
    probe = probe_options["S1"]
    accounts = tuple(_rotation_accounts(probe, probe["gate"].policy))
    assert len(accounts) == 1
    _, options = _pair(tmp_path, events, opening, alignment=True, scored=True)
    args = options["S1"]
    prepared = prepare_s1_trial(**args, accounts=accounts)
    receipt = commit_trial(args["registry"], prepared, artifacts=args["artifacts"])
    assert receipt.outcome is Outcome.COMPLETE
    report, proof = _performance_evidence(
        args["registry"], args["attempt"], expected_tip=receipt.tip, artifacts=args["artifacts"],
        gate=args["gate"], source=args["source"], sessions=args["sessions"])
    entries = proof["scored_entries"]
    assert len(entries) == report["performance"]["totals"]["submitted"] == 2
    boundary = proof["body"]["scored_alignment"]["boundary"]
    by_sequence = {q.stamp.arrival_sequence: q for q in events}
    for entry, cycle in zip(entries, proof["history"].cycles, strict=True):
        quote = by_sequence[entry["sequence"]]
        assert entry["available_ms"] == quote.stamp.received_time_ms == cycle.created_at
        assert entry["quote_digest"] == _digest(quote.canonical_record())
        assert entry["sequence"] >= boundary["sequence"]
    assert entries[0]["sequence"] < entries[1]["sequence"]
