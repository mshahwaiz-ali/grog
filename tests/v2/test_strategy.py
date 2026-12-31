"""Synthetic independent G01 arithmetic and intent checks; no performance claims."""

import ast
from dataclasses import FrozenInstanceError, replace
from fractions import Fraction as F
from itertools import product
from pathlib import Path
from random import Random

import pytest

from grog.v2 import strategy as st

H = st.HOUR
SCOPE = "1" * 64
POSITION = "2" * 64
S2 = st.Strategy(st.Rule.S2)
CALENDAR = (st.SessionWindow(0, 500 * H, 499 * H),)


def bar(i, close=100, *, high=None, low=None, offset=0, available=None):
    start = i * H + offset
    return st.Bar(SCOPE, start, start + H, start + H if available is None else available,
                  i + 1, close, close + 1 if high is None else high,
                  close - 1 if low is None else low, close, 2)


def features(closes, calendar=CALENDAR):
    stream = st.Features(SCOPE, calendar)
    return [stream.push(bar(i, c)) for i, c in enumerate(closes)]


def decide(frame, rule=S2, **changes):
    return st.decide(rule, frame, **(dict(occupied=False, short_allowed=True,
                                         entries_allowed=True) | changes))


def test_warmup_and_strict_prior_channel():
    stream = st.Features(SCOPE, CALENDAR)
    for i in range(99):
        f = stream.push(bar(i))
        assert decide(f).action is st.Action.NONE
    # 100th close outside prior high. Signal-bar high is 120, not threshold 101.
    f = stream.push(bar(99, 102, high=120))
    assert f.ready and f.breakout(20) == 1
    result = decide(f)
    assert result.action is st.Action.ENTER and result.side == 1
    assert result.reference == 102 and result.distance == 7
    assert result.decision_ms == 100 * H and result.expires == 101 * H
    assert result.identity == decide(f).identity
    assert decide(f, st.Strategy(st.Rule.FLAT)).reason == "flat-control"
    assert decide(f, occupied=True).action is st.Action.NONE
    assert decide(f, entries_allowed=False).action is st.Action.NONE
    with pytest.raises(FrozenInstanceError):
        result.side = -1


@pytest.mark.parametrize("close,side", [(101, 0), (99, 0), (102, 1), (98, -1)])
def test_equality_and_short_gate(close, side):
    f = features([100] * 99 + [close])[-1]
    assert decide(f).side == side
    if side < 0:
        assert decide(f, short_allowed=False).reason == "short-disabled"


@pytest.mark.parametrize("n,m", list(product((12, 20, 36), (3, 4, 5))))
def test_registered_grid(n, m):
    f = features([100] * 99 + [103])[-1]
    rule = st.Strategy(st.Rule.S2, n, m)
    proposal = decide(f, rule)
    # 13*2 + 4, divided by 14, then multiplied and rounded upward.
    expected = (30 * m + 27) // 28
    assert proposal.action is st.Action.ENTER and proposal.distance == expected
    assert proposal.strategy == rule.key


@pytest.mark.parametrize("changes", [dict(channel=21), dict(atr_half_units=6),
                                     dict(rule="S2"), dict(rule=st.Rule.EMA, channel=12)])
def test_reject_unregistered_variant(changes):
    with pytest.raises(ValueError):
        st.Strategy(**({"rule": st.Rule.S2} | changes))


def test_independent_exact_indicator_oracle():
    rng = Random(29122026)
    closes = [1000 + rng.randrange(-50, 51) for _ in range(300)]
    frames = features(closes)
    ranges = [max(2, abs(c + 1 - p), abs(c - 1 - p))
              for p, c in zip(closes[:-1], closes[1:], strict=True)]
    atr = None
    fast = slow = None
    for i, f in enumerate(frames):
        prev_fast, prev_slow = fast, slow
        if i == 14:
            atr = F(sum(ranges[:14]), 14)
        elif i > 14:
            atr += (ranges[i - 1] - atr) / 14
        if i == 19:
            fast = F(sum(closes[:20]), 20)
        elif i > 19:
            fast += F(2, 21) * (closes[i] - fast)
        if i == 49:
            slow = F(sum(closes[:50]), 50)
        elif i > 49:
            slow += F(2, 51) * (closes[i] - slow)
        assert (f.atr, f.ema_fast, f.ema_slow) == (atr, fast, slow)
        if i >= 50:
            cross = 1 if prev_fast <= prev_slow and fast > slow else (
                -1 if prev_fast >= prev_slow and fast < slow else 0)
            assert f.cross == cross
        if i >= 36:
            for n, high, low in f.channels:
                assert high == max(closes[i - n:i]) + 1
                assert low == min(closes[i - n:i]) - 1
        if i >= 20:
            assert f.momentum == (closes[i] > closes[i - 20]) - (closes[i] < closes[i - 20])


@pytest.mark.parametrize("rule", [st.Rule.S2, st.Rule.EMA, st.Rule.MOMENTUM, st.Rule.FLAT])
def test_future_append_invariance(rule):
    p = st.Strategy(rule)
    closes = [100] * 99 + [110, 111, 100]
    prefix = features(closes)
    longer = features(closes + [900, 1_000_000, 20])
    assert prefix == longer[:len(prefix)]
    assert [decide(f, p).identity for f in prefix] == [
        decide(f, p).identity for f in longer[:len(prefix)]]


def test_ema_cross_and_momentum_not_same_rule():
    fs = features([100] * 99 + [110, 111])
    ema = st.Strategy(st.Rule.EMA)
    mom = st.Strategy(st.Rule.MOMENTUM)
    assert decide(fs[-2], ema).side == 1
    assert decide(fs[-1], ema).action is st.Action.NONE
    assert decide(fs[-1], mom).side == 1
    assert decide(features([100] * 99 + [90])[-1], ema).side == -1


