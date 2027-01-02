"""M3b: bounded, independently paced LOCAL_TEST paper supervisor.

Only scheduled local virtual-clock observations are supported. Wall time paces
the exercise and bounds backlog; it is not evidence of external market timing.
One owner executes all financial transitions. No provider I/O or auto-restart.
"""

from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Condition, Lock, get_ident
from time import monotonic_ns

from grog.v2.domain import _uint
from grog.v2.market_admission import HypotheticalEconomics
from grog.v2.market_cycle import LocalPaperResult, open_local_cycle
from grog.v2.market_decisions import MarketDecisions
from grog.v2.market_ingress import MAX_READ, EvidenceClass, _decode
from grog.v2.risk import _require

MAX_RUNTIME_MS = 24 * 60 * 60 * 1000
MAX_DRAIN_MS = 60 * 1000


class StepClock:
    """A frozen logical UTC/elapsed clock, with one writer during supervision."""

    def __init__(self, start_ms: int = 0):
        _uint("virtual start", start_ms)
        self._wall = start_ms
        self._mono = 0
        self._owner = None
        self._lock = Lock()

    def now_ms(self):
        with self._lock:
            return self._wall

    def elapsed_ms(self):
        with self._lock:
            return self._mono

    def advance_to(self, at: int):
        _uint("virtual time", at)
        with self._lock:
            _require(self._owner in (None, get_ident()), "virtual clock owner")
            _require(at >= self._wall, "virtual clock regression")
            elapsed = self._mono + at - self._wall
            _uint("virtual elapsed time", elapsed)
            self._wall, self._mono = at, elapsed

    @contextmanager
    def _claim(self):
        with self._lock:
            _require(self._owner is None, "virtual clock already owned")
            self._owner = get_ident()
        try:
            yield
        finally:
            with self._lock:
                self._owner = None


@dataclass(frozen=True, slots=True)
class ScheduledDelivery:
    record: str
    raw: bytes
    payload: str
    receipt_ms: int
    sequence: int


class LocalInbox:
    """Bounded scheduled input, never silently drop or retry a delivery.

    Producers may offer normalized local-test frames concurrently. Recorded
    receipt times are immutable logical schedule points, not live arrival times.
    Stop requests are consumed at the next serialized supervisor boundary.
    """

    def __init__(self, capacity: int = 32):
        _uint("local inbox capacity", capacity, 1)
        _require(capacity <= MAX_READ, "local inbox capacity")
        self.capacity = capacity
        self._cv = Condition()
        self._queue = deque()
        self._last = None
        self._sealed = self._stop = self._claimed = self._closed = False
        self._fault = None

    def offer(self, record: str, raw: bytes, payload: str):
        with self._cv:
            _require(not self._sealed and not self._closed, "local inbox closed")
            _require(self._fault is None, "local inbox faulted")
            try:
                _require(len(self._queue) < self.capacity, "local inbox overflow")
                quote = _decode(record, raw, payload)
                stamp = quote.stamp
                item = ScheduledDelivery(
                    record, raw, payload, stamp.received_time_ms, stamp.arrival_sequence,
                )
                if self._last is not None:
                    at, seq = self._last
                    _require(item.receipt_ms >= at and item.sequence == seq + 1,
                             "local inbox order or sequence")
            except (ValueError, TypeError) as exc:
                self._fault = str(exc)
                self._cv.notify_all()
                raise
            self._queue.append(item)
            self._last = item.receipt_ms, item.sequence
            self._cv.notify_all()

    def seal(self):
        """Declare EOF; already accepted frames remain scheduled."""
        with self._cv:
            self._sealed = True
            self._cv.notify_all()

    def request_stop(self):
        """Request checked closeout; allow further bounded closeout observations."""
        with self._cv:
            self._stop = True
            self._cv.notify_all()

    def remaining(self) -> tuple[ScheduledDelivery, ...]:
        """Retained input, including any failed in-flight item; not retry authority."""
        with self._cv:
            return tuple(self._queue)

    def _claim(self, origin, sequence):
        with self._cv:
            _require(not self._claimed and not self._closed, "local inbox already used")
            _require(not self._stop and self._fault is None, "local inbox not armable")
            _require(not self._sealed or self._queue, "local inbox empty and sealed")
            if self._queue:
                first = self._queue[0]
                _require(first.sequence == sequence + 1 and first.receipt_ms >= origin,
                         "local inbox initial receipt")
            self._claimed = True

    def _snapshot(self):
        with self._cv:
            return (
                self._queue[0] if self._queue else None,
                self._sealed, self._stop, self._fault,
            )

    def _complete(self, item):
        with self._cv:
            _require(bool(self._queue) and self._queue[0] is item, "local inbox cursor")
            self._queue.popleft()
            self._cv.notify_all()

    def _wait(self, snapshot, milliseconds):
        with self._cv:
            # Avoid a missed notification between sampling and waiting.
            if self._snapshot() == snapshot:
                self._cv.wait(milliseconds / 1000)

    def _close(self):
        with self._cv:
            self._closed = True
            self._cv.notify_all()


@dataclass(frozen=True, slots=True)
class SupervisorLimits:
    poll_ms: int
    max_lag_ms: int
    run_ms: int
    drain_ms: int

    def __post_init__(self):
        for name in ("poll_ms", "max_lag_ms", "run_ms", "drain_ms"):
            _uint(name, getattr(self, name), 1)
        _require(self.run_ms <= MAX_RUNTIME_MS and self.drain_ms <= MAX_DRAIN_MS,
                 "local supervisor duration")
        _require(self.poll_ms <= self.run_ms and self.max_lag_ms <= self.run_ms,
                 "local supervisor timing")


