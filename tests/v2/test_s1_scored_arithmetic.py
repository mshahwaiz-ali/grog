"""A shared readiness latch is causal, fail-closed and preserves management steps."""

from dataclasses import dataclass
from types import SimpleNamespace

import pytest
from test_s1_warmup_arithmetic import row

from grog.v2.domain import _digest
from grog.v2.s1_scored import (
    _scored_steps,
    _ScoredCoverage,
    check_first_entry,
    scored_role_eligibility,
    validate_scored_terminal,
)
from grog.v2.s1_warmup import AlignmentTracker
from grog.v2.strategy import HOUR, SessionWindow


@dataclass(frozen=True)
class Step:
    seq: int
    comparator: str = "frozen"


@pytest.mark.parametrize("s1", [False, True])
def test_warmup_withholds_early_proposals_and_preserves_later_management(s1):
    tracker = AlignmentTracker()
    rows = [row(1, 10, frame=True, eligible=True, signal=True),
            row(2, 20, warm=True, ready=1, admissible=1),
            row(3, 20, frame=True, eligible=True, warm=True),
            row(4, 21, ready=1), row(5, 22, frame=True, eligible=True, signal=True)]
    stream = _scored_steps(zip([Step(i) for i in range(1, 6)], rows, strict=True),
                           tracker, s1=s1)
    first = next(stream)
    assert first.seq == 3 and tracker.last_seq == 3
    assert first.comparator == ("frozen" if s1 else None)
    assert [s.seq for s in stream] == [4, 5]
    evidence = tracker.report()
    assert evidence["before"]["h1_signals"] == evidence["before"]["s1_ready"] == 1
    assert evidence["after"]["observations"] == 3
    assert evidence["after"]["s1_not_warm"] == 2


def test_no_joint_readiness_yields_no_execution_steps():
    tracker = AlignmentTracker()
    assert list(_scored_steps([(Step(1), row(1, 10, frame=True, eligible=True, signal=True))],
                              tracker, s1=False)) == []
    assert tracker.report()["boundary"] is None


@pytest.mark.parametrize("entry", [
    {"sequence": 9, "available_ms": 100}, {"sequence": 10, "available_ms": 99},
])
def test_first_entry_earlier_than_boundary_is_refused(entry):
    with pytest.raises(ValueError, match="pre-boundary entry"):
        check_first_entry(entry, {"sequence": 10, "available_ms": 100})


def test_first_entry_boundary_includes_both_clocks():
    check_first_entry(None, None)
    check_first_entry({"sequence": 10, "available_ms": 100},
                      {"sequence": 10, "available_ms": 100})
    with pytest.raises(ValueError, match="pre-boundary entry"):
        check_first_entry({"sequence": 10, "available_ms": 100}, None)


def test_complete_terminal_requires_alignment_and_no_early_trips():
    window = SimpleNamespace(start=0, end=100)
    with pytest.raises(ValueError, match="missing scored alignment"):
        validate_scored_terminal({}, window, complete=True)
    validate_scored_terminal({}, window, complete=False)
    tracker = AlignmentTracker()
    tracker.observe(row(1, 10, frame=True, eligible=True, warm=True))
    body = dict(scored_alignment=tracker.report(), trips=[dict(entry_ms=10)],
                reason="reconciled synthetic replay")
    validate_scored_terminal(body, window, complete=True)
    with pytest.raises(ValueError, match="scored alignment boundary"):
        validate_scored_terminal(body | {"trips": [dict(entry_ms=9)]}, window, complete=True)


def test_no_boundary_cannot_claim_a_trade():
    tracker = AlignmentTracker()
    tracker.observe(row(1, 10))
    body = dict(scored_alignment=tracker.report(), trips=[], reason="no signal")
    window = SimpleNamespace(start=0, end=100)
    validate_scored_terminal(body, window, complete=True)
    with pytest.raises(ValueError, match="scored alignment boundary"):
        validate_scored_terminal(body | {"reason": "reconciled synthetic replay"},
                                 window, complete=True)


