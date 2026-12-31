"""Exact closed-cycle archival and cumulative replay, without multi-entry authority."""

import sqlite3
from dataclasses import asdict, replace
from fractions import Fraction

import pytest
from test_accounting import fact
from test_lifecycle import report, start
from test_lifecycle_cycle import flat_proof
from test_risk import BOOK, ORDER, P, S

from grog.domain.ids import canonical_json
from grog.v2.accounting import Kind, project
from grog.v2.cycle_history import _chain, _extend, _proof_body, archive_cycle, genesis, read_history
from grog.v2.domain import _digest
from grog.v2.lifecycle import Action, Lifecycle, Report
from grog.v2.risk import Gate


def expired(life):
    ack = report(life, 1, Action.ACK)
    life.apply(ack)
    life.expire_entry(ORDER.expiry)
    due = Report(life.token, 2, ORDER.expiry, Action.EXPIRED)
    return flat_proof(life, "EXPIRED", 0, 100000, ack, due)


def filled(life, fee="4", price=10400):
    incoming = fact(1002, 2, 10100, fee, b=BOOK)
    outgoing = fact(1003, -2, price, fee, b=BOOK)
    events = (report(life, 1, Action.ACK),
              report(life, 2, Action.ENTRY, incoming, 10000, 2),
              report(life, 3, Action.EXIT, outgoing))
    for e in events:
        life.apply(e)
    return events, incoming, outgoing


def test_archive_empty_reopen_and_exact_idempotence(tmp_path):
    life = start(tmp_path)
    initial = genesis(P)
    before = read_history(life.gate, expected_tip=initial)
    assert before.cash == 100000 and before.cycles == before.facts == ()
    with sqlite3.connect(life.gate.path) as db:
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='cycle_archive'").fetchone()
    proof = expired(life)
    status, view = life.gate.status(), life.view()
    history = archive_cycle(life, proof, expected_tip=initial)
    assert history.tip != initial and history.cash == 100000 and not history.facts
    assert len(history.cycles) == 1 and history.cycles[0].closed.proof == proof
    assert history.cycles[0].closed == life.closed_cycle(proof)
    with sqlite3.connect(life.gate.path) as db:
        assert history.cycles[0].reports == tuple(db.execute(
            "SELECT seq,body FROM reports ORDER BY seq"
        ))
    reopened = Lifecycle(Gate(life.gate.path, P), life.token)
    assert read_history(reopened.gate, expected_tip=history.tip) == history
    assert archive_cycle(reopened, proof, expected_tip=history.tip) == history
    assert reopened.view() == view and reopened.gate.status() == status
    with pytest.raises(ValueError, match="unexpected archive tip"):
        archive_cycle(reopened, proof, expected_tip=initial)


def test_archive_preserves_economic_facts_and_existing_halt(tmp_path):
    life = start(tmp_path)
    events, incoming, outgoing = filled(life)
    life.gate.halt("operator", 1004)
    proof = flat_proof(life, "FILLED", 2, 100052, *events)
    status = life.gate.status()
    history = archive_cycle(life, proof, expected_tip=genesis(P))
    assert history.cash == 100052 and history.facts == (incoming, outgoing)
    assert history.cycles[0].closed.halted and life.gate.status() == status
    assert read_history(life.gate, expected_tip=history.tip) == history


def test_working_or_unknown_is_not_archived(tmp_path):
    life = start(tmp_path, lost=True)
    rejected = report(life, 1, Action.REJECTED)
    life.apply(rejected)
    proof = flat_proof(life, "REJECTED", 0, 100000, rejected)
    with pytest.raises(ValueError, match="cycle not flat"):
        archive_cycle(life, proof, expected_tip=genesis(P))
    assert read_history(life.gate, expected_tip=genesis(P)).cycles == ()
    assert life.gate.status().reserved == 3000


def test_late_fee_correction_does_not_rewrite_historical_checkpoint(tmp_path):
    life = start(tmp_path)
    events, incoming, _ = filled(life)
    proof = flat_proof(life, "FILLED", 2, 100052, *events)
    history = archive_cycle(life, proof, expected_tip=genesis(P))
    revised = fact(1004, fee="5", kind=Kind.REVISE_FEE, link=incoming.identity, b=BOOK)
    correction = report(life, 4, Action.CORRECTION, revised)
    assert life.apply(correction).cash == 100051
    updated = flat_proof(life, "FILLED", 2, 100051, *events, correction)
    with pytest.raises(ValueError, match="archived cycle changed"):
        archive_cycle(life, updated, expected_tip=history.tip)
    assert read_history(life.gate, expected_tip=history.tip) == history
    assert life.view().cash == 100051


@pytest.mark.parametrize("mutation", ["body", "head", "drop"])
def test_archive_corruption_and_rollback_are_detected(tmp_path, mutation):
    life = start(tmp_path)
    history = archive_cycle(life, expired(life), expected_tip=genesis(P))
    with sqlite3.connect(life.gate.path) as db:
        if mutation == "body":
            db.execute("UPDATE cycle_archive SET body='{}'")
        elif mutation == "head":
            db.execute("UPDATE cycle_head SET tip='wrong'")
        else:
            db.execute("DROP TABLE cycle_archive")
            db.execute("DROP TABLE cycle_head")
    with pytest.raises(ValueError, match="archive"):
        read_history(life.gate, expected_tip=history.tip)


