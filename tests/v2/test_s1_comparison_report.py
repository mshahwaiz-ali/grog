"""Actual separately registered H1 and repeated S1 cells on the same inputs."""

import json
from dataclasses import replace
from fractions import Fraction

import pytest
from test_s1_repeat import _bundle, _filled_cycles, _quotes
from test_s1_replay import DELAY, FRICTION, T10, H, tick

from grog.v2.continuous_performance import WindowEvidence
from grog.v2.decision_stream import open_decisions
from grog.v2.research import Outcome, Registry
from grog.v2.s1_comparison import S1ComparisonDesign, s1_comparison_report
from grog.v2.strategy import Action, Rule, Strategy, decide
from grog.v2.trial_entry import simulator_pin
from grog.v2.trial_run import commit_trial, prepare_s1_trial, run_trial


def _pair(tmp_path, events, opening=None, *, alignment=False, scored=False):
    options, manifests = {}, {}
    primary = Strategy(Rule.S2)
    for role in ("H1", "S1"):
        folder = tmp_path / role
        folder.mkdir()
        args = _bundle(folder, events, opening=opening if role == "S1" else None)
        args.pop("policy")
        manifest, = (r.manifest for r in args["registry"].view(args["expected_tip"]).attempts)
        if role == "H1":
            pins = dict(manifest.pins)
            pins.update(strategy=primary.key, simulator=simulator_pin(
                FRICTION, True, checked=True, common_scored=scored))
            manifest = replace(manifest, pins=tuple(pins.items()))
            args.pop("first_postclose_delay_ms")
            args["strategy"] = primary
        elif scored:
            pins = dict(manifest.pins)
            pins["simulator"] = simulator_pin(FRICTION, True, checked=True, s1=True,
                                              repeat=True, common_scored=True)
            manifest = replace(manifest, pins=tuple(pins.items()))
        options[role], manifests[role] = args, manifest
    assert options["H1"]["source"] == options["S1"]["source"]
    assert options["H1"]["gate"].policy == options["S1"]["gate"].policy
    h1, s1 = manifests["H1"], manifests["S1"]
    base = replace(options["H1"]["registry"].plan, trials=(primary.key,), primary=primary.key,
                   profiles=(h1.profile,))
    design = S1ComparisonDesign(base, h1.phase, h1.fold, s1.profile, DELAY, FRICTION, True,
                                alignment=alignment, scored=scored)
    for role in ("H1", "S1"):
        args = options[role]
        plan = design.plan(role)
        registry = Registry.create(tmp_path / role / "matched.grogresearch", plan)
        manifest = replace(manifests[role], plan=plan.key)
        args.update(registry=registry, attempt=manifest.key,
                    expected_tip=registry.begin(manifest, expected_tip=plan.key))
        if scored:
            args["scoring_design"] = design
    return design, options


def _report(design, options, receipts=None, omit=()):
    registries = {role: args["registry"] for role, args in options.items()}
    tips = {role: args["expected_tip"] if receipts is None else receipts[role].tip
            for role, args in options.items()}
    evidence = {role: WindowEvidence(args["registry"], args["attempt"], tips[role],
                                    args["artifacts"], args["gate"], args["source"],
                                    args["sessions"])
                for role, args in options.items() if role not in omit}
    return s1_comparison_report(design, registries=registries, expected_tips=tips,
                                evidence=evidence)


def _h1_snapshot(args):
    # Mechanical test fixture only: find the first causal H1 decision, without orders.
    keys = ("expected_tip", "root", "max_bytes", "source", "sessions", "strategy")
    stream = {k: args[k] for k in keys}
    with open_decisions(args["registry"], args["attempt"], **stream) as steps:
        for step in steps:
            if step.frame is None:
                continue
            intent = decide(args["strategy"], step.frame, occupied=False, short_allowed=True,
                            entries_allowed=step.before_cutoff)
            if intent.action is Action.ENTER:
                q = step.observation
                return replace(args["snapshot"], observed=q.stamp.received_time_ms,
                               quote_observed=q.stamp.event_time_ms,
                               bid=q.bid_ticks, ask=q.ask_ticks)
    return args["snapshot"]


