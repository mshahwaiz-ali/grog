"""Independent synthetic paired bootstrap oracle and missing-evidence controls."""

from fractions import Fraction
from random import Random

import pytest

from grog.v2.evaluation import SessionNet
from grog.v2.paired_inference import paired_session_bootstrap


def _rows(dates, offset):
    return tuple(SessionNet(date, 0 if i % 4 == 0 else offset + i, 0 if i % 4 == 0 else i)
                 for i, date in enumerate(dates))


@pytest.mark.parametrize("block", [5, 10, 20])
def test_paired_matches_independent_fold_oracle(block):
    dates = (tuple(range(21)), tuple(range(100, 123)))
    left = tuple(_rows(fold, 4) for fold in dates)
    right = tuple(tuple(SessionNet(day, 0 if i % 3 == 0 else 2, 0 if i % 3 == 0 else 1)
                        for i, day in enumerate(fold)) for fold in dates)
    differences = [tuple(a.net - b.net for a, b in zip(x, y, strict=True))
                   for x, y in zip(left, right, strict=True)]
    total = sum(map(len, dates))
    rng = Random(4201)
    draws = []
    for _ in range(10_000):
        selected = []
        for fold in differences:
            local = []
            while len(local) < len(fold):
                start = rng.randrange(len(fold) - block + 1)
                local.extend(fold[start:start + block])
            selected.extend(local[:len(fold)])
        draws.append(sum(selected, Fraction(0)) / total)
    draws.sort()
    found = paired_session_bootstrap(dates, left, right, block)
    assert found.reason is None and found.paired_sessions == found.expected_sessions == total
    assert found.mean_difference == sum(map(sum, differences), Fraction(0)) / total
    assert found.interval.lower == draws[249] and found.interval.upper == draws[9749]
    assert found.interval.undefined == 0 and found.interval.draws == 10_000


def test_unequal_trade_counts_and_zero_trade_pair():
    dates = (tuple(range(5)),)
    left = ((SessionNet(0, 10, 10), *(SessionNet(i, 0, 0) for i in range(1, 5))),)
    right = (tuple(SessionNet(i, 0, 0) for i in dates[0]),)
    found = paired_session_bootstrap(dates, left, right, 5)
    assert found.mean_difference == found.interval.lower == found.interval.upper == 2
    flat = paired_session_bootstrap(dates, right, right, 5)
    assert flat.mean_difference == flat.interval.lower == flat.interval.upper == 0


def test_missing_common_dates_are_not_idle():
    dates = (tuple(range(5)),)
    rows = (_rows(dates[0], 1),)
    for left, right in ((rows, (rows[0][1:],)), ((rows[0][1:],), (rows[0][1:],))):
        found = paired_session_bootstrap(dates, left, right, 5)
        assert found.reason == "missing sessions" and found.paired_sessions == 4
        assert found.mean_difference is None and found.interval.lower is None
        assert found.interval.undefined == 10_000
    short = paired_session_bootstrap(dates, rows, rows, 10)
    assert short.reason == "short fold" and short.mean_difference == 0
    assert short.interval.lower is None


@pytest.mark.parametrize("dates,rows", [
    (((0, 1, 1, 2, 3),), ((SessionNet(0, 0, 0),),)),
    (((0, 1, 2, 3, 4),), ((SessionNet(9, 0, 0),),)),
    (((0, 1, 2, 3, 4),), ((SessionNet(2, 0, 0), SessionNet(1, 0, 0)),)),
    (((0, 1, 2, 3, 4),), ((SessionNet(1, 0, 0), SessionNet(1, 0, 0)),)),
    (((False, 1, 2, 3, 4),), ((SessionNet(1, 0, 0),),)),
    (((0, 1, 2, 3, 4),), ()),
])
def test_reject_malformed_coverage(dates, rows):
    with pytest.raises(ValueError):
        paired_session_bootstrap(dates, rows, rows, 5)


def test_single_fold_compatibility_wrapper():
    from grog.v2.cost_explain import paired_bootstrap

    left = (SessionNet(0, 10, 10), *(SessionNet(i, 0, 0) for i in range(1, 5)))
    right = tuple(SessionNet(i, 0, 0) for i in range(5))
    found = paired_bootstrap(left, right, block=5)
    assert found.lower == found.upper == 2
    with pytest.raises(ValueError, match="paired coverage"):
        paired_bootstrap(left, (*right[:4], SessionNet(5, 0, 0)))
