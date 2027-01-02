"""Registered synthetic H1 stream with explicit optional checked simulation."""

from contextlib import contextmanager
from dataclasses import asdict, replace

from grog.domain.ids import canonical_json
from grog.v2.cycle_rotation import _remember_trigger, rotate_cycle
from grog.v2.decision_stream import open_decisions
from grog.v2.domain import _digest
from grog.v2.evaluation import Friction
from grog.v2.event_calendar import EventCalendar
from grog.v2.execution_profile import ExecutionProfile, bind_profile
from grog.v2.fixture_statement import FixtureStatement
from grog.v2.lifecycle import Lifecycle
from grog.v2.management import supervise
from grog.v2.marked_statement import MarkedStatement
from grog.v2.risk import Request, Snapshot, _require, capacity, carried_opening_bases, reconcile
from grog.v2.s1_order import freeze_order
from grog.v2.strategy import Action, Strategy, decide

_SOFT_ROTATION = frozenset({
    "outstanding_reservation", "already_consumed", "missing_approval", "quantity",
    "notional", "per_entry_risk", "liquidity", "expiry", "stop_direction",
    "insufficient S1 capacity",
})


PAPER_OPERATOR_CONTROL = "paper-emergency-v1"
PAPER_OPERATOR_PROTOCOL = _digest(["local-paper-fixture-v1", "nonqualifying-paper-series"])


def check_operator_control(registry, callback, *, checked, strategy, scoring_design,
                           event_calendar):
    """Only the finite paper-series protocol may carry a cooperative operator veto."""
    if callback is not None:
        _require(callable(callback) and checked and strategy is not None
                 and registry.plan.protocol == PAPER_OPERATOR_PROTOCOL
                 and scoring_design is None and event_calendar is None,
                 "paper-only operator control")


def _operator_requested(callback):
    if callback is None:
        return False
    requested = callback()
    _require(type(requested) is bool, "invalid operator control")
    return requested


def s1_model(*, repeat, event_bound):
    mode = "repeat" if repeat else "first"
    return f"checked-s1-{mode}-event-v1" if event_bound else f"checked-s1-{mode}-v1"


def simulator_pin(friction, short_allowed, *, checked=False, s1=False, repeat=False,
                  event_bound=False, common_scored=False):
    _require(type(friction) is Friction and type(short_allowed) is bool, "trial configuration")
    _require(type(checked) is bool, "fixture mode")
    _require(type(repeat) is bool and (not repeat or s1 is True), "repeat mode")
    _require(type(event_bound) is bool and (not event_bound or checked),
             "event calendar requires checked execution")
    model = "checked-h1-v4" if checked else "first-h1-v1"
    if event_bound:
        model = "checked-h1-event-v1"
    if s1:
        _require(checked, "S1 requires checked execution")
        model = s1_model(repeat=repeat, event_bound=event_bound)
    _require(type(common_scored) is bool and (not common_scored or (
        checked and (not s1 or repeat))), "common scoring simulator")
    if common_scored:
        model = ["common-scored-v1", model]
    return _digest([model, asdict(friction), short_allowed])


def _s1_order(policy, step, friction, short_allowed, snapshot):
    current = step.comparator
    _require(step.before_cutoff and len(current.ready) == 1
             and current.ready[0] in current.unblocked, "ambiguous or blocked READY")
    if step.calendar_state is not None:
        _require(current.ready[0].cutoff_ms <= step.entry_cutoff, "S1 calendar horizon")
    bracket = freeze_order(current.ready[0], friction, short_allowed=short_allowed)
    stressed = replace(snapshot, liquidity=friction.depth(snapshot.liquidity))
    proposal = bracket.request(policy, policy.book.contract.min_steps)
    qty = capacity(policy, proposal, stressed, bracket.ready_ms)
    _require(qty > 0, "insufficient S1 capacity")
    return bracket, bracket.request(policy, qty)


