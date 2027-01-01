"""Registered forward windows open from a verified chain, not from a supplied balance."""

import json
import sqlite3
from dataclasses import asdict, replace
from decimal import Decimal
from fractions import Fraction

import pytest
from test_research_input import H
from test_trial_entry import setup

from grog.domain.ids import canonical_json
from grog.v2.account_chain import ChainLog
from grog.v2.continuous_performance import WindowEvidence
from grog.v2.cycle_history import read_history
from grog.v2.evaluation import Stress
from grog.v2.marked_statement import verify_bound_marks
from grog.v2.research import MAX_ATTEMPTS, Phase
from grog.v2.trial_run import (
    opening_snapshot,
    recover_linked_forward,
    rotation_snapshot,
    run_linked_forward,
    run_registered_forward,
)

PIN = "ab" * 32
CAPACITY = dict(attempts=1, cycles=2, bars=128, archive_bytes=262144,
                terminal_bytes=65536, claim_bytes=4095)


def _spec(args, book, manifest, part, *, scenario="BASE", window="forward"):
    return {
        "strategy": args["strategy"].key, "scenario": scenario,
        "account": book.contract.account, "window": window, "phase": "FORWARD",
        "start": part.window.start, "end": part.window.end, "contract": (
            book.contract.grid.identity.contract_id),
        "book_scope": book.scope, "policy_key": args["gate"].policy.key,
        "predecessor": None, "profile": manifest.profile,
    }


