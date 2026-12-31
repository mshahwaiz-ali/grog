"""Frozen synthetic S1 comparator; legacy READY is evidence, never order authority."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import (
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DivisionByZero,
    InvalidOperation,
    Overflow,
    localcontext,
)
from fractions import Fraction
from pathlib import Path

from grog.domain.enums import Side, SignalEventKind, SignalState, SourceOrigin
from grog.domain.models import (
    CANONICAL_SYMBOL,
    DataHealthPolicy,
    MarketClosure,
    NormalizedQuote,
    SignalRecord,
)
from grog.signals.engine import SignalPolicy
from grog.signals.pipeline import S1ResearchPipeline, StepResult
from grog.strategies.s1_pullback import S1_V0_2
from grog.v2.boundary import Manifest
from grog.v2.domain import QuoteEvent, _digest, _uint
from grog.v2.evaluation import Friction
from grog.v2.event_calendar import EventCalendar
from grog.v2.research import Registry, Window
from grog.v2.research_input import Epoch, open_epoch_replay
from grog.v2.strategy import HOUR, SessionWindow

# V1 also uses ambient Decimal arithmetic outside its explicit indicator context.
# Keep the ordinary V1 default context, independently of the research caller.
_LEGACY_CONTEXT = Context(
    prec=28, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999, capitals=1, clamp=0,
    traps=[InvalidOperation, DivisionByZero, Overflow],
)


def strategy_pin(first_postclose_delay_ms: int) -> str:
    """Bind the frozen parameter sets and explicit, previously OPEN delay threshold."""
    _uint("first postclose delay", first_postclose_delay_ms, 1)
    with localcontext(_LEGACY_CONTEXT):
        return _digest(["g01-frozen-s1-v1", S1_V0_2.parameter_set_hash,
                        SignalPolicy().parameter_set_hash, first_postclose_delay_ms])


def _closures(source: Manifest, window: Window) -> tuple[MarketClosure, ...]:
    """Only compare UTC-hour-aligned full buckets; never change the V1 bar anchor."""
    if window.start % HOUR or window.end % HOUR:
        raise ValueError("S1 requires an aligned partition")
    cursor = window.start
    closures = []
    covered = False
    for session in source.contract.sessions:
        start, end = max(window.start, session.start), min(window.end, session.end)
        if start >= end:
            continue
        if session.start % HOUR or session.end % HOUR:
            raise ValueError("S1 requires aligned sessions")
        covered = True
        if cursor < start:
            closures.append(MarketClosure(cursor, start))
        cursor = end
    if not covered:
        raise ValueError("S1 requires scheduled coverage")
    if cursor < window.end:
        closures.append(MarketClosure(cursor, window.end))
    return tuple(closures)


def _price(ticks: int, step: Decimal) -> Decimal:
    """Construct the exact grid price without ambient Decimal multiplication/rounding."""
    _, digits, exponent = step.as_tuple()
    coefficient = ticks * int("".join(map(str, digits)))
    return Decimal((0, tuple(map(int, str(coefficient))), exponent))


def _legacy_quote(q: QuoteEvent) -> NormalizedQuote:
    """Project a checked synthetic observation; keep the original envelope separately."""
    stamp = q.stamp
    return NormalizedQuote(
        source_id=stamp.stream.source_id, canonical_symbol=CANONICAL_SYMBOL,
        raw_symbol=q.grid.identity.symbol, provider_time_ms=stamp.event_time_ms,
        received_time_ms=stamp.received_time_ms, ingest_order=stamp.arrival_sequence,
        bid=_price(q.bid_ticks, q.grid.price_tick), ask=_price(q.ask_ticks, q.grid.price_tick),
        source_origin=SourceOrigin.SYNTHETIC, source_event_key=stamp.source_event_key,
        flags=q.source_flags,
    )


@dataclass(frozen=True, slots=True)
class S1Ready:
    """A legacy READY record and its causal provenance, not an executable order.

    The original M5 expiry and price plan stay in ``signal``. The common
    controller must check later legacy invalidation/blocking, current risk,
    actual adverse prices, liquidity, order state and all execution gates.
    """

    strategy: str
    scope: str
    tip: str
    observation: QuoteEvent
    signal: SignalRecord
    cutoff_ms: int

    def timing_eligible(self, friction: Friction, quote: QuoteEvent) -> bool:
        """Only the time/identity gate on a later accepted observation; no fill authority."""
        stamp, origin = quote.stamp, self.observation.stamp
        expiry = min(self.signal.expiry_ms, self.cutoff_ms)
        if (quote.grid != self.observation.grid or stamp.stream != origin.stream
                or quote.event_id == self.observation.event_id or stamp.clock_conflict
                or stamp.source_available_ms is None or stamp.source_sequence is None
                or origin.source_sequence is None or stamp.source_sequence <= origin.source_sequence
                or quote.source_flags or quote.bid_ticks >= quote.ask_ticks
                or expiry <= self.signal.first_ready_ms):
            return False
        return friction.eligible(
            decision_ms=self.signal.first_ready_ms, decision_seq=origin.arrival_sequence,
            expiry_ms=expiry, event_ms=stamp.event_time_ms,
            available_ms=stamp.available_at_ms, quote_seq=stamp.arrival_sequence,
        )


@dataclass(frozen=True, slots=True)
class S1Step:
    observation: QuoteEvent
    legacy: StepResult
    tip: str
    ready: tuple[S1Ready, ...]
    unblocked: tuple[S1Ready, ...] = ()

    def candidates(self, friction: Friction) -> tuple[S1Ready, ...]:
        """Current comparator candidates only. No reservation, sizing or fill."""
        if type(friction) is not Friction:
            raise ValueError("explicit friction required")
        q = self.observation
        bid, ask = friction.spread(q.bid_ticks, q.ask_ticks)
        unit = Fraction(q.grid.price_tick)
        eligible = []
        for item in self.unblocked:
            if not item.timing_eligible(friction, q):
                continue
            sig = item.signal
            buy = sig.side is Side.BUY
            depth = friction.depth(q.ask_size_steps if buy else q.bid_size_steps)
            if not depth:
                continue
            price = friction.price(q.bid_ticks, q.ask_ticks, 1 if buy else -1) * unit
            if not sig.entry_low <= price <= sig.entry_high:
                continue
            if buy:
                if (bid * unit <= max(sig.sl0, sig.structural_low)
                        or bid * unit < sig.retention_threshold):
                    continue
            elif (ask * unit >= sig.sl0 or bid * unit >= sig.structural_high
                  or bid * unit > sig.retention_threshold):
                continue
            eligible.append(item)
        return tuple(eligible)


class _FrozenS1:
    """Single-pass comparator state. Only the verified context below supplies input."""

    def __init__(self, source: Manifest, scope: str, window: Window,
                 sessions: tuple[SessionWindow, ...], first_postclose_delay_ms: int,
                 event_calendar: EventCalendar | None = None):
        if source.contract.grid.identity.symbol != CANONICAL_SYMBOL:
            raise ValueError("S1 requires explicit synthetic XAUUSD identity")
        self.source, self.scope, self.window, self.sessions = source, scope, window, sessions
        self.strategy = strategy_pin(first_postclose_delay_ms)
        if event_calendar is not None and type(event_calendar) is not EventCalendar:
            raise ValueError("versioned event calendar required")
        self._calendar = event_calendar.cursor() if event_calendar is not None else None
        policy = SignalPolicy(
            health=DataHealthPolicy(max_quote_age_ms=source.max_age_ms,
                                    max_first_postclose_delay_ms=first_postclose_delay_ms,
                                    market_closures=_closures(source, window)),
            price_step=source.contract.grid.price_tick,
        )
        with localcontext(_LEGACY_CONTEXT):
            self._pipe = S1ResearchPipeline(source.stream.source_id, policy)
            self._tip = _digest(["g01-s1-prefix-v1", scope, self.strategy,
                                 policy.parameter_set_hash])
        self._pending = {}
        self._sequence = 0
        self._failed = False

    def step(self, quote: QuoteEvent) -> S1Step:
        if self._failed:
            raise ValueError("failed S1 comparator")
        try:
            self.source.check(quote)
            stamp = quote.stamp
            self.window.check_observation(stamp.event_time_ms, stamp.available_at_ms)
            if stamp.arrival_sequence <= self._sequence:
                raise ValueError("S1 observation sequence regression")
            session = next((s for s in self.sessions if s.start <= stamp.event_time_ms < s.end),
                           None)
            if session is None:
                raise ValueError("S1 observation outside comparable full session")
            with localcontext(_LEGACY_CONTEXT):
                trace = self._pipe.on_quote(_legacy_quote(quote))
                tip = _digest(["g01-s1-observation-v1", self._tip, quote.canonical_record()])
            cutoff = min(self.window.end, session.flatten_at)
            if self._calendar is not None:
                horizon = self._calendar.state_at(stamp.available_at_ms).entry_deadline
                # Freeze the entry horizon at READY; later publication may cancel
                # risk but must not resurrect this particular signal.
                cutoff = (stamp.available_at_ms if horizon is None
                          else min(cutoff, horizon))
            ready = tuple(
                S1Ready(self.strategy, self.scope, tip, quote,
                        self._pipe.signals.signals[event.signal_id],
                        cutoff)
                for event in trace.signal_events if event.kind is SignalEventKind.READY_ISSUED
            )
            for item in ready:
                self._pending[item.signal.signal_id] = item
            unblocked = []
            for key, item in tuple(self._pending.items()):
                status = self._pipe.signals.status[key]
                if (status.state is not SignalState.READY
                        or stamp.available_at_ms >= min(item.signal.expiry_ms, item.cutoff_ms)):
                    del self._pending[key]
                elif not status.blocked:
                    unblocked.append(item)
            self._tip, self._sequence = tip, stamp.arrival_sequence
            return S1Step(quote, trace, tip, ready, tuple(unblocked))
        except Exception:
            # A partially advanced legacy pipeline must never be resumed after failure.
            self._failed = True
            raise


@contextmanager
def open_s1_replay(
    registry: Registry, attempt: str, *, expected_tip: str, root: Path,
    max_bytes: int, source: Manifest, sessions: tuple[SessionWindow, ...],
    first_postclose_delay_ms: int, on_duplicate=None, segments=None,
    event_calendar: EventCalendar | None = None,
) -> Iterator[tuple[Epoch, Iterator[S1Step]]]:
    """Read a registered synthetic S1 attempt through the verified B1 replay boundary.

    No future bar/checkpoint data reaches the comparator. Consume inside context;
    an early exit or exception is not a completed attempt. No holdout or order route.
    """
    matches = [a.manifest for a in registry.view(expected_tip).attempts
               if a.manifest.key == attempt and a.outcome is None]
    if (len(matches) != 1
            or dict(matches[0].pins)["strategy"] != strategy_pin(first_postclose_delay_ms)):
        raise ValueError("active frozen S1 attempt required")
    with open_epoch_replay(
        registry, attempt, expected_tip=expected_tip, root=root, max_bytes=max_bytes,
        source=source, sessions=sessions, on_duplicate=on_duplicate, segments=segments,
        event_calendar=event_calendar,
    ) as (epoch, quotes):
        adapter = _FrozenS1(source, epoch.scope, epoch.window, epoch.sessions,
                            first_postclose_delay_ms, epoch.event_calendar)
        steps = (adapter.step(quote) for quote in quotes)
        try:
            yield epoch, steps
        finally:
            steps.close()
