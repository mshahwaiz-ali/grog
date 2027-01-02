"""Bounded, single-entry synthetic order history in the existing risk transaction."""

import json
import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass, replace
from decimal import Decimal, localcontext
from enum import StrEnum
from fractions import Fraction
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory

from grog.domain.ids import canonical_json
from grog.v2.accounting import Fact, Kind, project
from grog.v2.boundary import Manifest
from grog.v2.domain import QuoteEvent, _digest, _uint
from grog.v2.event_calendar import CalendarState
from grog.v2.execution_profile import read_profile
from grog.v2.ledger import _decode
from grog.v2.risk import Gate, Request, Snapshot, _require, assess, through_floor


class Action(StrEnum):
    REDUCE = "REDUCE"
    TRIGGER = "TRIGGER"
    ACK = "ACK"
    REJECTED = "REJECTED"
    ENTRY = "ENTRY"
    CANCEL_REQUEST = "CANCEL_REQUEST"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"
    REPLACE_REQUEST = "REPLACE_REQUEST"
    REPLACED = "REPLACED"
    REPLACE_SUPERSEDED = "REPLACE_SUPERSEDED"
    REPLACE_REJECTED = "REPLACE_REJECTED"
    EXIT = "EXIT"
    STOP = "STOP"
    CORRECTION = "CORRECTION"


@dataclass(frozen=True, slots=True)
class Report:
    token: str
    seq: int
    at: int
    action: Action
    deal: Fact | None = None
    stop: int | None = None
    protected: int = 0

    def __post_init__(self):
        _uint("sequence", self.seq, 1)
        _uint("report time", self.at)
        _uint("protected", self.protected)
        _require(type(self.action) is Action and self.seq <= 4096, "unsupported report")
        if self.stop is not None:
            _uint("stop", self.stop, 1)
        economic = self.action in (Action.ENTRY, Action.STOP, Action.EXIT, Action.CORRECTION)
        if economic:
            _require(type(self.deal) is Fact and self.deal.at <= self.at, "invalid deal")
            kind = Kind.REVISE_FEE if self.action is Action.CORRECTION else Kind.FILL
            _require(self.deal.kind is kind, "unexpected deal kind")
        else:
            _require(self.deal is None, "unexpected deal")
        if self.action not in (
            Action.ENTRY,
            Action.STOP,
            Action.EXIT,
            Action.REPLACED,
            Action.REPLACE_REQUEST,
        ):
            _require(self.stop is None and not self.protected, "unexpected stop")

    def body(self):
        return canonical_json(
            [
                self.token,
                self.seq,
                self.at,
                self.action,
                self.deal.record() if self.deal else None,
                self.stop,
                self.protected,
            ]
        )

    @classmethod
    def decode(cls, body):
        token, seq, at, action, deal, stop, protected = json.loads(body)
        f = _decode(canonical_json(deal)) if deal is not None else None
        event = cls(token, seq, at, Action(action), f, stop, protected)
        _require(event.body() == body, "noncanonical report")
        return event


@dataclass(frozen=True, slots=True)
class Proof:
    token: str
    watermark: int
    tip: str
    phase: str
    filled: int
    position: int
    stop: int | None
    protected: int
    cash: Fraction


@dataclass(frozen=True, slots=True)
class View(Proof):
    pending: int
    unknown: bool
    at: int
    replacement: int | None = None
    triggered: bool = False
    terminal_at: int | None = None
    breach: bool = False
    reduce_at: int | None = None


@dataclass(frozen=True, slots=True)
class ClosedCycle:
    """Read-only, reconciled flat boundary; not approval to create another entry."""

    scope: str
    request: Request
    snapshot: Snapshot
    attempted_at: int
    proof: Proof
    report_at: int
    last_quote: tuple[int, int] | None  # arrival sequence, receipt time
    facts: tuple[Fact, ...]
    halted: bool


