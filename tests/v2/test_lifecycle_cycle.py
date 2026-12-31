"""Synthetic timer and flat-prefix checks against the existing B2 lifecycle."""

import sqlite3
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest
from test_accounting import fact
from test_lifecycle import MANIFEST, entry, quote, report, start
from test_risk import BOOK, ORDER, P, S

from grog.v2.accounting import Fact, Kind
from grog.v2.domain import _digest
from grog.v2.lifecycle import Action, Lifecycle, Proof, Report
from grog.v2.risk import Gate


def flat_proof(life, phase, filled, cash, *events):
    tip = life.token
    for e in events:
        tip = _digest([tip, e.body()])
    return Proof(life.token, len(events), tip, phase, filled, 0, None, 0, Fraction(cash))


def test_independent_timer_and_restart_idempotence(tmp_path):
    life = start(tmp_path)
    ack = report(life, 1, Action.ACK)
    initial = life.apply(ack)
    assert life.expire_entry(ORDER.expiry - 1) == initial
    assert life.gate.status().reserved == 3000
    due = life.expire_entry(ORDER.expiry)
    expired = Report(life.token, 2, ORDER.expiry, Action.EXPIRED)
    proof = flat_proof(life, "EXPIRED", 0, 100000, ack, expired)
    assert due.tip == proof.tip and due.at == ORDER.expiry
    assert not due.pending and not due.position and not due.unknown
    reopened = Lifecycle(Gate(life.gate.path, P), life.token)
    assert reopened.expire_entry(ORDER.expiry) == due
    assert reopened.expire_entry(ORDER.expiry + 10) == due
    status = reopened.gate.status()
    assert status.reserved == 0 and status.attempts == 1 and not status.halted
    cycle = reopened.closed_cycle(proof)
    assert cycle.proof == proof and cycle.scope == BOOK.scope
    assert cycle.request == ORDER and cycle.snapshot == S and cycle.attempted_at == 1000
    assert cycle.report_at == ORDER.expiry and cycle.last_quote is None and cycle.facts == ()
    assert not cycle.halted


@pytest.mark.parametrize("timer_first", [False, True])
@pytest.mark.parametrize("halted", [False, True])
def test_expiry_and_stop_share_clock_without_reentry(tmp_path, timer_first, halted):
    life = start(tmp_path)
    ack = report(life, 1, Action.ACK)
    life.apply(ack)
    first = quote(1, 1002, qty=1)
    assert life.quote(MANIFEST, first).pending == 1
    if halted:
        life.gate.halt("operator", 1003)
    if timer_first:
        partial = life.expire_entry(ORDER.expiry)
        assert (partial.pending, partial.position, partial.protected, partial.stop) == (
            0, 1, 1, 10000,
        )
        assert partial.phase == "EXPIRED" and life.gate.status().reserved == 1500
    gap = quote(2, ORDER.expiry, 9000, 9001, 1)
    flat = life.quote(MANIFEST, gap)
    assert (flat.phase, flat.watermark, flat.position, flat.pending) == ("EXPIRED", 4, 0, 0)
    assert flat.cash == 99886 and not flat.unknown
    assert life.gate.status().reserved == 0 and life.gate.status().halted is halted
    f1 = Fact(BOOK.scope, "sim-" + _digest(first.canonical_record()), 1002,
              Kind.FILL, 1, 10100, Decimal(2))
    f2 = Fact(BOOK.scope, "sim-" + _digest(gap.canonical_record()), ORDER.expiry,
              Kind.FILL, -1, 9000, Decimal(2))
    proof = flat_proof(
        life, "EXPIRED", 1, 99886, ack,
        Report(life.token, 2, 1002, Action.ENTRY, f1, 10000, 1),
        Report(life.token, 3, ORDER.expiry, Action.EXPIRED),
        Report(life.token, 4, ORDER.expiry, Action.STOP, f2),
    )
    cycle = life.closed_cycle(proof)
    assert cycle.facts == (f1, f2) and cycle.last_quote == (2, ORDER.expiry)
    assert cycle.halted is halted
    assert life.quote(MANIFEST, gap) == flat


