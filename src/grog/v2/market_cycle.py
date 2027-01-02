"""Bounded local paper series using the existing risk/OMS and statement witness.

Single writer, explicitly armed LOCAL_TEST, frozen injected step clocks.
No external source, order transport, automatic restart, session reset or funded mode.
"""

from contextlib import contextmanager
from dataclasses import dataclass, replace
from fractions import Fraction
from pathlib import Path

from grog.domain.ids import canonical_json
from grog.v2.cycle_history import MAX_CYCLES, _load, archive_cycle, genesis
from grog.v2.domain import _digest, _uint
from grog.v2.execution_profile import bind_profile
from grog.v2.fixture_statement import FixtureStatement
from grog.v2.ledger import append, read
from grog.v2.lifecycle import Lifecycle, Proof
from grog.v2.management import supervise
from grog.v2.marked_statement import MarkedStatement, verify_bound_marks
from grog.v2.market_admission import _entry_fresh, _prepare_first_entry
from grog.v2.market_binding import (
    LocalMarketSource,
    bind_local_source,
    file_identity,
    verify_local_tip,
)
from grog.v2.market_ingress import DeliveryMode
from grog.v2.market_rotation import rotate_local_cycle
from grog.v2.risk import Gate, _require
from grog.v2.session import lease
from grog.v2.strategy import Action
from grog.v2.trial_entry import _Schedule


@dataclass(frozen=True, slots=True)
class LocalPaperResult:
    """Reconciled local-test result, not market-performance or qualification evidence."""

    proof: Proof
    ledger_tip: str
    receipt_sequence: int
    receipt_chain: str
    marks_tip: str
    mode: str = "LOCAL_TEST"
    qualified: bool = False
    cycles: int = 1
    archive_tip: str | None = None


def _opening(ledger, book, identity):
    _require(file_identity(ledger) == identity, "opening ledger identity changed")
    history = read(ledger, book, expected_tip=book.scope)
    _require(not history.rows and not history.blocked, "opening ledger changed")


