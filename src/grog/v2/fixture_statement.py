"""Independent signed inventory and expected reports for synthetic protected orders."""

from dataclasses import dataclass, replace
from decimal import Decimal, localcontext
from fractions import Fraction
from math import ceil, floor

from grog.v2.accounting import Fact, Kind
from grog.v2.domain import QuoteEvent, _digest, _uint
from grog.v2.evaluation import Friction
from grog.v2.lifecycle import Action, Proof, Report
from grog.v2.risk import Policy, Request, _require, through_floor


@dataclass(frozen=True, slots=True)
class FixtureStatement:
    """One cycle. No access to OMS views, database, reports or account projector."""

    policy: Policy
    friction: Friction
    order: Request
    sent: int
    proof: Proof
    opening: Fraction
    prior_fees: Fraction
    sequence: int
    source: int
    event: int
    clock: int
    basis: Fraction = Fraction(0)
    realized: Fraction = Fraction(0)
    fees: Fraction = Fraction(0)
    triggered: bool = False
    reduce_at: int | None = None
    cancel_at: int | None = None
    replacement: int | None = None
    replace_at: int | None = None
    daily_base: int | None = None
    weekly_base: int | None = None
    other_risk: int = 0
    peak: int | None = None

    @classmethod
    def submitted(cls, policy, friction, order, token, trigger, *, previous=None,
                  snapshot=None):
        _require(type(policy) is Policy and type(friction) is Friction
                 and type(order) is Request and type(trigger) is QuoteEvent, "fixture input")
        stamp = trigger.stamp
        at = stamp.received_time_ms
        c = policy.book.contract
        _require(order.mode == "OFFLINE" and order.account == c.account
                 and order.instrument == c.grid.identity.contract_id and trigger.grid == c.grid
                 and order.side in ("BUY", "SELL") and stamp.source_sequence is not None
                 and at + friction.latency_ms < order.expiry, "fixture binding")
        _uint("quantity", order.quantity, c.min_steps)
        _require(order.quantity <= c.max_steps, "fixture quantity")
        cash, prior = Fraction(policy.book.initial), Fraction(0)
        if previous is not None:
            _require(type(previous) is cls and previous.policy == policy
                     and previous.friction == friction and previous.proof.position == 0
                     and previous.proof.phase in ("FILLED", "EXPIRED", "CANCELLED")
                     and previous.proof.token != token and previous.order.intent != order.intent
                     and previous.clock < stamp.event_time_ms
                     and previous.source + 1 == stamp.source_sequence
                     and previous.sequence < stamp.arrival_sequence, "fixture continuity")
            cash = previous.proof.cash
            prior = previous.prior_fees + previous.fees
        proof = Proof(token, 0, token, "SUBMITTED", 0, 0, None, 0, cash)
        bases = {}
        if snapshot is not None:
            bases = dict(daily_base=snapshot.daily_base, weekly_base=snapshot.weekly_base,
                         other_risk=snapshot.other_risk, peak=snapshot.peak)
        return cls(policy, friction, order, at, proof, cash, prior, stamp.arrival_sequence,
                   stamp.source_sequence, stamp.event_time_ms, at, **bases)

    def _report(self, action, at, *, fact=None, requested=None, **updates):
        p = self.proof
        _require(at >= self.clock, "fixture clock regression")
        updated = replace(p, watermark=p.watermark + 1, **updates)
        confirms = fact is not None or action is Action.REPLACED
        report = Report(p.token, updated.watermark, at, action, fact,
                        updated.stop if confirms else requested,
                        updated.protected if confirms else 0)
        tip = _digest([p.tip, report.body()])
        return replace(self, proof=replace(updated, tip=tip), clock=at), report

    def acknowledge(self, through):
        """Synthetic acceptance at order arrival, never inferred from silence."""
        _uint("receipt", through)
        due = self.sent + self.friction.latency_ms
        _require(self.proof.phase == "SUBMITTED" and due <= through, "ACK not due")
        return self._report(Action.ACK, due, phase="WORKING")

    def tighten(self, at, stop):
        self.policy.book.price(stop)
        p = self.proof
        _require(p.position and p.stop and (stop - p.stop) * p.position > 0
                 and self.replacement is None and not self.triggered
                 and self.reduce_at is None, "fixture replacement")
        state, _ = self._report(Action.REPLACE_REQUEST, at, requested=stop)
        return replace(state, replacement=stop, replace_at=at + self.friction.latency_ms)

    def confirm(self, at):
        _require(self.replace_at == at and self.replacement is not None
                 and self.proof.position, "replacement not due")
        if self.triggered:
            state, report = self._report(Action.REPLACE_SUPERSEDED, at)
        else:
            state, report = self._report(Action.REPLACED, at, stop=self.replacement)
        return replace(state, replacement=None, replace_at=None), report

    def reduce(self, at):
        """Expected cancellation and close requests. Neither is a fill."""
        state = self
        if self.proof.phase in ("WORKING", "PARTIAL"):
            state, _ = state._report(Action.CANCEL_REQUEST, at, phase="CANCEL_PENDING")
            state = replace(state, cancel_at=at + self.friction.latency_ms)
        if self.proof.position and self.reduce_at is None and not self.triggered:
            state, _ = state._report(Action.REDUCE, at)
            state = replace(state, reduce_at=at)
        return state

    def cancel(self, at):
        _require(self.proof.phase == "CANCEL_PENDING" and at == self.cancel_at
                 and at < self.order.expiry, "cancellation not due")
        state, report = self._report(Action.CANCELLED, at, phase="CANCELLED")
        return replace(state, cancel_at=None), report

    def expire(self, at):
        _uint("expiry", at)
        _require(at >= self.order.expiry and self.proof.phase in (
            "WORKING", "PARTIAL", "CANCEL_PENDING"), "expiry not due")
        return replace(self._report(Action.EXPIRED, at, phase="EXPIRED")[0], cancel_at=None)

    def observe(self, q, *, bracket=None, comparator=None):
        """Price an accepted observation independently of the lifecycle matcher."""
        p, f, o = self.proof, self.friction, self.order
        s = q.stamp
        now = s.received_time_ms
        _require(q.grid == self.policy.book.contract.grid and not q.source_flags
                 and not s.clock_conflict and s.source_available_ms is not None
                 and s.arrival_sequence > self.sequence and s.source_sequence == self.source + 1
                 and s.event_time_ms >= self.event and now >= self.clock
                 and now == s.available_at_ms and q.bid_ticks < q.ask_ticks
                 and now - s.event_time_ms <= min(f.max_age_ms, self.policy.max_age),
                 "fixture observation")
        _require(p.phase != "SUBMITTED" or now < self.sent + f.latency_ms, "ACK required")
        _require(now < o.expiry or p.phase not in ("WORKING", "PARTIAL"), "timer required")
        current = replace(self, sequence=s.arrival_sequence, source=s.source_sequence,
                          event=s.event_time_ms, clock=now)
        direction = 1 if o.side == "BUY" else -1
        bid, ask = f.spread(q.bid_ticks, q.ask_ticks)
        current, stressed = current._supervise(bid, ask)
        if stressed:
            current = current.reduce(now)
        p = current.proof
        level = p.stop or o.stop
        stopping = current.triggered or (bid <= level if direction == 1 else ask >= level)
        reducing = (current.reduce_at is not None and p.phase in (
            "FILLED", "CANCELLED", "EXPIRED")
                    and s.event_time_ms > current.reduce_at + f.latency_ms)
        target = False
        if bracket is not None:
            target = bool(p.position and
                          (bid - f.residual_ticks >= bracket.target if direction == 1
                           else ask + f.residual_ticks <= bracket.target))
            if p.phase in ("WORKING", "PARTIAL"):
                active, eligible = bracket.eligibility(comparator, q, f)
                if not active or target:
                    current, _ = current._report(Action.CANCEL_REQUEST, now,
                                                 phase="CANCEL_PENDING")
                    current = replace(current, cancel_at=now + f.latency_ms)
                if not stopping and (not eligible or target):
                    return current
            if current.proof.phase == "CANCEL_PENDING":
                target = False
        if (stopping or reducing or target) and p.position:
            side, remaining = -direction, abs(p.position)
        elif (not stopping and (not p.filled or p.position)
              and p.phase in ("WORKING", "PARTIAL")
              and s.event_time_ms > self.sent + f.latency_ms
              and ask - bid <= self.policy.max_spread):
            side, remaining = direction, o.quantity - p.filled
        else:
            return current
        depth = f.depth(q.ask_size_steps if side > 0 else q.bid_size_steps)
        if not depth:
            if stopping and not self.triggered:
                return replace(current._report(Action.TRIGGER, now)[0], triggered=True)
            return current
        price = f.price(q.bid_ticks, q.ask_ticks, side)
        if target and not stopping:
            price = bracket.target
        if not (stopping or reducing or target) and (price - o.adverse_entry) * side > 0:
            return current
        action = Action.STOP if stopping else Action.EXIT if reducing or target else Action.ENTRY
        return current._fill(q, min(remaining, depth) * side, price, action)

    def _supervise(self, bid, ask):
        """Same floor as lifecycle marks. No database or report inspection."""
        if self.daily_base is None:
            return self, False
        p, policy = self.proof, self.policy
        book = policy.book
        equity = p.cash
        if p.position:
            close = bid if p.position > 0 else ask
            equity += (close - self.basis) * p.position * book.tick_value
        units = equity / Fraction(book.quantum)
        peak = max(self.peak, ceil(units))
        limits = (99 * self.daily_base, 98 * self.weekly_base, 95 * peak)
        breaches = [through_floor(units, percent, base) for percent, base in (
            (99, self.daily_base), (98, self.weekly_base), (95, peak))]
        terminal = p.phase in ("FILLED", "CANCELLED", "EXPIRED", "REJECTED")
        if not any(breaches) and (p.position or not terminal):
            pending_steps = 0 if terminal else self.order.quantity - p.filled
            pending = pending_steps * (
                (abs(self.order.adverse_entry - self.order.stop) + policy.gap_ticks)
                * policy.tick_units + policy.round_trip_fee)
            additional = pending + self.other_risk
            if p.position and p.stop and p.protected == abs(p.position):
                distance = bid - p.stop if p.position > 0 else p.stop - ask
                additional += abs(p.position) * (
                    (max(0, distance) + policy.gap_ticks) * policy.tick_units
                    + ceil(Fraction(policy.round_trip_fee, 2)))
            breaches.append((units - additional) * 100 <= max(limits))
        return replace(self, peak=peak), any(breaches)

    def _fill(self, q, qty, price, action):
        p, book = self.proof, self.policy.book
        book.price(price)
        unit = Fraction(book.quantum)
        fee = abs(qty) * self.policy.round_trip_fee * unit / 2
        fees = self.fees + fee
        charged = (floor((self.prior_fees + fees) / unit + Fraction(1, 2))
                   - floor(self.prior_fees / unit + Fraction(1, 2))) * unit
        held = p.position + qty
        filled, basis, realized, phase = p.filled, self.basis, self.realized, p.phase
        if action is not Action.ENTRY:
            realized += (basis - price) * qty * book.tick_value
        else:
            filled += abs(qty)
            basis = (basis * p.position + price * qty) / held
            phase = "FILLED" if filled == self.order.quantity else "PARTIAL"
        with localcontext(prec=100):
            amount = Decimal(fee.numerator) / Decimal(fee.denominator)
        fact = Fact(book.scope, "sim-" + _digest(q.canonical_record()), self.clock,
                    Kind.FILL, qty, price, amount)
        state, _ = self._report(action, self.clock,
                                fact=fact, phase=phase, filled=filled, position=held,
                                stop=(p.stop or self.order.stop) if held else None,
                                protected=abs(held),
                                cash=self.opening + realized - charged)
        return replace(state, fees=fees, basis=basis, realized=realized,
                       triggered=action is Action.STOP and bool(held),
                       reduce_at=self.reduce_at if held else None,
                       replacement=self.replacement if held else None,
                       replace_at=self.replace_at if held else None)
