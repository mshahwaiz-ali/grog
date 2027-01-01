"""Original linked forward artifacts, not a synthetic continuity flag."""

import json
from decimal import Decimal
from fractions import Fraction

import pytest
from test_linked_forward import CAPACITY, _prepare, _spec, _template
from test_research_input import H

from grog.v2.account_chain import ChainLog
from grog.v2.continuous_performance import WindowEvidence, continuous_report
from grog.v2.trial_run import run_linked_forward


def _window(name, part, contract):
    return dict(id=name, phase="FORWARD", start=part.window.start, end=part.window.end,
                contract=contract, capacity=CAPACITY)


def _run(log, prepared, name, *, predecessor=None, previous=None, previous_evidence=None):
    quote, args, book, manifest, part = prepared
    spec = _spec(args, book, manifest, part, window=name)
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


def test_original_linked_path_carries_loss_and_observes_idle(tmp_path):
    first = _prepare(tmp_path, "first", closeout=True, origin=3 * H,
                     contract_id="C1", contract_until=104 * H)
    quote, args, book, manifest, part = first
    strategy = args["strategy"].key
    start, end = 104 * H, 205 * H
    windows = (_window("loss", part, "C1"),
               dict(id="idle", phase="FORWARD", start=start, end=end,
                    contract="C2", capacity=CAPACITY))
    template = _template(book.contract.account, strategy, manifest.profile, windows)
    log = ChainLog.create(tmp_path / "chain.sqlite", template)
    loss, tip, original, carry = _run(log, first, "loss")
    cash = Fraction(loss["cash"])
    assert cash < 100000
    second = _prepare(tmp_path, "second", breakout=False, origin=start,
                      contract_id="C2", contract_until=end,
                      initial=Decimal(cash.numerator) / Decimal(cash.denominator),
                      carried_from=carry)
    idle, _, following, _ = _run(log, second, "idle", predecessor=tip,
                                 previous=book.contract, previous_evidence=original)
    assert idle["reason"] == "no signal"
    options = dict(expected_tip=log.tip(), strategy=strategy, scenario="BASE")
    report = continuous_report(log, **options, evidence={"loss": original, "idle": following})
    perf = report["performance"]
    assert report["continuity_verified"] and not report["incident"] and not report["qualified"]
    assert perf["closing"] == str(cash) and perf["net"] == str(cash - 100000)
    assert perf["drawdown"]["peak"] == "100000"
    assert perf["drawdown"]["longest_underwater_ms"] > 101 * H
    assert perf["risk_ratios"]["sharpe"] is None  # No pinned risk-day calendar.
    eligibility = report["windows"][1]["eligibility"]
    assert eligibility["observed_eligible_idle_sessions"] == 1
    assert eligibility["idle_coverage_complete"]
    prefix = continuous_report(log, **options, evidence={"loss": original})
    assert not prefix["continuity_verified"] and prefix["linked_windows"] == 1
    assert prefix["performance"]["closing"] == str(cash)
    with pytest.raises(ValueError, match="noncontiguous forward evidence"):
        continuous_report(log, **options, evidence={"idle": following})
    duplicate = _prepare(tmp_path, "duplicate", closeout=True, origin=3 * H,
                         contract_id="C1", contract_until=104 * H)
    other = ChainLog.create(tmp_path / "other.sqlite", template)
    _, _, substitute, _ = _run(other, duplicate, "loss")
    with pytest.raises(ValueError, match="registered chain binding"):
        continuous_report(log, **options, evidence={"loss": substitute})


def test_flat_halted_loss_remains_financial_evidence(tmp_path):
    prepared = _prepare(tmp_path, "halted", silence=True, origin=3 * H)
    _, args, book, manifest, part = prepared
    strategy = args["strategy"].key
    window = _window("loss", part, book.contract.grid.identity.contract_id)
    log = ChainLog.create(tmp_path / "chain.sqlite", _template(
        book.contract.account, strategy, manifest.profile, (window,)))
    body, _, evidence, _ = _run(log, prepared, "loss")
    assert body["outcome"] == "FAILED" and body["reason"] == "halted"
    report = continuous_report(log, expected_tip=log.tip(), strategy=strategy,
                               scenario="BASE", evidence={"loss": evidence})
    assert report["continuity_verified"] and report["incident"] and not report["qualified"]
    assert Fraction(report["performance"]["net"]) < 0
    assert report["performance"]["risk_ratios"]["sharpe"] is None
    assert report["windows"][0]["eligibility"]["coverage"] == "unavailable"
    missing = continuous_report(log, expected_tip=log.tip(), strategy=strategy,
                                scenario="BASE", evidence={})
    assert missing["incident"] and not missing["continuity_verified"]
    assert missing["performance"] is None
    assert missing["windows"][0]["status"] == "recorded halt; missing original evidence"
    assert missing["windows"][0]["reason"] == body["reason"]
