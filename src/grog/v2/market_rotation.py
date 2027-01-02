"""Bounded same-session rotation of an explicitly armed local-test paper account."""

from dataclasses import replace
from fractions import Fraction

from grog.domain.ids import canonical_json
from grog.v2.cycle_history import MAX_CYCLES, MAX_REPORTS, _active_prefix, _archive, _load
from grog.v2.cycle_rotation import Rotation, _checked_rotation_snapshot, _reserve_next
from grog.v2.domain import _digest
from grog.v2.execution_profile import base_profile
from grog.v2.market_admission import _entry_fresh, _entry_inputs, _size_entry
from grog.v2.market_binding import _initial, advance_local_cursor, next_local_receipt
from grog.v2.risk import _require


def rotate_local_cycle(life, proof, runtime, source, *, expected_tip):
    """Archive a proven flat cycle and reserve the new causal trigger atomically.

    Called only by the held, explicitly armed controller. Return None for a
    noncausal trigger or zero feasible quantity; caller must still match that
    receipt as a flat observation. No send, rearm, reset or external route.
    """
    gate = life.gate
    p = gate.policy
    decision, q, order, candidate = _entry_inputs(runtime, source.economics)
    receipt = decision.receipt
    stamp = q.stamp
    now = stamp.received_time_ms
    with gate._transaction() as db:
        data = next_local_receipt(db, source, receipt, life.token)
        history = _load(db, gate, expected_tip)
        closed = life._closed_cycle(db, proof)
        clock, peak = db.execute("SELECT clock,peak FROM control").fetchone()
        base = base_profile(db)
        _require(not closed.halted and base is not None and base.s1 is None
                 and base.window == candidate.window and base.friction == candidate.friction
                 and p.book.contract.session_index(closed.attempted_at)
                 == p.book.contract.session_index(now), "local rotation session or halt")
        _require(len(history.cycles) + 1 < min(data.get("max_cycles", 1), MAX_CYCLES),
                 "local cycle capacity")
        boundary = max(clock, closed.report_at, (closed.last_quote or (0, 0))[1])
        if stamp.event_time_ms <= boundary or now <= boundary:
            return None
        cash = Fraction(closed.proof.cash) / Fraction(p.book.quantum)
        _require(cash.denominator == 1 and cash > 0, "unreconciled rotation cash")
        equity = int(cash)
        depth = q.ask_size_steps if order.side == "BUY" else q.bid_size_steps
        snapshot = replace(
            closed.snapshot, revision=closed.snapshot.revision + 1, observed=now,
            quote_observed=stamp.event_time_ms, equity=equity, available_margin=equity,
            peak=peak, other_risk=0, margin_used=0, liquidity=depth,
            bid=q.bid_ticks, ask=q.ask_ticks,
        )
    order, quantity, _ = _size_entry(p, candidate, order, snapshot, now)
    _entry_fresh(runtime, source.economics, decision, order)
    if not quantity:
        return None
    with gate._checked(now, snapshot, advance_after=True) as db:
        data = next_local_receipt(db, source, receipt, life.token)
        _, seal, _, _ = _initial(db)
        history = _archive(db, life, proof, _load(db, gate, expected_tip))
        _require(history.cycles[-1].closed.proof.token == life.token
                 and history.cycles[-1].control_peak == snapshot.peak
                 and len(history.cycles) < min(data.get("max_cycles", 1), MAX_CYCLES)
                 and sum(len(c.reports) for c in history.cycles) < MAX_REPORTS,
                 "local rotation archive bound")
        body = canonical_json({
            "version": "local-paper-rotation-v1", "source_seal": seal,
            "previous": life.token, "prior_tip": history.tip,
            "trigger": [receipt.sequence, receipt.chain], "frame": decision.frame.tip,
            "intent": order.intent, "profile": base.key, "stream": source.stream_key,
        })
        pin = _digest(body)
        bound, qrow, srow = _checked_rotation_snapshot(
            gate, history, order, snapshot, q, now, source_pin=pin, stream_key=source.stream_key,
        )
        token = _reserve_next(db, life, history, order, bound, now, pin, qrow, srow)
        db.execute("CREATE TABLE IF NOT EXISTS local_market_rotations("
                   "token TEXT PRIMARY KEY,body TEXT NOT NULL)")
        db.execute("INSERT INTO local_market_rotations VALUES(?,?)", (token, body))
        advance_local_cursor(db, receipt, token)
        _require(_active_prefix(db, gate, token) == history, "local rotation prefix mismatch")
        gate._audit(db, canonical_json([
            "local-paper-rotated-v1", life.token, token, history.tip, pin,
        ]), now)
    return Rotation(history, token, bound), order, decision
