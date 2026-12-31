"""Registered checked synthetic H1 calendar deadlines with real OMS reports."""

import json
from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from test_research_input import H
from test_trial_entry import setup
from test_trial_run import args_for

from grog.v2.event_calendar import CalendarCoverage, EventCalendar, ScheduledRelease
from grog.v2.lifecycle import Action, Report
from grog.v2.research import Outcome
from grog.v2.trial_entry import open_first
from grog.v2.trial_run import read_receipt, run_trial

T = 100 * H
COVER = (CalendarCoverage(0, 101 * H, 0),)


def _release(cutoff, *, available=0, revision=1, event_id="a"):
    # The offsets are artificial milliseconds, not venue or policy recommendations.
    wall = datetime(1970, 1, 1) + timedelta(milliseconds=T + cutoff + 200)
    return ScheduledRelease(event_id, revision, available, wall, 100, 100, 100, timezone="UTC")


def _calendar(*revisions, coverage=COVER):
    return EventCalendar(coverage, revisions)


def _ticks(first=5, last=12, depth=2):
    return tuple((offset, 112, depth, 2) for offset in range(first, last + 1))


def _reports(gate):
    with gate._transaction() as db:
        return tuple(Report.decode(body) for body, in db.execute(
            "SELECT body FROM reports ORDER BY seq"))


def _calendar_audit(gate):
    with gate._transaction() as db:
        return [(at, json.loads(reason)) for at, reason in db.execute(
            "SELECT at,reason FROM audit ORDER BY seq")
                if reason.startswith('["calendar-closeout-v1",')]


@pytest.mark.parametrize("cutoff", [6, 7, 8])
def test_actual_calendar_flatten_waits_for_executable_post_latency_quote(tmp_path, cutoff):
    calendar = _calendar(_release(cutoff))
    _, args = setup(tmp_path, checked=True, event_calendar=calendar, event_ticks=_ticks())
    with open_first(**args) as (life, steps):
        states = {}
        for step in steps:
            states[step.observation.stamp.event_time_ms - T] = steps.match()
        assert steps.exhausted
        assert states[4].position == 2
        # Receipt at cutoff minus one is before the timer; cutoff itself initiates reduction.
        assert states[cutoff - 2].reduce_at is None
        assert states[cutoff - 1].reduce_at == T + cutoff
        assert states[cutoff + 2].position == 2
        assert states[cutoff + 3].position == 0
        assert life.closed_cycle(steps.statement.proof).proof.position == 0
    reports = _reports(args["gate"])
    assert [r.at for r in reports if r.action is Action.REDUCE] == [T + cutoff]
    assert [r.at for r in reports if r.action is Action.EXIT] == [T + cutoff + 4]
    audit = _calendar_audit(args["gate"])
    assert len(audit) == 1 and audit[0][0] == T + cutoff
    assert audit[0][1][2:4] == [T + cutoff, calendar.state_at(T + cutoff).visible_tip]


def test_reschedule_before_ack_latches_cancellation_even_if_revised_again(tmp_path):
    first = _release(1000)
    early = _release(2, available=T + 2, revision=2)
    later = _release(1000, available=T + 3, revision=3)
    calendar = _calendar(first, early, later)
    _, args = setup(tmp_path, checked=True, early=True, event_calendar=calendar,
                    event_ticks=_ticks())
    with open_first(**args) as (life, steps):
        for _ in steps:
            steps.match()
        assert steps.exhausted
        assert life.view().position == 0 and life.view().pending == 0
        assert life.view().phase == "CANCELLED"
    reports = _reports(args["gate"])
    assert [(r.action, r.at) for r in reports] == [
        (Action.ACK, T + 3), (Action.CANCEL_REQUEST, T + 3), (Action.CANCELLED, T + 5)]
    audit = _calendar_audit(args["gate"])
    assert [at for at, _ in audit] == [T + 2, T + 3]
    assert all(row[2] == T + 2 for _, row in audit)
    assert args["gate"].status().attempts == 1


def test_earlier_revision_cancels_partial_remainder_then_reduces(tmp_path):
    calendar = _calendar(_release(1000), _release(6, available=T + 6, revision=2))
    _, args = setup(tmp_path, checked=True, partial=True, event_calendar=calendar,
                    event_ticks=_ticks())
    with open_first(**args) as (life, steps):
        for _ in steps:
            steps.match()
        assert steps.exhausted
        proof = steps.statement.proof
        assert life.closed_cycle(proof).proof.filled == 1
        assert proof.position == 0 and proof.phase == "CANCELLED"
    reports = _reports(args["gate"])
    assert [(r.action, r.at) for r in reports] == [
        (Action.ACK, T + 3), (Action.ENTRY, T + 5),
        (Action.CANCEL_REQUEST, T + 6), (Action.REDUCE, T + 6),
        (Action.CANCELLED, T + 8), (Action.EXIT, T + 10)]