def test_cancel_pending_can_expire_known_remainder(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    assert life.apply(report(life, 2, Action.CANCEL_REQUEST)).pending == 2
    due = life.expire_entry(ORDER.expiry)
    assert due.phase == "EXPIRED" and due.pending == 0 and due.watermark == 3
    assert life.gate.status().reserved == 0


def test_unacknowledged_expiry_latches_instead_of_releasing(tmp_path):
    life = start(tmp_path)
    due = life.expire_entry(ORDER.expiry)
    assert due.phase == "SUBMITTED" and due.unknown and due.watermark == 0 and due.pending == 2
    status = life.gate.status()
    assert status.state == "UNKNOWN" and status.reserved == 3000 and status.halted
    assert life.expire_entry(ORDER.expiry + 1) == due


def test_unknown_remainder_stays_reserved(tmp_path):
    life = start(tmp_path, lost=True)
    before = life.apply(report(life, 1, Action.ACK))
    assert before.unknown and before.pending == 2
    assert life.expire_entry(ORDER.expiry) == before
    assert life.gate.status().reserved == 3000 and life.gate.status().halted


def test_timer_regression_checks_observation_without_report(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    before = life.quote(MANIFEST, quote(1, 1005, qty=0))
    assert before.watermark == 1
    with pytest.raises(ValueError, match="timer regression"):
        life.expire_entry(1004)
    assert life.view() == before and life.gate.status().halted
    assert life.gate.status().reserved == 3000


def test_expiry_rolls_back_with_failed_risk_projection(tmp_path):
    life = start(tmp_path)
    before = life.apply(report(life, 1, Action.ACK))
    with sqlite3.connect(life.gate.path) as db:
        db.execute("CREATE TRIGGER fail_timer BEFORE UPDATE ON outbox "
                   "BEGIN SELECT RAISE(ABORT,'full'); END")
    with pytest.raises(sqlite3.DatabaseError):
        life.expire_entry(ORDER.expiry)
    assert life.view() == before and life.gate.status().reserved == 3000
    with sqlite3.connect(life.gate.path) as db:
        assert db.execute("SELECT count(*) FROM reports").fetchone() == (1,)
        assert db.execute("SELECT clock FROM control").fetchone() == (1000,)
        db.execute("DROP TRIGGER fail_timer")
    assert life.expire_entry(ORDER.expiry).phase == "EXPIRED"


def test_closed_cycle_rejects_working_order_even_when_position_is_flat(tmp_path):
    life = start(tmp_path)
    ack = report(life, 1, Action.ACK)
    before = life.apply(ack)
    with pytest.raises(ValueError, match="cycle not flat"):
        life.closed_cycle(flat_proof(life, "WORKING", 0, 100000, ack))
    assert life.view() == before and life.gate.status().reserved == 3000


def test_closed_cycle_exact_facts_and_inconsistent_reservation(tmp_path):
    life = start(tmp_path)
    ack = report(life, 1, Action.ACK)
    incoming = entry(qty=2)
    outgoing = fact(1003, -2, 10400, "4", b=BOOK)
    entered = report(life, 2, Action.ENTRY, incoming, 10000, 2)
    exited = report(life, 3, Action.EXIT, outgoing)
    for e in (ack, entered, exited):
        life.apply(e)
    proof = flat_proof(life, "FILLED", 2, 100052, ack, entered, exited)
    with pytest.raises(ValueError, match="inconsistent snapshot"):
        life.closed_cycle(replace(proof, cash=100053))
    assert life.closed_cycle(proof).facts == (incoming, outgoing)
    with sqlite3.connect(life.gate.path) as db:
        db.execute("UPDATE outbox SET reserved=1")
    with pytest.raises(ValueError, match="cycle reservation"):
        life.closed_cycle(proof)
    assert life.gate.status().reserved == 1


def test_flat_proof_does_not_clear_uncertainty_or_halt(tmp_path):
    life = start(tmp_path, lost=True)
    rejected = report(life, 1, Action.REJECTED)
    life.apply(rejected)
    proof = flat_proof(life, "REJECTED", 0, 100000, rejected)
    with pytest.raises(ValueError, match="cycle not flat"):
        life.closed_cycle(proof)
    assert life.gate.status().reserved == 3000
    life.reconcile(proof)
    closed = life.closed_cycle(proof)
    assert closed.halted and life.gate.status().halted
    assert closed.facts == () and life.gate.status().reserved == 0


def test_closed_cycle_rejects_missing_report_prefix(tmp_path):
    life = start(tmp_path)
    ack = report(life, 1, Action.ACK)
    life.apply(ack)
    late = Report(life.token, 3, ORDER.expiry, Action.EXPIRED)
    assert life.apply(late).unknown
    with pytest.raises(ValueError, match="incomplete history"):
        life.closed_cycle(flat_proof(life, "WORKING", 0, 100000, ack))