def test_archive_head_and_row_commit_atomically(tmp_path):
    life = start(tmp_path)
    proof = expired(life)
    initial = genesis(P)
    with sqlite3.connect(life.gate.path) as db:
        db.execute("CREATE TABLE cycle_archive(seq INTEGER PRIMARY KEY,token TEXT UNIQUE,"
                   "body TEXT NOT NULL,chain TEXT)")
        db.execute("CREATE TABLE cycle_head(id INTEGER PRIMARY KEY CHECK(id=1),policy,tip)")
        db.execute("INSERT INTO cycle_head VALUES(1,?,?)", (P.key, initial))
        db.execute("CREATE TRIGGER fail_archive BEFORE UPDATE ON cycle_head "
                   "BEGIN SELECT RAISE(ABORT,'full'); END")
    before = life.view(), life.gate.status()
    with pytest.raises(sqlite3.DatabaseError):
        archive_cycle(life, proof, expected_tip=initial)
    assert read_history(life.gate, expected_tip=initial).cycles == ()
    assert (life.view(), life.gate.status()) == before
    with sqlite3.connect(life.gate.path) as db:
        db.execute("DROP TRIGGER fail_archive")
    assert archive_cycle(life, proof, expected_tip=initial).cash == 100000


def second_record(life, history, *, duplicate=False, reset=False, stale=False):
    """Construct historical rows only; never reserve or dispatch a second order."""
    now = 1040
    o = replace(ORDER, intent="intent-2", expiry=1070)
    s = replace(S, revision=2, observed=1035, quote_observed=1037,
                equity=9999999, available_margin=9999999)
    if reset:
        s = replace(s, daily_base=s.equity)
    if stale:
        s = replace(s, revision=1)
    request, snapshot = canonical_json(asdict(o)), canonical_json(asdict(s))
    token = _digest([P.key, request, snapshot, now])
    incoming = fact(now + 2, 2, 10100, ".0025", b=BOOK)
    if duplicate:
        incoming = replace(incoming, identity=history.facts[0].identity)
    outgoing = fact(now + 3, -2, 10100, ".0025", b=BOOK)
    events = (
        Report(token, 1, now + 1, Action.ACK),
        Report(token, 2, now + 2, Action.ENTRY, incoming, 10000, 2),
        Report(token, 3, now + 3, Action.EXIT, outgoing),
    )
    later = Lifecycle(life.gate, token)
    proof = flat_proof(later, "FILLED", 2, Fraction("99999.99"), *events)
    body = canonical_json(dict(
        request=request, snapshot=snapshot, created=now, attempted=now,
        proof=_proof_body(proof), report_at=now + 3, last_quote=None,
        halted=False, clock=now, peak=S.peak, reports=[(e.seq, e.body()) for e in events],
    ))
    return later, o, s, events, token, body


def test_cumulative_rounding_and_second_historical_cycle(tmp_path):
    life = start(tmp_path)
    events, _, _ = filled(life, fee=".0025", price=10100)
    first = flat_proof(life, "FILLED", 2, Fraction("99999.99"), *events)
    history = archive_cycle(life, first, expected_tip=genesis(P))
    later, o, s, rows, token, body = second_record(life, history)
    report_rows = tuple((e.seq, e.body()) for e in rows)
    legacy, _ = later._replay((o, s, 1040), report_rows, False)
    cumulative, _ = later._replay((o, s, 1040), report_rows, False, prior_facts=history.facts)
    assert legacy.cash == Fraction("99999.98")
    assert cumulative.cash == Fraction("99999.99")
    chain = _chain(history.tip, 2, token, body)
    extended = _extend(life.gate, history, 2, token, body, chain, (S.daily_base, S.weekly_base))
    assert extended.cash == cumulative.cash and len(extended.facts) == 4
    assert project(BOOK, extended.facts)[-1].cash == extended.cash
    assert len(extended.cycles) == 2 and life.gate.status().attempts == 1
    assert read_history(life.gate, expected_tip=history.tip) == history


@pytest.mark.parametrize(
    ("changes", "reason"),
    [(dict(duplicate=True), "cross-cycle deal identity"),
     (dict(reset=True), "risk baseline continuity"), (dict(stale=True), "cycle continuity")],
)
def test_second_historical_cycle_cannot_reuse_deals_or_reset_baselines(tmp_path, changes, reason):
    life = start(tmp_path)
    events, _, _ = filled(life, fee=".0025", price=10100)
    proof = flat_proof(life, "FILLED", 2, Fraction("99999.99"), *events)
    history = archive_cycle(life, proof, expected_tip=genesis(P))
    *_, token, body = second_record(life, history, **changes)
    with pytest.raises(ValueError, match=reason):
        _extend(life.gate, history, 2, token, body, _chain(history.tip, 2, token, body),
                (S.daily_base, S.weekly_base))
    assert read_history(life.gate, expected_tip=history.tip) == history
