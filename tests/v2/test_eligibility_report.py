from collections import namedtuple

import pytest

from grog.v2.eligibility_report import _coverage

Window = namedtuple("Window", "start end")
Session = namedtuple("Session", "start end flatten_at")


def test_idle_and_ineligible_sessions_are_retained():
    rows = (Session(0, 30, 29), Session(40, 70, 69), Session(80, 85, 84))
    expected = (0, 10, 20, 40, 50, 60)
    observed = ((0, 11, False, 20, 29), (10, 21, True, 29, 29),
                (20, 40, True, 29, 69), (40, 51, False, 60, 69),
                (50, 61, True, 69, 62))
    report = _coverage(Window(0, 85), rows, expected, observed, hour=10, latency=1)
    first, second, short = report["sessions"]
    assert first["eligible_bars"] == 1 and first["first_eligible_ms"] == 21
    assert first["warmup_or_zero_atr"] == first["cutoff_or_latency_veto"] == 1
    assert second["eligible_bars"] == 0 and second["missing_bars"] == 1
    assert not second["missing_possible"]  # The bar cannot close before the cutoff.
    assert short["scheduled_bars"] == 0 and short["status"] == "no eligible decision"
    assert report["coverage"] == "observed opportunity coverage"


def test_missing_possible_decision_is_not_zero_eligibility():
    report = _coverage(Window(0, 35), (Session(0, 35, 34),), (0, 10, 20),
                       ((0, 11, False, 20, 34), (10, 21, True, 30, 34)),
                       hour=10, latency=1)
    row, = report["sessions"]
    assert row["eligible_bars"] == 1 and row["missing_possible"]
    assert row["status"] == "incomplete possible eligibility"
    assert report["incomplete_sessions"] == 1 and report["coverage"] == "incomplete"


def test_sequence_mismatch_rejects():
    with pytest.raises(ValueError, match="bar sequence"):
        _coverage(Window(0, 30), (Session(0, 30, 29),), (0, 10, 20),
                  ((10, 21, True, 29, 29),), hour=10, latency=1)