@pytest.mark.parametrize("mutation", [dict(start=H), dict(end=0), dict(available=0),
                                      dict(high=99), dict(low=101), dict(n=0),
                                      dict(seq=True), dict(close=100.0)])
def test_invalid_bar(mutation):
    with pytest.raises(ValueError):
        replace(bar(0), **mutation)


@pytest.mark.parametrize("bad", [bar(2), replace(bar(1), scope="3" * 64),
                                 replace(bar(1), seq=1)])
def test_gap_identity_or_order_latches(bad):
    stream = st.Features(SCOPE, CALENDAR)
    stream.push(bar(0))
    with pytest.raises(ValueError):
        stream.push(bad)
    with pytest.raises(ValueError, match="blocked"):
        stream.push(bar(1))


def test_scheduled_break_carries_prior_close_and_skips_partial_tail():
    cal = (st.SessionWindow(0, 16 * H + 1, 16 * H),
           st.SessionWindow(30 * H, 120 * H, 119 * H))
    stream = st.Features(SCOPE, cal)
    for i in range(16):
        f = stream.push(bar(i))
    assert f.atr == 2
    f = stream.push(bar(16, 120, offset=14 * H))
    assert f.atr == F(47, 14)  # 13*2 + 21
    assert f.count == 17


def test_late_bar_expired_and_zero_atr_not_tradeable():
    stream = st.Features(SCOPE, CALENDAR)
    for i in range(99):
        stream.push(bar(i))
    f = stream.push(bar(99, 110, available=101 * H))
    assert decide(f).reason == "expired"
    stream = st.Features(SCOPE, CALENDAR)
    for i in range(100):
        f = stream.push(bar(i, high=100, low=100))
    assert not f.ready and decide(f).action is st.Action.NONE


def position(side=1, **kwargs):
    default = dict(scope=SCOPE, identity=POSITION, strategy=S2.key, side=side,
                   first_fill_ms=99 * H + 1, closeout_at=200 * H,
                   initial_stop=90 if side > 0 else 110,
                   confirmed_stop=90 if side > 0 else 110)
    return st.Position(**(default | kwargs))


def manage(f, p, **changes):
    return st.manage(S2, f, p, **(dict(adjustment_pending=False, exit_pending=False) | changes))


@pytest.mark.parametrize("side,price", [(1, 110), (-1, 90)])
def test_trailing_proposal_not_confirmation_and_no_loosen(side, price):
    f = features([100] * 99 + [price])[-1]
    p = position(side)
    updated, intent = manage(f, p)
    assert intent.action is st.Action.TIGHTEN
    assert updated.confirmed_stop == p.confirmed_stop
    assert updated.held_bars == 0  # Entry occurred inside this bar.
    assert intent.stop == price - side * 6
    _, pending = manage(f, p, adjustment_pending=True)
    assert pending.action is st.Action.NONE
    _, tighter = manage(f, replace(p, confirmed_stop=intent.stop + side))
    assert tighter.action is st.Action.NONE
    with pytest.raises(ValueError):
        manage(f, updated)


def test_opposite_and_time_stop_and_clock_closeout():
    fs = features([100] * 99 + [100] * 13)
    p = position()
    for f in fs[99:111]:
        p, intent = manage(f, p)
        assert intent.action is not st.Action.EXIT
    p, intent = manage(fs[111], p)
    assert p.held_bars == 12 and intent.reason == "time-stop"
    assert intent.expires is None
    f = features([100] * 99 + [90])[-1]
    assert manage(f, position())[1].reason == "opposite-signal"
    p = position(closeout_at=100 * H)
    assert st.closeout(p, now=100 * H - 1, clock_seq=1, clock_tip=SCOPE,
                       exit_pending=False) is None
    exit_intent = st.closeout(p, now=100 * H, clock_seq=2, clock_tip=SCOPE,
                              exit_pending=False)
    assert exit_intent.action is st.Action.EXIT and exit_intent.reference is None
    assert st.closeout(p, now=100 * H, clock_seq=2, clock_tip=SCOPE,
                       exit_pending=True) is None


def test_no_risk_or_execution_imports_in_strategy():
    imports = [node.module for node in ast.walk(ast.parse(Path(st.__file__).read_text()))
               if isinstance(node, ast.ImportFrom)]
    assert set(imports) == {"collections", "dataclasses", "enum", "fractions", "math",
                            "grog.domain.ids"}


def test_explicit_epoch_anchor_requires_alignment_and_rewarm():
    calendar = (st.SessionWindow(0, 3 * H, 3 * H),
                st.SessionWindow(10 * H, 120 * H, 119 * H))
    stream = st.Features(SCOPE, calendar, start_at=11 * H)
    f = stream.push(bar(11))
    assert f.count == 1 and not f.ready
    with pytest.raises(ValueError):
        st.Features(SCOPE, calendar, start_at=11 * H + 1)
    with pytest.raises(ValueError):
        st.Features(SCOPE, calendar, start_at=4 * H)
    with pytest.raises(ValueError):
        st.Features(SCOPE, calendar).push(bar(11))


def test_late_fill_requires_immediate_timer_closeout():
    p = position(closeout_at=99 * H)
    intent = st.closeout(p, now=p.first_fill_ms, clock_seq=1,
                         clock_tip=SCOPE, exit_pending=False)
    assert intent.action is st.Action.EXIT
    with pytest.raises(ValueError):
        position(first_fill_ms="invalid")