@dataclass(frozen=True, slots=True)
class SupervisorOutcome:
    reason: str
    processed: int
    timer_ticks: int
    remaining: int
    elapsed_ms: int
    max_observed_lag_ms: int
    result: LocalPaperResult | None
    mode: str = "LOCAL_TEST"
    qualified: bool = False


def _flat(state):
    return not (state.pending or state.position or state.unknown or state.breach)


def _contain(cycle, clock, at, reason):
    # First apply the existing checked operator/timer path. Never manufacture
    # a fill to make a stalled stream flat. Containment also covers its failure.
    try:
        clock.advance_to(at)
        cycle.request_close()
    finally:
        cycle._contain(reason)


def _drive(cycle, clock, inbox, limits, started, origin, stop_requested):
    previous = started
    next_tick = origin
    end = origin + limits.run_ms
    drain_until = None
    stop_reason = None
    processed = ticks = max_lag = 0
    result = None

    def sample():
        nonlocal previous
        stamp = monotonic_ns()
        _require(stamp >= previous, "supervisor monotonic regression")
        previous = stamp
        elapsed = (stamp - started) // 1_000_000
        _uint("supervisor elapsed", elapsed)
        return origin + elapsed

    while True:
        target = sample()
        snapshot = inbox._snapshot()
        head, sealed, stop, fault = snapshot
        if stop_requested is not None:
            requested = stop_requested()
            _require(type(requested) is bool, "invalid supervisor stop callback")
            stop = stop or requested
        if fault is not None:
            reason = "local input fault: " + fault
            _contain(cycle, clock, target, reason)
            break
        if target > next_tick + limits.max_lag_ms:
            reason = "local supervisor timer overrun"
            _contain(cycle, clock, target, reason)
            break
        if drain_until is not None and target >= drain_until:
            reason = "local shutdown drain expired"
            _contain(cycle, clock, target, reason)
            break

        # Stop/EOF/runtime deadline is a veto at the next serialized boundary.
        # Do not match older queued observations by backdating that boundary.
        stopping = drain_until is None and (stop or target >= end or sealed and head is None)
        if stopping:
            stop_reason = "operator stop" if stop else (
                "runtime limit" if target >= end else "input exhausted"
            )
            clock.advance_to(target)
            state = cycle.request_close()
            ticks += 1
            drain_until = target + limits.drain_ms
            next_tick = target + limits.poll_ms
        elif head is not None and head.receipt_ms <= target:
            lag = target - head.receipt_ms
            max_lag = max(max_lag, lag)
            if head.receipt_ms < clock.now_ms() or lag > limits.max_lag_ms:
                reason = "local input missed scheduled receipt"
                _contain(cycle, clock, target, reason)
                break
            clock.advance_to(head.receipt_ms)
            state = cycle.observe(head.record, head.raw, head.payload)
            inbox._complete(head)
            processed += 1
            next_tick = head.receipt_ms + limits.poll_ms
        elif target >= next_tick:
            clock.advance_to(target)
            state = cycle.tick()
            ticks += 1
            next_tick = target + limits.poll_ms
        else:
            due = min(next_tick, drain_until if drain_until is not None else end)
            if head is not None:
                due = min(due, head.receipt_ms)
            inbox._wait(snapshot, max(1, due - target))
            continue

        if cycle.fault is not None:
            reason = cycle.fault
            break
        if _flat(state) and (
            drain_until is not None or cycle._stop_requested
            or cycle.cycles >= cycle._max_cycles or clock.now_ms() >= cycle._session_end
        ):
            result = cycle.finish()
            reason = stop_reason or "flat session complete"
            break

    elapsed = sample() - origin
    inbox._close()
    return SupervisorOutcome(
        reason, processed, ticks, len(inbox.remaining()), elapsed, max_lag, result,
    )


def run_local_supervisor(
    runtime, economics, ledger, clock: StepClock, inbox: LocalInbox,
    *, expected_preview: str, arm: bool, max_cycles: int = 1, limits: SupervisorLimits,
    stop_requested=None,
) -> SupervisorOutcome:
    """Run a bounded explicitly armed local series, paced by an independent timer.

    The initial entry is the existing checked current preview. Subsequent entries
    and closeout use the existing controller. Queue overflow, missed receipt,
    clock/scheduler failure or incomplete drain retain the original risk store.
    A blocked database call can delay this single-threaded watchdog; a separate
    process watchdog and real-time source admission are not established here.
    """
    _require(type(runtime) is MarketDecisions and type(clock) is StepClock
             and type(economics) is HypotheticalEconomics
             and type(inbox) is LocalInbox and type(limits) is SupervisorLimits,
             "local supervisor configuration")
    journal = runtime.journal
    _require(journal.policy.evidence.kind is EvidenceClass.LOCAL_TEST
             and journal._clock is clock and journal._monotonic_ms == clock.elapsed_ms,
             "local supervisor requires its original virtual step clock")
    health = min(journal.policy.max_age_ms, journal.policy.max_silence_ms,
                 economics.policy.max_age, economics.friction.max_age_ms)
    _require(limits.poll_ms <= health and limits.max_lag_ms <= health,
             "local supervisor timing exceeds health bound")
    _require(arm is True, "explicit local paper arm required")
    _require(stop_requested is None or callable(stop_requested), "local stop callback")
    if stop_requested is not None:
        requested = stop_requested()
        _require(type(requested) is bool and not requested, "local supervisor stopped before arm")
    with clock._claim():
        origin = clock.now_ms()
        inbox._claim(origin, journal.verify().sequence)
        try:
            started = monotonic_ns()
            with open_local_cycle(
                runtime, economics, ledger, expected_preview=expected_preview,
                arm=arm, max_cycles=max_cycles,
            ) as cycle:
                return _drive(cycle, clock, inbox, limits, started, origin, stop_requested)
        finally:
            inbox._close()