def _open_order(policy, profile, intent, step, snapshot):
    c = policy.book.contract
    q = step.observation
    now = q.stamp.received_time_ms
    f = profile.friction
    _require(intent.decision_ms == now and step.before_cutoff, "decision clock")
    expires = min(intent.expires, step.entry_cutoff, profile.window.end)
    _require(now + f.latency_ms < expires, "no eligible interval")
    price = f.price(q.bid_ticks, q.ask_ticks, intent.side)
    order = Request(intent.identity, "OFFLINE", c.account, c.grid.identity.contract_id,
                    "BUY" if intent.side == 1 else "SELL", c.min_steps, price,
                    price - intent.side * intent.distance, expires)
    depth = q.ask_size_steps if intent.side == 1 else q.bid_size_steps
    _require(type(snapshot) is Snapshot and depth is not None and snapshot.liquidity <= depth,
             "unverified decision depth")
    stressed = replace(snapshot, liquidity=f.depth(snapshot.liquidity))
    qty = capacity(policy, order, stressed, now)
    _require(qty > 0, "insufficient capacity")
    return replace(order, quantity=qty)


def _duplicate(life, source, q):
    """Only invoked by the verified B1 spool. Never spend duplicate depth."""
    stamp = q.stamp
    now = stamp.received_time_ms
    try:
        with life.gate._transaction() as db:
            ctx = life._open(db)
            v, _ = life._rebuild(db, ctx)
            seq, at, stream = db.execute(
                "SELECT seq,at,source FROM quotes ORDER BY seq DESC LIMIT 1"
            ).fetchone()
            clock = db.execute("SELECT clock FROM control").fetchone()[0]
            _require(stamp.arrival_sequence == seq + 1 and now >= max(at, clock, v.at)
                     and stream == _digest([stamp.stream.record(), source.adapter_version]),
                     "duplicate delivery ordering")
            db.execute("INSERT INTO quotes VALUES(?,?,?,?)",
                       (seq + 1, _digest(q.canonical_record()), now, stream))
            life.gate._audit(db, canonical_json(["verified duplicate", seq + 1, q.event_id]), now)
            life._expire(db, ctx, v, now)
    except ValueError:
        life.gate.halt("duplicate delivery rejected", now)
        raise