def _step(v, e, o):
    """Apply a contiguous observation. Deal identity deduplication precedes this step."""
    a = e.action
    if a is Action.ACK:
        _require(v.phase == "SUBMITTED", "invalid acknowledgement")
        return replace(v, phase="WORKING")
    if a is Action.REJECTED:
        _require(v.phase == "SUBMITTED" and not v.filled, "invalid rejection")
        return replace(v, phase="REJECTED", terminal_at=e.at)
    if a is Action.CANCEL_REQUEST:
        _require(v.phase in ("WORKING", "PARTIAL"), "no cancellable entry")
        return replace(v, phase="CANCEL_PENDING")
    if a in (Action.CANCELLED, Action.EXPIRED):
        _require(v.phase in ("WORKING", "PARTIAL", "CANCEL_PENDING"), "unexpected terminal")
        _require(a is not Action.EXPIRED or e.at >= o.expiry, "premature expiry")
        return replace(v, phase=a.value, terminal_at=e.at)
    sign = 1 if o.side == "BUY" else -1
    if a is Action.REPLACE_REQUEST:
        _require(
            v.stop and v.position and e.stop and not v.replacement and not e.protected
            and not v.triggered and v.reduce_at is None,
            "replacement",
        )
        _require((e.stop - v.stop) * sign > 0, "stop widening")
        return replace(v, replacement=e.stop)
    if a is Action.REPLACE_SUPERSEDED:
        _require(v.replacement is not None and v.triggered and v.position
                 and v.protected == abs(v.position), "replacement not superseded")
        return replace(v, replacement=None)
    if a is Action.REPLACE_REJECTED:
        _require(v.replacement is not None, "no pending replacement")
        return replace(v, replacement=None, breach=True)
    if a is Action.REPLACED:
        _require(
            not v.triggered and v.replacement and e.stop == v.replacement
            and e.protected == abs(v.position),
            "unconfirmed replacement",
        )
        return replace(v, stop=e.stop, protected=e.protected, replacement=None)
    if a is Action.REDUCE:
        _require(v.position and v.stop and v.protected == abs(v.position)
                 and v.reduce_at is None, "invalid reduction")
        return replace(v, reduce_at=e.at)
    if a is Action.TRIGGER:
        _require(v.position and v.stop and v.protected == abs(v.position), "missing protection")
        return replace(v, triggered=True)
    if a is Action.CORRECTION:
        return v
    qty = e.deal.steps * sign
    position = v.position + e.deal.steps
    filled = v.filled
    phase = v.phase
    if a is Action.ENTRY:
        _require(
            qty > 0
            and filled + qty <= o.quantity
            and phase in ("WORKING", "PARTIAL", "CANCEL_PENDING", "CANCELLED", "EXPIRED"),
            "entry quantity or state",
        )
        _require(
            e.deal.at < o.expiry and (v.terminal_at is None or e.deal.at <= v.terminal_at),
            "late execution",
        )
        filled += qty
        if filled == o.quantity:
            phase = "FILLED"
        elif phase == "WORKING":
            phase = "PARTIAL"
    else:
        _require(qty < 0 and position * sign >= 0, "exit exceeds owned position")
        if a is Action.STOP:
            _require(v.stop and v.protected >= -qty, "unverified stop")
    expected = (v.stop or o.stop) if position else None
    breach = e.protected != abs(position) or e.stop != expected
    return replace(
        v,
        phase=phase,
        position=position,
        reduce_at=v.reduce_at if position else None,
        filled=filled,
        stop=e.stop,
        protected=e.protected,
        breach=v.breach or breach,
        triggered=bool(position and (v.triggered or a is Action.STOP)),
        replacement=v.replacement if position else None,
    )


