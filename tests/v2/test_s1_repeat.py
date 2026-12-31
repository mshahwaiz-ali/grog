"""Adversarial repeated frozen S1 cycles. Synthetic fixtures only."""

import json
import shutil
import sqlite3
from dataclasses import replace
from decimal import Decimal

import pytest
from test_risk import S
from test_s1_replay import (
    AGE,
    DELAY,
    FRICTION,
    GRID,
    T10,
    H,
    registered,
    source_for,
    tick,
)

from grog.domain.enums import Side
from grog.v2.accounting import Book
from grog.v2.boundary import Session
from grog.v2.cycle_history import archive_cycle, genesis, read_history
from grog.v2.cycle_rotation import rotate_cycle
from grog.v2.cycle_statement import reconcile_archive
from grog.v2.domain import exact_units
from grog.v2.execution_profile import base_profile, read_profile
from grog.v2.ledger import create_empty
from grog.v2.lifecycle import Lifecycle
from grog.v2.recovery_pin import recovery_pin
from grog.v2.research import Outcome, Window
from grog.v2.risk import Gate, Policy, Request, Snapshot, capacity
from grog.v2.s1_order import freeze_order
from grog.v2.s1_replay import _FrozenS1
from grog.v2.strategy import SessionWindow
from grog.v2.trial_entry import open_first, simulator_pin
from grog.v2.trial_inventory import export_inventory
from grog.v2.trial_run import commit_trial, prepare_s1_trial, prepare_trial
from quote_stream import stress_stream


def _events():
    events = []
    for old in stress_stream(days=15).quotes:
        q = tick(old.ingest_order, old.provider_time_ms, received=old.received_time_ms,
                 key=old.source_event_key, bid=exact_units(old.bid, GRID.price_tick),
                 ask=exact_units(old.ask, GRID.price_tick))
        events.append(replace(q, bid_size_steps=2, ask_size_steps=2))
        if old.ingest_order == 17671:
            break
    if events[-1].stamp.arrival_sequence != 17671:
        pytest.fail("frozen stream does not reach the fourth READY")
    last = events[-1]
    events.append(replace(tick(17672, last.stamp.received_time_ms + 1, bid=last.bid_ticks,
                               ask=last.ask_ticks), bid_size_steps=2, ask_size_steps=2))
    events.append(replace(tick(17673, last.stamp.received_time_ms + 2, bid=last.bid_ticks,
                               ask=last.ask_ticks), bid_size_steps=2, ask_size_steps=2))
    events.append(replace(tick(17674, last.stamp.received_time_ms + 3, bid=900_000,
                               ask=900_001), bid_size_steps=2, ask_size_steps=2))
    return events


def _clone(tmp_path, gate, token, name):
    path = tmp_path / name
    shutil.copy(gate.path, path)
    return Lifecycle(Gate(path, gate.policy), token)


