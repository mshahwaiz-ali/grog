"""Causal registered observations. No future bars or fill authority in a step."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from grog.v2.domain import QuoteEvent
from grog.v2.event_calendar import CalendarState, EventCalendar
from grog.v2.research_input import open_epoch_replay
from grog.v2.s1_replay import S1Step, open_s1_replay
from grog.v2.strategy import DecisionFeatures, DecisionFrame, Strategy


@dataclass(frozen=True, slots=True)
class DecisionStep:
    observation: QuoteEvent
    frame: DecisionFrame | None
    comparator: S1Step | None
    flatten_at: int | None
    calendar_state: CalendarState | None = None

    @property
    def entry_cutoff(self):
        """Entry horizon, distinct from the authenticated session close-out."""
        if self.calendar_state is None:
            return self.flatten_at
        deadline = self.calendar_state.entry_deadline
        if deadline is None or self.flatten_at is None:
            return None
        return min(self.flatten_at, deadline)

    @property
    def before_cutoff(self):
        cutoff = self.entry_cutoff
        return cutoff is not None and self.observation.stamp.available_at_ms < cutoff


def _steps(epoch, observations, comparator):
    features = DecisionFeatures(epoch.scope, epoch.sessions, start_at=epoch.start_at)
    warmed = epoch.rewarm_at is None
    bars = iter(epoch.bars)
    pending = next(bars, None)
    sessions = iter(epoch.sessions)
    session = next(sessions, None)
    for item in observations:
        quote = item.observation if comparator else item
        stamp = quote.stamp
        while session and stamp.event_time_ms >= session.end:
            session = next(sessions, None)
        cutoff = session.flatten_at if session and stamp.event_time_ms >= session.start else None
        if not warmed and stamp.event_time_ms >= epoch.rewarm_at:
            features = DecisionFeatures(epoch.scope, epoch.sessions, start_at=epoch.rewarm_at)
            warmed = True
        frame = None
        if pending and pending.seq <= stamp.arrival_sequence:
            if (pending.seq != stamp.arrival_sequence or pending.available != stamp.received_time_ms
                    or pending.end > stamp.event_time_ms):
                raise ValueError("unmatched bar finalization")
            frame = features.push(pending)
            pending = next(bars, None)
        state = (epoch.event_calendar.state_at(stamp.available_at_ms)
                 if epoch.event_calendar is not None else None)
        yield DecisionStep(quote, frame, item if comparator else None, cutoff, state)
    if pending:
        raise ValueError("incomplete replay")


@contextmanager
def open_decisions(registry, attempt, *, expected_tip, root, max_bytes, source, sessions,
                   strategy: Strategy | None = None, on_duplicate=None,
                   first_postclose_delay_ms: int | None = None,
                   segments=None, event_calendar: EventCalendar | None = None,
                   ) -> Iterator[Iterator[DecisionStep]]:
    """Exactly one registered H1 strategy or frozen S1. Exhaustion never finishes a trial."""
    options = dict(expected_tip=expected_tip, root=root, max_bytes=max_bytes,
                   source=source, sessions=sessions, segments=segments)
    if strategy is None:
        if event_calendar is not None:
            raise ValueError("event calendar execution integration pending")
        replay = open_s1_replay(registry, attempt,
                                first_postclose_delay_ms=first_postclose_delay_ms,
                                on_duplicate=on_duplicate, **options)
    else:
        if type(strategy) is not Strategy or first_postclose_delay_ms is not None:
            raise ValueError("ambiguous strategy")
        if not any(a.manifest.key == attempt and a.outcome is None
                   and dict(a.manifest.pins)["strategy"] == strategy.key
                   for a in registry.view(expected_tip).attempts):
            raise ValueError("active registered H1 strategy required")
        replay = open_epoch_replay(registry, attempt, on_duplicate=on_duplicate,
                                   event_calendar=event_calendar, **options)
    with replay as (epoch, observations):
        stream = _steps(epoch, observations, strategy is None)
        try:
            yield stream
        finally:
            stream.close()
