"""Streaming independent check of synthetic mark evidence across flat rotations."""

import json
from fractions import Fraction
from math import ceil

from grog.v2.domain import _digest
from grog.v2.risk import _require, through_floor


def mark_payload(row, *, bind_reasons):
    """mark-v1 leaves the reason list outside the digest. A bound payload includes it."""
    _require(type(row) is list and len(row) == 11 and type(row[-1]) is list, "mark format")
    _require(type(bind_reasons) is bool, "mark binding")
    return row if bind_reasons else row[:-1]


def independent_breaches(*, units, daily_base, weekly_base, peak, position=0, pending=0,
                         unknown=False, stop=None, protected=0, bid=None, ask=None,
                         gap_ticks=0, tick_units=0, round_trip_fee=0, other_risk=0,
                         adverse_entry=None, request_stop=None):
    """Recompute the lifecycle latch. Equality on a floor is a breach."""
    breaches = [name for name, percent, base in (
        ("daily", 99, daily_base), ("weekly", 98, weekly_base), ("hard", 95, peak),
    ) if through_floor(units, percent, base)]
    limits = (99 * daily_base, 98 * weekly_base, 95 * peak)
    if not breaches and not unknown and (pending or position):
        level = request_stop if request_stop is not None else stop
        pending_cost = 0 if not pending else pending * (
            (abs(adverse_entry - level) + gap_ticks) * tick_units + round_trip_fee)
        additional = pending_cost + other_risk
        if position:
            if not stop or protected != abs(position):
                breaches.append("protection")
            else:
                distance = bid - stop if position > 0 else stop - ask
                additional += abs(position) * (
                    (max(0, distance) + gap_ticks) * tick_units
                    + ceil(Fraction(round_trip_fee, 2))
                )
        if (units - additional) * 100 <= max(limits):
            breaches.append("stressed-floor")
    return breaches


def verify_bound_marks(gate):
    """mark-v1 stays readable. mark-v2 fails if its breach list was replaced."""
    with gate._transaction() as db:
        return _bound_marks(db, gate.policy.key)


def _bound_marks(db, policy_key):
    v1, v2 = [], []
    rows = db.execute(
        """SELECT at,reason FROM audit WHERE reason LIKE '["mark-v%' ORDER BY seq"""
    )
    for at, body in rows:
        row = json.loads(body)
        if row[0] == "mark-v1":
            v1.append((at, row))
        elif row[0] == "mark-v2":
            v2.append((at, row))
    if not v2:
        _require(all(len(row) == 11 for _, row in v1), "mark format")
        return {"schema": "mark-v1", "bound": False, "count": len(v1)}
    _require(len(v1) == len(v2), "mark version count")
    tip = _digest(["mark-v2", policy_key])
    for (left_at, left), (right_at, right) in zip(v1, v2, strict=True):
        _require(left_at == right_at and len(left) == 11 and len(right) == 23
                 and left[1:10] == right[1:10], "mark version prefix")
        expected = independent_breaches(
            units=Fraction(right[8]), daily_base=right[10], weekly_base=right[11],
            peak=right[9], position=right[5], pending=right[12], unknown=right[13],
            stop=right[14], protected=right[15], bid=right[6], ask=right[7],
            gap_ticks=right[16], tick_units=Fraction(right[17]), round_trip_fee=right[18],
            other_risk=right[19], adverse_entry=right[20], request_stop=right[21])
        _require(left[-1] == right[-1] == expected, "mark reasons")
        tip = _digest([tip, right])
    return {"schema": "mark-v2", "bound": True, "count": len(v2), "tip": tip}