class _Schedule:
    """Advance through observed receipts or an explicit contract deadline."""

    def __init__(self, age, trigger, expiry, statement, flatten, strategy, bracket,
                 event_calendar=None, operator_stop=None):
        self.bracket = bracket
        self.strategy = strategy
        self.flatten = flatten if statement else None
        self.statement = statement
        self.age = age
        self.expiry = expiry
        self.timeout = trigger.stamp.event_time_ms + age + 1
        self.calendar = event_calendar
        self.calendar_at = (event_calendar.next_change(trigger.stamp.available_at_ms)
                            if event_calendar is not None else None)
        self.calendar_due = None
        self.operator_stop = operator_stop
        self.operator_stopped = False

    def operator_boundary(self, life, now):
        if not self.operator_stopped and not _operator_requested(self.operator_stop):
            return
        witness = self.statement
        _require(witness is not None, "checked operator statement")
        first = not self.operator_stopped
        self.operator_stopped = True
        if not first and witness.proof.phase not in ("WORKING", "PARTIAL") and (
                not witness.proof.position or witness.reduce_at is not None
                or witness.triggered):
            return
        life.operator_closeout(witness.proof, now)
        expected = witness.reduce(now)
        if expected.proof.watermark:
            life.reconcile(expected.proof)
        self.statement = expected

    def before(self, life, q, *, duplicate=False):
        self.advance(life, q.stamp.received_time_ms)
        self.operator_boundary(life, q.stamp.received_time_ms)
        if not duplicate:
            self.timeout = q.stamp.event_time_ms + self.age + 1

    def advance(self, life, now):
        while True:
            witness = self.statement
            ack = cancel = None
            if witness is not None:
                if witness.proof.phase == "SUBMITTED":
                    ack = witness.sent + witness.friction.latency_ms
                cancel = witness.cancel_at
            adjustment = witness.replace_at if witness else None
            legacy_timers = (self.expiry, self.timeout, self.flatten, ack, cancel, adjustment)
            timers = (*legacy_timers, self.calendar_at)
            at = min((t for t in timers if t is not None), default=None)
            if at is None or at > now:
                break
            state = life.view()
            if at == ack:
                _require(not state.unknown and state.phase == "SUBMITTED", "unexpected ACK state")
                witness, report = witness.acknowledge(at)
                state = life.apply(report)
            if (at == self.expiry or at == self.timeout) and (
                    state.unknown or state.pending or state.position):
                state = life.supervise_clock(at)
            if at == self.expiry:
                if witness and witness.proof.phase in ("WORKING", "PARTIAL", "CANCEL_PENDING"):
                    witness = witness.expire(at)
                self.expiry = None
            if at == self.timeout:
                if witness:
                    witness = witness.reduce(at)
                self.timeout = None
            if at == cancel and witness.cancel_at is not None:
                witness, report = witness.cancel(at)
                state = life.apply(report)
            if at == adjustment:
                witness, report = witness.confirm(at)
                state = life.apply(report)
            if at == self.flatten:
                if witness.proof.position and witness.reduce_at is None and not witness.triggered:
                    state = life.request_exit(witness.proof, at, "scheduled-closeout")
                    witness = witness.reduce(at)
                self.flatten = None
            calendar_changed = at == self.calendar_at
            if calendar_changed:
                calendar = self.calendar.state_at(at)
                self.calendar_at = self.calendar.next_change(at)
                if not calendar.entries_allowed and (state.position or state.pending):
                    if self.calendar_due is None:
                        self.calendar_due = (at, calendar)
                else:
                    # A previously triggered pre-ACK cancellation cannot be undone.
                    calendar_changed = False
            acted = False
            if self.calendar_due is not None and (calendar_changed or at == ack):
                due, calendar = self.calendar_due
                if state.position or state.pending:
                    state = life.calendar_closeout(witness.proof, at, due=due, calendar=calendar)
                    witness = witness.reduce(at)
                    acted = True
                if state.phase != "SUBMITTED":
                    self.calendar_due = None
            if witness and witness.proof.watermark and (at in legacy_timers or acted):
                _require(not state.unknown and not state.breach, "unresolved timer")
                life.reconcile(witness.proof)
            self.statement = witness

    def stream(self, steps, active):
        for step in steps:
            self.before(active(), step.observation)
            yield step
            # The caller must match this exact accepted observation or consume
            # it as a rotation trigger before any later timer can run.
            life = active()
            q = step.observation
            with life.gate._transaction() as db:
                latest = db.execute(
                    "SELECT seq,digest FROM quotes ORDER BY seq DESC LIMIT 1"
                ).fetchone()
            if latest != (q.stamp.arrival_sequence, _digest(q.canonical_record())):
                life.gate.halt("unconsumed trial observation", q.stamp.received_time_ms)
                raise ValueError("unconsumed trial observation")


