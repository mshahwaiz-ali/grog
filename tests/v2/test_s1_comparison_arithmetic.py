"""Description of two observed paths is not paired inference or a ranking."""

import pytest

from grog.v2.s1_comparison import _describe


def _row(net, exposure=0, *, outcome="COMPLETE", opening="100000", currency="USD"):
    return dict(outcome=outcome, currency=currency, opening=opening,
                performance=dict(totals=dict(net=net, exposure_ms=exposure)))


@pytest.mark.parametrize(("h1", "s1", "expected"), [
    ("0", "0", "0"), ("-2", "3", "-5"), ("3/2", "-7/4", "13/4"),
])
def test_observed_difference_never_becomes_paired_inference(h1, s1, expected):
    report = _describe(_row(h1, 10), _row(s1, 4))
    assert report["observed_h1_minus_s1_net"] == expected
    assert report["observed_h1_minus_s1_exposure_ms"] == 6
    assert report["status"] == "incomparable"
    assert report["common_scored_start"] is report["paired_net_difference"] is None
    assert report["ranking"] is None and not report["qualified"]


@pytest.mark.parametrize("right", [
    dict(outcome=None, performance=None), dict(outcome="COMPLETE", performance=None),
    _row("-5", outcome="FAILED"),
])
def test_missing_or_failed_evidence_has_no_difference(right):
    report = _describe(_row("-9"), right)
    assert report["status"] == "insufficient"
    assert report["observed_h1_minus_s1_net"] is None
    assert report["observed_h1_minus_s1_exposure_ms"] is None


@pytest.mark.parametrize("right", [_row("1", opening="99999"), _row("1", currency="PKR")])
def test_economic_confound_refused(right):
    with pytest.raises(ValueError, match="opening economics"):
        _describe(_row("1"), right)
