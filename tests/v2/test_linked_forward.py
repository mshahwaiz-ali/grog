"""Registered forward windows open from a verified chain, not from a supplied balance."""

import json
import sqlite3
from dataclasses import asdict
from fractions import Fraction

import pytest
from test_research_input import H
from test_trial_entry import setup

from grog.domain.ids import canonical_json
from grog.v2.account_chain import ChainLog
from grog.v2.cycle_history import read_history
from grog.v2.marked_statement import verify_bound_marks
from grog.v2.research import Phase
from grog.v2.trial_run import (
    opening_snapshot,
    recover_linked_forward,
    rotation_snapshot,
    run_linked_forward,
)

PIN = "ab" * 32


def _spec(args, book, manifest, part):
    return {
        "strategy": args["strategy"].key, "scenario": "BASE",
        "account": book.contract.account, "window": "forward", "phase": "FORWARD",
        "start": part.window.start, "end": part.window.end, "contract": (
            book.contract.grid.identity.contract_id),
        "book_scope": book.scope, "policy_key": args["gate"].policy.key,
        "predecessor": None, "profile": manifest.profile,
    }


def test_linked_forward_derives_cash_and_binds_mark_reasons(tmp_path):
    quote, args = setup(tmp_path / "cell", checked=True, closeout=True, phase=Phase.FORWARD,
                        origin=3 * H)
    folder = tmp_path / "artifacts"
    folder.mkdir()
    args.pop("snapshot")
    args.pop("checked")
    args["artifacts"] = folder
    book = args["gate"].policy.book
    manifest = args["registry"].view(args["expected_tip"]).attempts[0].manifest
    part = args["registry"].plan.partition(manifest.phase, manifest.fold)
    spec = _spec(args, book, manifest, part)
    window = {"id": "forward", "phase": "FORWARD", "start": part.window.start,
              "end": part.window.end, "contract": spec["contract"]}
    template = {
        "schema": "study-template-v1", "protocol": PIN, "source_tree": PIN, "lock": PIN,
        "calendar": PIN, "seed": 7, "genesis_equity": str(int(book.initial)),
        "account": spec["account"], "evidence": "SYNTHETIC", "qualified": False,
        "predecessor_rule": "immediate-prior-forward-v1",
        "pins": {"data": {"class": "verified-content", "label": "synthetic-fixture",
                          "value": PIN}},
        "chains": ({"strategy": spec["strategy"], "scenario": "BASE", "account": spec["account"],
                    "profile": spec["profile"], "windows": (window,)},),
    }
    log = ChainLog.create(tmp_path / "chain.sqlite", template)
    now = quote.stamp.received_time_ms
    derived = opening_snapshot(args["gate"].policy, args["ledger"], quote, now, side="BUY")
    rejected = {**spec, "oracle": {**asdict(derived), "equity": derived.equity - 1}}
    try:
        run_linked_forward(log, rejected, book=book, quote=quote, now=now,
                           chain_tip=log.tip(), **args)
    except ValueError as exc:
        assert "snapshot oracle" in str(exc)
    else:
        raise AssertionError("altered cash was accepted")
    assert log.verify()["chains"][spec["strategy"], "BASE", spec["account"]]["open"] is None
    receipt, _link = run_linked_forward(
        log, spec, book=book, quote=quote, now=now, chain_tip=log.tip(), **args)
    body = json.loads((folder / receipt.artifact).read_bytes())
    assert body["qualified"] is False and body["mark_evidence"]["bound"] is True
    assert body["mark_evidence"]["schema"] == "mark-v2"
    assert body["cost_explanation"]["qualified"] is False
    assert body["cost_explanation"]["shortfall"] == "unknown"
    curve = log.performance_curve(spec["strategy"], "BASE")
    assert curve["qualified"] is False and curve["cash"] == body["cash"]
    assert curve["cash"] != template["genesis_equity"]
    archived = read_history(args["gate"], expected_tip=body["archive"])
    rotated = rotation_snapshot(args["gate"].policy, archived, quote, quote.stamp.received_time_ms,
                                side="BUY")
    assert rotated.equity == int(Fraction(body["cash"]) / Fraction(book.quantum))
    with sqlite3.connect(args["gate"].path) as db:
        seq, reason = db.execute(
            """SELECT seq,reason FROM audit WHERE reason LIKE '["mark-v2",%' LIMIT 1"""
        ).fetchone()
        altered = json.loads(reason)
        altered[-1] = ["daily"]
        db.execute("UPDATE audit SET reason=? WHERE seq=?", (canonical_json(altered), seq))
    with pytest.raises(ValueError, match="mark reasons"):
        verify_bound_marks(args["gate"])


def test_open_binding_runs_once_and_a_started_gate_is_not_sent_again(tmp_path):
    quote, args = setup(tmp_path / "cell", checked=True, closeout=True, phase=Phase.FORWARD,
                        origin=3 * H)
    folder = tmp_path / "artifacts"
    folder.mkdir()
    args.pop("snapshot")
    args.pop("checked")
    args["artifacts"] = folder
    book = args["gate"].policy.book
    manifest = args["registry"].view(args["expected_tip"]).attempts[0].manifest
    part = args["registry"].plan.partition(manifest.phase, manifest.fold)
    spec = _spec(args, book, manifest, part)
    window = {"id": "forward", "phase": "FORWARD", "start": part.window.start,
              "end": part.window.end, "contract": spec["contract"]}
    template = {
        "schema": "study-template-v1", "protocol": PIN, "source_tree": PIN, "lock": PIN,
        "calendar": PIN, "seed": 7, "genesis_equity": str(int(book.initial)),
        "account": spec["account"], "evidence": "SYNTHETIC", "qualified": False,
        "predecessor_rule": "immediate-prior-forward-v1",
        "pins": {"data": {"class": "verified-content", "label": "synthetic-fixture",
                          "value": PIN}},
        "chains": ({"strategy": spec["strategy"], "scenario": "BASE", "account": spec["account"],
                    "profile": spec["profile"], "windows": (window,)},),
    }
    log = ChainLog.create(tmp_path / "chain.sqlite", template)
    now = quote.stamp.received_time_ms
    log.bind(
        {**spec, "observed": now}, expected_tip=log.tip(), book=book, quote={
            "available": quote.stamp.available_at_ms, "bid": quote.bid_ticks,
            "ask": quote.ask_ticks})
    with sqlite3.connect(args["gate"].path) as db:
        db.execute("INSERT INTO intents VALUES('started','{}','{}',1)")
    with pytest.raises(ValueError, match="interrupted execution"):
        recover_linked_forward(log, spec, book=book, quote=quote, now=now, **args)
    with sqlite3.connect(args["gate"].path) as db:
        db.execute("DELETE FROM intents")
    receipt, _link = recover_linked_forward(
        log, spec, book=book, quote=quote, now=now, **args)
    assert receipt.outcome.value == "COMPLETE"
    with pytest.raises(ValueError, match="missing binding"):
        recover_linked_forward(log, spec, book=book, quote=quote, now=now, **args)