class _Remaining:
    """Only the most recently yielded decision may rotate a proven flat cycle."""

    def __init__(self, steps, rotate, schedule, active, source):
        self._schedule = schedule
        self._marks = MarkedStatement(schedule.statement) if schedule.statement else None
        self._active = active
        self._source = source
        self._steps = steps
        self._rotate = rotate
        self._failed = False
        self._exhausted = False
        self._current = None

    def __iter__(self):
        return self

    def __next__(self):
        if self.statement and self._current is not None:
            self._failed = True
            self._active().gate.halt("unchecked observation",
                                     self._current.observation.stamp.received_time_ms)
            raise ValueError("unchecked observation")
        self._current = None
        _require(not self._failed, "failed trial stream")
        try:
            self._current = next(self._steps)
        except StopIteration:
            self._exhausted = True
            raise
        except Exception:
            self._failed = True
            raise
        return self._current

    @property
    def exhausted(self):
        return self._exhausted and not self._failed

    @property
    def statement(self):
        return self._schedule.statement

    def contract_deadline(self, at):
        """Drain earlier timers without inventing a final quote or execution."""
        life = self._active()
        contract = life.gate.policy.book.contract
        _require(self.exhausted and type(at) is int
                 and at == contract.valid_until == contract.grid.expiry_ms,
                 "contract deadline")
        self._schedule.advance(life, at - 1)
        state = life.view()
        if (state.position or state.pending or state.unknown or state.breach
                or state.replacement is not None):
            state = life.supervise_clock(at)
            life.gate.halt("unresolved contract expiry", at)
        else:
            # A flat trade's label must stay inside its half-open partition.
            with life.gate._transaction() as db:
                life.gate._audit(db, "flat contract expiry", at)
        return state

    def calendar_deadline(self, end):
        """Advance the event-bound research clock, without a synthetic EOF quote."""
        _require(self.exhausted and self._schedule.calendar is not None
                 and type(end) is int, "calendar deadline")
        life = self._active()
        state = life.view()
        if state.pending or state.position:
            self._schedule.advance(life, end - 1)

    def verified_marks(self):
        _require(self.exhausted and self._marks is not None, "unfinished marks")
        return self._marks.verify(self._active().gate)

    def match(self):
        """Compare one verified observation against the independently computed wire tip."""
        step, self._current = self._current, None
        _require(step is not None and self.statement is not None, "missing checked step")
        life = self._active()
        q = step.observation
        try:
            expected = self.statement.observe(q, bracket=self._schedule.bracket,
                                              comparator=step.comparator)
            actual = life.quote(self._source, q, comparator=step.comparator)
            self._marks.observe(self.statement, expected, q)
            _require(not actual.unknown and not actual.breach, "unresolved fixture")
            if expected.proof.watermark:
                life.reconcile(expected.proof)
            else:
                _require(actual.phase == "SUBMITTED" and not actual.watermark, "early ACK")
            if (self._schedule.bracket is None and step.frame
                    and expected.proof.position and not expected.triggered
                    and expected.reduce_at is None):
                managed = supervise(life, expected.proof, self._schedule.strategy,
                                    scope=step.frame.bar.scope, deadline=self._schedule.flatten,
                                    now=q.stamp.received_time_ms, frame=step.frame, quote=q)
                proposal = managed.proposal
                if proposal.action is Action.TIGHTEN:
                    expected = expected.tighten(proposal.decision_ms, proposal.stop)
                elif proposal.action is Action.EXIT:
                    expected = expected.reduce(proposal.decision_ms)
                actual = life.reconcile(expected.proof)
            self._schedule.statement = expected
            self._schedule.operator_boundary(life, q.stamp.received_time_ms)
            return life.view() if self._schedule.operator_stopped else actual
        except Exception:
            self._failed = True
            life.gate.halt("fixture reconciliation failed", q.stamp.received_time_ms)
            raise

    def rotate(self, proof, account, *, archive_tip):
        step, self._current = self._current, None
        _require(step is not None and (step.frame is not None or step.comparator is not None),
                 "missing rotation frame")
        try:
            if self.statement:
                _require(proof == self.statement.proof, "fixture proof mismatch")
            return self._rotate(step, proof, account, archive_tip)
        except Exception:
            self._failed = True
            raise

    def close(self):
        if not self._exhausted:
            self._failed = True
        self._current = None
        self._steps = iter(())
        self._rotate = None


def check_epoch_window(gate, window):
    carried = gate.carried()
    if carried is not None:
        _require(carried.prior_end_ms is not None and window.start >= carried.prior_end_ms,
                 "overlapping or undated epoch")
        if gate.policy.risk_periods:
            _require(carried.risk_anchor_ms == window.start, "risk anchor differs from window")
            _require(gate.policy.book.contract.session_index(window.start) >= 0,
                     "unknown risk session")


def _first_snapshot(policy, carried, snapshot, now):
    """Derive only the risk-period bases; retain independently supplied quote facts."""
    if carried is None or carried.risk_anchor_ms is None:
        return snapshot
    daily, weekly = carried_opening_bases(policy, carried, now)
    _require(type(snapshot) is Snapshot
             and (snapshot.daily_base, snapshot.weekly_base) in (
                 (carried.daily_base, carried.weekly_base), (daily, weekly)),
             "opening fixture bases")
    return replace(snapshot, daily_base=daily, weekly_base=weekly)


