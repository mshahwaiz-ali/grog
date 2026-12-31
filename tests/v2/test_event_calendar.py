"""Synthetic event-calendar registration and causal observation checks."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from test_research_input import DEFAULT, Case, H, W, full

from grog.v2.decision_stream import open_decisions
from grog.v2.event_calendar import CalendarCoverage, EventCalendar, ScheduledRelease, utc_ms
from grog.v2.research_input import calendar_pin
from grog.v2.strategy import Rule, Strategy


def _release(event_id, at, *, available=0, revision=1):
    wall = datetime(1970, 1, 1) + timedelta(milliseconds=at)
    return ScheduledRelease(event_id, revision, available, wall, 100, 100, 100, timezone="UTC")


def test_coverage_is_published_half_open_and_must_be_explicit():
    calendar = EventCalendar((CalendarCoverage(0, 100, 10),
                              CalendarCoverage(100, 200, 150)), ())
    for now, expected in ((9, None), (10, 100), (11, 100), (99, 100), (100, None),
                          (101, None), (149, None), (150, 200), (151, 200),
                          (199, 200), (200, None), (201, None)):
        state = calendar.state_at(now)
        assert state.known_until == expected
        assert state.entries_allowed is (expected is not None)
        assert state.entry_deadline == expected
    assert not EventCalendar((), ()).state_at(10).known
    adjacent = EventCalendar((CalendarCoverage(0, 100, 0),
                              CalendarCoverage(100, 200, 0)), ())
    assert adjacent.state_at(50).entry_deadline == 200


@pytest.mark.parametrize(("now", "active", "deadline"), [
    (799, (), 800), (800, ("a",), None), (801, ("a",), None),
    (899, ("a",), None), (900, ("a", "b"), None), (901, ("a", "b"), None),
    (999, ("a", "b"), None), (1000, ("a", "b"), None), (1001, ("a", "b"), None),
    (1099, ("a", "b"), None), (1100, ("b",), None), (1101, ("b",), None),
    (1199, ("b",), None), (1200, (), 3000), (1201, (), 3000),
])
def test_overlapping_event_blackouts(now, active, deadline):
    calendar = EventCalendar((CalendarCoverage(0, 3000, 0),),
                             (_release("a", 1000), _release("b", 1100)))
    state = calendar.state_at(now)
    assert state.active_events == active
    assert state.entry_deadline == deadline
    assert state.entries_allowed is (deadline is not None)


def test_reschedule_and_new_identity_do_not_leak_future_information():
    cover = (CalendarCoverage(0, 3000, 0),)
    first = _release("a", 1000)
    revised = _release("a", 2000, available=850, revision=2)
    later = _release("b", 2400, available=851)
    old = EventCalendar(cover, (first,))
    new = EventCalendar(cover, (first, revised, later))
    assert old.key != new.key
    for now in (0, 799, 800, 849):
        assert old.state_at(now) == new.state_at(now)
    assert new.state_at(850).entry_deadline == 1800
    assert new.state_at(850) != old.state_at(850)
    assert new.state_at(851).visible_tip != new.state_at(850).visible_tip
    assert not new.state_at(1800).entries_allowed


def test_original_timezone_and_utc_are_frozen():
    local = datetime(2026, 11, 1, 1, 30)
    first = ScheduledRelease("a", 1, 0, local, 100, 100, 100, fold=0)
    second = replace(first, fold=1)
    assert second.record()["release_ms"] - first.record()["release_ms"] == H
    assert first.record()["timezone"] == "America/New_York"
    pkt = replace(first, local=datetime(2026, 11, 1, 12), fold=None, timezone="Asia/Karachi")
    instant = datetime(2026, 11, 1, 7, tzinfo=UTC)
    assert pkt.record()["release_ms"] == int(instant.timestamp()) * 1000
    assert pkt.record()["timezone"] == "Asia/Karachi"
    with pytest.raises(ValueError, match="timezone"):
        utc_ms(local, timezone="invalid-zone")


def test_invalid_calendar_inputs_reject():
    one = _release("a", 1000, available=20)
    with pytest.raises(ValueError, match="overlapping"):
        EventCalendar((CalendarCoverage(0, 100, 0), CalendarCoverage(99, 200, 0)), ())
    with pytest.raises(ValueError, match="noncanonical"):
        EventCalendar((), (one, one))
    with pytest.raises(ValueError, match="noncanonical"):
        EventCalendar((), (_release("b", 1200), one))
    with pytest.raises(ValueError, match="regressing"):
        EventCalendar((), (one, replace(one, revision=2, available_ms=19)))
    with pytest.raises(ValueError, match="availability"):
        EventCalendar((), (replace(one, available_ms=True),))


def _decisions(case):
    with open_decisions(case.registry, case.manifest.key, expected_tip=case.tip,
                        root=case.root, max_bytes=case.max_bytes, source=case.source,
                        sessions=case.sessions, strategy=Strategy(Rule.S2),
                        event_calendar=case.event_calendar) as steps:
        return tuple(steps)


def test_registered_calendar_binds_content_without_changing_feature_prefix(tmp_path):
    coverage = (CalendarCoverage(0, W.end, 0),)
    first = _release("a", H + 200)
    calendar = EventCalendar(coverage, (first,))
    revised = EventCalendar(coverage, (first, _release("a", 2 * H + 200,
                                                      available=2 * H, revision=2)))
    case = Case(tmp_path / "original", full(), event_calendar=calendar)
    other = Case(tmp_path / "revised", full(), event_calendar=revised)
    assert case.registry.plan.calendar != other.registry.plan.calendar
    assert calendar_pin(case.source, DEFAULT) != case.registry.plan.calendar
    assert case.read().event_calendar == calendar
    assert case.read().scope == other.read().scope
    with pytest.raises(ValueError, match="registered synthetic scope"):
        case.read(event_calendar=None)
    with pytest.raises(ValueError, match="registered synthetic scope"):
        case.read(event_calendar=revised)
    before, after = _decisions(case), _decisions(other)
    assert before[:3] == after[:3]
    assert tuple(s.frame for s in before) == tuple(s.frame for s in after)
    assert before[1].entry_cutoff == H
    assert before[1].before_cutoff
    assert before[2].calendar_state.active_events == ("a",)
    assert not before[2].before_cutoff
    assert before[3].before_cutoff and not after[3].before_cutoff
    assert before[3].entry_cutoff == DEFAULT[0].flatten_at


def test_registered_unknown_calendar_blocks_entries_without_inventing_coverage(tmp_path):
    case = Case(tmp_path, full(), event_calendar=EventCalendar((), ()))
    assert all(not s.before_cutoff and s.calendar_state.known is False
               for s in _decisions(case))
    # A session-only caller cannot accidentally consume an event-bound attempt.
    with pytest.raises(ValueError, match="registered synthetic scope"):
        case.read(event_calendar=None)

def test_transition_clock_ignores_hidden_and_superseded_boundaries():
    cover = (CalendarCoverage(0, 3000, 0),)
    one = _release("a", 1000)
    later = _release("a", 2000, available=800, revision=2)
    invisible = _release("b", 400, available=900)
    calendar = EventCalendar(cover, (one, later, invisible))
    assert calendar.next_change(0) == 800
    assert calendar.next_change(799) == 800
    assert calendar.state_at(800).entries_allowed
    assert calendar.next_change(800) == 900
    assert calendar.next_change(900) == 1800
    assert calendar.next_change(1800) == 2100
    assert calendar.next_change(2100) == 3000
    assert calendar.next_change(3000) is None


def test_timer_is_bounded_by_publication_not_future_revision_content():
    cover = (CalendarCoverage(0, 3000, 0),)
    old = _release("a", 1000)
    moved = _release("a", 2500, available=900, revision=2)
    early = _release("a", 500, available=900, revision=2)
    a = EventCalendar(cover, (old, moved))
    b = EventCalendar(cover, (old, early))
    assert a.next_change(0) == b.next_change(0) == 800
    assert a.next_change(800) == b.next_change(800) == 900
    assert a.state_at(899) == b.state_at(899)
    assert a.state_at(900) != b.state_at(900)
    assert a.next_change(900) == 2300
    assert b.next_change(900) == 3000
