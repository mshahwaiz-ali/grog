"""G01 paired exit-session inference, not strategy ranking or release authority."""

from dataclasses import dataclass
from fractions import Fraction
from random import Random

from grog.v2.evaluation import IntervalEstimate, SessionNet, _uint


@dataclass(frozen=True, slots=True)
class PairedEstimate:
    interval: IntervalEstimate
    expected_sessions: int
    paired_sessions: int
    mean_difference: Fraction | None
    reason: str | None


def _observed(rows, expected):
    if type(rows) is not tuple:
        raise ValueError("paired fold rows")
    found = {}
    last = -1
    for row in rows:
        if (type(row) is not SessionNet or row.session_start <= last
                or row.session_start not in expected):
            raise ValueError("paired coverage")
        last = row.session_start
        found[last] = row.net
    return found


def paired_session_bootstrap(expected_folds, left_folds, right_folds, block):
    """Mean left-minus-right exit-session net; equal dates, not equal trade counts.

    Expected starts come from the precommitted evaluation calendar. Missing rows
    are insufficient evidence, never implicit zero. A verified idle row is zero.
    This arithmetic consumer does not authenticate the supplied calendar or paths.
    """
    draws = 10_000
    if type(block) is not int or block not in (5, 10, 20):
        raise ValueError("unsupported paired block")
    if (any(type(item) is not tuple for item in (expected_folds, left_folds, right_folds))
            or not expected_folds):
        raise ValueError("paired folds")
    if len(left_folds) != len(expected_folds) or len(right_folds) != len(expected_folds):
        raise ValueError("paired folds")
    prefixes = []
    total = paired = 0
    last = -1
    for dates, left, right in zip(expected_folds, left_folds, right_folds, strict=True):
        if type(dates) is not tuple or not dates:
            raise ValueError("expected sessions")
        for date in dates:
            _uint(date)
            if date <= last:
                raise ValueError("expected session order")
            last = date
        expected = set(dates)
        first, second = _observed(left, expected), _observed(right, expected)
        total += len(dates)
        common = first.keys() & second.keys()
        paired += len(common)
        if len(common) == len(dates):
            prefix = [Fraction(0)]
            for date in dates:
                prefix.append(prefix[-1] + first[date] - second[date])
            prefixes.append((len(dates), prefix))
    if paired != total:
        return PairedEstimate(IntervalEstimate(block, draws, draws, None, None),
                              total, paired, None, "missing sessions")
    mean = sum((prefix[-1] for _, prefix in prefixes), Fraction(0)) / total
    if any(length < block for length, _ in prefixes):
        return PairedEstimate(IntervalEstimate(block, draws, draws, None, None),
                              total, paired, mean, "short fold")
    rng = Random(4201)
    samples = []
    for _ in range(draws):
        net = Fraction(0)
        for length, prefix in prefixes:
            for offset in range(0, length, block):
                start = rng.randrange(length - block + 1)
                end = start + min(block, length - offset)
                net += prefix[end] - prefix[start]
        samples.append(net / total)
    samples.sort()
    interval = IntervalEstimate(block, draws, 0, samples[(draws + 39) // 40 - 1],
                                samples[(39 * draws + 39) // 40 - 1])
    return PairedEstimate(interval, total, paired, mean, None)