def _run(options):
    h1 = options["H1"]
    h1["snapshot"] = _h1_snapshot(h1)
    primary = run_trial(**h1, causal_rotations=True)
    s1 = options["S1"]
    diagnostic = commit_trial(s1["registry"], prepare_s1_trial(**s1), artifacts=s1["artifacts"])
    return {"H1": primary, "S1": diagnostic}


def test_shared_quiet_window_is_not_equal_scored_opportunity(tmp_path):
    events = [replace(tick(n, T10 + (n - 1) * H), bid_size_steps=2, ask_size_steps=2)
              for n in range(1, 4)]
    design, options = _pair(tmp_path, events)
    unfinished = _report(design, options)
    assert unfinished["status"] == "insufficient"
    assert all(r["coverage"] == "unfinished" for r in unfinished["paths"].values())
    receipts = _run(options)
    assert all(r.outcome is Outcome.COMPLETE and r.reason == "no signal"
               for r in receipts.values())
    before = {role: args["gate"].path.read_bytes() for role, args in options.items()}
    report = _report(design, options, receipts)
    assert report == _report(design, options, receipts)
    assert before == {role: args["gate"].path.read_bytes() for role, args in options.items()}
    assert report["status"] == "incomparable" and report["verdict"] == "INSUFFICIENT"
    assert report["observed_h1_minus_s1_net"] == "0"
    assert report["common_scored_start"] is report["paired_net_difference"] is None
    assert report["ranking"] is None and not report["qualified"]
    assert not report["holdout_access_authorized"] and not report["continuity_verified"]
    assert report["paths"]["H1"]["role"] == "primary"
    assert report["paths"]["S1"]["role"] == "diagnostic"
    for row in report["paths"].values():
        assert row["opening"] == row["closing"] == "100000"
        assert row["performance"]["totals"]["trips"] == 0
    absent = _report(design, options, receipts, omit=("S1",))
    assert absent["status"] == "insufficient" and absent["observed_h1_minus_s1_net"] is None
    assert absent["paths"]["H1"]["performance"]["totals"]["net"] == "0"
    with pytest.raises(ValueError, match="uncommitted S1 comparison plan"):
        _report(replace(design, delay_ms=DELAY + 1), options, receipts)
    with pytest.raises(ValueError, match="reused S1 comparison store"):
        bad = options | {"S1": options["S1"] | {"gate": options["H1"]["gate"]}}
        _report(design, bad, receipts)


def test_same_registered_bytes_retain_actual_s1_trade_without_ranking(tmp_path):
    events, opening = _filled_cycles(_quotes(15586), partial=False)
    events = events[:opening.stamp.arrival_sequence + 3]
    design, options = _pair(tmp_path, events, opening)
    receipts = _run(options)
    assert receipts["S1"].outcome is Outcome.COMPLETE
    body = json.loads((options["S1"]["artifacts"] / receipts["S1"].artifact).read_bytes())
    report = _report(design, options, receipts)
    s1 = report["paths"]["S1"]
    assert s1["performance"]["totals"]["trips"] == body["execution"]["closed"] == 1
    assert s1["performance"]["totals"]["net"] == body["economics"]["net"]
    assert s1["closing"] == body["cash"]
    h1 = report["paths"]["H1"]
    assert h1["outcome"] == receipts["H1"].outcome and h1["reason"] == receipts["H1"].reason
    if h1["outcome"] == "COMPLETE":
        expected = (Fraction(h1["performance"]["totals"]["net"])
                    - Fraction(body["economics"]["net"]))
        assert report["observed_h1_minus_s1_net"] == str(expected)
    else:
        assert report["verdict"] == "REJECT" and report["observed_h1_minus_s1_net"] is None
    assert report["ranking"] is report["paired_net_difference"] is None
    assert not report["qualified"] and not report["holdout_access_authorized"]
