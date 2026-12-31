"""Actual same-store cycle rotation, independent proofs and fail-closed controls."""

import sqlite3
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest
from test_accounting import fact
from test_cycle_history import filled
from test_lifecycle import MANIFEST, quote, start
from test_lifecycle_cycle import flat_proof
from test_risk import BOOK, ORDER, P, S

from grog.v2.accounting import Fact, Kind, project
from grog.v2.cycle_history import archive_cycle, genesis, read_history
from grog.v2.cycle_rotation import rotate_cycle
from grog.v2.domain import _digest
from grog.v2.lifecycle import Action, Lifecycle, Report
from grog.v2.risk import Gate


def first_trade(tmp_path, *, fee="4", price=10400, cash=100052):
    life = start(tmp_path)
    events, incoming, outgoing = filled(life, fee=fee, price=price)
    proof = flat_proof(life, "FILLED", 2, cash, *events)
    return life, proof, events, (incoming, outgoing)


def next_input(cash=100052, *, n=2, now=1040, seq=1, peak=None):
    equity = int(Fraction(cash) * 100)
    order = replace(ORDER, intent=f"intent-{n}", expiry=now + 30)
    snapshot = replace(S, revision=n, observed=now - 1, quote_observed=now,
                       equity=equity, available_margin=equity, liquidity=2,
                       peak=max(S.peak, equity) if peak is None else peak)
    return order, snapshot, quote(seq, now, qty=2), now


def rotate(life, proof, tip, data):
    order, snapshot, trigger, now = data
    return rotate_cycle(life, proof, order, snapshot, MANIFEST, trigger, now, expected_tip=tip)


def dispatch(life, rotation, data):
    order, _, _, now = data
    life.gate.dispatch(rotation.token, order, rotation.snapshot, now)
    current = Lifecycle(life.gate, rotation.token)
    ack = Report(current.token, 1, now + 1, Action.ACK)
    current.apply(ack)
    return current, ack


def test_three_actual_cycles_preserve_account_and_attempts(tmp_path):
    first, proof, _, first_facts = first_trade(tmp_path)
    data = next_input()
    second = rotate(first, proof, genesis(P), data)
    assert second.history.cash == 100052 and second.history.facts == first_facts
    assert first.gate.status().state == "APPROVED" and first.gate.status().attempts == 1
    with pytest.raises(ValueError, match="no matching simulated attempt"):
        first.view()
    life, ack = dispatch(first, second, data)
    assert life.quote(MANIFEST, data[2]).filled == 0  # trigger cannot spend its depth
    incoming = quote(2, 1042, qty=2)
    assert life.quote(MANIFEST, incoming).position == 2
    outgoing = quote(3, 1043, bid=9900, ask=9901, qty=2)
    closed = life.quote(MANIFEST, outgoing)
    assert closed.position == closed.pending == 0 and closed.cash == 100004
    f1 = Fact(BOOK.scope, "sim-" + _digest(incoming.canonical_record()), 1042,
              Kind.FILL, 2, 10100, Decimal(4))
    f2 = Fact(BOOK.scope, "sim-" + _digest(outgoing.canonical_record()), 1043,
              Kind.FILL, -2, 9900, Decimal(4))
    proof2 = flat_proof(life, "FILLED", 2, 100004, ack,
                       Report(life.token, 2, 1042, Action.ENTRY, f1, 10000, 2),
                       Report(life.token, 3, 1043, Action.STOP, f2))
    assert life.closed_cycle(proof2).facts == (f1, f2)
    data3 = next_input(100004, n=3, now=1080, seq=4, peak=10005200)
    third = rotate(life, proof2, second.history.tip, data3)
    assert third.history.cash == 100004 and third.history.facts == (*first_facts, f1, f2)
    final, ack3 = dispatch(life, third, data3)
    expired = final.expire_entry(1110)
    proof3 = flat_proof(final, "EXPIRED", 0, 100004, ack3,
                       Report(final.token, 2, 1110, Action.EXPIRED))
    assert expired.position == expired.pending == 0
    full = archive_cycle(final, proof3, expected_tip=third.history.tip)
    assert full.cash == project(BOOK, full.facts)[-1].cash == 100004
    assert len(full.cycles) == 3 and len(full.facts) == 4
    assert final.gate.status().attempts == 3 and not final.gate.status().halted
    reopened = Lifecycle(Gate(final.gate.path, P), final.token)
    assert reopened.view() == expired
    assert read_history(reopened.gate, expected_tip=full.tip) == full
    with sqlite3.connect(final.gate.path) as db:
        assert db.execute("SELECT count(*) FROM cycle_bindings").fetchone() == (2,)
        assert db.execute("SELECT seq FROM quotes ORDER BY seq").fetchall() == [
            (1,), (2,), (3,), (4,),
        ]
        assert db.execute("SELECT count(*) FROM seen").fetchone() == (4,)