def test_repeated_s1_rejects_bad_cycles_and_keeps_three(tmp_path):
    events = _events()
    end = (events[-1].stamp.event_time_ms // H + 1) * H
    sessions = (SessionWindow(T10, end, end - 1),)
    source = source_for(sessions)
    contract = replace(source.contract, settlement="variation-v1", fees="aggregate-half-up-v1",
                       tax="zero-v1", margin="fixed-v1", sessions=(Session(T10, end),))
    book = Book(contract, "s1", Decimal(100000), Decimal(".01"), Decimal(25), AGE)
    policy = Policy(book, AGE, 10, 400, 0, 500)
    pin = simulator_pin(FRICTION, False, checked=True, s1=True, repeat=True)
    registry, attempt, args = registered(
        tmp_path, events, sessions=sessions, window=Window(T10, end), execution=(policy, pin))
    ledger = tmp_path / "opening.grogledger"
    create_empty(ledger, policy.book)
    gate = Gate.create(tmp_path / "fixture.grogrisk", policy)
    trigger = next(q for q in events if q.stamp.arrival_sequence == 15301)

    def account(q, revision, cash):
        return replace(S, scope=policy.book.scope, observed=q.stamp.received_time_ms,
                       quote_observed=q.stamp.event_time_ms, bid=q.bid_ticks, ask=q.ask_ticks,
                       liquidity=2, revision=revision, equity=cash, available_margin=cash,
                       peak=max(10000000, cash))

    def reject(name, ready, snapshot, proof, tip, order, reason, *, unblocked=True):
        bad = _clone(tmp_path, gate, life.token, name)
        before = bad.gate.status().attempts
        quote = step.observation
        admitted = (ready,) if unblocked else ()
        with pytest.raises(ValueError, match=reason):
            rotate_cycle(bad, proof, order, snapshot, args["source"], quote,
                         quote.stamp.received_time_ms, expected_tip=tip,
                         comparator=replace(step.comparator, ready=(ready,), unblocked=admitted))
        assert bad.gate.status().halted and bad.gate.status().attempts == before
        assert read_history(bad.gate, expected_tip=tip).cycles == ()
        assert not gate.status().halted

    s = account(trigger, 1, 10000000)
    with open_first(registry, attempt, **args, gate=gate, ledger=ledger, snapshot=s,
                    strategy=None, checked=True, repeat=True, friction=FRICTION,
                    short_allowed=False) as (life, steps):
        tip = genesis(policy)
        rotations = []
        occupied = restarted = mutated = False
        with gate._transaction() as db:
            original = base_profile(db)
        for step in steps:
            proof = steps.statement.proof
            state = life.view()
            fresh = step.comparator.ready
            if fresh and not state.position and not state.pending and len(rotations) < 2:
                ready = fresh[0]
                snapshot = account(step.observation, len(rotations) + 2, int(proof.cash * 100))
                bracket = freeze_order(ready, FRICTION, short_allowed=False)
                stressed = replace(snapshot, liquidity=FRICTION.depth(snapshot.liquidity))
                qty = capacity(policy, bracket.request(policy, policy.book.contract.min_steps),
                               stressed, bracket.ready_ms)
                order = bracket.request(policy, qty)
                if not rotations:
                    reject("scope.grogrisk", replace(ready, scope="b" * 64), snapshot, proof,
                           tip, order, "S1 rotation provenance")
                    reject("stale.grogrisk", replace(ready, observation=trigger), snapshot, proof,
                           tip, order, "S1 rotation provenance")
                    reject("blocked.grogrisk", ready, snapshot, proof, tip, order,
                           "S1 rotation provenance", unblocked=False)
                    blocked = _clone(tmp_path, gate, life.token, "blocked.grogrisk")
                    with pytest.raises(ValueError, match="missing fresh S1 decision"):
                        rotate_cycle(blocked, proof, order, snapshot, args["source"],
                                     step.observation, step.observation.stamp.received_time_ms,
                                     expected_tip=tip, comparator=replace(
                                         step.comparator, ready=(ready, ready)))
                    assert blocked.gate.status().halted
                    forged = replace(ready, signal=replace(
                        ready.signal, signal_id=original.repeat[3]))
                    reused = freeze_order(forged, FRICTION, short_allowed=False)
                    reject("reused.grogrisk", forged, snapshot, proof, tip,
                           reused.request(policy, qty), "S1 trigger or signal reuse")
                    sell = replace(ready, signal=replace(ready.signal, side=Side.SELL))
                    reject("short.grogrisk", sell, snapshot, proof, tip, order, "short disabled")
                    disk = _clone(tmp_path, gate, life.token, "disk.grogrisk")
                    with sqlite3.connect(disk.gate.path) as db:
                        db.execute("CREATE TRIGGER fail_rotation BEFORE INSERT ON intents "
                                   "BEGIN SELECT RAISE(ABORT,'simulated disk failure'); END")
                    with pytest.raises(sqlite3.DatabaseError):
                        rotate_cycle(disk, proof, order, snapshot, args["source"],
                                     step.observation, step.observation.stamp.received_time_ms,
                                     expected_tip=tip, comparator=step.comparator)
                    assert not disk.gate.status().halted and disk.gate.status().attempts == 1
                life, history = steps.rotate(proof, snapshot, archive_tip=tip)
                tip = history.tip
                rotations.append(step.observation.stamp.arrival_sequence)
                with gate._transaction() as db:
                    assert base_profile(db).key == original.key
                    assert base_profile(db).trigger_seq == 15301
                    assert read_profile(db).trigger_seq == rotations[-1]
                    assert read_profile(db).s1 != original.s1
                if len(rotations) == 1 and not restarted:
                    restarted = True
                    now = step.observation.stamp.received_time_ms
                    restored = life.backup(tmp_path / "restart.grogrisk", life.view().tip, now,
                                           expected_store=recovery_pin(life))
                    assert restored.view().unknown and restored.gate.status().halted
                    with restored.gate._transaction() as db:
                        assert base_profile(db).trigger_seq == 15301
                        assert read_profile(db).trigger_seq == rotations[-1]
                    changed = _clone(tmp_path, gate, life.token, "binding.grogrisk")
                    with sqlite3.connect(changed.gate.path) as db:
                        db.execute("UPDATE cycle_bindings SET quote_body='[]'")
                    with pytest.raises(ValueError):
                        changed.view()
                    assert not changed.gate.status().halted
                    with pytest.raises(ValueError):
                        changed.gate.recover(now + 1)
                    assert not changed.gate.status().halted
                    extra = _clone(tmp_path, gate, life.token, "extra.grogrisk")
                    with sqlite3.connect(extra.gate.path) as db:
                        db.execute("INSERT INTO intents VALUES('extra','{}','{}',1)")
                    with pytest.raises(ValueError, match="ambiguous S1 cycle"):
                        recovery_pin(extra)
                    mutated = True
            else:
                view = steps.match()
                if (view.position or view.pending) and not occupied:
                    occupied = True
                    with gate._transaction() as db:
                        request, body = db.execute(
                            "SELECT request,snapshot FROM intents").fetchone()
                    bad = _clone(tmp_path, gate, life.token, "occupied.grogrisk")
                    before = bad.gate.status().attempts
                    with pytest.raises(ValueError, match="not flat"):
                        rotate_cycle(bad, steps.statement.proof, Request(**json.loads(request)),
                                     Snapshot(**json.loads(body)), args["source"],
                                     step.observation, step.observation.stamp.received_time_ms,
                                     expected_tip=tip, comparator=step.comparator)
                    assert bad.gate.status().halted and bad.gate.status().attempts == before
                    assert not gate.status().halted
        assert rotations == [15586, 15691] or rotations == [15586, 17671]
        assert occupied and restarted and mutated
        assert steps.exhausted and not gate.status().halted
        marks = steps.verified_marks()
        archived = archive_cycle(life, steps.statement.proof, expected_tip=tip)
        result = reconcile_archive(gate, expected_tip=archived.tip)
        assert len(archived.cycles) == 3
        assert marks["last"] == str(result.cash)
        assert [c.closed.proof.position for c in archived.cycles] == [0, 0, 0]
        # Later natural quotes cancel these entries before M5 expiry. Not filled trips.
        assert [c.closed.proof.filled for c in archived.cycles] == [0, 0, 0]
        assert [c.closed.proof.phase for c in archived.cycles] == [
            "CANCELLED", "CANCELLED", "CANCELLED"]
        assert len({c.closed.request.intent for c in archived.cycles}) == 3


def _bundle(tmp_path, events, *, repeat=True, short=True, opening=None):
    end = (events[-1].stamp.event_time_ms // H + 1) * H
    sessions = (SessionWindow(T10, end, end - 1),)
    source = source_for(sessions)
    contract = replace(source.contract, settlement="variation-v1", fees="aggregate-half-up-v1",
                       tax="zero-v1", margin="fixed-v1", sessions=(Session(T10, end),))
    book = Book(contract, "s1", Decimal(100000), Decimal(".01"), Decimal(25), AGE)
    policy = Policy(book, AGE, 10, 400, 0, 500)
    pin = simulator_pin(FRICTION, short, checked=True, s1=True, repeat=repeat)
    registry, attempt, args = registered(
        tmp_path, events, sessions=sessions, window=Window(T10, end), execution=(policy, pin))
    ledger = tmp_path / "opening.grogledger"
    create_empty(ledger, policy.book)
    gate = Gate.create(tmp_path / "fixture.grogrisk", policy)
    q = opening or events[0]
    snapshot = replace(S, scope=policy.book.scope, observed=q.stamp.received_time_ms,
                       quote_observed=q.stamp.event_time_ms, bid=q.bid_ticks, ask=q.ask_ticks,
                       liquidity=2)
    folder = tmp_path / "artifacts"
    folder.mkdir()
    return dict(registry=registry, attempt=attempt, artifacts=folder, gate=gate, ledger=ledger,
                snapshot=snapshot, friction=FRICTION, short_allowed=short, policy=policy, **args)


def _quotes(last):
    events = []
    for old in stress_stream(days=15).quotes:
        q = tick(old.ingest_order, old.provider_time_ms, received=old.received_time_ms,
                 key=old.source_event_key, bid=exact_units(old.bid, GRID.price_tick),
                 ask=exact_units(old.ask, GRID.price_tick))
        events.append(replace(q, bid_size_steps=2, ask_size_steps=2))
        if old.ingest_order == last:
            break
    return events


def test_s1_admission_rejects_blocked_and_ambiguous_ready():
    from types import SimpleNamespace

    from grog.v2.trial_run import _s1_ready

    ready = object()
    admitted = SimpleNamespace(before_cutoff=True, comparator=SimpleNamespace(
        ready=(ready,), unblocked=(ready,)))
    blocked = SimpleNamespace(before_cutoff=True, comparator=SimpleNamespace(
        ready=(ready,), unblocked=()))
    ambiguous = SimpleNamespace(before_cutoff=True, comparator=SimpleNamespace(
        ready=(ready, ready), unblocked=(ready, ready)))
    after_cutoff = SimpleNamespace(before_cutoff=False, comparator=SimpleNamespace(
        ready=(ready,), unblocked=(ready,)))
    empty = SimpleNamespace(before_cutoff=True, comparator=SimpleNamespace(
        ready=(), unblocked=()))
    assert _s1_ready(admitted) is ready
    assert _s1_ready(blocked) is _s1_ready(ambiguous) is _s1_ready(after_cutoff) is False
    assert _s1_ready(empty) is None
    assert _s1_ready(SimpleNamespace(before_cutoff=True, comparator=None)) is None


def test_partial_s1_stream_cannot_become_a_clean_result(tmp_path):
    events = [replace(tick(n, T10 + n), bid_size_steps=2, ask_size_steps=2) for n in range(1, 4)]
    options = _bundle(tmp_path, events)
    policy = options.pop("policy")
    with pytest.raises(ValueError, match="H1 report required"):
        prepare_trial(**options, strategy=None)
    prepared = prepare_s1_trial(**options)
    assert prepared.receipt.outcome is Outcome.FAILED
    body = json.loads((options["artifacts"] / prepared.receipt.artifact).read_bytes())
    assert body["schema"] == "checked-s1-result-v1"
    assert body["simulator"] == "checked-s1-repeat-v1"
    assert body["verdict"] == "REJECT" and body["qualified"] is False
    assert body["reason"] == "replay validation failed" and "economics" not in body
    assert body["decisions"] == {} and len(body["error_digest"]) == 64
    receipt = commit_trial(options["registry"], prepared, artifacts=options["artifacts"])
    path = tmp_path / "cells.jsonl"
    inventory = export_inventory(options["registry"], receipt.tip, path,
                                 artifacts=options["artifacts"])
    assert inventory.failed == 1 and inventory.complete == 0
    saved = json.loads(path.read_text().splitlines()[1])["attempts"][0]["result"]
    assert saved["simulator"] == body["simulator"] and saved["verified"]
    assert saved["verdict"] == "REJECT" and policy.key == body["policy"]


def _opening_ready(events):
    end = (events[-1].stamp.event_time_ms // H + 1) * H
    sessions = (SessionWindow(T10, end, end - 1),)
    adapter = _FrozenS1(source_for(sessions), "a" * 64, Window(T10, end), sessions, DELAY)
    for quote in events:
        if adapter.step(quote).ready:
            return quote
    raise AssertionError("no READY")


def test_s1_terminal_retains_rotation_and_missing_account(tmp_path):
    events = _quotes(15586)
    opening = _opening_ready(events)
    now = events[-1].stamp.received_time_ms
    for i, bid, ask in ((1, events[-1].bid_ticks, events[-1].ask_ticks),
                        (2, events[-1].bid_ticks, events[-1].ask_ticks),
                        (3, 412500, 412501)):
        events.append(replace(tick(15586 + i, now + i, bid=bid, ask=ask),
                              bid_size_steps=2, ask_size_steps=2))
    probe_dir = tmp_path / "probe"
    probe_dir.mkdir()
    probe = _bundle(probe_dir, events, opening=opening)
    policy = probe.pop("policy")
    accounts = []
    with open_first(probe["registry"], probe["attempt"], expected_tip=probe["expected_tip"],
                    root=probe["root"], max_bytes=probe["max_bytes"], source=probe["source"],
                    sessions=probe["sessions"],
                    first_postclose_delay_ms=probe["first_postclose_delay_ms"],
                    gate=probe["gate"], ledger=probe["ledger"], snapshot=probe["snapshot"],
                    strategy=None, checked=True, repeat=True, friction=FRICTION,
                    short_allowed=True) as (life, steps):
        tip = genesis(policy)
        for step in steps:
            proof = steps.statement.proof
            if step.comparator.ready and not proof.position:
                q = step.observation
                cash = int(proof.cash * 100)
                accounts.append(replace(
                    S, scope=policy.book.scope, observed=q.stamp.received_time_ms,
                    quote_observed=q.stamp.event_time_ms, bid=q.bid_ticks, ask=q.ask_ticks,
                    liquidity=2, revision=len(accounts) + 2, equity=cash, available_margin=cash,
                    peak=max(10000000, cash)))
                life, history = steps.rotate(proof, accounts[-1], archive_tip=tip)
                tip = history.tip
            else:
                steps.match()
    assert accounts
    denied_dir = tmp_path / "denied"
    denied_dir.mkdir()
    denied = _bundle(denied_dir, events, opening=opening)
    denied.pop("policy")
    failed = commit_trial(denied["registry"], prepare_s1_trial(**denied, accounts=()),
                          artifacts=denied["artifacts"])
    failure = json.loads((denied["artifacts"] / failed.artifact).read_bytes())
    assert failed.outcome is Outcome.FAILED and failure["verdict"] == "REJECT"
    assert failure["decisions"]["missing-account"] == 1 and failure["schema"].startswith(
        "checked-s1")
    accepted_dir = tmp_path / "accepted"
    accepted_dir.mkdir()
    accepted = _bundle(accepted_dir, events, opening=opening)
    accepted.pop("policy")
    prepared = prepare_s1_trial(**accepted, accounts=tuple(accounts))
    receipt = commit_trial(accepted["registry"], prepared, artifacts=accepted["artifacts"])
    body = json.loads((accepted["artifacts"] / receipt.artifact).read_bytes())
    assert receipt.outcome is Outcome.COMPLETE and body["schema"] == "checked-s1-result-v1"
    assert body["simulator"] == "checked-s1-repeat-v1"
    assert body["decisions"]["signal"] == len(accounts) + 1
    assert body["execution"]["submitted"] == len(body["cycles"]) == len(accounts) + 1
    assert body["qualified"] is False and body["marks"]["last"] == body["economics"]["closing"]
    path = tmp_path / "cells.jsonl"
    exported = export_inventory(accepted["registry"], receipt.tip, path,
                                artifacts=accepted["artifacts"])
    assert exported.complete == 1
    row = json.loads(path.read_text().splitlines()[1])["attempts"][0]["result"]
    assert row["cycles"] == body["cycles"] and row["simulator"] == body["simulator"]