class LocalPaperCycle:
    """Held lease and one active lifecycle. All methods require serialized use."""

    def __init__(
        self, runtime, source, ledger, identity, life, witness, trigger, cutoff, max_cycles,
    ):
        self._runtime = runtime
        self._source = source
        self._ledger = ledger
        self._identity = identity
        self._life = life
        self._active = True
        self._fault = None
        self._result = None
        self._stop_requested = False
        self._max_cycles = max_cycles
        self._cycles = 1
        self._archive_tip = genesis(life.gate.policy)
        contract = life.gate.policy.book.contract
        self._session_end = contract.sessions[
            contract.session_index(trigger.stamp.received_time_ms)
        ].end
        self._age = min(life.gate.policy.max_age, source.economics.friction.max_age_ms)
        self._marks = MarkedStatement(witness)
        self._schedule = _Schedule(
            self._age, trigger, witness.order.expiry, witness, cutoff,
            runtime.strategy, None, runtime.calendar, lambda: self._stop_requested,
        )
        self._now, self._mono = source.journal._clocks()
        _require(self._now == trigger.stamp.received_time_ms, "local virtual step clock")

    @property
    def fault(self):
        return self._fault

    @property
    def risk_path(self):
        return self._life.gate.path

    @property
    def result(self):
        return self._result

    @property
    def cycles(self):
        return self._cycles

    def _check_active(self):
        _require(self._active and self._result is None, "local cycle not active")
        _require(self._fault is None, "local cycle contained")

    def _sample(self):
        wall, mono = self._source.journal._clocks()
        _require(mono >= self._mono, "local monotonic regression")
        self._now = max(wall, self._now + mono - self._mono)
        self._mono = mono
        _uint("local effective UTC", self._now)
        return self._now

    def _contain(self, reason):
        self._fault = self._fault or reason
        self._life.gate._contain(self._now)

    def _verify_source(self):
        _opening(self._ledger, self._life.gate.policy.book, self._identity)
        with self._life.gate._transaction() as db:
            history = _load(db, self._life.gate, self._archive_tip)
            _require(len(history.cycles) == self._cycles - 1, "local archive prefix")
            return verify_local_tip(db, self._source, self._life.token, self._ledger)

    def _reconcile(self, expected, actual):
        _require(not actual.unknown and not actual.breach, "unresolved local lifecycle")
        if expected.proof.watermark:
            return self._life.reconcile(expected.proof)
        _require(all(getattr(actual, name) == getattr(expected.proof, name)
                     for name in Proof.__annotations__), "unconfirmed local submission")
        return actual

    def _operator_boundary(self, now):
        if self._life.gate.status().halted:
            self._stop_requested = True
        self._schedule.operator_boundary(self._life, now)
        return self._life.view()

    def tick(self):
        """Drive due timers even without quotes. Never invent a market fill."""
        self._check_active()
        try:
            now = self._sample()
            self._verify_source()
            self._schedule.advance(self._life, now)
            state = self._operator_boundary(now)
            _require(not state.unknown and not state.breach, "unresolved local timer")
            if state.pending or state.position:
                if (
                    not self._runtime.watchdog()
                    or not self._source.journal.fresh(max_age_ms=self._age)
                ):
                    self._stop_requested = True
                    self._schedule.operator_boundary(self._life, now)
                    self._contain("local observation freshness lost")
                    state = self._life.view()
            return state
        except Exception:
            self._contain("local timer or custody failure")
            raise

    def request_close(self):
        """Operator veto plus confirmed cancellation/reduction requests, not flatness."""
        self._check_active()
        self._stop_requested = True
        return self.tick()

    def _rotate(self, decision):
        previous = self._schedule.statement
        gate = self._life.gate
        rotated = rotate_local_cycle(
            self._life, previous.proof, self._runtime, self._source,
            expected_tip=self._archive_tip,
        )
        if rotated is None:
            return None
        rotation, order, admitted = rotated
        _require(admitted == decision, "local rotation decision changed")
        q = self._source.current(decision.receipt)
        now = q.stamp.received_time_ms
        _opening(self._ledger, gate.policy.book, self._identity)
        _entry_fresh(self._runtime, self._source.economics, decision, order)
        witness = FixtureStatement.submitted(
            gate.policy, self._source.economics.friction, order, rotation.token, q,
            previous=previous, snapshot=rotation.snapshot,
        )
        gate.dispatch(rotation.token, order, rotation.snapshot, now)
        life = Lifecycle(gate, rotation.token)
        cutoff = self._runtime.sessions[gate.policy.book.contract.session_index(now)].flatten_at
        self._life = life
        self._archive_tip = rotation.history.tip
        self._cycles += 1
        self._schedule = _Schedule(
            self._age, q, order.expiry, witness, cutoff,
            self._runtime.strategy, None, self._runtime.calendar,
            lambda: self._stop_requested,
        )
        return self._reconcile(witness, life.view())

    def observe(self, record: str, raw: bytes, payload: str):
        """One new current delivery, exactly one original simulated matching opportunity."""
        self._check_active()
        state = self.tick()
        self._check_active()
        flat = not state.pending and not state.position
        _require(not flat or (
            self._cycles < self._max_cycles and not self._stop_requested
            and self._now < self._session_end
        ), "cycle already flat")
        try:
            decision = self._runtime.observe(record, raw, payload, DeliveryMode.CURRENT)
            receipt = decision.receipt
            q = self._source.current(receipt)
            now = q.stamp.received_time_ms
            _require(now == self._now, "local virtual step clock")
            if flat and decision.proposal is not None and decision.proposal.action is Action.ENTER:
                rotated = self._rotate(decision)
                if rotated is not None:
                    return rotated
            self._schedule.before(self._life, q)
            before = self._schedule.statement
            expected = before.observe(q)
            actual = self._life.quote_market(self._source, receipt)
            self._marks.observe(before, expected, q)
            self._reconcile(expected, actual)
            if (
                decision.frame is not None and expected.proof.position
                and not expected.triggered and expected.reduce_at is None
                and not self._stop_requested and not self._life.gate.status().halted
            ):
                managed = supervise(
                    self._life, expected.proof, self._runtime.strategy,
                    scope=decision.frame.bar.scope, deadline=self._schedule.flatten,
                    now=now, frame=decision.frame, quote=q,
                )
                proposal = managed.proposal
                if proposal.action is Action.TIGHTEN:
                    expected = expected.tighten(proposal.decision_ms, proposal.stop)
                elif proposal.action is Action.EXIT:
                    expected = expected.reduce(proposal.decision_ms)
                self._reconcile(expected, managed.view)
            self._schedule.statement = expected
            return self._operator_boundary(now)
        except Exception:
            self._contain("local matching or reconciliation failure")
            raise

    def finish(self) -> LocalPaperResult:
        """Publish the original reconciled flat facts once, never reset the account."""
        self._check_active()
        # A premature finish is a harmless refusal. Do not consume the session.
        state = self._life.view()
        _require(not state.pending and not state.position and not state.unknown
                 and not state.breach, "local cycle not flat")
        try:
            now = self._sample()
            seq, chain = self._verify_source()
            gate = self._life.gate
            book = gate.policy.book
            proof = self._schedule.statement.proof
            closed = self._life.closed_cycle(proof)
            marks = self._marks.verify(gate)
            bound = verify_bound_marks(gate)
            _require(bound["count"] == marks["count"], "local mark count mismatch")
            _opening(self._ledger, book, self._identity)
            facts = closed.facts
            archive_tip = None
            if self._max_cycles > 1:
                archive = archive_cycle(self._life, proof, expected_tip=self._archive_tip)
                _require(len(archive.cycles) == self._cycles and archive.cash == proof.cash,
                         "local closing archive mismatch")
                facts = archive.facts
                archive_tip = archive.tip
            if facts:
                history = append(self._ledger, book, facts, expected_tip=book.scope)
            else:
                history = read(self._ledger, book, expected_tip=book.scope)
            verified = read(self._ledger, book, expected_tip=history.tip)
            _require(file_identity(self._ledger) == self._identity
                     and not verified.blocked, "local closing ledger")
            if verified.rows:
                row = verified.rows[-1]
                _require(not row.position and not row.margin and row.cash == proof.cash,
                         "local closing cash mismatch")
            else:
                _require(not facts and proof.cash == Fraction(book.initial),
                         "local opening cash mismatch")
            result = LocalPaperResult(
                proof, verified.tip, seq, chain, marks["tip"],
                cycles=self._cycles, archive_tip=archive_tip,
            )
            with gate._transaction() as db:
                _require(verify_local_tip(db, self._source, self._life.token, self._ledger)
                         == (seq, chain), "local terminal source changed")
                terminal = [
                    "local-paper-terminal-v1", proof.token, proof.tip, verified.tip,
                    seq, chain, marks["tip"], str(proof.cash),
                ]
                if archive_tip is not None:
                    _require(_load(db, gate, archive_tip).cash == proof.cash,
                             "local closing archive changed")
                    terminal[0] = "local-paper-terminal-v2"
                    terminal.extend([self._cycles, archive_tip])
                gate._audit(db, canonical_json(terminal), now)
            self._result = result
            return result
        except Exception:
            self._contain("local terminal reconciliation failure")
            raise