def read_verified_marks(gate, body, *, token, start, end):
    """Resolve the original timed marks, not a replacement closing-cash series."""
    summary = body["marks"]
    tip = _digest(["fixture-marks-v1", token])
    unit = Fraction(gate.policy.book.quantum)
    found = []
    last = start
    with gate._transaction() as db:
        # Compare reasons and timestamped equity under the same SQLite lock.
        actual = _bound_marks(db, gate.policy.key)
        if actual["bound"] or "mark_evidence" in body or "mark_schema" in body:
            _require(actual["bound"] and actual == body.get("mark_evidence"),
                     "bound mark mismatch")
        rows = db.execute(
            """SELECT at,reason FROM audit WHERE reason LIKE '["mark-v1",%' ORDER BY seq"""
        )
        for at, raw in rows:
            _require(type(at) is int and last <= at < end, "mark chronology")
            row = json.loads(raw)
            tip = _digest([tip, at, mark_payload(row, bind_reasons=False)])
            found.append((at, Fraction(row[8]) * unit))
            last = at
    _require(len(found) == summary["count"] and tip == summary["tip"], "marked path mismatch")
    if found:
        _require(found[-1][1] == Fraction(summary["last"]), "mark cash")
    return tuple(found)


def audit_mark_reasons(row, expected):
    """Reject a missing or invented reason list even when the v1 digest matches."""
    _require(mark_payload(row, bind_reasons=False) is not None, "mark format")
    _require(row[-1] == expected, "mark reasons")
    return _digest(["mark-reasons-v2", row])


class MarkedStatement:
    """Retain a prefix digest and exact drawdown statistics, not the entire path."""

    def __init__(self, statement):
        self.unit = Fraction(statement.policy.book.quantum)
        self.initial = statement.opening / self.unit
        self.peak = self.initial
        if statement.peak is not None:
            _require(Fraction(statement.peak) >= self.initial, "marked peak below opening")
            self.peak = Fraction(statement.peak)
        self.peak_at = self.last = statement.sent
        self.last_equity = self.initial
        self.amount = self.fraction = Fraction(0)
        self.duration = self.count = 0
        self.origin = self.tip = _digest(["fixture-marks-v1", statement.proof.token])

    def observe(self, before, after, q):
        bid, ask = before.friction.spread(q.bid_ticks, q.ask_ticks)
        self._add(before, q, "before", bid, ask)
        if before.proof.position != after.proof.position:
            self._add(after, q, "after", bid, ask)

    def _add(self, witness, q, stage, bid, ask):
        p = witness.proof
        at = q.stamp.received_time_ms
        _require(at >= self.last, "statement mark regression")
        close = bid if p.position > 0 else ask
        change = (close - witness.basis) * p.position * witness.policy.book.tick_value
        equity = (p.cash + change) / self.unit
        loss = self.peak - equity
        if loss > 0 or self.last_equity < self.peak:
            self.duration = max(self.duration, at - self.peak_at)
        if loss > 0:
            self.amount = max(self.amount, loss)
            self.fraction = max(self.fraction, loss / self.peak)
        else:
            self.peak, self.peak_at = equity, at
        self.last, self.last_equity = at, equity
        self.count += 1
        row = ["mark-v1", p.token, q.stamp.arrival_sequence, stage, p.watermark,
               p.position, bid, ask, str(equity), ceil(self.peak)]
        self.tip = _digest([self.tip, at, row])

    def verify(self, gate):
        """Compare all mark rows, including quote-only peaks and partial exits."""
        actual = self.origin
        count = 0
        with gate._transaction() as db:
            for at, body in db.execute(
                """SELECT at,reason FROM audit WHERE reason LIKE '["mark-v1",%' ORDER BY seq"""
            ):
                row = json.loads(body)
                _require(len(row) == 11 and isinstance(row[-1], list), "mark format")
                actual = _digest([actual, at, mark_payload(row, bind_reasons=False)])
                count += 1
            _require(count == self.count and actual == self.tip, "marked path mismatch")
            _require(db.execute("SELECT peak FROM control").fetchone() == (ceil(self.peak),),
                     "marked peak mismatch")
        return dict(tip=self.tip, count=count, peak=str(self.peak * self.unit),
                    last=str(self.last_equity * self.unit), loss=str(self.amount * self.unit),
                    fraction=str(self.fraction), duration_ms=self.duration)
