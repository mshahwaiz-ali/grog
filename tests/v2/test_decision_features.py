"""Exact decision backend: differential and long-decay cases, all synthetic."""

from dataclasses import replace
from fractions import Fraction
from itertools import product
from math import ceil
from random import Random

import pytest

from grog.v2 import strategy as st

H = st.HOUR
SCOPE = "1" * 64
VARIANTS = tuple(st.Strategy(st.Rule.S2, n, m) for n, m in product(st.CHANNELS, (3, 4, 5))) + (
    st.Strategy(st.Rule.FLAT), st.Strategy(st.Rule.EMA), st.Strategy(st.Rule.MOMENTUM)
)


def bar(i, close, spread=1, *, offset=0):
    start = i * H + offset
    return st.Bar(SCOPE, start, start + H, start + H, i + 1,
                  close, close + spread, close - spread, close, 1)


def assert_parity(exact, compact):
    for field in ("bar", "tip", "count", "expires", "cross", "momentum", "channels", "ready"):
        assert getattr(exact, field) == getattr(compact, field), field
    if exact.atr is None:
        assert compact.distances is None
    else:
        assert compact.distances == tuple(ceil(exact.atr * m / 2) for m in (3, 4, 5))
    for rule in VARIANTS:
        controls = dict(occupied=False, short_allowed=True, entries_allowed=True)
        assert st.decide(rule, compact, **controls) == st.decide(rule, exact, **controls)
        if rule.rule is st.Rule.FLAT or not exact.ready:
            continue
        # Exercise both sides; confirmed stops remain independent of proposals.
        for side in (-1, 1):
            stop = exact.bar.close + side * -1
            if not 0 < stop <= st.MAX_INT:
                continue
            position = st.Position(SCOPE, "2" * 64, rule.key, side,
                                   exact.bar.start, exact.expires + H, stop, stop)
            flags = dict(adjustment_pending=False, exit_pending=False)
            assert st.manage(rule, compact, position, **flags) == (
                st.manage(rule, exact, position, **flags)
            )


@pytest.mark.parametrize("mode", ["random", "constant", "large", "alternating", "shock", "zero"])
def test_every_frame_and_intent_matches_fraction_oracle(mode):
    rng = Random(31122026)
    cal = (st.SessionWindow(0, 700 * H, 699 * H),)
    oracle = st.Features(SCOPE, cal)
    stream = st.DecisionFeatures(SCOPE, cal)
    for i in range(700):
        close, spread = 1000, 1
        if mode == "random":
            close, spread = rng.randrange(500, 1500), rng.randrange(0, 20)
        elif mode == "large":
            close = st.MAX_INT - rng.randrange(100, 10000)
        elif mode == "alternating":
            close = 1 if i % 2 else st.MAX_INT
            spread = 0
        elif mode == "shock" and i == 99:
            close = 1100
        elif mode == "zero":
            spread = 0
        b = bar(i, close, spread)
        exact, compact = oracle.push(b), stream.push(b)
        assert_parity(exact, compact)
        # Check the actual recurrence, not merely an often-zero crossing bit.
        if exact.atr is not None:
            assert Fraction(stream._atr_num, stream._atr_den) == exact.atr
        if exact.ema_fast is not None:
            assert Fraction(stream._ema_fast_num, stream._ema_den) == exact.ema_fast
        if exact.ema_slow is not None:
            assert Fraction(stream._ema_slow_num, stream._ema_den) == exact.ema_slow


@pytest.mark.parametrize("spread", [0, 1])
def test_long_shock_decay_does_not_round_to_equilibrium(spread):
    # After a single upward shock, both EMAs remain strictly above the flat
    # price. Slow decays more slowly. Once slow overtakes fast, no further
    # crossover can occur while the price remains flat.
    n = 10_000
    cal = (st.SessionWindow(0, n * H, n * H),)
    stream = st.DecisionFeatures(SCOPE, cal)
    crossings = []
    for i in range(n):
        frame = stream.push(bar(i, 1100 if i == 99 else 1000, spread))
        if frame.cross:
            crossings.append((i, frame.cross))
    k = 1
    while Fraction(51, 21) * Fraction(19 * 51, 21 * 49) ** k >= 1:
        k += 1
    assert crossings == [(99, 1), (99 + k, -1)]
    # With flat price/range after a nonzero shock, ATR approaches its limit
    # strictly from above forever. All three ceiling ties remain one above.
    assert frame.ready
    assert frame.distances == tuple(m * spread + 1 for m in (3, 4, 5))
    assert stream._ema_fast_num < stream._ema_slow_num
    assert stream._ema_fast_num > 1000 * stream._ema_den


def test_calendar_anchor_prefix_and_late_availability_match():
    cal = (st.SessionWindow(0, 3 * H + 1, 3 * H),
           st.SessionWindow(10 * H, 120 * H, 119 * H),
           st.SessionWindow(130 * H, 220 * H, 220 * H))
    oracle = st.Features(SCOPE, cal, start_at=11 * H)
    stream = st.DecisionFeatures(SCOPE, cal, start_at=11 * H)
    replay = st.DecisionFeatures(SCOPE, cal, start_at=11 * H)
    prefixes = []
    for i, h in enumerate([*range(11, 120), *range(130, 220)]):
        b = bar(i, 1000 + i % 11, offset=(h - i) * H)
        if h == 118:
            b = replace(b, available=130 * H)
        if h == 119:
            b = replace(b, available=130 * H)
        compact = stream.push(b)
        assert_parity(oracle.push(b), compact)
        if i < 140:
            prefixes.append(compact)
            assert replay.push(b) == compact
    assert prefixes[-1].count == 140
    assert prefixes[-1].tip != compact.tip


@pytest.mark.parametrize("failure", ["gap", "scope", "sequence", "availability", "cap"])
def test_shared_fail_closed_epoch_semantics(monkeypatch, failure):
    cal = (st.SessionWindow(0, 10 * H, 10 * H),)
    stream = st.DecisionFeatures(SCOPE, cal)
    first = replace(bar(0, 100), available=3 * H)
    stream.push(first)
    good = replace(bar(1, 100), available=3 * H)
    bad = good
    if failure == "gap":
        bad = replace(bar(2, 100), available=3 * H)
    elif failure == "scope":
        bad = replace(good, scope="3" * 64)
    elif failure == "sequence":
        bad = replace(good, seq=1)
    elif failure == "availability":
        bad = replace(good, available=2 * H)
    elif failure == "cap":
        monkeypatch.setattr(st, "MAX_BARS", 1)
    with pytest.raises(ValueError):
        stream.push(bad)
    with pytest.raises(ValueError, match="blocked"):
        stream.push(good)


def test_invalid_distance_request():
    cal = (st.SessionWindow(0, 100 * H, 100 * H),)
    stream = st.DecisionFeatures(SCOPE, cal)
    first = stream.push(bar(0, 100))
    with pytest.raises(ValueError):
        first.stop_distance(3)
    for i in range(1, 100):
        last = stream.push(bar(i, 100))
    with pytest.raises(ValueError):
        last.stop_distance(2)