@contextmanager
def open_local_cycle(
    runtime, economics, ledger: Path, *, expected_preview: str, arm: bool, max_cycles: int = 1,
):
    """Create-only execution scope. Explicit arm applies only to this bounded local series.

    The ledger directory is the cooperating single-writer lease. The dedicated
    risk file is the durable one-use claim. Existing claims cannot be reopened;
    interruptions retain their original artifacts and require reconciliation.
    """
    _require(arm is True, "explicit local paper arm required")
    _require(type(max_cycles) is int and 1 <= max_cycles <= MAX_CYCLES, "local cycle bound")
    ledger = Path(ledger)
    _require(ledger.suffix == ".grogledger", "dedicated local opening ledger")
    with lease(ledger.parent):
        identity = file_identity(ledger)
        preview, order, snapshot, profile, decision = _prepare_first_entry(
            runtime, economics, ledger,
        )
        _require(preview.evidence == expected_preview and preview.quantity > 0,
                 "local preview changed or no risk capacity")
        p = economics.policy
        _require(p.book.contract.capabilities == "bracket", "local protection unsupported")
        _opening(ledger, p.book, identity)
        source = LocalMarketSource(runtime.journal, economics)
        q = source.current(decision.receipt)
        now = q.stamp.received_time_ms
        _require(runtime.current_decision() == decision, "local proposal changed")
        # A fresh create-only Gate file prevents implicit repeat submission.
        gate = Gate.create(ledger.with_suffix(".grogrisk"), p)
        cycle = None
        try:
            bind_profile(gate, profile)
            # These flags now bind a held local lease, explicit arm, empty
            # reconciled account, and supported simulated protection model.
            snapshot = replace(snapshot, evidence=_digest([
                "local-paper-reservation-v1", preview.evidence, source.identity(), identity,
            ]))
            with gate._checked(now, snapshot) as db:
                token = gate._reserve(db, order, snapshot, now)
                bind_local_source(
                    db, source, decision.receipt, token, preview, profile, ledger,
                    max_cycles=max_cycles,
                )
            _opening(ledger, p.book, identity)
            _require(runtime.current_decision() == decision, "local proposal changed")
            source.current(decision.receipt)
            gate.dispatch(token, order, snapshot, now)
            life = Lifecycle(gate, token)
            witness = FixtureStatement.submitted(
                p, economics.friction, order, token, q, snapshot=snapshot,
            )
            cutoff = runtime.sessions[p.book.contract.session_index(now)].flatten_at
            cycle = LocalPaperCycle(
                runtime, source, ledger, identity, life, witness, q, cutoff, max_cycles,
            )
            cycle._reconcile(witness, life.view())
            yield cycle
        finally:
            if cycle is not None:
                cycle._active = False
            if cycle is None or cycle.result is None:
                # No new order, retry, or fabricated flatness on interruption.
                gate._contain(now if cycle is None else cycle._now)