def test_real_second_cycle_preserves_aggregate_fee_rounding(tmp_path):
    cash = Fraction("99999.99")
    first, proof, _, _ = first_trade(tmp_path, fee=".0025", price=10100, cash=cash)
    data = next_input(cash)
    second = rotate(first, proof, genesis(P), data)
    life, ack = dispatch(first, second, data)
    incoming = fact(1042, 2, 10100, ".0025", b=BOOK)
    outgoing = fact(1043, -2, 10100, ".0025", b=BOOK)
    entry = Report(life.token, 2, 1042, Action.ENTRY, incoming, 10000, 2)
    exit_ = Report(life.token, 3, 1043, Action.EXIT, outgoing)
    life.apply(entry)
    assert life.apply(exit_).cash == cash  # rounding each cycle separately loses another cent
    proof2 = flat_proof(life, "FILLED", 2, cash, ack, entry, exit_)
    full = archive_cycle(life, proof2, expected_tip=second.history.tip)
    assert full.cash == cash and len(full.cycles) == 2 and len(full.facts) == 4


def test_prearchived_cycle_is_not_duplicated(tmp_path):
    life, proof, _, _ = first_trade(tmp_path)
    archive = archive_cycle(life, proof, expected_tip=genesis(P))
    rotation = rotate(life, proof, archive.tip, next_input())
    assert rotation.history == archive
    assert read_history(life.gate, expected_tip=archive.tip) == archive


@pytest.mark.parametrize(("part", "changes", "reason"), [
    ("order", {"intent": ORDER.intent}, "reused cycle identity"),
    ("snapshot", {"revision": 1}, "rotation decision continuity"),
    ("snapshot", {"equity": 10005201}, "cumulative account mismatch"),
    ("snapshot", {"daily_base": 10005200}, "risk baseline continuity"),
    ("snapshot", {"peak": 10000000}, "risk baseline continuity"),
    ("snapshot", {"bid": 10098}, "rotation quote mismatch"),
    ("snapshot", {"liquidity": 3}, "unverified rotation liquidity"),
    ("order", {"quantity": 3}, "liquidity"),
    ("order", {"mode": "LIVE"}, "mode"),
])
def test_rotation_veto_keeps_old_slot_and_archive(tmp_path, part, changes, reason):
    life, proof, _, _ = first_trade(tmp_path)
    order, snapshot, trigger, now = next_input()
    if part == "order":
        order = replace(order, **changes)
    else:
        snapshot = replace(snapshot, **changes)
    with pytest.raises(ValueError, match=reason):
        rotate(life, proof, genesis(P), (order, snapshot, trigger, now))
    assert life.closed_cycle(proof).proof == proof
    assert life.gate.status().attempts == 1 and life.gate.status().reserved == 0
    assert read_history(life.gate, expected_tip=genesis(P)).cycles == ()


def test_rotate_does_not_bypass_persistent_halt(tmp_path):
    life, proof, _, _ = first_trade(tmp_path)
    life.gate.halt("fixture veto", 1005)
    with pytest.raises(ValueError, match="halted"):
        rotate(life, proof, genesis(P), next_input())
    assert life.gate.status().halted and life.gate.status().attempts == 1
    assert read_history(life.gate, expected_tip=genesis(P)).cycles == ()


def test_atomic_failure_does_not_lose_closed_history(tmp_path):
    life, proof, _, _ = first_trade(tmp_path)
    before = life.closed_cycle(proof), life.gate.status()
    with sqlite3.connect(life.gate.path) as db:
        db.execute("CREATE TRIGGER fail_rotation BEFORE INSERT ON intents "
                   "BEGIN SELECT RAISE(ABORT,'simulated disk failure'); END")
    with pytest.raises(sqlite3.DatabaseError):
        rotate(life, proof, genesis(P), next_input())
    assert (life.closed_cycle(proof), life.gate.status()) == before
    assert read_history(life.gate, expected_tip=genesis(P)).cycles == ()
    with sqlite3.connect(life.gate.path) as db:
        assert db.execute("SELECT count(*) FROM quotes").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM seen").fetchone() == (0,)


