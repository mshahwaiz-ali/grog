"""Actual common readiness from identical committed synthetic observation bytes."""

from dataclasses import replace

import pytest
from test_s1_comparison_report import _pair
from test_s1_replay import T10, H, tick

from grog.v2.continuous_performance import WindowEvidence
from grog.v2.research import Outcome
from grog.v2.s1_warmup import common_warmup_report
from grog.v2.trial_run import commit_trial, prepare_s1_trial, run_trial


def _run_idle(options):
    h1, s1 = options["H1"], options["S1"]
    primary = run_trial(**h1, causal_rotations=True)
    diagnostic = commit_trial(s1["registry"], prepare_s1_trial(**s1), artifacts=s1["artifacts"])
    assert all(r.outcome is Outcome.COMPLETE and r.reason == "no signal"
               for r in (primary, diagnostic))
    return dict(H1=primary, S1=diagnostic)


def _options(options, receipts):
    registries = {role: args["registry"] for role, args in options.items()}
    tips = {role: receipt.tip for role, receipt in receipts.items()}
    evidence = {role: WindowEvidence(args["registry"], args["attempt"], tips[role],
                                    args["artifacts"], args["gate"], args["source"],
                                    args["sessions"], root=args["root"],
                                    max_bytes=args["max_bytes"]) for role, args in options.items()}
    return dict(registries=registries, expected_tips=tips, evidence=evidence)


def test_short_window_cannot_supply_s1_warmup(tmp_path):
    events = [replace(tick(n, T10 + (n - 1) * H), bid_size_steps=2, ask_size_steps=2)
              for n in range(1, 4)]
    design, options = _pair(tmp_path, events, alignment=True)
    receipts = _run_idle(options)
    args = _options(options, receipts)
    report = common_warmup_report(design, **args)
    assert report["status"] == "insufficient warmup"
    result = report["alignment"]
    assert result["boundary"] is None and result["expected_bars"] == 3
    assert result["before"]["observations"] == 3 and result["before"]["h1_frames"] == 2
    assert result["before"]["s1_not_warm"] == 3 and not any(result["after"].values())
    assert result["unfinalized_start"] == T10 + 2 * H
    assert report["common_scored_start"] is report["paired_net_difference"] is None
    with pytest.raises(ValueError, match="uncommitted common warmup design"):
        common_warmup_report(replace(design, alignment=False), **args)
    missing = args["evidence"] | {"H1": replace(args["evidence"]["H1"], root=None)}
    assert common_warmup_report(design, **(args | {"evidence": missing}))["alignment"] is None
    withheld = {"H1": args["evidence"]["H1"]}
    assert common_warmup_report(design, **(args | {"evidence": withheld}))["alignment"] is None


def test_dense_neutral_stream_reaches_common_readiness_without_fills(tmp_path):
    # 250 complete H1 bars; every minute is present. Constant H1 closes and
    # ranges make S2 abstain, while M5 ATR remains positive and S1 bias neutral.
    minutes = 250 * 60
    events = []
    for i in range(minutes + 1):
        bid = 400000 + 20 * (i % 2)
        events.append(replace(tick(i + 1, T10 + i * 60000, bid=bid, ask=bid + 20),
                              bid_size_steps=2, ask_size_steps=2))
    design, options = _pair(tmp_path, events, alignment=True)
    receipts = _run_idle(options)
    args = _options(options, receipts)
    before = [(a["gate"].path.read_bytes(), a["registry"].path.read_bytes())
              for a in options.values()]
    report = common_warmup_report(design, **args)
    assert before == [(a["gate"].path.read_bytes(), a["registry"].path.read_bytes())
                      for a in options.values()]
    assert report["status"] == "observed common readiness"
    result = report["alignment"]
    assert result["boundary"] == dict(sequence=minutes + 1, available_ms=T10 + 250 * H)
    assert result["before"]["h1_frames"] == 249 and result["before"]["h1_eligible"] == 150
    assert result["before"]["s1_not_warm"] == minutes
    assert result["after"]["h1_frames"] == result["after"]["joint_h1_frames"] == 1
    assert result["after"]["s1_not_warm"] == result["after"]["s1_irregular"] == 0
    assert result["before"]["h1_signals"] == result["after"]["h1_signals"] == 0
    assert result["before"]["s1_ready"] == result["after"]["s1_ready"] == 0
    assert result["unfinalized_start"] == T10 + 250 * H
    assert report["common_scored_start"] is report["paired_net_difference"] is None
    assert report["ranking"] is None and not report["qualified"]