@contextmanager
def open_first(registry, attempt, *, expected_tip, root, max_bytes, source, sessions,
                strategy: Strategy | None, friction: Friction, short_allowed: bool, gate, ledger,
                first_postclose_delay_ms=None,
                snapshot: Snapshot, checked=False, repeat=False, lose_reply=False,
                segments=None, _trace=None, archive_limit=None, event_calendar=None,
                scoring_design=None, _alignment=None, _linked_scoring=None,
                _operator_stop=None):
    """Consume the first actionable signal only. Never skip a failed reservation."""
    check_operator_control(registry, _operator_stop, checked=checked, strategy=strategy,
                           scoring_design=scoring_design, event_calendar=event_calendar)
    matches = [a.manifest for a in registry.view(expected_tip).attempts
               if a.manifest.key == attempt and a.outcome is None]
    s1 = strategy is None
    _require(len(matches) == 1 and (s1 or type(strategy) is Strategy), "active trial")
    manifest = matches[0]
    pins = dict(manifest.pins)
    _require(event_calendar is None or type(event_calendar) is EventCalendar,
             "versioned event calendar required")
    simulator = simulator_pin(friction, short_allowed, checked=checked, s1=s1, repeat=repeat,
                              event_bound=event_calendar is not None,
                              common_scored=scoring_design is not None)
    _require(pins["policy"] == gate.policy.key
             and pins["simulator"] == simulator,
             "trial pins")
    window = registry.plan.partition(manifest.phase, manifest.fold).window
    check_epoch_window(gate, window)
    carried = gate.carried()
    decisions = open_decisions
    scoring = {}
    if scoring_design is not None:
        from grog.v2.s1_scored import checked_design, open_scored_decisions
        from grog.v2.s1_warmup import AlignmentTracker

        _require(checked and (not s1 or repeat), "common scoring execution")
        validated = checked_design(
            scoring_design, registry, expected_tip, attempt, gate,
            strategy=strategy, friction=friction, short_allowed=short_allowed,
            delay_ms=first_postclose_delay_ms, event_bound=event_calendar is not None,
            linked=_linked_scoring)
        if validated is not None:
            from grog.v2.linked_scoring import validate_execution_claim

            validate_execution_claim(registry, attempt, expected_tip, gate, validated)
        tracker = AlignmentTracker() if _alignment is None else _alignment
        _require(type(tracker) is AlignmentTracker and tracker.last_seq is None
                 and tracker.report() == AlignmentTracker().report(),
                 "fresh common scoring tracker")
        decisions = open_scored_decisions
        scoring = dict(design=scoring_design, tracker=tracker, policy=gate.policy,
                       linked=_linked_scoring)
    else:
        _require(_alignment is None and _linked_scoring is None, "unbound common scoring tracker")
    life = None

    def first_account(q, now, side):
        if _linked_scoring is None:
            return _first_snapshot(gate.policy, carried, snapshot, now)
        from grog.v2.trial_run import opening_snapshot

        return opening_snapshot(gate.policy, ledger, q, now, side=side, carried=carried)

    def rotate(step, proof, account, archive_tip):
        nonlocal life
        now = step.observation.stamp.received_time_ms
        try:
            registry.view(expected_tip)
            bracket = None
            if s1:
                _require(repeat, "single S1 cycle only")
                bracket, order = _s1_order(gate.policy, step, friction, short_allowed, account)
            else:
                intent = decide(strategy, step.frame, occupied=False, short_allowed=short_allowed,
                                entries_allowed=step.before_cutoff)
                _require(intent.action is Action.ENTER, "no entry proposal")
                order = _open_order(gate.policy, profile, intent, step, account)
            rotated = rotate_cycle(life, proof, order, account, source, step.observation, now,
                                   expected_tip=archive_tip, comparator=step.comparator,
                                   archive_limit=archive_limit)
            gate.dispatch(rotated.token, order, rotated.snapshot, now)
        except ValueError as exc:
            if s1 and life is not None and not life.gate.status().halted:
                reason = str(exc)
                if reason not in _SOFT_ROTATION:
                    life.gate.halt(reason, now)
                elif reason == "insufficient S1 capacity":
                    with life.gate._transaction() as db:
                        life.gate._audit(db, reason, now)
            raise
        life = Lifecycle(gate, rotated.token)
        if checked:
            schedule.statement = FixtureStatement.submitted(
                gate.policy, friction, order, rotated.token, step.observation,
                previous=schedule.statement, snapshot=rotated.snapshot)
        schedule.bracket = bracket
        schedule.expiry = order.expiry
        schedule.flatten = step.flatten_at if checked else None
        _require(schedule.calendar_due is None, "unresolved calendar cancellation")
        schedule.operator_boundary(life, now)
        return life, rotated.history

    def active():
        return life

    def on_duplicate(q):
        if life is not None:
            schedule.before(life, q, duplicate=True)
            _duplicate(life, source, q)

    with decisions(registry, attempt, expected_tip=expected_tip, root=root,
                        max_bytes=max_bytes, source=source, sessions=sessions,
                        strategy=strategy, first_postclose_delay_ms=first_postclose_delay_ms,
                        on_duplicate=on_duplicate, segments=segments,
                        event_calendar=event_calendar, **scoring) as steps:
        for step in steps:
            q = step.observation
            stamp = q.stamp
            now = stamp.received_time_ms
            _require(not _operator_requested(_operator_stop), "paper operator stop before entry")
            if s1:
                current = step.comparator
                if not current.ready or not step.before_cutoff:
                    continue
                snapshot = first_account(q, now, current.ready[0].signal.side.value)
                bracket, order = _s1_order(gate.policy, step, friction, short_allowed, snapshot)
                ready = current.ready[0]
                config = (ready.strategy, ready.scope, short_allowed,
                          ready.signal.signal_id) if repeat else None
                profile = ExecutionProfile(friction, window, stamp.arrival_sequence,
                                           bracket, config)
            else:
                if step.frame is None:
                    continue
                intent = decide(strategy, step.frame, occupied=False, short_allowed=short_allowed,
                                entries_allowed=step.before_cutoff)
                if _trace is not None:
                    _trace(intent)
                if intent.action is not Action.ENTER:
                    continue
                snapshot = first_account(q, now, "BUY" if intent.side == 1 else "SELL")
                profile = ExecutionProfile(friction, window, stamp.arrival_sequence)
                order = _open_order(gate.policy, profile, intent, step, snapshot)
            _require(gate.carried() == carried, "opening carry changed")
            bound = reconcile(gate.policy, order, snapshot, source, q, ledger,
                              gate.policy.book.scope, now, opening=carried is None,
                              carried=carried)
            bound = replace(bound, evidence=_digest([attempt, profile.key, bound.evidence]))
            registry.view(expected_tip)
            _require(not _operator_requested(_operator_stop), "paper operator stop before entry")
            bind_profile(gate, profile)
            with gate._checked(now, bound) as db:
                token = gate._reserve(db, order, bound, now)
                db.execute("CREATE TABLE quotes(seq INTEGER PRIMARY KEY,digest,at,source)")
                db.execute("CREATE TABLE seen(id PRIMARY KEY,payload,number,stamp)")
                stream = _digest([stamp.stream.record(), source.adapter_version])
                _remember_trigger(db, (stamp.arrival_sequence, _digest(q.canonical_record()),
                                       now, stream),
                                  (q.event_id, q.payload_hash, stamp.source_sequence,
                                   stamp.event_time_ms))
                gate._audit(db, canonical_json(["trial-v1", attempt, order.intent, token]), now)
            gate.dispatch(token, order, bound, now, lose_reply=lose_reply)
            life = Lifecycle(gate, token)
            age = min(friction.max_age_ms, gate.policy.max_age)
            statement = (FixtureStatement.submitted(
                gate.policy, friction, order, token, q, snapshot=snapshot)
                         if checked else None)
            schedule = _Schedule(age, q, order.expiry, statement, step.flatten_at, strategy,
                                 profile.s1, event_calendar, _operator_stop)
            schedule.operator_boundary(life, now)
            remaining = _Remaining(schedule.stream(steps, active), rotate, schedule, active,
                                   source)
            try:
                yield life, remaining
            finally:
                remaining.close()
            return
        yield None, steps