@dataclass(frozen=True, slots=True)
class Lifecycle:
    gate: Gate
    token: str

    def _context(self, db):
        row = db.execute(
            "SELECT request,snapshot,created,at,state FROM intents "
            "JOIN attempts USING(token) JOIN outbox USING(token) WHERE token=?",
            (self.token,),
        ).fetchone()
        _require(row is not None, "no matching simulated attempt")
        request, snapshot, created, at, state = row
        _require(
            _digest([self.gate.policy.key, request, snapshot, created]) == self.token, "binding"
        )
        _require(not db.execute("SELECT 1 FROM fills").fetchone(), "legacy fixture history")
        return (Request(**json.loads(request)), Snapshot(**json.loads(snapshot)), at), state

    def inspect(self, db):
        """Replay an already initialized store using the caller's read-only transaction."""
        ctx, _ = self._context(db)
        self._verify_seal(db)
        return self._rebuild(db, ctx)[0]

    @staticmethod
    def _verify_seal(db):
        seal = db.execute("SELECT seal FROM uncertainty").fetchone()
        _require(
            seal == (_digest(db.execute("SELECT seq,body FROM reports ORDER BY seq").fetchall()),),
            "history mismatch",
        )

    def _open(self, db):
        ctx, state = self._context(db)
        fresh = not db.execute("SELECT 1 FROM sqlite_master WHERE name='reports'").fetchone()
        db.execute("CREATE TABLE IF NOT EXISTS reports(seq INTEGER PRIMARY KEY,body TEXT NOT NULL)")
        db.execute(
            "CREATE TABLE IF NOT EXISTS uncertainty(id INTEGER PRIMARY KEY "
            "CHECK(id=1),latched,incident,seal)"
        )
        if fresh:
            _require(state in ("SUBMITTED", "UNKNOWN"), "lost order history")
            db.execute(
                "INSERT INTO uncertainty VALUES(1,?,0,?)", (int(state == "UNKNOWN"), _digest([]))
            )
        self._verify_seal(db)
        db.execute("CREATE TABLE IF NOT EXISTS quotes(seq INTEGER PRIMARY KEY,digest,at,source)")
        db.execute("CREATE TABLE IF NOT EXISTS seen(id PRIMARY KEY,payload,number,stamp)")
        db.execute("CREATE INDEX IF NOT EXISTS seen_number ON seen(number)")
        db.execute("CREATE INDEX IF NOT EXISTS seen_stamp ON seen(stamp)")
        db.execute("CREATE INDEX IF NOT EXISTS quote_time ON quotes(at)")
        return ctx

    def _rebuild(self, db, ctx):
        from grog.v2.cycle_history import _active_prefix

        prefix = _active_prefix(db, self.gate, self.token)
        latched, incident = db.execute("SELECT latched,incident FROM uncertainty").fetchone()
        rows = db.execute("SELECT seq,body FROM reports ORDER BY seq")
        return self._replay(
            ctx, rows, bool(latched or incident),
            prior_facts=prefix.facts if prefix is not None else None,
        )

    def _replay(self, ctx, rows, unknown, *, prior_facts=None):
        """Shared ordered report reconstruction; cumulative accounting is opt-in."""
        o, s, at = ctx
        book = self.gate.policy.book
        v = View(
            self.token,
            0,
            self.token,
            "SUBMITTED",
            0,
            0,
            None,
            0,
            s.equity * Fraction(book.quantum),
            o.quantity,
            unknown,
            at,
        )
        facts = {}
        signatures = {}
        for seq, body in rows:
            if seq != v.watermark + 1:
                v = replace(v, unknown=True)
                break
            e = Report.decode(body)
            _require(e.token == self.token and e.seq == seq and e.at >= v.at, "report ordering")
            if e.stop is not None:
                book.price(e.stop)
            if e.deal:
                _require(e.deal.scope == book.scope and e.deal.at >= at, "foreign fill")
                signature = (e.deal, e.action, e.stop, e.protected)
                prior = signatures.get(e.deal.identity)
                if prior is not None:
                    _require(prior == signature, "conflicting deal")
                else:
                    signatures[e.deal.identity] = signature
                    facts[e.deal.identity] = e.deal
                    v = _step(v, e, o)
            else:
                v = _step(v, e, o)
            v = replace(v, watermark=seq, tip=_digest([v.tip, body]), at=e.at)
        if prior_facts is not None:
            prefix = project(book, prior_facts)
            opening = prefix[-1].cash if prefix else Fraction(book.initial)
            _require(not prefix or not prefix[-1].position, "prior cycle not flat")
            _require(v.cash == opening, "cumulative opening cash")
            _require(
                not ({f.identity for f in prior_facts} & facts.keys()), "cross-cycle deal identity"
            )
            _require(
                all(f.kind is not Kind.REVISE_FEE or f.link in facts for f in facts.values()),
                "cross-cycle correction",
            )
            combined = project(book, (*prior_facts, *facts.values()))
            if combined:
                _require(combined[-1].position == v.position, "position divergence")
                v = replace(v, cash=combined[-1].cash)
        elif facts:
            row = project(book, facts.values())[-1]
            _require(row.position == v.position, "position divergence")
            v = replace(v, cash=v.cash + row.cash - Fraction(book.initial))
        pending = o.quantity - v.filled if v.unknown or v.terminal_at is None else 0
        return replace(v, pending=pending), facts

    def _save(self, db, ctx):
        o, s, at = ctx
        p = self.gate.policy
        v, facts = self._rebuild(db, ctx)
        budget = assess(p, o, s, at)
        risk = v.pending * (budget.risk // o.quantity)
        notional = v.pending * (budget.notional // o.quantity)
        sign = 1 if o.side == "BUY" else -1
        tick = int(p.tick_units)
        if v.position:
            entries = [f for f in facts.values() if f.kind is Kind.FILL and f.steps * sign > 0]
            distance = max(max(0, (f.ticks - o.stop) * sign) for f in entries)
            charge = max(
                ceil(2 * Fraction(f.fee) / Fraction(p.book.quantum) / abs(f.steps)) for f in entries
            )
            # Revisions retain the maximum fee stress seen for the group.
            for revision in facts.values():
                if revision.kind is Kind.REVISE_FEE:
                    charge = max(
                        charge, ceil(2 * Fraction(revision.fee) / Fraction(p.book.quantum))
                    )
            risk += abs(v.position) * (
                (distance + p.gap_ticks) * tick + max(charge, p.round_trip_fee)
            )
            notional += abs(v.position) * max(f.ticks for f in entries) * tick
        margin = max(
            ceil(Fraction(notional, 10)),
            (v.pending + abs(v.position))
            * int(Fraction(p.book.margin_per_step) / Fraction(p.book.quantum)),
        )
        if v.unknown:
            risk = max(risk, budget.risk)
            notional = max(notional, budget.notional)
            margin = max(margin, budget.margin)
            db.execute("UPDATE uncertainty SET latched=1")
        for n in (risk, notional, margin):
            _uint("risk", n)
        post = s.equity - s.other_risk - risk
        if (
            v.unknown
            or v.breach
            or risk * 400 > s.equity
            or (risk + s.other_risk) * 200 > s.equity
            or notional > s.equity
            or margin + p.buffer > s.available_margin
            or (s.margin_used + margin) * 5 > s.equity
            or through_floor(post, 99, s.daily_base)
            or through_floor(post, 98, s.weekly_base)
            or through_floor(post, 95, s.peak)
        ):
            db.execute("UPDATE control SET halted=1")
        db.execute(
            "UPDATE outbox SET reserved=?,notional=?,margin=?,state=?",
            (risk, notional, margin, "UNKNOWN" if v.unknown else v.phase),
        )
        return v

    def view(self):
        with self.gate._transaction() as db:
            return self._rebuild(db, self._open(db))[0]

    def _insert(self, db, ctx, event):
        if event.action is Action.REPLACE_REQUEST:
            profile = read_profile(db)
            _require(profile is None or profile.s1 is None, "frozen S1 stop")
        prior = db.execute("SELECT body FROM reports WHERE seq=?", (event.seq,)).fetchone()
        if prior:
            _require(prior == (event.body(),), "conflicting sequence")
        else:
            before, _ = self._rebuild(db, ctx)
            if before.terminal_at is not None and event.action is Action.ENTRY:
                db.execute("UPDATE uncertainty SET latched=1")
            if event.action in (Action.EXIT, Action.STOP, Action.TRIGGER) and before.pending:
                db.execute("UPDATE control SET halted=1")
            db.execute("INSERT INTO reports VALUES(?,?)", (event.seq, event.body()))
            seal = _digest(db.execute("SELECT seq,body FROM reports ORDER BY seq").fetchall())
            db.execute("UPDATE uncertainty SET seal=?", (seal,))
            self.gate._audit(db, event.action.value, event.at)
        return self._save(db, ctx)

    def apply(self, event: Report):
        """Record an observed synthetic report, including out-of-order delivery."""
        from grog.v2.cycle_history import _retired_report

        _require(type(event) is Report, "foreign report")
        failure = None
        with self.gate._transaction() as db:
            retired = _retired_report(db, self.gate, event)
            if retired is not None:
                failure = ValueError(retired)
            else:
                _require(event.token == self.token, "foreign report")
                ctx = self._open(db)
                db.execute("SAVEPOINT delivery")
                try:
                    result = self._insert(db, ctx, event)
                except ValueError as exc:
                    db.execute("ROLLBACK TO delivery")
                    db.execute("UPDATE uncertainty SET latched=1,incident=1")
                    self.gate._audit(db, canonical_json([str(exc), event.body()]), event.at)
                    self._save(db, ctx)
                    failure = exc
                db.execute("RELEASE delivery")
        if failure:
            raise failure
        return result

    @staticmethod
    def _check_proof(db, v, proof):
        _require(
            type(proof) is Proof
            and v.watermark
            and not v.breach
            and db.execute("SELECT count(*) FROM reports").fetchone() == (v.watermark,)
            and db.execute("SELECT incident FROM uncertainty").fetchone() == (0,),
            "incomplete history",
        )
        _require(
            type(proof.cash) in (int, Fraction) and type(proof.position) is int, "bad proof"
        )
        for n in (proof.filled, proof.protected, proof.watermark):
            _uint("proof", n)
        _require(
            all(getattr(proof, k) == getattr(v, k) for k in Proof.__annotations__),
            "inconsistent snapshot",
        )
        if proof.stop is not None:
            _uint("stop", proof.stop, 1)

    def reconcile(self, proof: Proof):
        """Require matching complete ordered venue history and an independent snapshot."""
        with self.gate._transaction() as db:
            ctx = self._open(db)
            v, _ = self._rebuild(db, ctx)
            failure = None
            try:
                self._check_proof(db, v, proof)
            except ValueError as exc:
                failure = exc
                db.execute("UPDATE uncertainty SET latched=1")
                self.gate._audit(db, str(exc), v.at)
            else:
                db.execute("UPDATE uncertainty SET latched=0")
                self.gate._audit(db, "snapshot reconciled", v.at)
            result = self._save(db, ctx)
        if failure:
            raise failure
        return result

    def closed_cycle(self, proof: Proof) -> ClosedCycle:
        """Export the exact flat prefix under the same risk-store transaction.

        Requires independently obtained matching proof; does not reconcile, reset,
        archive, clear a halt, consume an approval, or authorize a later order.
        The future controller must reconcile cumulative facts and enforce a new
        causal decision after the confirmed flat boundary.
        """
        with self.gate._transaction() as db:
            return self._closed_cycle(db, proof)

    def _closed_cycle(self, db, proof):
        ctx, _ = self._context(db)
        _require(
            db.execute("SELECT 1 FROM sqlite_master WHERE name='reports'").fetchone(),
            "missing lifecycle history",
        )
        self._verify_seal(db)
        v, facts = self._rebuild(db, ctx)
        self._check_proof(db, v, proof)
        _require(
            not v.unknown
            and not v.breach
            and not v.pending
            and not v.position
            and v.stop is None
            and not v.protected
            and v.replacement is None
            and not v.triggered
            and v.phase in ("FILLED", "REJECTED", "CANCELLED", "EXPIRED"),
            "cycle not flat",
        )
        _require(
            db.execute("SELECT token,reserved,notional,margin,state FROM outbox").fetchone()
            == (self.token, 0, 0, 0, v.phase),
            "cycle reservation",
        )
        last = db.execute(
            "SELECT seq,at FROM quotes ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        halted = db.execute("SELECT halted FROM control").fetchone()[0]
        o, s, at = ctx
        profile = read_profile(db)
        if profile:
            profile.window.check_label(at, max(v.at, last[1] if last else at))
        return ClosedCycle(
            self.gate.policy.book.scope, o, s, at, proof, v.at, last,
            tuple(facts.values()), bool(halted),
        )

    def _expire(self, db, ctx, v, now):
        o, _, _ = ctx
        if now < o.expiry or not v.pending or v.unknown:
            return v
        db.execute("UPDATE control SET clock=max(clock,?) WHERE id=1", (now,))
        if v.phase == "SUBMITTED":
            # An attempt without acknowledgement is not a definitive expiration.
            db.execute("UPDATE uncertainty SET latched=1")
            self.gate._audit(db, "entry expiry without acknowledgement", now)
            return self._save(db, ctx)
        return self._insert(
            db, ctx, Report(self.token, v.watermark + 1, now, Action.EXPIRED)
        )

    def expire_entry(self, now: int) -> View:
        """Process a synthetic entry deadline independently of market observations.

        Only a known working remainder can expire. An unacknowledged attempt is
        latched UNKNOWN, and an already uncertain remainder remains reserved.
        No quote, fill, stop change, risk reset, or new order is fabricated.
        """
        _uint("timer", now)
        try:
            with self.gate._transaction() as db:
                ctx = self._open(db)
                v, _ = self._rebuild(db, ctx)
                last = db.execute("SELECT max(at) FROM quotes").fetchone()[0]
                clock = db.execute("SELECT clock FROM control").fetchone()[0]
                _require(now >= max(v.at, clock, last or 0), "timer regression")
                return self._expire(db, ctx, v, now)
        except ValueError:
            self.gate.halt("entry timer rejected", now)
            raise

    def supervise_clock(self, now: int) -> View:
        """Profiled observation watchdog. Never advance price or assume a fill."""
        _uint("supervision clock", now)
        try:
            with self.gate._transaction() as db:
                ctx = self._open(db)
                v, _ = self._rebuild(db, ctx)
                profile = read_profile(db)
                _require(profile is not None, "missing supervision profile")
                receipt = db.execute("SELECT max(at) FROM quotes").fetchone()[0]
                clock = db.execute("SELECT clock FROM control").fetchone()[0]
                _require(now >= max(v.at, receipt or 0, clock), "supervision regression")
                db.execute("UPDATE control SET clock=?", (now,))
                v = self._expire(db, ctx, v, now)
                if not (v.pending or v.position):
                    return v
                event = db.execute("SELECT max(stamp) FROM seen").fetchone()[0]
                if event is None:
                    _require(receipt is None, "missing quote history")
                    event = ctx[1].quote_observed
                p = self.gate.policy
                _require(event <= now, "future observation")
                age = min(p.max_age, profile.friction.max_age_ms)
                if (now - event <= age and now < profile.window.end
                        and p.book.contract.session_index(now)
                        == p.book.contract.session_index(ctx[2])):
                    return v
                db.execute("UPDATE control SET halted=1")
                reason = canonical_json(["observation timeout", self.token, event])
                self.gate._audit(db, reason, now)
                if v.phase == "SUBMITTED" and not v.unknown:
                    db.execute("UPDATE uncertainty SET latched=1")
                    return self._save(db, ctx)
                return self._reduce(db, ctx, v, now)
        except ValueError:
            self.gate.halt("supervision rejected", now)
            raise

    def quote(self, manifest: Manifest, q: QuoteEvent, *, comparator=None):
        """One synthetic market observation, one use of its displayed liquidity."""
        try:
            return self._quote(manifest, q, comparator=comparator)
        except ValueError as exc:
            if str(exc) != "early quote":
                self.gate.halt("quote rejected", q.stamp.received_time_ms)
            raise

    def quote_market(self, source, receipt):
        """Explicit local-test receipt path; never accepts a research Manifest."""
        from grog.v2.market_binding import LocalMarketSource
        from grog.v2.market_ingress import MarketReceipt

        _require(type(source) is LocalMarketSource and type(receipt) is MarketReceipt,
                 "local market receipt")
        q = receipt.quote
        try:
            return self._quote(None, q, local=(source, receipt))
        except ValueError:
            self.gate.halt("local market quote rejected", q.stamp.received_time_ms)
            raise

    def _reduce(self, db, ctx, v, now):
        if v.unknown or v.breach:
            return v
        if v.pending and v.phase in ("PARTIAL", "WORKING"):
            v = self._insert(db, ctx, Report(self.token, v.watermark + 1, now,
                                             Action.CANCEL_REQUEST))
        if v.position and v.reduce_at is None and not v.triggered:
            v = self._insert(db, ctx, Report(self.token, v.watermark + 1, now, Action.REDUCE))
        return v

    def calendar_closeout(self, proof: Proof, now: int, *, due: int,
                          calendar: CalendarState) -> View:
        """Cancel known pending risk and reduce verified exposure, never fill.

        The checked synthetic scheduler supplies the authenticated as-of state.
        A cutoff before acknowledgement is retained as an obligation by the
        caller; do not invent acknowledgement or release its reservation.
        """
        _uint("calendar clock", now)
        _uint("calendar cutoff", due)
        _require(due <= now and type(calendar) is CalendarState
                 and not calendar.entries_allowed, "calendar closeout")
        with self.gate._transaction() as db:
            ctx = self._open(db)
            v, _ = self._rebuild(db, ctx)
            _require(read_profile(db) is not None and not v.unknown and not v.breach,
                     "unconfirmed calendar exposure")
            if v.watermark:
                self._check_proof(db, v, proof)
            else:
                _require(type(proof) is Proof and v.phase == "SUBMITTED"
                         and not v.position
                         and all(getattr(v, k) == getattr(proof, k)
                                 for k in Proof.__annotations__), "unconfirmed calendar entry")
            last = db.execute("SELECT max(at) FROM quotes").fetchone()[0]
            clock = db.execute("SELECT clock FROM control").fetchone()[0]
            _require(now >= max(clock, last or 0, v.at), "calendar timer regression")
            if not (v.pending or v.position):
                return v
            db.execute("UPDATE control SET clock=?", (now,))
            self.gate._audit(db, canonical_json([
                "calendar-closeout-v1", self.token, due, calendar.visible_tip,
                calendar.known_until, list(calendar.active_events)]), now)
            return self._reduce(db, ctx, v, now)

    def operator_closeout(self, proof: Proof, now: int) -> View:
        """Latch synthetic entry veto and request only known cancellation/reduction."""
        _uint("operator clock", now)
        with self.gate._transaction() as db:
            ctx = self._open(db)
            v, _ = self._rebuild(db, ctx)
            _require(read_profile(db) is not None and not v.unknown and not v.breach,
                     "unconfirmed operator exposure")
            if v.watermark:
                self._check_proof(db, v, proof)
            else:
                _require(type(proof) is Proof and v.phase == "SUBMITTED"
                         and not v.position
                         and all(getattr(v, k) == getattr(proof, k)
                                 for k in Proof.__annotations__), "unconfirmed operator entry")
            last = db.execute("SELECT max(at) FROM quotes").fetchone()[0]
            clock, halted = db.execute("SELECT clock,halted FROM control").fetchone()
            _require(now >= max(clock, last or 0, v.at), "operator timer regression")
            if not halted:
                db.execute("UPDATE control SET clock=?,halted=1", (now,))
                self.gate._audit(db, "paper operator emergency halt", now)
            elif v.pending or v.position:
                db.execute("UPDATE control SET clock=?", (now,))
            return self._reduce(db, ctx, v, now)

    def request_exit(self, proof: Proof, now: int, reason: str) -> View:
        """Schedule a synthetic close against a reconciled position, without filling."""
        _uint("exit clock", now)
        _require(reason in ("scheduled-closeout", "time-stop", "opposite-signal"),
                 "exit reason")
        with self.gate._transaction() as db:
            ctx = self._open(db)
            v, _ = self._rebuild(db, ctx)
            self._check_proof(db, v, proof)
            last = db.execute("SELECT max(at) FROM quotes").fetchone()[0]
            clock = db.execute("SELECT clock FROM control").fetchone()[0]
            _require(now >= max(clock, last or 0, v.at), "exit regression")
            _require(not v.unknown and v.position and v.stop and v.protected == abs(v.position),
                     "unconfirmed position")
            if v.reduce_at is not None or (v.triggered and not v.pending):
                return v
            db.execute("UPDATE control SET clock=?", (now,))
            self.gate._audit(db, canonical_json(["exit", self.token, reason]), now)
            return self._reduce(db, ctx, v, now)

    def _mark(self, db, ctx, q, v, facts, stage):
        """Use cumulative cash and this flat-start cycle's open basis only."""
        order, snapshot, _ = ctx
        policy = self.gate.policy
        book = policy.book
        now = q.stamp.received_time_ms
        equity = v.cash
        if v.position:
            row = project(book, facts.values())[-1]
            equity += row.mark(book, q.bid_ticks, q.ask_ticks, now).equity - row.cash
        units = equity / Fraction(book.quantum)
        stored = db.execute("SELECT peak FROM control WHERE id=1").fetchone()[0]
        peak = max(stored, snapshot.peak, ceil(units))
        _uint("marked peak", peak, 1)
        limits = (99 * snapshot.daily_base, 98 * snapshot.weekly_base, 95 * peak)
        breaches = [name for name, percent, base in (
            ("daily", 99, snapshot.daily_base), ("weekly", 98, snapshot.weekly_base),
            ("hard", 95, peak),
        ) if through_floor(units, percent, base)]
        if not breaches and not v.unknown and (v.pending or v.position):
            # Current marks already include open P&L and paid charges. Stress
            # only the additional move to protection, gap and remaining fees.
            pending = v.pending * (
                (abs(order.adverse_entry - order.stop) + policy.gap_ticks) * policy.tick_units
                + policy.round_trip_fee
            )
            additional = pending + snapshot.other_risk
            if v.position:
                if not v.stop or v.protected != abs(v.position):
                    breaches.append("protection")
                else:
                    distance = (q.bid_ticks - v.stop if v.position > 0
                                else v.stop - q.ask_ticks)
                    additional += abs(v.position) * (
                        (max(0, distance) + policy.gap_ticks) * policy.tick_units
                        + ceil(Fraction(policy.round_trip_fee, 2))
                    )
            if (units - additional) * 100 <= max(limits):
                breaches.append("stressed-floor")
        db.execute("UPDATE control SET peak=?,halted=max(halted,?) WHERE id=1",
                   (peak, int(bool(breaches))))
        shared = [self.token, q.stamp.arrival_sequence, stage, v.watermark,
                  v.position, q.bid_ticks, q.ask_ticks, str(units), peak]
        self.gate._audit(db, canonical_json(["mark-v1", *shared, breaches]), now)
        self.gate._audit(db, canonical_json([
            "mark-v2", *shared, snapshot.daily_base, snapshot.weekly_base, v.pending,
            v.unknown, v.stop, v.protected, policy.gap_ticks, str(policy.tick_units),
            policy.round_trip_fee, snapshot.other_risk, order.adverse_entry, order.stop,
            breaches,
        ]), now)
        return breaches

    def _quote(self, manifest, q, *, comparator=None, local=None):
        from grog.v2.market_binding import consume_local_source, has_local_binding

        p = self.gate.policy
        if local is None:
            _require(type(manifest) is Manifest and manifest.contract == p.book.contract,
                     "manifest")
            manifest.check(q)
        else:
            _require(manifest is None and comparator is None, "local market only")
        stamp = q.stamp
        _require(stamp.received_time_ms - stamp.event_time_ms <= p.max_age, "stale")
        with self.gate._transaction() as db:
            if local is None:
                _require(not has_local_binding(db), "local source receipt required")
                stream = _digest([stamp.stream.record(), manifest.adapter_version])
            else:
                local_source, receipt = local
                _require(local_source.economics.policy == p and receipt.quote == q,
                         "local policy")
                stream = consume_local_source(db, local_source, receipt, self.token)
            ctx = self._open(db)
            o, s, attempted = ctx
            v, facts = self._rebuild(db, ctx)
            seq = stamp.arrival_sequence
            digest = _digest(q.canonical_record())
            previous = db.execute("SELECT digest FROM quotes WHERE seq=?", (seq,)).fetchone()
            if previous:
                _require(previous == (digest,), "conflicting quote")
                return v
            last = db.execute(
                "SELECT seq,at,source FROM quotes ORDER BY seq DESC LIMIT 1"
            ).fetchone()
            if last:
                n, at, source = last
                _require(
                    seq == n + 1 and stamp.received_time_ms >= at and source == stream,
                    "quote ordering",
                )
            profile = read_profile(db)
            delayed = stamp.event_time_ms <= attempted or stamp.event_time_ms < v.at
            if delayed:
                _require(profile is not None, "early quote")
                _require(stamp.received_time_ms >= v.at, "receipt before lifecycle")
                # A timer or ACK can precede delivery without changing owned
                # exposure. Never apply a later position or stop retroactively.
                for (body,) in db.execute("SELECT body FROM reports ORDER BY seq DESC"):
                    event = Report.decode(body)
                    if event.at <= stamp.event_time_ms:
                        break
                    _require(event.action in (Action.ACK, Action.EXPIRED, Action.REDUCE,
                                              Action.CANCEL_REQUEST, Action.CANCELLED),
                             "delayed quote crosses exposure change")
            if profile:
                clock = db.execute("SELECT clock FROM control").fetchone()[0]
                _require(stamp.received_time_ms >= clock, "receipt before control")
            _require(v.phase != "SUBMITTED" or (
                profile is not None and not v.unknown
                and stamp.received_time_ms < attempted + profile.friction.latency_ms
            ), "unconfirmed order")
            if v.unknown:
                _require(
                    db.execute("SELECT incident FROM uncertainty").fetchone() == (0,)
                    and db.execute("SELECT count(*) FROM reports").fetchone() == (v.watermark,)
                    and v.position
                    and v.stop
                    and v.protected == abs(v.position),
                    "unconfirmed protection",
                )
            db.execute(
                "INSERT INTO quotes VALUES(?,?,?,?)", (seq, digest, stamp.received_time_ms, stream)
            )
            seen = db.execute("SELECT payload FROM seen WHERE id=?", (q.event_id,)).fetchone()
            if seen:
                _require(seen == (q.payload_hash,), "conflicting quote payload")
                return v
            latest = db.execute(
                "SELECT number,stamp FROM seen ORDER BY number DESC LIMIT 1"
            ).fetchone()
            if latest:
                _require(
                    stamp.source_sequence == latest[0] + 1 and stamp.event_time_ms >= latest[1],
                    "source gap",
                )
            db.execute(
                "INSERT INTO seen VALUES(?,?,?,?)",
                (q.event_id, q.payload_hash, stamp.source_sequence, stamp.event_time_ms),
            )
            latency = residual = 0
            bracket = profile.s1 if profile else None
            active = eligible = True
            if bracket and v.pending:
                active, eligible = bracket.eligibility(comparator, q, profile.friction)
            if profile:
                profile.window.check_observation(s.quote_observed, attempted)
                _require(seq > profile.trigger_seq and (last or seq == profile.trigger_seq + 1),
                         "trigger reuse or gap")
                q = profile.observed(q)
                if local is None:
                    manifest.check(q)
                else:
                    local_source.check_transformed(q)
                latency = profile.friction.latency_ms
                residual = profile.friction.residual_ticks
            # At an equal receipt watermark, expire the known entry remainder
            # first; any still-owned protection remains eligible on this quote.
            v = self._expire(db, ctx, v, stamp.received_time_ms)
            if self._mark(db, ctx, q, v, facts, "before"):
                v = self._reduce(db, ctx, v, stamp.received_time_ms)
            sign = 1 if o.side == "BUY" else -1
            close = q.bid_ticks if sign > 0 else q.ask_ticks
            stop = v.stop is not None and (v.triggered or (close - v.stop) * sign <= 0)
            reducing = (v.reduce_at is not None and stamp.event_time_ms > v.reduce_at + latency
                        and not v.unknown and not v.pending and not v.breach)
            target = (bracket is not None and v.position and not v.unknown and not v.breach
                      and (close - sign * residual - bracket.target) * sign >= 0)
            if bracket and v.pending and not v.unknown and (not active or target):
                if v.phase in ("WORKING", "PARTIAL"):
                    v = self._insert(db, ctx, Report(
                        self.token, v.watermark + 1, stamp.received_time_ms, Action.CANCEL_REQUEST
                    ))
                elif v.phase == "SUBMITTED":
                    db.execute("UPDATE control SET halted=1")
                    self.gate._audit(db, "S1 blocked before ACK", stamp.received_time_ms)
            take_profit = target and not v.pending
            if (stop or reducing or take_profit) and v.position:
                _require(v.protected == abs(v.position), "protection mismatch")
                size = q.bid_size_steps if sign > 0 else q.ask_size_steps
                qty = -sign * min(abs(v.position), size or 0)
                price = close - sign * residual
                if take_profit and not stop:
                    price = bracket.target
                action = Action.STOP if stop else Action.EXIT
            elif v.unknown:
                return v
            elif (
                v.pending
                and v.phase in ("WORKING", "PARTIAL")
                and not db.execute("SELECT halted FROM control").fetchone()[0]
            ):
                size = q.ask_size_steps if sign > 0 else q.bid_size_steps
                if not eligible or delayed or stamp.event_time_ms <= attempted + latency:
                    return v
                if q.ask_ticks - q.bid_ticks > p.max_spread:
                    db.execute("UPDATE control SET halted=1")
                    self.gate._audit(db, "spread exceeded", stamp.received_time_ms)
                    return v
                price = (q.ask_ticks if sign > 0 else q.bid_ticks) + sign * residual
                qty = sign * min(v.pending, size or 0)
                if (price - o.adverse_entry) * sign > 0 or (close - o.stop) * sign <= 0:
                    return v
                action = Action.ENTRY
            else:
                return v
            # Bind the actual observed trigger in the same transaction as the
            # report. No trigger quote is invented for a timer-driven reduction.
            if profile is not None and (
                (action is Action.STOP and not v.triggered)
                or (action is Action.EXIT and take_profit and qty)
            ):
                kind = "stop" if action is Action.STOP else "target"
                self.gate._audit(db, canonical_json([
                    "exit-benchmark-v1", self.token, v.watermark + 1, kind, seq,
                    stamp.event_time_ms, stamp.received_time_ms, q.bid_ticks, q.ask_ticks,
                ]), stamp.received_time_ms)
            if not qty:
                if action is Action.STOP and not v.triggered:
                    return self._insert(
                        db,
                        ctx,
                        Report(self.token, v.watermark + 1, stamp.received_time_ms, Action.TRIGGER),
                    )
                return v
            p.book.price(price)
            with localcontext(prec=100):
                fee = Decimal(abs(qty) * p.round_trip_fee) * p.book.quantum / 2
            f = Fact(
                p.book.scope, "sim-" + digest, stamp.received_time_ms, Kind.FILL, qty, price, fee
            )
            protected = abs(v.position + qty)
            level = (v.stop or o.stop) if protected else None
            result = self._insert(
                db,
                ctx,
                Report(
                    self.token, v.watermark + 1, stamp.received_time_ms, action, f, level, protected
                ),
            )

            facts[f.identity] = f
            if self._mark(db, ctx, q, result, facts, "after"):
                result = self._reduce(db, ctx, result, stamp.received_time_ms)
            return result

    def backup(self, path: Path, expected_tip: str, now: int, *, expected_store=None):
        """Publish an independently checked disarmed recovery copy, never overwrite a store."""
        from grog.v2.recovery_pin import _checkpoint

        _require(path.suffix == ".grogrisk", "backup suffix")
        with TemporaryDirectory(dir=path.parent) as temp:
            target = Path(temp) / "restored.grogrisk"
            uri = self.gate.path.resolve().as_uri() + "?mode=ro"
            with (
                closing(sqlite3.connect(uri, uri=True)) as src,
                closing(sqlite3.connect(target)) as dst,
            ):
                src.backup(dst)
                _require(dst.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "integrity")
                if read_profile(dst) or expected_store is not None:
                    _require(expected_store == _checkpoint(self, dst), "wrong store checkpoint")
                    latest = dst.execute("SELECT max(at) FROM quotes").fetchone()[0]
                    clock = dst.execute("SELECT clock FROM control").fetchone()[0]
                    _require(now >= max(latest or 0, clock), "restore clock regression")
            restored = Lifecycle(Gate(target, self.gate.policy), self.token)
            state = restored.view()
            _require(state.tip == expected_tip and state.at <= now, "wrong checkpoint")
            restored.gate.recover(now)
            with restored.gate._transaction() as db:
                replayed = restored._save(db, restored._open(db))
                _require(replayed.tip == expected_tip and replayed.unknown, "unsafe restore")
            os.link(target, path)
        return Lifecycle(Gate(path, self.gate.policy), self.token)
