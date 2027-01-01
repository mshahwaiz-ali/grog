"""Common readiness uses only a joint causal observation, never future results."""

import pytest

from grog.v2.s1_warmup import summarize_alignment


def row(seq, at, *, frame=False, eligible=False, signal=False, warm=False,
        ready=0, admissible=0, irregular=False):
    return seq, at, frame, eligible, signal, warm, ready, admissible, irregular


def test_joint_readiness_starts_on_an_eligible_frame_and_preserves_prior_signals():
    events = [row(1, 10, frame=True, eligible=True, signal=True),
              row(2, 20, warm=True, ready=1, admissible=1),
              row(3, 20, frame=True, eligible=True, warm=True),
              row(5, 30, frame=True, eligible=True, signal=True, irregular=True),
              row(6, 31, warm=True, ready=2)]
    found = summarize_alignment(events)
    assert found["boundary"] == {"sequence": 3, "available_ms": 20}
    assert found["before"] == dict(observations=2, h1_frames=1, h1_eligible=1,
                                   h1_signals=1, s1_ready=1, s1_timing_candidates=1,
                                   s1_not_warm=1, joint_h1_frames=0, s1_irregular=0)
    assert found["after"] == dict(observations=3, h1_frames=2, h1_eligible=2,
                                  h1_signals=1, s1_ready=2, s1_timing_candidates=0,
                                  s1_not_warm=1, joint_h1_frames=1, s1_irregular=1)
    assert found["common_scored_start"] is found["paired_net_difference"] is None
    assert not found["qualified"]
    prefix = summarize_alignment(events[:3])
    assert prefix["boundary"] == found["boundary"] and prefix["before"] == found["before"]


@pytest.mark.parametrize("events", [[], [row(1, 0, warm=True)],
    [row(1, 0, frame=True, eligible=True), row(2, 1, frame=True, warm=True)]])
def test_no_joint_frame_is_insufficient(events):
    report = summarize_alignment(events)
    assert report["status"] == "insufficient warmup" and report["boundary"] is None
    assert report["before"]["observations"] == len(events)
    assert not any(report["after"].values())


@pytest.mark.parametrize("events", [
    [row(1, 10), row(1, 11)], [row(1, 10), row(2, 9)],
    [row(True, 10)], [row(1, 0, eligible=True)], [row(1, 0, signal=True)],
    [row(1, 0, ready=0, admissible=1)], [row(1, 0, ready=1, admissible=1)],
    [row(1, 0, ready=2, admissible=2, warm=True)],
])
def test_bad_observation_refused(events):
    with pytest.raises(ValueError, match="alignment observation"):
        summarize_alignment(events)
