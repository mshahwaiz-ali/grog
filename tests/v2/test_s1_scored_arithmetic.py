"""A shared readiness latch is causal, fail-closed and preserves management steps."""

from dataclasses import dataclass
from types import SimpleNamespace

import pytest
from test_s1_warmup_arithmetic import row

from grog.v2.s1_scored import _scored_steps, check_first_entry, validate_scored_terminal
from grog.v2.s1_warmup import AlignmentTracker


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