def _coverage_fixture(*, bad_entry=False, omit_entry=False, flat_periods=True):
    h = HOUR
    sessions = tuple(SessionWindow(a * h, b * h, b * h) for a, b in
                     ((0, 2), (3, 4), (4, 5), (6, 7)))
    periods = ((0, 0), (1, 0), (1, 0), (2, 0))
    observations = (
        (row(1, 0), None),
        (row(2, h, frame=True, eligible=True, signal=True, warm=True), 0),
        (row(3, 3 * h, frame=True, eligible=True, signal=True, warm=True), h),
        (row(4, 3 * h + 1, warm=True, ready=1, admissible=1), None),
        (row(5, 4 * h, frame=True, warm=True), 3 * h),
        (row(6, 4 * h + 1, warm=True, ready=1, admissible=1), None),
        (row(7, 6 * h, frame=True, warm=True), 4 * h),
    )

    def entry(index):
        seq, at = observations[index][0][:2]
        return dict(sequence=seq, available_ms=at, quote_digest=_digest([seq, at]))

    last = entry(5)
    if bad_entry:
        last["quote_digest"] = "0" * 64
    if omit_entry:
        last["sequence"] = 8
    entries = {"H1": (entry(1),), "S1": (entry(3), last)}
    tracker = AlignmentTracker()
    coverage = _ScoredCoverage(SimpleNamespace(start=0, end=7 * h), sessions,
                               periods, entries)
    for observation, bar in observations:
        seq, at = observation[:2]
        quote = SimpleNamespace(canonical_record=lambda seq=seq, at=at: [seq, at])
        step = SimpleNamespace(
            observation=quote,
            frame=None if bar is None else SimpleNamespace(bar=SimpleNamespace(start=bar)))
        coverage.observe(step, observation, tracker.observe(observation))

    def financial(nets, submitted):
        rows = [dict(start=s.start, end=s.end, net=net, submitted=count)
                for s, net, count in zip(sessions, nets, submitted, strict=True)]
        return dict(performance=dict(totals=dict(submitted=sum(submitted)),
                                     sessions=rows if flat_periods else None))

    comparison = {"paths": {
        "H1": financial(("-7", "0", "0", "0"), (1, 0, 0, 0)),
        "S1": financial(("0", "0", "3", "0"), (0, 1, 1, 0)),
    }}
    alignment = tracker.report() | {"expected_bars": 5}
    return coverage.finish(alignment, comparison)


def test_scored_calendar_retains_partial_loss_and_counts_idle_complete_risk_days():
    found = _coverage_fixture()
    assert [r["status"] for r in found["sessions"]] == [
        "partial warmup", "complete scored calendar", "complete scored calendar",
        "incomplete observation coverage",
    ]
    assert [r["finalized_bars"] for r in found["sessions"]] == [2, 1, 1, 0]
    assert found["sessions"][0]["observed_net"] == {"H1": "-7", "S1": "0"}
    assert [r["observed_scored_net_difference"] for r in found["sessions"]] == [
        None, "0", "-3", None,
    ]
    assert found["complete_scored_sessions"] == 2
    assert found["complete_scored_risk_days"] == 1
    assert found["scheduled_gap_ms"] == 2 * HOUR
    assert [r["observed_scored_net_difference"] for r in found["risk_days"]] == [
        None, "-3", None,
    ]
    assert found["risk_days"][1]["sessions"] == 2 and not found["qualified"]


@pytest.mark.parametrize(("changes", "reason"), [
    ({"bad_entry": True}, "scored entry observation mismatch"),
    ({"omit_entry": True}, "missing scored entry observation"),
])
def test_later_scored_entry_requires_original_observation(changes, reason):
    with pytest.raises(ValueError, match=reason):
        _coverage_fixture(**changes)


def test_calendar_coverage_does_not_invent_unavailable_period_money():
    found = _coverage_fixture(flat_periods=False)
    assert found["complete_scored_risk_days"] == 1
    assert all(r["observed_scored_net_difference"] is None for r in found["risk_days"])
    assert all(r["observed_scored_net_difference"] is None for r in found["sessions"])


def test_scored_opportunities_match_actual_submission_at_its_observation():
    coverage = _coverage_fixture()
    h1 = scored_role_eligibility(coverage, "H1")
    s1 = scored_role_eligibility(coverage, "S1")
    assert h1["totals"] == {
        "candidate_observations": 2, "submitted": 1, "submitted_on_candidate": 1,
        "unsubmitted_candidate_observations": 1, "submitted_without_diagnostic_candidate": 0,
    }
    assert h1["sessions"][1]["unsubmitted_candidate_observations"] == 1
    assert h1["sessions_with_unsubmitted_candidates"] == 1
    assert s1["totals"]["submitted_on_candidate"] == 2
    assert s1["totals"]["unsubmitted_candidate_observations"] == 0
    assert not h1["qualified"] and not s1["qualified"]
