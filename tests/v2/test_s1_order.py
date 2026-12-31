"""Frozen positive multi-timeframe signal through the synthetic order boundary."""

from dataclasses import replace
from decimal import Decimal

import pytest
from test_risk import S
from test_s1_replay import (
    AGE,
    DELAY,
    FRICTION,
    GRID,
    T10,
    H,
    source_for,
    stress_stream,
    tick,
)

from grog.v2.accounting import Book
from grog.v2.domain import exact_units
from grog.v2.execution_profile import ExecutionProfile, bind_profile
from grog.v2.lifecycle import Action, Lifecycle, Report
from grog.v2.research import Window
from grog.v2.risk import Gate, Policy
from grog.v2.s1_order import freeze_order
from grog.v2.s1_replay import _FrozenS1
from grog.v2.strategy import SessionWindow


@pytest.fixture(scope="module")
def vector():
    end = T10 + 11 * 24 * H
    sessions = (SessionWindow(T10, end, end - 1),)
    window = Window(T10, end)
    source = source_for(sessions)
    c = replace(source.contract, settlement="variation-v1", fees="aggregate-half-up-v1",
                tax="zero-v1", margin="fixed-v1")
    source = replace(source, contract=c)
    adapter = _FrozenS1(source, "a" * 64, window, sessions, DELAY)
    for old in stress_stream().quotes:
        q = tick(old.ingest_order, old.provider_time_ms, received=old.received_time_ms,
                 key=old.source_event_key, bid=exact_units(old.bid, GRID.price_tick),
                 ask=exact_units(old.ask, GRID.price_tick))
        q = replace(q, bid_size_steps=2, ask_size_steps=2)
        step = adapter.step(q)
        if step.ready and step.ready[0].signal.expiry_ms > old.received_time_ms + 10:
            break
    else:
        pytest.fail("no READY in frozen stream")
    ready = step.ready[0]
    bracket = freeze_order(ready, FRICTION, short_allowed=True)
    book = Book(c, "s1", Decimal(100000), Decimal(".01"), Decimal(25), AGE)
    policy = Policy(book, AGE, 10, 400, 0, 500)
    seq = q.stamp.arrival_sequence
    events = []
    for n in range(1, 4):
        later = tick(seq + n, bracket.ready_ms + n, bid=q.bid_ticks, ask=q.ask_ticks)
        events.append(adapter.step(replace(later, bid_size_steps=2, ask_size_steps=2)))
    profile = ExecutionProfile(FRICTION, window, seq, bracket)
    return source, policy, profile, ready, events


def submit(tmp_path, vector):
    source, policy, profile, ready, _ = vector
    gate = Gate.create(tmp_path / "orders.grogrisk", policy)
    bind_profile(gate, profile)
    q = ready.observation
    now = profile.s1.ready_ms
    order = profile.s1.request(policy, 2)
    s = replace(S, scope=policy.book.scope, observed=now, quote_observed=q.stamp.event_time_ms,
                bid=q.bid_ticks, ask=q.ask_ticks, liquidity=2)
    token = gate.reserve(order, s, now)
    gate.dispatch(token, order, s, now)
    life = Lifecycle(gate, token)
    life.apply(Report(token, 1, now + 1, Action.ACK))
    return life


def test_actual_ready_uses_later_depth_and_caps_tp2(tmp_path, vector):
    source, _, profile, ready, events = vector
    life = submit(tmp_path, vector)
    first, second, _ = events
    assert not life.quote(source, first.observation, comparator=first).position
    v = life.quote(source, second.observation, comparator=second)
    assert abs(v.position) == 2 and v.stop == exact_units(ready.signal.sl0, GRID.price_tick)
    assert profile.s1.expiry == ready.signal.expiry_ms
    target = exact_units(ready.signal.tp2, GRID.price_tick)
    price = target + 100 if v.position > 0 else target - 100
    for offset, size in enumerate((0, 1, 2), 3):
        q = tick(profile.trigger_seq + offset, profile.s1.ready_ms + offset,
                 bid=price, ask=price + 1)
        v = life.quote(source, replace(q, bid_size_steps=size, ask_size_steps=size))
        assert abs(v.position) == 5 - offset
    assert v.cash * 100 == 10000000 + 2 * abs(target - profile.s1.entry) - 800


def test_missing_overlay_cancels_and_cannot_reactivate(tmp_path, vector):
    source, _, _, _, events = vector
    life = submit(tmp_path, vector)
    first, second, _ = events
    assert life.quote(source, first.observation).phase == "CANCEL_PENDING"
    v = life.quote(source, second.observation, comparator=second)
    assert not v.position and v.pending == 2


def test_mutated_plan_cannot_reserve(tmp_path, vector):
    _, policy, profile, ready, _ = vector
    q = ready.observation
    gate = Gate.create(tmp_path / "orders.grogrisk", policy)
    bind_profile(gate, profile)
    now = profile.s1.ready_ms
    order = replace(profile.s1.request(policy, 2), expiry=profile.s1.expiry - 1)
    s = replace(S, scope=policy.book.scope, observed=now, quote_observed=q.stamp.event_time_ms,
                bid=q.bid_ticks, ask=q.ask_ticks, liquidity=2)
    with pytest.raises(ValueError, match="S1 request"):
        gate.reserve(order, s, now)
    assert not gate.status().attempts


def test_trigger_depth_and_later_signal_identity(tmp_path, vector):
    source, policy, profile, ready, events = vector
    first, second, _ = events
    assert profile.s1.eligibility(second, second.observation, FRICTION) == (True, True)
    altered = replace(profile.s1, target=profile.s1.target + 1)
    assert altered.eligibility(second, second.observation, FRICTION) == (False, False)
    q = ready.observation
    snapshot = replace(S, scope=policy.book.scope, observed=profile.s1.ready_ms,
                       quote_observed=q.stamp.event_time_ms, bid=q.bid_ticks,
                       ask=q.ask_ticks, liquidity=3)
    with pytest.raises(ValueError, match="S1 request"):
        profile.check_request(policy, profile.s1.request(policy, 2), snapshot, profile.s1.ready_ms)
    life = submit(tmp_path, vector)
    life.quote(source, first.observation, comparator=first)
    v = life.quote(source, second.observation, comparator=second)
    with pytest.raises(ValueError, match="frozen S1 stop"):
        life.apply(Report(life.token, 3, v.at, Action.REPLACE_REQUEST,
                          stop=v.stop + (1 if v.position > 0 else -1)))
    assert life.gate.status().halted and life.view().stop == v.stop
