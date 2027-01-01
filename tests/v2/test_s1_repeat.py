"""Adversarial repeated frozen S1 cycles. Synthetic fixtures only."""

import json
import shutil
import sqlite3
from dataclasses import replace
from datetime import datetime, timedelta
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
from grog.v2.event_calendar import CalendarCoverage, EventCalendar, ScheduledRelease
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
                    assert changed.gate.status().halted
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


def _bundle(tmp_path, events, *, repeat=True, short=True, opening=None, event_calendar=None):
    end = (events[-1].stamp.event_time_ms // H + 1) * H
    sessions = (SessionWindow(T10, end, end - 1),)
    source = source_for(sessions)
    contract = replace(source.contract, settlement="variation-v1", fees="aggregate-half-up-v1",
                       tax="zero-v1", margin="fixed-v1", sessions=(Session(T10, end),))
    book = Book(contract, "s1", Decimal(100000), Decimal(".01"), Decimal(25), AGE)
    policy = Policy(book, AGE, 10, 400, 0, 500)
    pin = simulator_pin(FRICTION, short, checked=True, s1=True, repeat=repeat,
                        event_bound=event_calendar is not None)
    registry, attempt, args = registered(
        tmp_path, events, sessions=sessions, window=Window(T10, end), execution=(policy, pin),
        event_calendar=event_calendar)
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


def _renumber(events):
    return [replace(item, stamp=replace(item.stamp, arrival_sequence=n, source_sequence=n))
            for n, item in enumerate(events, 1)]


def _sized(at, key, bid, ask, size):
    return replace(tick(1, at, key=key, bid=bid, ask=ask), bid_size_steps=size, ask_size_steps=size)


def _filled_cycles(events, *, partial=True):
    """Insert round trips after each fresh READY without changing earlier prices."""
    end = (events[-1].stamp.event_time_ms // H + 1) * H
    sessions = (SessionWindow(T10, end, end - 1),)
    adapter = _FrozenS1(source_for(sessions), "a" * 64, Window(T10, end), sessions, DELAY)
    points = []
    for index, quote in enumerate(events):
        step = adapter.step(quote)
        if step.ready and len(step.ready) == 1 and step.ready[0] in step.unblocked:
            points.append((index, step.ready[0]))
    if len(points) < 2:
        raise AssertionError("two fresh READY observations required")
    built, shift = list(events), 0
    for number, (index, ready) in enumerate(points, 1):
        bracket = freeze_order(ready, FRICTION, short_allowed=True)
        at = ready.observation.stamp.received_time_ms
        bid, ask = ready.observation.bid_ticks, ready.observation.ask_ticks
        size = 1 if partial and number == 1 else 2
        high, higher = bracket.target + 100, bracket.target + 101
        # Latency is 1ms, so the first later quote cannot fill. The target quote
        # cancels the displayed remainder, and the following quote closes it.
        quotes = [
            _sized(at + 2, f"entry-{number}", bid, ask, size),
            _sized(at + 3, f"cancel-{number}", high, higher, 2),
            _sized(at + 4, f"target-{number}", high, higher, 2),
        ]
        at_index = index + shift + 1
        built[at_index:at_index] = quotes
        shift += len(quotes)
    return _renumber(built), points[0][1].observation


def _run(tmp_path, events, opening, accounts=(), *, repeat=True, lose_reply=False,
         event_calendar=None):
    options = _bundle(tmp_path, events, opening=opening, repeat=repeat,
                      event_calendar=event_calendar)
    policy = options.pop("policy")
    prepared = prepare_s1_trial(**options, accounts=tuple(accounts), repeat=repeat,
                                lose_reply=lose_reply)
    return policy, options, prepared


def _rotation_accounts(probe, policy):
    """Replay once to learn the flat cash required before each later cycle."""
    accounts = []
    with open_first(probe["registry"], probe["attempt"], expected_tip=probe["expected_tip"],
                    root=probe["root"], max_bytes=probe["max_bytes"], source=probe["source"],
                    sessions=probe["sessions"],
                    first_postclose_delay_ms=probe["first_postclose_delay_ms"],
                    gate=probe["gate"], ledger=probe["ledger"], snapshot=probe["snapshot"],
                    strategy=None, checked=True, repeat=True, friction=FRICTION,
                    short_allowed=True, event_calendar=probe.get("event_calendar"),
                    scoring_design=probe.get("scoring_design")) as (_, steps):
        tip = genesis(policy)
        for step in steps:
            proof = steps.statement.proof
            fresh = (step.before_cutoff and step.comparator.ready
                     and len(step.comparator.ready) == 1
                     and step.comparator.ready[0] in step.comparator.unblocked)
            if fresh and not proof.position and proof.phase in ("FILLED", "EXPIRED", "CANCELLED"):
                quote = step.observation
                cash = int(proof.cash * 100)
                with probe["gate"]._transaction() as db:
                    peak = db.execute("SELECT peak FROM control").fetchone()[0]
                accounts.append(replace(
                    S, scope=policy.book.scope, observed=quote.stamp.received_time_ms,
                    quote_observed=quote.stamp.event_time_ms, bid=quote.bid_ticks,
                    ask=quote.ask_ticks, liquidity=2, revision=len(accounts) + 2, equity=cash,
                    available_margin=cash, peak=max(peak, cash)))
                _, history = steps.rotate(proof, accounts[-1], archive_tip=tip)
                tip = history.tip
            else:
                steps.match()
        assert steps.exhausted
    return accounts


@pytest.mark.parametrize("event_bound", [False, True])
def test_registered_s1_records_partial_and_full_cycles(tmp_path, event_bound):
    events, opening = _filled_cycles(_quotes(15586))
    calendar = None
    if event_bound:
        at = opening.stamp.received_time_ms
        end = (events[-1].stamp.event_time_ms // H + 1) * H
        # Publication advances the flatten boundary only after the first fill.
        release = datetime(1970, 1, 1) + timedelta(milliseconds=at + 203)
        event = ScheduledRelease("fixture", 1, at + 3, release, 100, 100, 100, timezone="UTC")
        calendar = EventCalendar((CalendarCoverage(T10, end, 0),), (event,))
    probe_dir = tmp_path / "probe"
    probe_dir.mkdir()
    probe = _bundle(probe_dir, events, opening=opening, event_calendar=calendar)
    policy = probe.pop("policy")
    accounts = _rotation_accounts(probe, policy)
    assert len(accounts) == 1
    accepted_dir = tmp_path / "accepted"
    accepted_dir.mkdir()
    _, options, prepared = _run(accepted_dir, events, opening, accounts, event_calendar=calendar)
    gate = options["gate"]
    with gate._transaction() as db:
        token = db.execute("SELECT token FROM outbox").fetchone()[0]
        now = max(db.execute("SELECT max(at) FROM quotes").fetchone()[0],
                  db.execute("SELECT clock FROM control").fetchone()[0])
    current = Lifecycle(gate, token)
    copy = current.backup(tmp_path / "restart.grogrisk", current.view().tip, now,
                          expected_store=recovery_pin(current))
    assert copy.view().unknown and copy.gate.status().halted and not gate.status().halted
    from grog.v2.trial_run import recover_trial

    restart = {k: options[k] for k in ("registry", "attempt", "expected_tip", "artifacts", "gate")}
    before = recovery_pin(current)
    assert recover_trial(**restart) == prepared.receipt
    # A lost FINISH reply only reads the already committed result.
    receipt = commit_trial(options["registry"], prepared, artifacts=options["artifacts"])
    assert receipt == prepared.receipt and recovery_pin(current) == before
    body = json.loads((options["artifacts"] / receipt.artifact).read_bytes())
    history = read_history(gate, expected_tip=body["archive"])
    reconciled = reconcile_archive(gate, expected_tip=body["archive"])
    assert receipt.outcome is Outcome.COMPLETE
    assert body["cash"] == body["marks"]["last"] == body["economics"]["closing"] == str(
        reconciled.cash)
    assert [row.closed.proof.filled for row in history.cycles] == [
        item["filled"] for item in body["cycles"]]
    assert history.cycles[0].closed.proof.filled < history.cycles[0].closed.request.quantity
    assert history.cycles[1].closed.proof.filled == history.cycles[1].closed.request.quantity

    from grog.v2.fault_evidence import fault_report

    faults = fault_report(options["registry"], options["attempt"], expected_tip=receipt.tip,
                          artifacts=options["artifacts"], gate=gate)
    assert faults["coverage"] == "reconciled" and faults["net"] == body["economics"]["net"]
    assert [row["token"] for row in faults["cycles"]] == [
        row.closed.proof.token for row in history.cycles]
    assert [row["filled_steps"] for row in faults["cycles"]] == [
        row.closed.proof.filled for row in history.cycles]
    assert faults["cycles"][0]["cancellation"]["resolution"] in ("CANCELLED", "EXPIRED")
    assert recovery_pin(current) == before
    assert body["decisions"]["signal"] == 2
    assert body["decisions"].get("occupied", 0) == body["decisions"].get(
        "ambiguous-or-blocked", 0) == 0
    if not event_bound:
        costs = body["cost_explanation"]
        exits = [row for row in costs["attribution"] if row["action"] == "EXIT"]
        assert len(exits) == 2 and all(
            row["decision_kind"] == "target" and row["decision_seq"] == row["arrival_seq"]
            and row["delay"] == "0" for row in exits)
        assert costs["coverage"]["complete"] == costs["coverage"]["fills"]
    path = tmp_path / "cells.jsonl"
    assert export_inventory(options["registry"], receipt.tip, path,
                            artifacts=options["artifacts"]).complete == 1
    saved = json.loads(path.read_text().splitlines()[1])["attempts"][0]["result"]
    assert saved["cycles"] == body["cycles"] and saved["economics"]["closing"] == body["cash"]
    if event_bound:
        assert saved["event_calendar"] == body["event_calendar"] == calendar.key
        assert body["simulator"] == "checked-s1-repeat-event-v1"
        with gate._transaction() as db:
            audits = db.execute("SELECT reason FROM audit ORDER BY seq").fetchall()
        assert any(reason.startswith('["calendar-closeout-v1",') for reason, in audits)


def test_registered_s1_archives_three_filled_cycles(tmp_path):
    from grog.v2.accounting import Fact, Kind
    from grog.v2.lifecycle import Action, Report

    events, opening = _filled_cycles(_quotes(15691), partial=False)
    probe_dir = tmp_path / "probe"
    probe_dir.mkdir()
    probe = _bundle(probe_dir, events, opening=opening)
    policy = probe.pop("policy")
    accounts = _rotation_accounts(probe, policy)
    assert len(accounts) == 2
    accepted_dir = tmp_path / "accepted"
    accepted_dir.mkdir()
    _, options, prepared = _run(accepted_dir, events, opening, accounts)
    receipt = commit_trial(options["registry"], prepared, artifacts=options["artifacts"])
    body = json.loads((options["artifacts"] / receipt.artifact).read_bytes())
    history = read_history(options["gate"], expected_tip=body["archive"])
    reconciled = reconcile_archive(options["gate"], expected_tip=body["archive"])
    assert receipt.outcome is Outcome.COMPLETE
    assert len(history.cycles) == len(body["cycles"]) == 3
    assert all(row.closed.proof.filled == row.closed.request.quantity for row in history.cycles)
    assert [row.closed.proof.filled for row in history.cycles] == [
        item["filled"] for item in body["cycles"]]
    # This prefix reaches TP2 before the next READY and issues no blocked READY.
    assert body["decisions"]["signal"] == 3
    assert body["decisions"].get("occupied", 0) == 0
    assert body["decisions"].get("ambiguous-or-blocked", 0) == 0
    assert body["cash"] == body["marks"]["last"] == str(reconciled.cash)
    gate = options["gate"]
    with gate._transaction() as db:
        token = db.execute("SELECT token FROM outbox").fetchone()[0]
        now = db.execute("SELECT max(at) FROM quotes").fetchone()[0]
        seq = db.execute("SELECT COALESCE(MAX(seq),0) FROM reports").fetchone()[0] + 1
    late = Fact(policy.book.scope, "late-fill", now + 1, Kind.FILL, 1, 1, Decimal(0))
    with pytest.raises(ValueError):
        Lifecycle(gate, token).apply(Report(token, seq, now + 1, Action.ENTRY, late))
    assert Lifecycle(gate, token).view().unknown
    with pytest.raises(ValueError, match="incomplete history"):
        reconcile_archive(gate, expected_tip=body["archive"])
    path = tmp_path / "cells.jsonl"
    exported = export_inventory(options["registry"], receipt.tip, path,
                                artifacts=options["artifacts"])
    assert exported.complete == 1
    saved = json.loads(path.read_text().splitlines()[1])["attempts"][0]["result"]
    assert saved["cycles"] == body["cycles"] and saved["economics"]["closing"] == body["cash"]


def test_fresh_heartbeats_reach_original_m5_expiry(tmp_path):
    raw = _quotes(15301)
    end = (raw[-1].stamp.event_time_ms // H + 1) * H
    sessions = (SessionWindow(T10, end, end - 1),)
    adapter = _FrozenS1(source_for(sessions), "a" * 64, Window(T10, end), sessions, DELAY)
    ready = None
    for quote in raw:
        step = adapter.step(quote)
        if step.ready:
            ready = step.ready[0]
            break
    start = ready.observation.stamp.received_time_ms
    bid, ask = ready.observation.bid_ticks, ready.observation.ask_ticks
    heartbeats = []
    at = start + 60000
    while at < ready.signal.expiry_ms:
        heartbeats.append(_sized(at, f"fresh-{at}", bid, ask, 0))
        at += 60000
    heartbeats.append(_sized(ready.signal.expiry_ms, "m5-expiry", bid, ask, 0))
    events = _renumber(raw + heartbeats)
    folder = tmp_path / "expired"
    folder.mkdir()
    _, options, prepared = _run(folder, events, ready.observation, repeat=False)
    receipt = commit_trial(options["registry"], prepared, artifacts=options["artifacts"])
    body = json.loads((options["artifacts"] / receipt.artifact).read_bytes())
    history = read_history(options["gate"], expected_tip=body["archive"])
    reconciled = reconcile_archive(options["gate"], expected_tip=body["archive"])
    assert history.cycles[0].closed.proof.phase == body["cycles"][0]["phase"] == "EXPIRED"
    assert history.cycles[0].closed.proof.filled == 0
    assert body["execution"]["expired"] == body["execution"]["unfilled"] == 1
    assert body["execution"]["cancelled"] == 0
    assert body["cash"] == str(reconciled.cash) and not reconciled.trips


def test_registered_s1_keeps_stressed_floor_and_restart(tmp_path):
    raw = _quotes(15301)
    end = (raw[-1].stamp.event_time_ms // H + 1) * H
    sessions = (SessionWindow(T10, end, end - 1),)
    adapter = _FrozenS1(source_for(sessions), "a" * 64, Window(T10, end), sessions, DELAY)
    ready = None
    for quote in raw:
        step = adapter.step(quote)
        if step.ready:
            ready = step.ready[0]
            break
    bracket = freeze_order(ready, FRICTION, short_allowed=True)
    at = ready.observation.stamp.received_time_ms
    bid, ask = ready.observation.bid_ticks, ready.observation.ask_ticks
    # The favorable move must exceed about five percent of equity. A move equal
    # to the original stop distance raises the peak and the stress together.
    spike = bracket.target + 400000
    events = _renumber(raw + [
        _sized(at + 2, "entry-fill", bid, ask, 2),
        _sized(at + 3, "stress-spike", spike, spike + 1, 2),
    ])
    folder = tmp_path / "stress"
    folder.mkdir()
    _, options, prepared = _run(folder, events, ready.observation, repeat=False)
    receipt = commit_trial(options["registry"], prepared, artifacts=options["artifacts"])
    body = json.loads((options["artifacts"] / receipt.artifact).read_bytes())
    assert receipt.outcome is Outcome.FAILED and receipt.reason == "halted"
    assert body["verdict"] == "REJECT" and body["qualified"] is False
    assert body["cash"] == body["marks"]["last"]
    gate = options["gate"]
    with gate._transaction() as db:
        reasons = [row[0] for row in db.execute("SELECT reason FROM audit")]
        token = db.execute("SELECT token FROM outbox").fetchone()[0]
        now = db.execute("SELECT max(at) FROM quotes").fetchone()[0]
    assert any("stressed-floor" in reason for reason in reasons)
    assert gate.status().halted
    assert Lifecycle(gate, token).gate.recover(now + 1).halted
    assert Lifecycle(gate, token).view().unknown
    path = tmp_path / "cells.jsonl"
    exported = export_inventory(options["registry"], receipt.tip, path,
                                artifacts=options["artifacts"])
    assert exported.failed == 1 and exported.complete == 0
    saved = json.loads(path.read_text().splitlines()[1])["attempts"][0]["result"]
    assert saved["verdict"] == "REJECT" and saved["verified"]


def test_registered_s1_keeps_expiry_late_report_and_timeout(tmp_path):
    from grog.v2.lifecycle import Action, Report

    raw = _quotes(15301)
    end = (raw[-1].stamp.event_time_ms // H + 1) * H
    sessions = (SessionWindow(T10, end, end - 1),)
    adapter = _FrozenS1(source_for(sessions), "a" * 64, Window(T10, end), sessions, DELAY)
    ready = None
    for quote in raw:
        step = adapter.step(quote)
        if step.ready:
            ready = step.ready[0]
            break
    start = ready.observation.stamp.received_time_ms
    bid, ask = ready.observation.bid_ticks, ready.observation.ask_ticks
    heartbeats = []
    at = start + 100000
    while at < ready.signal.expiry_ms:
        heartbeats.append(_sized(at, f"beat-{at}", bid, ask, 0))
        at += 100000
    heartbeats.append(_sized(ready.signal.expiry_ms, "entry-expiry", bid, ask, 0))
    events = _renumber(raw + heartbeats)
    expired_dir = tmp_path / "expired"
    expired_dir.mkdir()
    _, options, prepared = _run(expired_dir, events, ready.observation, repeat=False)
    receipt = commit_trial(options["registry"], prepared, artifacts=options["artifacts"])
    body = json.loads((options["artifacts"] / receipt.artifact).read_bytes())
    history = read_history(options["gate"], expected_tip=body["archive"])
    reconciled = reconcile_archive(options["gate"], expected_tip=body["archive"])
    # The 120s observation limit withdraws the working entry before its 300s M5 expiry.
    assert body["schema"] == "checked-s1-result-v1" and body["simulator"] == "checked-s1-first-v1"
    assert [row.closed.proof.phase for row in history.cycles] == ["CANCELLED"]
    assert history.cycles[0].closed.proof.filled == body["cycles"][0]["filled"] == 0
    assert body["execution"]["cancelled"] == body["execution"]["unfilled"] == 1
    assert body["execution"]["expired"] == 0
    assert body["cash"] == str(reconciled.cash) and not reconciled.trips
    gate = options["gate"]
    with gate._transaction() as db:
        token = db.execute("SELECT token FROM outbox").fetchone()[0]
        now = db.execute("SELECT max(at) FROM quotes").fetchone()[0]
        seq = db.execute("SELECT COALESCE(MAX(seq),0) FROM reports").fetchone()[0] + 1
    with pytest.raises(ValueError, match="invalid acknowledgement"):
        Lifecycle(gate, token).apply(Report(token, seq, now + 1, Action.ACK))
    assert Lifecycle(gate, token).view().unknown
    with pytest.raises(ValueError, match="incomplete history"):
        reconcile_archive(gate, expected_tip=body["archive"])
    assert body["cash"] == str(reconciled.cash)
    timeout_dir = tmp_path / "timeout"
    timeout_dir.mkdir()
    _, failed, prepared = _run(
        timeout_dir, events, ready.observation, repeat=False, lose_reply=True)
    body = json.loads((failed["artifacts"] / prepared.receipt.artifact).read_bytes())
    assert prepared.receipt.outcome is Outcome.FAILED
    assert prepared.receipt.reason == "replay timeout"
    assert body["verdict"] == "REJECT" and body["unresolved"] is True and "trips" in body
    assert failed["gate"].status().halted and not body["qualified"]


def test_s1_contract_controller_stops_at_incomplete_stream(tmp_path):
    from grog.v2.trial_run import run_contracts

    events = [replace(tick(n, T10 + n), bid_size_steps=2, ask_size_steps=2) for n in range(1, 4)]
    options = _bundle(tmp_path, events)
    options.pop("policy")

    def first(previous):
        assert previous is None
        return options

    receipt, = run_contracts([first, first], s1=True)
    assert receipt.outcome is Outcome.FAILED and options["gate"].status().halted


def test_filled_s1_contract_transitions(tmp_path):
    from fractions import Fraction

    from grog.v2.trial_run import authenticate_opening, run_contracts

    # Reuse the same synthetic price scenario at whole-week offsets. Each
    # contract must regenerate READY from its own observations.
    template, signal = _filled_cycles(_quotes(15586), partial=False)
    index = signal.stamp.arrival_sequence - 1
    template = template[:index + 4]
    epochs = []

    def build(previous):
        n = len(epochs)
        folder = tmp_path / str(n)
        folder.mkdir()
        offset = n * 21 * 24 * H
        start = T10 + offset
        end = (template[-1].stamp.event_time_ms // H + 1) * H + offset
        grid = replace(GRID, expiry_ms=end,
                       identity=replace(GRID.identity, contract_id=f"S1-{n}"))
        events = [replace(tick(i, q.stamp.event_time_ms + offset, grid=grid,
                               received=q.stamp.received_time_ms + offset,
                               key=q.stamp.source_event_key, bid=q.bid_ticks, ask=q.ask_ticks),
                          bid_size_steps=2, ask_size_steps=2)
                  for i, q in enumerate(template, 1)]
        sessions = (SessionWindow(start, end, end - 1),)
        contract = replace(source_for(sessions, grid=grid).contract, valid_from=start,
                           known_at=start, settlement="variation-v1", fees="aggregate-half-up-v1",
                           tax="zero-v1", margin="fixed-v1")
        cash = Decimal(100000)
        if previous:
            prior = json.loads((previous["artifacts"] / previous["receipt"].artifact).read_bytes())
            cents = Fraction(prior["cash"]) * 100
            assert cents.denominator == 1
            cash = Decimal(cents.numerator).scaleb(-2)
        book = Book(contract, f"s1-{n}", cash, Decimal(".01"), Decimal(25), AGE)
        carried = None
        if previous:
            carried = authenticate_opening(
                previous["registry"], previous["attempt"], expected_tip=previous["receipt"].tip,
                artifacts=previous["artifacts"], prior_gate=previous["gate"], book=book, now=start)
            assert carried.rewarm
        policy = Policy(book, AGE, 10, 400, 0, 500)
        pin = simulator_pin(FRICTION, True, checked=True, s1=True, repeat=True)
        registry, attempt, args = registered(
            folder, events, sessions=sessions, window=Window(start, end), execution=(policy, pin))
        ledger = folder / "opening.grogledger"
        create_empty(ledger, book)
        gate = Gate.create(folder / "fixture.grogrisk", policy, carried=carried)
        q = events[index]
        units = exact_units(cash, book.quantum)
        snapshot = replace(S, scope=book.scope, observed=q.stamp.received_time_ms,
                           quote_observed=q.stamp.event_time_ms, bid=q.bid_ticks, ask=q.ask_ticks,
                           liquidity=2, equity=units, available_margin=units,
                           peak=carried.peak if carried else units,
                           daily_base=carried.daily_base if carried else units,
                           weekly_base=carried.weekly_base if carried else units)
        artifacts = folder / "artifacts"
        artifacts.mkdir()
        epochs.append((gate, artifacts))
        return dict(registry=registry, attempt=attempt, artifacts=artifacts, gate=gate,
                    ledger=ledger, snapshot=snapshot, friction=FRICTION, short_allowed=True,
                    contract_expiry_ms=end, **args)

    receipts = run_contracts([build] * 3, s1=True)
    assert all(r.outcome is Outcome.COMPLETE for r in receipts), receipts
    assert len(receipts) == 3
    cash, peak = Fraction(100000), Fraction(100000)
    for (gate, folder), receipt in zip(epochs, receipts, strict=True):
        body = json.loads((folder / receipt.artifact).read_bytes())
        assert body["simulator"] == "checked-s1-repeat-v1"
        assert body["execution"]["full"] == body["execution"]["closed"] == 1
        assert body["expiry_state"]["position"] == 0 and not gate.status().halted
        assert Fraction(body["economics"]["opening"]) == cash
        assert Fraction(body["marks"]["peak"]) >= peak
        cash, peak = Fraction(body["cash"]), Fraction(body["marks"]["peak"])