def test_revision_at_exact_old_cutoff_defers_closeout(tmp_path):
    calendar = _calendar(_release(6), _release(8, available=T + 6, revision=2))
    _, args = setup(tmp_path, checked=True, event_calendar=calendar, event_ticks=_ticks())
    with open_first(**args) as (life, steps):
        for _ in steps:
            steps.match()
        assert steps.exhausted and life.view().position == 0
    assert [r.at for r in _reports(args["gate"]) if r.action is Action.REDUCE] == [T + 8]


def test_overlapping_event_and_session_cutoffs_do_not_duplicate_exit(tmp_path):
    from grog.v2.strategy import SessionWindow

    calendar = _calendar(_release(6), _release(6, event_id="b"))
    _, args = setup(tmp_path, checked=True, event_calendar=calendar, event_ticks=_ticks(),
                    calendar=(SessionWindow(0, 101 * H, T + 6),))
    with open_first(**args) as (life, steps):
        for _ in steps:
            steps.match()
        assert steps.exhausted and life.view().position == 0
    reports = _reports(args["gate"])
    assert sum(r.action is Action.REDUCE for r in reports) == 1
    assert sum(r.action is Action.EXIT for r in reports) == 1


@pytest.mark.parametrize("missing_quotes", [True, False])
def test_calendar_exit_without_liquidity_remains_unresolved(tmp_path, missing_quotes):
    calendar = _calendar(_release(6))
    args = args_for(tmp_path, event_calendar=calendar,
                    event_ticks=() if missing_quotes else _ticks(depth=0))
    receipt = run_trial(**args)
    body = json.loads((args["artifacts"] / receipt.artifact).read_bytes())
    assert receipt.outcome is Outcome.FAILED and body["unresolved"] is True
    assert body["position"] == 2 and "cash" not in body
    assert body["calendar"] == args["registry"].plan.calendar
    assert body["event_calendar"] == calendar.key and body["qualified"] is False
    assert args["gate"].status().halted
    reports = _reports(args["gate"])
    assert any(r.action is Action.REDUCE for r in reports)
    assert not any(r.action in (Action.EXIT, Action.STOP) for r in reports)


def test_unknown_coverage_blocks_entry_and_expiration_reduces_open_risk(tmp_path):
    blocked = args_for(tmp_path / "blocked", event_calendar=_calendar(coverage=()))
    idle = run_trial(**blocked)
    assert idle.reason == "no signal" and blocked["gate"].status().attempts == 0
    limited = _calendar(coverage=(CalendarCoverage(0, T + 6, 0),))
    args = args_for(tmp_path / "limited", event_calendar=limited, event_ticks=_ticks())
    receipt = run_trial(**args)
    assert receipt.outcome is Outcome.COMPLETE
    body = json.loads((args["artifacts"] / receipt.artifact).read_bytes())
    assert body["position"] == 0 and body["event_calendar"] == limited.key
    assert read_receipt(args["registry"], args["attempt"], expected_tip=receipt.tip,
                        artifacts=args["artifacts"]) == receipt
    audit = _calendar_audit(args["gate"])
    assert len(audit) == 1 and audit[0][1][4:] == [None, []]


def test_changed_or_omitted_calendar_refused_before_claim_or_dispatch(tmp_path):
    calendar = _calendar(_release(6))
    args = args_for(tmp_path, event_calendar=calendar, event_ticks=_ticks())
    changed = replace(calendar, revisions=(_release(7),))
    with pytest.raises(ValueError, match="registered scope"):
        run_trial(**(args | {"event_calendar": changed}))
    with pytest.raises(ValueError, match="missing event calendar"):
        run_trial(**(args | {"event_calendar": None}))
    assert args["gate"].status().attempts == 0
    assert not tuple(args["artifacts"].iterdir())


def test_calendar_model_cannot_be_read_as_legacy_terminal(tmp_path):
    from grog.v2.trial_run import _validate_terminal

    calendar = _calendar(_release(6))
    args = args_for(tmp_path, event_calendar=calendar, event_ticks=_ticks())
    receipt = run_trial(**args)
    body = json.loads((args["artifacts"] / receipt.artifact).read_bytes())
    assert receipt.outcome is Outcome.COMPLETE
    registry = args["registry"]
    manifest = registry.view(receipt.tip).attempts[0].manifest
    _validate_terminal(body, manifest, registry.plan)
    stripped = {k: v for k, v in body.items() if k not in ("calendar", "event_calendar")}
    with pytest.raises(ValueError, match="terminal simulator"):
        _validate_terminal(stripped, manifest, registry.plan)
