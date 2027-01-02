"""M2a: incremental, nonqualifying market frames and pure flat-account proposals."""

import sqlite3
from bisect import bisect_right
from dataclasses import dataclass

from grog.v2.domain import StreamRole, _digest, _uint
from grog.v2.event_calendar import EventCalendar
from grog.v2.market_ingress import (
    GENESIS,
    MAX_DELIVERIES,
    DeliveryMode,
    MarketJournal,
    MarketReceipt,
)
from grog.v2.strategy import (
    HOUR,
    Bar,
    DecisionFeatures,
    DecisionFrame,
    Intent,
    SessionWindow,
    Strategy,
    decide,
)


@dataclass(frozen=True, slots=True)
class ObservationDecision:
    """Diagnostic proposal only; never a reservation, fill, or order request."""

    receipt: MarketReceipt
    frame: DecisionFrame | None
    proposal: Intent | None
    reason: str
    cutoff_ms: int | None


class _Projection:
    """Session-anchored H1 bars finalized only by a later committed observation."""

    def __init__(self, scope, sessions, start_at):
        if type(sessions) is not tuple or not 1 <= len(sessions) <= MAX_DELIVERIES:
            raise ValueError("bounded session calendar required")
        if any(type(s) is not SessionWindow for s in sessions):
            raise ValueError("invalid session window")
        _uint("feature start", start_at)
        self.features = DecisionFeatures(scope, sessions, start_at=start_at)
        self.scope = scope
        self.sessions = sessions
        self.session_starts = tuple(s.start for s in sessions)
        starts = []
        for s in sessions:
            if start_at >= s.end:
                continue
            first = max(start_at, s.start)
            count = max(0, (s.end - first) // HOUR)
            if len(starts) + count > MAX_DELIVERIES:
                raise ValueError("scheduled bar capacity exceeded")
            starts.extend(range(first, first + count * HOUR, HOUR))
        if not starts or starts[0] != start_at:
            raise ValueError("invalid first full bar")
        self.starts = tuple(starts)
        self.index = 0
        self.open_bar = None
        self.started = False

    def session_at(self, at):
        index = bisect_right(self.session_starts, at) - 1
        if index < 0 or at >= self.sessions[index].end:
            return None
        return self.sessions[index]

    def push(self, quote, *, sequence_offset=0):
        stamp = quote.stamp
        return self.push_ticks(
            stamp.event_time_ms, stamp.received_time_ms,
            stamp.arrival_sequence + sequence_offset, quote.bid_ticks,
        )

    def push_ticks(self, event, receipt, sequence, price):
        """Project already verified observations, not a financial receipt."""
        session = self.session_at(event)
        if session is None or event < self.starts[0]:
            raise ValueError("observation outside feature calendar")
        start = session.start + (event - session.start) // HOUR * HOUR
        full = start + HOUR <= session.end
        bar = self.open_bar
        if not self.started and event != self.starts[0]:
            raise ValueError("first observation must cover the configured bar start")
        if bar is not None and start == bar[0]:
            bar[2] = max(bar[2], price)
            bar[3] = min(bar[3], price)
            bar[4] = price
            bar[5] += 1
            return None
        index = self.index + int(bar is not None)
        expected = self.starts[index] if index < len(self.starts) else None
        if (
            (full and start != expected)
            or (not full and expected is not None and event >= expected)
            or (bar is not None and event < bar[0] + HOUR)
        ):
            raise ValueError("missing scheduled full bar")
        frame = None
        if bar is not None:
            frame = self.features.push(Bar(
                self.scope, bar[0], bar[0] + HOUR, receipt,
                sequence, *bar[1:],
            ))
        self.index = index
        self.open_bar = [start, price, price, price, price, 1] if full else None
        self.started = True
        return frame


class MarketDecisions:
    """Single-process diagnostic consumer of an original M1 local-test journal.

    Rebuild features from retained receipts, never emit a proposal during replay.
    Caller must serialize calls and poll watchdog independently of data arrival.
    No account, execution transport, durable arm state or financial authority.
    """

    def __init__(
        self, journal: MarketJournal, sessions: tuple[SessionWindow, ...],
        strategy: Strategy, calendar: EventCalendar, *, start_at: int,
        short_allowed: bool = False,
    ):
        if (
            type(journal) is not MarketJournal
            or type(strategy) is not Strategy
            or type(calendar) is not EventCalendar
            or type(short_allowed) is not bool
        ):
            raise ValueError("invalid local decision configuration")
        self.journal = journal
        self.strategy = strategy
        self.calendar = calendar
        self.short_allowed = short_allowed
        self.scope = _digest(["market-h1-v1", journal.policy.record()])
        self._projection = _Projection(self.scope, sessions, start_at)
        self._feature_offset = (journal.model.warm_projection(self._projection)
                                if journal.model is not None else 0)
        self._sequence = 0
        self._chain = GENESIS
        self._live_seen = False
        self._fault = None
        self._latest: ObservationDecision | None = None
        tip = journal.verify()
        if tip.fault is not None:
            raise ValueError("journal contains an unresolved observation fault")
        while self._sequence < tip.sequence:
            rows = journal.read_after(self._sequence, self._chain)
            if not rows:
                raise ValueError("incomplete observation prefix")
            for row in rows:
                if row.sequence > tip.sequence:
                    raise ValueError("observation prefix changed during rebuild")
                self._consume(row)
        if (self._sequence, self._chain) != (tip.sequence, tip.chain):
            raise ValueError("observation rebuild tip mismatch")
        self._check_tip()

    @property
    def fault(self) -> str | None:
        return self._fault

    @property
    def sessions(self) -> tuple[SessionWindow, ...]:
        return self._projection.sessions

    def feature_sequence(self, receipt_sequence):
        """Feature watermark includes verified history, OMS receipts remain local."""
        _uint("feature receipt sequence", receipt_sequence, 1)
        return self._feature_offset + receipt_sequence

    def current_decision(self) -> ObservationDecision | None:
        """Return only the latest current in-process diagnostic, never a replay result."""
        if not self.watchdog():
            self._latest = None
        return self._latest

    def _check_tip(self):
        state = self.journal.snapshot()
        if (
            state.fault is not None
            or (state.sequence, state.chain) != (self._sequence, self._chain)
        ):
            raise ValueError("observation custody changed")

    def _consume(self, receipt):
        if receipt.sequence != self._sequence + 1:
            raise ValueError("decision cursor discontinuity")
        if receipt.status == "duplicate":
            frame = None
        else:
            if receipt.status not in ("current", "historical"):
                raise ValueError("observation fault: " + receipt.status)
            if receipt.quote.source_flags:
                raise ValueError("unverified source flags")
            if receipt.quote.stamp.source_available_ms is None:
                raise ValueError("missing source availability")
            if receipt.status == "historical" and receipt.mode is not DeliveryMode.CATCHUP:
                raise ValueError("stale current observation")
            frame = self._projection.push(receipt.quote, sequence_offset=self._feature_offset)
        self._sequence, self._chain = receipt.sequence, receipt.chain
        return frame

    def watchdog(self) -> bool:
        """Call on an independent timer even with no quote. False is never trade-ready."""
        if self._fault is not None:
            return False
        try:
            self._check_tip()
            if not self._live_seen:
                return False
            if self.journal.fresh():
                return True
            self._fault = "observation freshness lost"
        except (ValueError, sqlite3.Error, OSError) as exc:
            self._fault = str(exc)
        return False

    def observe(
        self, record: str, raw: bytes, payload: str, mode: DeliveryMode,
    ) -> ObservationDecision:
        """Commit, consume exactly one receipt, evaluate only a fresh current frame."""
        self._latest = None
        if self._fault is not None:
            raise ValueError("decision consumer halted: " + self._fault)
        try:
            self._check_tip()
            if self._live_seen and not self.watchdog():
                raise ValueError("observation freshness lost")
            if self._live_seen and mode is DeliveryMode.CATCHUP:
                raise ValueError("catch-up requires a separate rebuild")
            receipt = self.journal.append(record, raw, payload, mode)
            rows = self.journal.read_after(self._sequence, self._chain, limit=1)
            if rows != (receipt,):
                raise ValueError("committed observation receipt mismatch")
            frame = self._consume(receipt)
            self._check_tip()
            if receipt.status != "current":
                if self._live_seen:
                    self.watchdog()
                return ObservationDecision(receipt, frame, None, receipt.status, None)
            self._live_seen = True
            if not self.watchdog():
                return ObservationDecision(receipt, frame, None, "not fresh", None)
            self._latest = self._decision(receipt, frame)
            return self._latest
        except (ValueError, sqlite3.Error, OSError) as exc:
            self._fault = self._fault or str(exc)
            raise

    def _decision(self, receipt, frame):
        quote = receipt.quote
        now = quote.stamp.received_time_ms
        session = self._projection.session_at(now)
        state = self.calendar.state_at(now)
        cutoff = (
            min(session.flatten_at, state.entry_deadline)
            if session is not None and state.entry_deadline is not None else None
        )
        if frame is None:
            reason = "no finalized bar"
        elif cutoff is None or now >= min(cutoff, frame.expires):
            reason = "calendar or session veto"
        elif quote.stamp.stream.role is StreamRole.REFERENCE:
            reason = "reference-only observation"
        elif not quote.bid_size_steps or not quote.ask_size_steps:
            reason = "unknown or zero displayed depth"
        else:
            # Flat-account counterfactual only. Actual position and economics belong
            # to the future authenticated risk/OMS controller, not this projector.
            proposal = decide(
                self.strategy, frame, occupied=False, short_allowed=self.short_allowed,
                entries_allowed=True,
            )
            return ObservationDecision(receipt, frame, proposal, proposal.reason, cutoff)
        return ObservationDecision(receipt, frame, None, reason, cutoff)
