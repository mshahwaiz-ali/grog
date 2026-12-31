"""Streaming independent check of synthetic mark evidence across flat rotations."""

import json
from fractions import Fraction
from math import ceil

from grog.v2.domain import _digest
from grog.v2.risk import _require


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
                actual = _digest([actual, at, row[:-1]])
                count += 1
            _require(count == self.count and actual == self.tip, "marked path mismatch")
            _require(db.execute("SELECT peak FROM control").fetchone() == (ceil(self.peak),),
                     "marked peak mismatch")
        return dict(tip=self.tip, count=count, peak=str(self.peak * self.unit),
                    last=str(self.last_equity * self.unit), loss=str(self.amount * self.unit),
                    fraction=str(self.fraction), duration_ms=self.duration)
