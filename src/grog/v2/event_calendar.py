"""Versioned synthetic scheduled-event evidence, with no execution authority."""

from bisect import bisect_right
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from grog.v2.domain import _digest, _uint

MAX_CALENDAR_ROWS = 4096  # Explicit bound on each frozen synthetic calendar input.


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def utc_ms(local, *, fold=None, timezone="America/New_York"):
    """Resolve an original IANA wall clock only if its occurrence is unambiguous."""
    _require(type(local) is datetime and local.tzinfo is None
             and not local.microsecond % 1000, "local time")
    _require(fold is None or (type(fold) is int and fold in (0, 1)), "fold")
    _require(type(timezone) is str and timezone, "timezone")
    try:
        zone = ZoneInfo(timezone)
    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise ValueError("invalid timezone") from exc
    candidates = []
    for occurrence in (0, 1):
        instant = local.replace(tzinfo=zone, fold=occurrence).astimezone(UTC)
        back = instant.astimezone(zone)
        if back.replace(tzinfo=None) == local and back.fold == occurrence:
            if fold is None or fold == occurrence:
                candidates.append(instant)
    _require(len(candidates) == 1, "ambiguous or nonexistent local time")
    return (candidates[0] - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(milliseconds=1)


def visible_revision(revisions, decision_ms):
    """Select a published schedule. Reject duplicate or regressing versions."""
    _require(type(revisions) is tuple and type(decision_ms) is int and decision_ms >= 0,
             "revision")
    prior, publication, visible = -1, -1, None
    for item in revisions:
        _require(type(item) is dict and all(type(item.get(k)) is int and item[k] >= 0
                 for k in ("available_ms", "revision", "release_ms")), "revision")
        _require(item["revision"] > prior and item["available_ms"] >= publication, "revision")
        prior, publication = item["revision"], item["available_ms"]
        if publication <= decision_ms:
            visible = item
    return visible


@dataclass(frozen=True, slots=True)
class ScheduledRelease:
    """Synthetic schedule only. No release value or revised surprise enters a decision."""

    event_id: str
    revision: int
    available_ms: int
    local: datetime
    blackout_before_ms: int
    blackout_after_ms: int
    flatten_lead_ms: int
    fold: int | None = None
    timezone: str = "America/New_York"

    def record(self):
        _require(type(self.event_id) is str and self.event_id.strip(), "event identity")
        _uint("event revision", self.revision)
        _uint("publication availability", self.available_ms)
        release = utc_ms(self.local, fold=self.fold, timezone=self.timezone)
        _require(all(type(x) is int and x > 0 for x in (
            self.blackout_before_ms, self.blackout_after_ms, self.flatten_lead_ms)), "event lead")
        start = release - self.blackout_before_ms
        flatten = start - self.flatten_lead_ms
        _uint("event flatten", flatten)
        _uint("blackout end", release + self.blackout_after_ms)
        return {**asdict(self), "local": self.local.isoformat(),
                "release_ms": release, "blackout_start": start,
                "blackout_end": release + self.blackout_after_ms, "flatten_at": flatten}


def event_window(revisions, decision_ms):
    """One scheduled event, half-open blackout, no authority to assume an exit fill."""
    _require(type(revisions) is tuple and all(type(r) is ScheduledRelease for r in revisions),
             "event calendar")
    _require(len({r.event_id for r in revisions}) <= 1, "event identity")
    records = tuple(r.record() for r in revisions)
    event = visible_revision(records, decision_ms)
    if event is None:
        return dict(known=False, entries_allowed=False, flatten_at=None, visible_tip=None)
    blocked = event["flatten_at"] <= decision_ms < event["blackout_end"]
    return dict(known=True, entries_allowed=not blocked, flatten_at=event["flatten_at"],
                visible_tip=_digest(["scheduled-event-v1", event]))


@dataclass(frozen=True, slots=True)
class CalendarCoverage:
    """A published assertion of schedule coverage, not evidence of venue hours."""

    start_ms: int
    end_ms: int
    available_ms: int

    def __post_init__(self):
        _uint("coverage start", self.start_ms)
        _uint("coverage end", self.end_ms)
        _uint("coverage availability", self.available_ms)
        _require(self.start_ms < self.end_ms, "empty calendar coverage")


@dataclass(frozen=True, slots=True)
class CalendarState:
    """As-of facts only. Future publication times and revisions are not exposed."""

    known_until: int | None
    active_events: tuple[str, ...]
    next_flatten_at: int | None
    visible_tip: str

    @property
    def known(self):
        return self.known_until is not None

    @property
    def entry_deadline(self):
        if not self.known or self.active_events:
            return None
        if self.next_flatten_at is None:
            return self.known_until
        return min(self.known_until, self.next_flatten_at)

    @property
    def entries_allowed(self):
        return self.entry_deadline is not None


@dataclass(frozen=True, slots=True)
class _VisibleRelease:
    event_id: str
    revision: int
    available_ms: int
    flatten_at: int
    blackout_end: int
    digest: str


@dataclass(frozen=True, slots=True)
class EventCalendar:
    """Frozen multi-event schedule with explicit, independently published coverage.

    The content key authenticates the whole research input. The as-of state
    deliberately does not contain that key: later revisions cannot alter earlier
    decisions. Unknown coverage never means a known empty calendar.
    """

    coverage: tuple[CalendarCoverage, ...]
    revisions: tuple[ScheduledRelease, ...]
    key: str = field(init=False)
    _records: tuple[_VisibleRelease, ...] = field(init=False, repr=False, compare=False)
    _transitions: tuple[int, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        _require(type(self.coverage) is tuple
                 and len(self.coverage) <= MAX_CALENDAR_ROWS
                 and all(type(c) is CalendarCoverage for c in self.coverage),
                 "calendar coverage")
        _require(type(self.revisions) is tuple
                 and len(self.revisions) <= MAX_CALENDAR_ROWS
                 and all(type(r) is ScheduledRelease for r in self.revisions),
                 "event calendar")
        for previous, current in zip(self.coverage, self.coverage[1:], strict=False):
            _require(previous.end_ms <= current.start_ms, "overlapping calendar coverage")
        records = tuple(r.record() for r in self.revisions)
        keys = tuple((r["event_id"], r["revision"]) for r in records)
        _require(keys == tuple(sorted(set(keys))), "noncanonical event revisions")
        previous = None
        rows = []
        for record in records:
            if previous is not None and record["event_id"] == previous["event_id"]:
                _require(previous["available_ms"] <= record["available_ms"],
                         "regressing publication availability")
            previous = record
            rows.append(_VisibleRelease(
                record["event_id"], record["revision"], record["available_ms"],
                record["flatten_at"], record["blackout_end"],
                _digest(["scheduled-event-v1", record])))
        object.__setattr__(self, "_records", tuple(rows))
        clocks = {t for c in self.coverage for t in (c.start_ms, c.end_ms, c.available_ms)}
        clocks.update(t for r in rows for t in (r.available_ms, r.flatten_at, r.blackout_end))
        object.__setattr__(self, "_transitions", tuple(sorted(clocks)))
        object.__setattr__(self, "key", _digest([
            "multi-event-calendar-v1", [asdict(c) for c in self.coverage], records]))

    def state_at(self, now):
        """Select only published coverage and the latest visible revision per ID."""
        _uint("calendar decision time", now)
        coverage = tuple(c for c in self.coverage if c.available_ms <= now)
        until = None
        for c in coverage:
            if until is None and c.start_ms <= now < c.end_ms:
                until = c.end_ms
            elif until is not None:
                if c.start_ms != until:
                    break
                until = c.end_ms
        visible = {}
        for row in self._records:
            if row.available_ms <= now:
                visible[row.event_id] = row
        active = tuple(key for key, row in visible.items()
                       if row.flatten_at <= now < row.blackout_end)
        next_flatten = min((row.flatten_at for row in visible.values()
                            if row.flatten_at > now), default=None)
        tip = _digest(["calendar-visible-v1", [asdict(c) for c in coverage],
                       [row.digest for row in visible.values()]])
        return CalendarState(until, active, next_flatten, tip)

    def next_change(self, after):
        """Next effective as-of transition; invisible future boundaries are inert.

        The controller may schedule the delivery clock but must not use its
        future state until that clock is reached. Exact ties apply all visible
        publications before evaluating eligibility.
        """
        prior = self.state_at(after)
        index = bisect_right(self._transitions, after)
        for at in self._transitions[index:]:
            if self.state_at(at) != prior:
                return at
        return None
