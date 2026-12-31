"""Synthetic arithmetic, friction and statistical fixtures; not evidence of edge."""

from dataclasses import replace
from fractions import Fraction as F
from math import ceil
from random import Random

import pytest

from grog.v2 import evaluation as e


@pytest.mark.parametrize("case,expected", [(e.Stress.BASE, (100, 101)),
                                          (e.Stress.ADVERSE, (99, 102)),
                                          (e.Stress.SEVERE, (99, 102))])
def test_outward_spread_and_residual_cost_once(case, expected):
    friction = e.Friction(case, 150, 100, 2, 1, 2)
    assert friction.spread(100, 101) == expected
    assert friction.price(100, 101, 1) == expected[1] + 2
    assert friction.price(100, 101, -1) == expected[0] - 2
    assert friction.depth(3) == 1 and friction.depth(None) is None
    assert friction.depth(0) == 0


@pytest.mark.parametrize("case,multiplier", [(e.Stress.BASE, F(1)),
                                            (e.Stress.ADVERSE, F(3, 2)),
                                            (e.Stress.SEVERE, F(2))])
def test_independent_spread_inequalities(case, multiplier):
    p = e.Friction(case, 1, 1, 0, 1, 1)
    for bid in range(20, 40):
        for ask in range(bid + 1, bid + 10):
            lo, hi = p.spread(bid, ask)
            # No floating point, independently test the tightest enclosing grid.
            midpoint = F(bid + ask, 2)
            half = F(ask - bid, 2) * multiplier
            assert lo <= midpoint - half < lo + 1
            assert hi - 1 < midpoint + half <= hi
            assert hi - lo >= (ask - bid) * multiplier


def test_latency_after_arrival_and_no_trigger_quote():
    p = e.Friction(e.Stress.BASE, 150, 100, 0, 1, 1)
    def ok(event, available, seq=11):
        return p.eligible(decision_ms=1000, decision_seq=10, expiry_ms=2000,
                          event_ms=event, available_ms=available, quote_seq=seq)
    assert not ok(1100, 1100)
    assert not ok(1150, 1150)
    assert ok(1180, 1180)
    assert not ok(1180, 1180, 10)
    assert not ok(1100, 1180)
    assert not ok(1180, 1281)
    assert not ok(1999, 2000)
    with pytest.raises(ValueError):
        ok(1180, 1179)


@pytest.mark.parametrize("changes", [dict(latency_ms=0), dict(depth_num=2, depth_den=1),
                                     dict(case="BASE"), dict(residual_ticks=-1)])
def test_bad_friction(changes):
    p = e.Friction(e.Stress.BASE, 1, 1, 0, 1, 1)
    with pytest.raises(ValueError):
        replace(p, **changes)


def test_60_percent_wins_negative_expected_value():
    def trip(i, gross):
        return e.RoundTrip(gross, F(12, 100), 1, 100, 1, i * 2, i * 2 + 1)
    trips = tuple(trip(i, 1 if i < 60 else F(-5, 4)) for i in range(100))
    result = e.summarize(trips, unresolved=1, hard_violations=0)
    assert result.gross == 10 and result.costs == 12 and result.net == -2
    assert result.expectancy == F(-1, 50) and result.mean_r == F(-1, 50)
    assert result.hit_rate == F(3, 5) and result.profit_factor == F(132, 137)
    assert result.unresolved == 1 and result.trips == 100
    flat = e.summarize((), unresolved=0, hard_violations=0)
    assert flat.net == 0 and flat.expectancy is None and flat.profit_factor is None


def test_executable_spread_not_double_counted():
    # G01 independent fixture: buy two at 101, sell at 104, $10 per point.
    trip = e.RoundTrip((104 - 101) * 2 * 10, 8, 250, (104 + 101) * 2 * 10, 1, 1, 2)
    assert trip.net == 52


def test_marked_drawdown_and_recovery_duration():
    marks = tuple(e.EquityMark(i * 10, i + 1, cash)
                  for i, cash in enumerate((100, 100, 120, 90, 120, 150, 130, 110)))
    d = e.drawdown(marks)
    assert d.amount == 40 and d.fraction == F(4, 15) and d.duration_ms == 20
    marks = (e.EquityMark(0, 1, 100), e.EquityMark(1, 2, 90), e.EquityMark(50, 3, 100))
    assert e.drawdown(marks).duration_ms == 50
    assert e.drawdown((e.EquityMark(0, 1, 100), e.EquityMark(10, 2, 100))).duration_ms == 0
    with pytest.raises(ValueError):
        e.drawdown((marks[0], marks[2], marks[1]))


def test_bootstrap_independent_sample_oracle():
    folds = (tuple(e.SessionNet(i, 2 * i - 5, 1) for i in range(7)),
             tuple(e.SessionNet(i, 4 - i, 2) for i in range(10, 17)))
    draws, seed = 200, 4201
    rng = Random(seed)
    reference = []
    for _ in range(draws):
        sample = []
        for fold in folds:
            local = []
            while len(local) < len(fold):
                start = rng.randrange(len(fold) - 4)
                local.extend(fold[start:start + 5])
            sample.extend(local[:len(fold)])
        reference.append(sum((s.net for s in sample), F(0)) / sum(s.trips for s in sample))
    reference.sort()
    result = e.bootstrap(folds, 5, draws=draws, seed=seed)
    assert result.lower == reference[ceil(F(draws, 40)) - 1]
    assert result.upper == reference[ceil(F(draws * 39, 40)) - 1]
    assert result == e.bootstrap(folds, 5, draws=draws, seed=seed)


@pytest.mark.parametrize("block", [5, 10, 20])
def test_bootstrap_idle_and_undefined(block):
    sessions = tuple(e.SessionNet(i, 0, 0) for i in range(25))
    result = e.bootstrap((sessions,), block, draws=200)
    assert result.undefined == 200 and result.lower is None and result.upper is None
    constant = tuple(e.SessionNet(i, 2, 1) for i in range(25))
    valid = e.bootstrap((constant,), block, draws=200)
    assert valid.lower == valid.upper == 2
    assert e.bootstrap((constant[:4],), block, draws=200).lower is None
    with pytest.raises(ValueError):
        e.bootstrap((constant, constant), block, draws=200)


def test_reject_float_and_idle_phantom_profit():
    with pytest.raises(ValueError):
        e.RoundTrip(0.1, 0, 1, 1, 1, 1, 2)
    with pytest.raises(ValueError):
        e.SessionNet(1, 1, 0)