@pytest.mark.parametrize("mutation", [
    "DELETE FROM cycle_bindings", "DELETE FROM quotes", "UPDATE cycle_head SET tip='wrong'",
])
def test_dispatch_rechecks_durable_rotation_binding(tmp_path, mutation):
    life, proof, _, _ = first_trade(tmp_path)
    data = next_input()
    second = rotate(life, proof, genesis(P), data)
    with sqlite3.connect(life.gate.path) as db:
        db.execute(mutation)
    with pytest.raises(ValueError):
        life.gate.dispatch(second.token, data[0], second.snapshot, data[3])
    assert life.gate.status().attempts == 1 and life.gate.status().halted


def test_retired_report_conflict_cannot_dispatch_new_entry(tmp_path):
    first, proof, events, facts = first_trade(tmp_path)
    data = next_input()
    second = rotate(first, proof, genesis(P), data)
    with pytest.raises(ValueError, match="retired duplicate report"):
        first.apply(events[-1])
    assert not first.gate.status().halted
    correction = fact(1041, fee="5", kind=Kind.REVISE_FEE, link=facts[0].identity, b=BOOK)
    late = Report(first.token, 4, 1041, Action.CORRECTION, correction)
    with pytest.raises(ValueError, match="retired report conflict"):
        Lifecycle(first.gate, second.token).apply(late)
    assert first.gate.status().halted and first.gate.status().attempts == 1
    with pytest.raises(ValueError, match="halted"):
        first.gate.dispatch(second.token, data[0], second.snapshot, data[3])
    assert read_history(first.gate, expected_tip=second.history.tip) == second.history
    with sqlite3.connect(first.gate.path) as db:
        assert any("retired report conflict" in reason for (reason,) in
                   db.execute("SELECT reason FROM audit"))


def test_second_lost_reply_remains_unknown_and_reserved(tmp_path):
    first, proof, _, _ = first_trade(tmp_path)
    data = next_input()
    second = rotate(first, proof, genesis(P), data)
    with pytest.raises(TimeoutError):
        first.gate.dispatch(second.token, data[0], second.snapshot, data[3], lose_reply=True)
    life = Lifecycle(first.gate, second.token)
    state = life.view()
    assert state.unknown and state.pending == 2 and state.cash == 100052
    assert first.gate.status().attempts == 2 and first.gate.status().halted
    assert first.gate.status().reserved == 3000


def test_active_cycle_cannot_correct_archived_fact(tmp_path):
    first, proof, _, facts = first_trade(tmp_path)
    data = next_input()
    second = rotate(first, proof, genesis(P), data)
    life, _ = dispatch(first, second, data)
    correction = fact(1042, fee="5", kind=Kind.REVISE_FEE, link=facts[0].identity, b=BOOK)
    with pytest.raises(ValueError, match="cross-cycle correction"):
        life.apply(Report(life.token, 2, 1042, Action.CORRECTION, correction))
    assert life.view().unknown and life.view().cash == 100052
    assert life.gate.status().halted
    assert read_history(life.gate, expected_tip=second.history.tip) == second.history


def test_realized_loss_cannot_reset_daily_floor(tmp_path):
    first, proof, _, _ = first_trade(tmp_path, price=5000, cash=98972)
    with pytest.raises(ValueError, match="daily_floor"):
        rotate(first, proof, genesis(P), next_input(98972))
    assert first.gate.status().attempts == 1 and first.gate.status().halted
    assert read_history(first.gate, expected_tip=genesis(P)).cycles == ()


def test_stale_archive_tip_cannot_rotate(tmp_path):
    first, proof, _, _ = first_trade(tmp_path)
    history = archive_cycle(first, proof, expected_tip=genesis(P))
    with pytest.raises(ValueError, match="unexpected archive tip"):
        rotate(first, proof, genesis(P), next_input())
    assert first.gate.status().attempts == 1 and first.gate.status().halted
    assert read_history(first.gate, expected_tip=history.tip) == history


def test_preflat_source_observation_is_not_a_new_decision(tmp_path):
    first, proof, _, _ = first_trade(tmp_path)
    order, snapshot, trigger, now = next_input(now=1005)
    trigger = replace(trigger, stamp=replace(trigger.stamp, event_time_ms=1003,
                                             source_available_ms=1003))
    snapshot = replace(snapshot, quote_observed=1003)
    with pytest.raises(ValueError, match="rotation decision continuity"):
        rotate(first, proof, genesis(P), (order, snapshot, trigger, now))
    assert first.gate.status().attempts == 1 and first.gate.status().halted