def _prepare(tmp, name, **kwargs):
    root = tmp / name
    root.mkdir()
    quote, args = setup(root, checked=True, phase=Phase.FORWARD, **kwargs)
    folder = root / "artifacts"
    folder.mkdir()
    args.pop("snapshot")
    args.pop("checked")
    args["artifacts"] = folder
    book = args["gate"].policy.book
    manifest = args["registry"].view(args["expected_tip"]).attempts[0].manifest
    part = args["registry"].plan.partition(manifest.phase, manifest.fold)
    return quote, args, book, manifest, part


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
    window = {"capacity": CAPACITY, "id": "forward", "phase": "FORWARD", "start": part.window.start,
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
    assert body["capacity"] == CAPACITY
    assert body["qualified"] is False and body["mark_evidence"]["bound"] is True
    assert body["mark_evidence"]["schema"] == "mark-v2"
    cost = body["cost_explanation"]
    assert cost["qualified"] is False
    assert body["cost_schema"] == "cost-attribution-v4"
    # The scheduled closeout is timer-driven: no authenticated exit decision quote.
    # Arrival-to-fill execution remains known; do not invent the missing benchmark.
    assert cost["shortfall"] == "unknown"
    assert cost["reconciliation_residual"] == "0"
    entry, exit_row = cost["attribution"]
    assert (entry["action"], exit_row["action"]) == ("ENTRY", "EXIT")
    assert entry["decision_kind"] == "entry"
    assert entry["shortfall"] is not None
    assert Fraction(entry["spread"]) == (
        Fraction(entry["decision_ask"] - entry["decision_bid"], 2)
        * entry["quantity"] * Fraction(entry["multiplier"])
    )
    assert all(exit_row[key] is None for key in (
        "decision_kind", "decision_seq", "decision_at", "decision_quote_at",
        "decision_bid", "decision_ask", "spread", "delay", "shortfall",
    ))
    assert exit_row["execution"] is not None
    assert cost["coverage"] == dict(spread=1, delay=1, execution=2, complete=1, fills=2)
    assert cost["known_components"] == dict(
        spread=entry["spread"], delay=entry["delay"],
        execution=str(Fraction(entry["execution"]) + Fraction(exit_row["execution"])),
    )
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


def _template(account, strategy, profile, windows):
    return {
        "schema": "study-template-v1", "protocol": PIN, "source_tree": PIN, "lock": PIN,
        "calendar": PIN, "seed": 7, "genesis_equity": "100000",
        "account": account, "evidence": "SYNTHETIC", "qualified": False,
        "predecessor_rule": "immediate-prior-forward-v1",
        "pins": {"data": {"class": "verified-content", "label": "synthetic-fixture",
                          "value": PIN}},
        "chains": tuple({"strategy": strategy, "scenario": scenario, "account": account,
                         "profile": profile, "windows": windows} for scenario in (
                             "BASE", "ADVERSE")),
    }


def test_second_entry_uses_the_archived_account(tmp_path):
    quote, args = setup(tmp_path / "cell", checked=True, repeated=True, phase=Phase.FORWARD,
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
    window = {"capacity": CAPACITY, "id": "forward", "phase": "FORWARD", "start": part.window.start,
              "end": part.window.end, "contract": spec["contract"]}
    log = ChainLog.create(tmp_path / "chain.sqlite", _template(
        spec["account"], spec["strategy"], spec["profile"], (window,)))
    now = quote.stamp.received_time_ms
    try:
        run_linked_forward(log, spec, book=book, quote=quote, now=now, chain_tip=log.tip(),
                           **args)
    except ValueError as exc:
        assert "unresolved link" in str(exc)
    else:
        raise AssertionError("an open second position was carried")
    assert args["gate"].status().attempts == 2
    with sqlite3.connect(args["gate"].path) as db:
        live = json.loads(db.execute("SELECT snapshot FROM intents").fetchone()[0])
        archived = db.execute("SELECT count(*) FROM cycle_archive").fetchone()[0]
        attempts = db.execute("SELECT count(*) FROM attempts").fetchone()[0]
    assert archived == 1 and attempts == 2
    assert live["equity"] == 9998980 and live["peak"] >= 10000000
    assert live["equity"] < live["peak"]
    state = log.verify()["chains"][spec["strategy"], "BASE", spec["account"]]
    assert state["open"] is None and state["halted"]
    incident, = state["slots"]
    assert incident["window"] == "forward" and incident["status"] == "incident"
    assert incident["risk_at_record"]["attempts"] == 2
    assert "cash" not in incident


def test_two_closed_entries_carry_one_account(tmp_path):
    quote, args = setup(tmp_path / "cell", checked=True, repeated=True, second_flat=True,
                        phase=Phase.FORWARD, origin=3 * H)
    folder = tmp_path / "artifacts"
    folder.mkdir()
    args.pop("snapshot")
    args.pop("checked")
    args["artifacts"] = folder
    book = args["gate"].policy.book
    manifest = args["registry"].view(args["expected_tip"]).attempts[0].manifest
    part = args["registry"].plan.partition(manifest.phase, manifest.fold)
    spec = _spec(args, book, manifest, part)
    window = {"capacity": CAPACITY, "id": "forward", "phase": "FORWARD", "start": part.window.start,
              "end": part.window.end, "contract": spec["contract"]}
    log = ChainLog.create(tmp_path / "chain.sqlite", {
        "schema": "study-template-v1", "protocol": PIN, "source_tree": PIN, "lock": PIN,
        "calendar": PIN, "seed": 7, "genesis_equity": "100000",
        "account": spec["account"], "evidence": "SYNTHETIC", "qualified": False,
        "predecessor_rule": "immediate-prior-forward-v1",
        "pins": {"data": {"class": "verified-content", "label": "synthetic-fixture",
                          "value": PIN}},
        "chains": ({"strategy": spec["strategy"], "scenario": "BASE",
                    "account": spec["account"], "profile": spec["profile"],
                    "windows": (window,)},),
    })
    now = quote.stamp.received_time_ms
    receipt, _link = run_linked_forward(
        log, spec, book=book, quote=quote, now=now, chain_tip=log.tip(), **args)
    body = json.loads((folder / receipt.artifact).read_bytes())
    assert receipt.reason == "reconciled synthetic replay"
    assert len(body["trips"]) == 2 and body["execution"]["submitted"] == 2
    assert body["position"] == 0 and body["cost_explanation"]["reconciliation_residual"] == "0"
    curve = log.performance_curve(spec["strategy"], "BASE")
    assert curve["qualified"] is False and curve["cash"] == body["cash"]
    assert curve["cash"] != "100000"

    from grog.v2.window_performance import performance_report

    options = {k: args[k] for k in ("artifacts", "gate", "source", "sessions")}
    report = performance_report(args["registry"], args["attempt"], expected_tip=receipt.tip,
                                **options)
    observed = report["performance"]["trip_diagnostics"]
    nets = [Fraction(t["gross"]) - Fraction(t["costs"]) for t in body["trips"]]
    assert observed["trips"] == 2
    assert Fraction(observed["net_wins"]) == sum(max(net, 0) for net in nets)
    assert Fraction(observed["net_losses"]) == sum(max(-net, 0) for net in nets)
    assert observed["holding_ms"] == sum(t["exit_ms"] - t["entry_ms"] for t in body["trips"])


def test_open_binding_runs_once_and_a_started_gate_is_not_sent_again(tmp_path, monkeypatch):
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
    window = {"capacity": CAPACITY, "id": "forward", "phase": "FORWARD", "start": part.window.start,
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
    def interrupt(**kwargs):
        raise InterruptedError

    with monkeypatch.context() as patch:
        patch.setattr("grog.v2.trial_run.run_trial", interrupt)
        with pytest.raises(InterruptedError):
            run_linked_forward(log, spec, book=book, quote=quote, now=now, chain_tip=log.tip(),
                               **args)
    with pytest.raises(ValueError, match="opening binding"):
        recover_linked_forward(log, spec, book=book, quote=quote, now=now + 1, **args)
    with pytest.raises(ValueError, match="opening binding"):
        recover_linked_forward(log, dict(spec, predecessor=PIN), book=book, quote=quote,
                               now=now, **args)
    for changed in ({"quote": replace(quote, bid_size_steps=quote.bid_size_steps + 1)},
                    {"side": "SELL"}):
        with pytest.raises(ValueError, match="opening binding"):
            recover_linked_forward(log, spec, book=book, now=now,
                                   **(args | {"quote": quote} | changed))
    other = tmp_path / "substituted"
    other.mkdir()
    with pytest.raises(ValueError, match="opening binding"):
        recover_linked_forward(log, spec, book=book, quote=quote, now=now,
                               **(args | {"artifacts": other}))
    assert not list(other.iterdir())
    with pytest.raises(ValueError, match="capacity binding"):
        recover_linked_forward(log, dict(spec, forecast_cycles=1), book=book,
                               quote=quote, now=now, **args)
    assert not args["gate"].status().attempts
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


def _one_chain(path, spec, window, *, extra_windows=()):
    return ChainLog.create(path, {
        "schema": "study-template-v1", "protocol": PIN, "source_tree": PIN, "lock": PIN,
        "calendar": PIN, "seed": 7, "genesis_equity": "100000",
        "account": spec["account"], "evidence": "SYNTHETIC", "qualified": False,
        "predecessor_rule": "immediate-prior-forward-v1",
        "pins": {"data": {"class": "verified-content", "label": "synthetic-fixture",
                          "value": PIN}},
        "chains": ({"strategy": spec["strategy"], "scenario": spec["scenario"],
                    "account": spec["account"], "profile": spec["profile"],
                    "windows": (window, *extra_windows)},),
    })


def test_over_cap_forecast_does_not_bind(tmp_path):
    quote, args, book, manifest, part = _prepare(
        tmp_path, "cell", closeout=True, origin=3 * H)
    spec = _spec(args, book, manifest, part)
    window = {"capacity": CAPACITY, "id": "forward", "phase": "FORWARD", "start": part.window.start,
              "end": part.window.end, "contract": spec["contract"]}
    log = _one_chain(tmp_path / "chain.sqlite", spec, window)
    spec["forecast_attempts"] = MAX_ATTEMPTS + 1
    tip = log.tip()
    with pytest.raises(ValueError, match="explicit capacity stop"):
        run_linked_forward(log, spec, book=book, quote=quote,
                           now=quote.stamp.received_time_ms, chain_tip=tip, **args)
    assert log.tip() == tip and log.verify()["chains"][
        spec["strategy"], "BASE", spec["account"]]["open"] is None


def test_forward_paths_keep_independent_risk_history(tmp_path):
    gain_at, idle_at, roll_at = 3 * H, 104 * H, 205 * H
    span, roll_end = idle_at + 101 * H, roll_at + 101 * H

    def prepare(name, **kwargs):
        kwargs.pop("window", None)
        return _prepare(tmp_path, name, **kwargs)

    def run(log, scenario, predecessor, carried, previous, name, **kwargs):
        window = kwargs.pop("window")
        quote, args, book, manifest, part = prepare(name, carried_from=carried, **kwargs)
        spec = _spec(args, book, manifest, part, scenario=scenario, window=window)
        spec["predecessor"] = predecessor
        if previous is not None:
            spec["previous"] = previous
        receipt, link = run_linked_forward(
            log, spec, book=book, quote=quote, now=quote.stamp.received_time_ms,
            chain_tip=log.tip(),
            previous_evidence=None if carried is None else carried["evidence"], **args)
        body = json.loads((args["artifacts"] / receipt.artifact).read_bytes())
        original = WindowEvidence(args["registry"], args["attempt"], receipt.tip,
                                  args["artifacts"], args["gate"], args["source"], args["sessions"])
        carried_next = dict(registry=args["registry"], attempt=args["attempt"], receipt=receipt,
                            artifacts=args["artifacts"], gate=args["gate"], now=part.window.end,
                            evidence=original)
        return body, link, carried_next, book

    base_quote, base_args, base_book, base_manifest, base_part = prepare(
        "base-shape", closeout=True, origin=gain_at, contract_id="C1", contract_until=span)
    adverse_manifest = prepare(
        "adverse-shape", closeout=True, origin=gain_at, contract_id="C1", contract_until=span,
        stress=Stress.ADVERSE)[3]
    idle_part = prepare(
        "idle-shape", origin=idle_at, breakout=False, contract_id="C1", contract_from=0,
        contract_until=span)[4]
    roll_part = prepare(
        "roll-shape", origin=roll_at, closeout=True, contract_id="C2", contract_until=roll_end)[4]
    windows = (
        {"capacity": CAPACITY, "id": "gain", "phase": "FORWARD", "start": base_part.window.start,
         "end": base_part.window.end, "contract": "C1"},
        {"capacity": CAPACITY, "id": "idle", "phase": "FORWARD", "start": idle_part.window.start,
         "end": idle_part.window.end, "contract": "C1"},
        {"capacity": CAPACITY, "id": "roll", "phase": "FORWARD", "start": roll_part.window.start,
         "end": roll_part.window.end, "contract": "C2"},
    )
    account = base_book.contract.account
    strategy = base_args["strategy"].key
    template = {
        "schema": "study-template-v1", "protocol": PIN, "source_tree": PIN, "lock": PIN,
        "calendar": PIN, "seed": 7, "genesis_equity": "100000",
        "account": account, "evidence": "SYNTHETIC", "qualified": False,
        "predecessor_rule": "immediate-prior-forward-v1",
        "pins": {"data": {"class": "verified-content", "label": "synthetic-fixture",
                          "value": PIN}},
        "chains": (
            {"strategy": strategy, "scenario": "BASE", "account": account,
             "profile": base_manifest.profile, "windows": windows},
            {"strategy": strategy, "scenario": "ADVERSE", "account": account,
             "profile": adverse_manifest.profile, "windows": windows},
        ),
    }
    log = ChainLog.create(tmp_path / "paths.sqlite", template)
    tips = {"BASE": None, "ADVERSE": None}
    carried = {"BASE": None, "ADVERSE": None}
    books = {}
    peaks = {}
    shared = dict(closeout=True, origin=gain_at, contract_id="C1", contract_until=span)
    base_body, tips["BASE"], carried["BASE"], books["BASE"] = run(
        log, "BASE", None, None, None, "base-gain", window="gain", **shared)
    adverse_body, tips["ADVERSE"], carried["ADVERSE"], books["ADVERSE"] = run(
        log, "ADVERSE", None, None, None, "adverse-gain", window="gain",
        stress=Stress.ADVERSE, **shared)
    assert base_body["cash"] != "100000" and adverse_body["cash"] != base_body["cash"]
    peaks["BASE"] = log.verify()["chains"][strategy, "BASE", account]["peak"]
    assert peaks["BASE"] == Fraction(100000)
    stale, args, book, manifest, part = prepare(
        "stale", window="idle", origin=idle_at, breakout=False, contract_id="C1",
        contract_from=0, contract_until=span,
        initial=Decimal(Fraction(base_body["cash"]).numerator) / Decimal(
            Fraction(base_body["cash"]).denominator),
        carried_from=carried["BASE"])
    stale_spec = _spec(args, book, manifest, part, window="idle")
    stale_spec["predecessor"] = None
    with pytest.raises(ValueError, match="stale parent"):
        run_linked_forward(log, stale_spec, book=book, quote=stale,
                           now=stale.stamp.received_time_ms, chain_tip=log.tip(), **args)
    idle_body, tips["BASE"], carried["BASE"], books["BASE"] = run(
        log, "BASE", tips["BASE"], carried["BASE"], None, "base-idle", window="idle",
        origin=idle_at, breakout=False, contract_id="C1", contract_from=0, contract_until=span,
        initial=Decimal(Fraction(base_body["cash"]).numerator) / Decimal(
            Fraction(base_body["cash"]).denominator))
    assert idle_body["reason"] == "no signal" and "economics" not in idle_body
    assert str(log.verify()["chains"][strategy, "BASE", account]["cash"]) == base_body["cash"]
    assert log.verify()["chains"][strategy, "BASE", account]["peak"] == peaks["BASE"]
    adverse_cash = Fraction(adverse_body["cash"])
    idle_adverse, tips["ADVERSE"], carried["ADVERSE"], books["ADVERSE"] = run(
        log, "ADVERSE", tips["ADVERSE"], carried["ADVERSE"], None, "adverse-idle",
        window="idle", origin=idle_at, breakout=False, stress=Stress.ADVERSE,
        contract_id="C1", contract_from=0, contract_until=span,
        initial=Decimal(adverse_cash.numerator) / Decimal(adverse_cash.denominator))
    assert idle_adverse["reason"] == "no signal"
    roll_initial = Decimal(Fraction(base_body["cash"]).numerator) / Decimal(
        Fraction(base_body["cash"]).denominator)
    roll_body, _tip, roll_carried, roll_book = run(
        log, "BASE", tips["BASE"], carried["BASE"], books["BASE"].contract, "base-roll",
        window="roll", origin=roll_at, closeout=True, contract_id="C2", contract_until=roll_end,
        initial=roll_initial)
    state = log.verify()["chains"][strategy, "BASE", account]
    assert roll_body["position"] == 0 and state["contract"] == "C2"
    assert state["peak"] == peaks["BASE"] and str(state["cash"]) == roll_body["cash"]
    assert roll_book.contract.grid.identity.contract_id == "C2"
    assert roll_carried["gate"].carried().rewarm is True
    with pytest.raises(ValueError, match="partial path"):
        log.performance_curve(strategy, "ADVERSE")
    halted_quote, halted_args, halted_book, halted_manifest, halted_part = prepare(
        "halt", silence=True, origin=gain_at)
    halted_spec = _spec(halted_args, halted_book, halted_manifest, halted_part, scenario="SEVERE",
                        window="loss")
    later = {"capacity": CAPACITY, "id": "blocked", "phase": "FORWARD",
             "start": halted_part.window.end,
             "end": halted_part.window.end + 101 * H, "contract": halted_spec["contract"]}
    first = {"capacity": CAPACITY, "id": "loss", "phase": "FORWARD",
             "start": halted_part.window.start,
             "end": halted_part.window.end, "contract": halted_spec["contract"]}
    halted_log = ChainLog.create(tmp_path / "halt.sqlite", {
        "schema": "study-template-v1", "protocol": PIN, "source_tree": PIN, "lock": PIN,
        "calendar": PIN, "seed": 7, "genesis_equity": "100000",
        "account": halted_spec["account"], "evidence": "SYNTHETIC", "qualified": False,
        "predecessor_rule": "immediate-prior-forward-v1",
        "pins": {"data": {"class": "verified-content", "label": "synthetic-fixture",
                          "value": PIN}},
        "chains": ({"strategy": halted_spec["strategy"], "scenario": "SEVERE",
                    "account": halted_spec["account"], "profile": halted_spec["profile"],
                    "windows": (first, later)},),
    })
    halted_receipt, _link = run_linked_forward(
        halted_log, halted_spec, book=halted_book, quote=halted_quote,
        now=halted_quote.stamp.received_time_ms, chain_tip=halted_log.tip(), **halted_args)
    assert halted_receipt.reason == "halted"
    blocked = {**halted_spec, "window": "blocked"}
    with pytest.raises(ValueError, match="halted path"):
        halted_log.bind({**blocked, "observed": later["start"]}, expected_tip=halted_log.tip(),
                        book=halted_book, quote={"available": later["start"], "bid": 1, "ask": 2})
    with pytest.raises(ValueError, match="roster complete"):
        halted_log.block(blocked, expected_tip=halted_log.tip(), cause="prior halt")
    slots = halted_log.verify()["chains"][halted_spec["strategy"], "SEVERE",
                                          halted_spec["account"]]["slots"]
    assert [slot["status"] for slot in slots] == ["finished", "blocked"]
    assert slots[0]["tip"] == slots[1]["tip"] == halted_log.tip()
    assert slots[1]["cause"] == "halted" and "cash" not in slots[1]
    with pytest.raises(ValueError, match="incident path"):
        halted_log.performance_curve(halted_spec["strategy"], "SEVERE")


@pytest.mark.parametrize("change", ["missing", "bars", "changed", "boolean", "unknown"])
def test_capacity_refusal_precedes_binding(tmp_path, change):
    quote, args, book, manifest, part = _prepare(tmp_path, "cell", closeout=True, origin=3 * H)
    spec = _spec(args, book, manifest, part)
    window = dict(id="forward", phase="FORWARD", start=part.window.start,
                  end=part.window.end, contract=spec["contract"])
    if change != "missing":
        window["capacity"] = dict(CAPACITY)
    if change == "bars":
        window["capacity"]["bars"] = 1
    if change == "changed":
        spec["forecast_cycles"] = 1
    if change == "boolean":
        spec["forecast_attempts"] = True
    if change == "unknown":
        spec["forecast_bar"] = 1
    log = _one_chain(tmp_path / "chain.sqlite", spec, window)
    tip = log.tip()
    with pytest.raises(ValueError, match="capacity"):
        run_linked_forward(log, spec, book=book, quote=quote, now=quote.stamp.received_time_ms,
                           chain_tip=tip, **args)
    assert log.tip() == tip and not args["gate"].status().attempts
    assert not list(args["artifacts"].iterdir()) and not list(args["root"].parent.glob(".*.claim"))


@pytest.mark.parametrize(("field", "limit", "repeated"), [
    ("claim_bytes", 64, False), ("terminal_bytes", 64, False),
    ("terminal_bytes", 2048, False), ("archive_bytes", 1, False),
    ("archive_bytes", 1, True), ("cycles", 1, True),
])
def test_forward_capacity_overrun(tmp_path, field, limit, repeated):
    quote, args, book, manifest, part = _prepare(
        tmp_path, "cell", origin=3 * H, closeout=not repeated, repeated=repeated)
    spec = _spec(args, book, manifest, part)
    capacity = CAPACITY | {field: limit}
    window = dict(id="forward", phase="FORWARD", start=part.window.start,
                  end=part.window.end, contract=spec["contract"], capacity=capacity)
    log = _one_chain(tmp_path / "chain.sqlite", spec, window)
    tip = log.tip()
    with pytest.raises(ValueError, match="explicit capacity stop"):
        run_linked_forward(log, spec, book=book, quote=quote, now=quote.stamp.received_time_ms,
                           chain_tip=tip, **args)
    status = args["gate"].status()
    if limit == 64:
        assert log.tip() == tip and not status.attempts
        assert not list(args["artifacts"].iterdir())
        return
    assert status.attempts == 1 and status.halted
    state = log.verify()["chains"][spec["strategy"], "BASE", spec["account"]]
    assert state["open"] is None and state["halted"]
    incident, = state["slots"]
    assert incident["status"] == "incident"
    assert incident["reason"] == "explicit capacity stop" and "cash" not in incident
    artifact, = args["artifacts"].iterdir()
    body = json.loads(artifact.read_bytes())
    assert artifact.stat().st_size <= capacity["terminal_bytes"]
    assert body["reason"] == "explicit capacity stop" and body["outcome"] == "FAILED"
    assert body["unresolved"] and "cash" not in body
    if field == "archive_bytes":
        with args["gate"]._transaction() as db:
            table = db.execute("SELECT 1 FROM sqlite_master WHERE name='cycle_archive'")
            assert not table.fetchone()


def test_full_chain_capacity_stop_precedes_binding_and_factories(tmp_path):
    quote, args, book, manifest, part = _prepare(tmp_path, "cell", closeout=True, origin=3 * H)
    spec = _spec(args, book, manifest, part)
    window = dict(id="forward", phase="FORWARD", start=part.window.start,
                  end=part.window.end, contract=spec["contract"], capacity=CAPACITY)
    width = window["end"] - window["start"]
    extra = tuple(dict(window, id=f"later-{i}", start=window["start"] + i * width,
                       end=window["end"] + i * width) for i in range(1, 624))
    log = _one_chain(tmp_path / "full.sqlite", spec, window, extra_windows=extra)
    tip = log.tip()
    now = quote.stamp.received_time_ms
    with pytest.raises(ValueError, match="explicit capacity stop"):
        run_linked_forward(log, spec, book=book, quote=quote, now=now, chain_tip=tip, **args)
    with pytest.raises(ValueError, match="explicit capacity stop"):
        run_registered_forward(log, [lambda _: pytest.fail("factory executed")] * 624)
    assert log.tip() == tip and args["gate"].status().attempts == 0
    row = log.verify()["chains"][spec["strategy"], "BASE", spec["account"]]
    assert len(row["windows"]) == 624 and row["index"] == 0 and row["open"] is None
    assert not list(args["artifacts"].iterdir()) and not list(args["root"].parent.glob(".*.claim"))
