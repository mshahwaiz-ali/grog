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


def test_registered_first_s1_cycle_from_verified_input(tmp_path, vector):
    from test_s1_replay import registered

    from grog.v2.boundary import Session
    from grog.v2.cycle_history import archive_cycle, genesis
    from grog.v2.cycle_statement import reconcile_archive
    from grog.v2.ledger import create_empty
    from grog.v2.trial_entry import open_first, simulator_pin

    _, policy, profile, ready, later = vector
    trigger = ready.observation
    events = []
    for old in stress_stream().quotes:
        q = tick(old.ingest_order, old.provider_time_ms, received=old.received_time_ms,
                 key=old.source_event_key, bid=exact_units(old.bid, GRID.price_tick),
                 ask=exact_units(old.ask, GRID.price_tick))
        events.append(replace(q, bid_size_steps=2, ask_size_steps=2))
        if q.stamp == trigger.stamp:
            break
    assert events[-1] == trigger
    events.extend(step.observation for step in later[:2])
    price = profile.s1.target + (100 if profile.s1.side == "BUY" else -100)
    tp = tick(profile.trigger_seq + 3, profile.s1.ready_ms + 3, bid=price, ask=price + 1)
    events.append(replace(tp, bid_size_steps=2, ask_size_steps=2))
    end = (tp.stamp.event_time_ms // H + 1) * H
    sessions = (SessionWindow(T10, end, end - 1),)
    contract = replace(policy.book.contract, sessions=(Session(T10, end),))
    policy = replace(policy, book=replace(policy.book, contract=contract))
    pin = simulator_pin(FRICTION, True, checked=True, s1=True)
    registry, attempt, args = registered(tmp_path, events, sessions=sessions,
                                         window=Window(T10, end), execution=(policy, pin))
    ledger = tmp_path / "opening.grogledger"
    create_empty(ledger, policy.book)
    gate = Gate.create(tmp_path / "fixture.grogrisk", policy)
    s = replace(S, scope=policy.book.scope, observed=trigger.stamp.received_time_ms,
                quote_observed=trigger.stamp.event_time_ms, bid=trigger.bid_ticks,
                ask=trigger.ask_ticks, liquidity=2)
    with open_first(registry, attempt, **args, gate=gate, ledger=ledger, snapshot=s,
                    strategy=None, checked=True, friction=FRICTION, short_allowed=True) as (
        life, steps,
    ):
        assert [abs(steps.match().position) for _ in steps] == [0, 2, 0]
        assert steps.exhausted
        marks = steps.verified_marks()
        h = archive_cycle(life, steps.statement.proof, expected_tip=genesis(policy))
        result = reconcile_archive(gate, expected_tip=h.tip)
        assert len(result.trips) == 1 and marks["last"] == str(result.cash)
        assert h.facts[-1].ticks == profile.s1.target


def test_repeat_profile_rejects_short_and_corrupt_rows(tmp_path, vector):
    import sqlite3

    from grog.domain.enums import Side
    from grog.v2.execution_profile import ExecutionProfile, bind_profile, read_profile

    _, policy, profile, ready, _ = vector
    sell = replace(profile.s1, side="SELL", target=profile.s1.stop, stop=profile.s1.target)
    repeat = (ready.strategy, ready.scope, False, ready.signal.signal_id)
    with pytest.raises(ValueError, match="S1 repeat configuration"):
        ExecutionProfile(profile.friction, profile.window, sell.trigger, sell, repeat)
    with pytest.raises(ValueError, match="short disabled"):
        freeze_order(replace(ready, signal=replace(ready.signal, side=Side.SELL)),
                     FRICTION, short_allowed=False)
    stored = ExecutionProfile(profile.friction, profile.window, profile.trigger_seq, profile.s1,
                              (ready.strategy, ready.scope, True, ready.signal.signal_id))
    gate = Gate.create(tmp_path / "orders.grogrisk", policy)
    bind_profile(gate, stored)
    with sqlite3.connect(gate.path) as db:
        db.execute("UPDATE execution_profile SET body='{}'")
    with gate._transaction() as db, pytest.raises(ValueError, match="execution profile mismatch"):
        read_profile(db)
    other = Gate.create(tmp_path / "ambiguous.grogrisk", policy)
    bind_profile(other, stored)
    with sqlite3.connect(other.path) as db:
        db.execute("CREATE TABLE cycle_bindings(token TEXT PRIMARY KEY,prior_tip TEXT,"
                   "manifest TEXT,quote_body TEXT,seen_body TEXT)")
        db.execute("INSERT INTO intents VALUES('t1','{}','{}',1)")
        db.execute("INSERT INTO intents VALUES('t2','{}','{}',1)")
    with other._transaction() as db, pytest.raises(ValueError, match="ambiguous S1 cycle"):
        read_profile(db)


def test_first_only_pin_rejects_repeated_s1(tmp_path, vector):
    from test_s1_replay import registered

    from grog.v2.boundary import Session
    from grog.v2.ledger import create_empty
    from grog.v2.trial_entry import open_first, simulator_pin

    _, policy, _, ready, _ = vector
    end = T10 + 11 * 24 * H
    sessions = (SessionWindow(T10, end, end - 1),)
    contract = replace(policy.book.contract, sessions=(Session(T10, end),))
    policy = replace(policy, book=replace(policy.book, contract=contract))
    q = replace(ready.observation, bid_size_steps=2, ask_size_steps=2)
    pin = simulator_pin(FRICTION, True, checked=True, s1=True)
    with pytest.raises(ValueError, match="repeat mode"):
        simulator_pin(FRICTION, True, checked=True, repeat=True)
    registry, attempt, args = registered(tmp_path, [q], sessions=sessions,
                                         window=Window(T10, end), execution=(policy, pin))
    ledger = tmp_path / "opening.grogledger"
    create_empty(ledger, policy.book)
    gate = Gate.create(tmp_path / "fixture.grogrisk", policy)
    s = replace(S, scope=policy.book.scope, observed=q.stamp.received_time_ms,
                quote_observed=q.stamp.event_time_ms, bid=q.bid_ticks, ask=q.ask_ticks,
                liquidity=2)
    with pytest.raises(ValueError, match="trial pins"):
        with open_first(registry, attempt, **args, gate=gate, ledger=ledger, snapshot=s,
                        strategy=None, checked=True, repeat=True, friction=FRICTION,
                        short_allowed=True):
            pass
    assert gate.status().attempts == 0


def test_repeat_s1_from_registered_stream(tmp_path, vector):
    from test_s1_replay import registered

    from grog.v2.boundary import Session
    from grog.v2.cycle_history import archive_cycle, genesis
    from grog.v2.cycle_statement import reconcile_archive
    from grog.v2.execution_profile import base_profile, read_profile
    from grog.v2.ledger import create_empty
    from grog.v2.trial_entry import open_first, simulator_pin

    _, policy, _, ready, _ = vector
    events = []
    for old in stress_stream(days=15).quotes:
        q = tick(old.ingest_order, old.provider_time_ms, received=old.received_time_ms,
                 key=old.source_event_key, bid=exact_units(old.bid, GRID.price_tick),
                 ask=exact_units(old.ask, GRID.price_tick))
        events.append(replace(q, bid_size_steps=2, ask_size_steps=2))
        if old.ingest_order == 15586:
            break
    now = q.stamp.received_time_ms
    for i, bid, ask in ((1, q.bid_ticks, q.ask_ticks), (2, q.bid_ticks, q.ask_ticks),
                        (3, 412500, 412501)):
        events.append(replace(tick(15586 + i, now + i, bid=bid, ask=ask),
                              bid_size_steps=2, ask_size_steps=2))
    end = (now // H + 1) * H
    sessions = (SessionWindow(T10, end, end - 1),)
    contract = replace(policy.book.contract, sessions=(Session(T10, end),))
    policy = replace(policy, book=replace(policy.book, contract=contract))
    pin = simulator_pin(FRICTION, True, checked=True, s1=True, repeat=True)
    assert pin != simulator_pin(FRICTION, True, checked=True, s1=True)
    registry, attempt, args = registered(tmp_path, events, sessions=sessions,
                                         window=Window(T10, end), execution=(policy, pin))
    ledger = tmp_path / "opening.grogledger"
    create_empty(ledger, policy.book)
    gate = Gate.create(tmp_path / "fixture.grogrisk", policy)

    def account(q, revision, cash):
        return replace(S, scope=policy.book.scope, observed=q.stamp.received_time_ms,
                       quote_observed=q.stamp.event_time_ms, bid=q.bid_ticks,
                       ask=q.ask_ticks, liquidity=2, revision=revision,
                       equity=cash, available_margin=cash)

    s = account(ready.observation, 1, 10000000)
    with open_first(registry, attempt, **args, gate=gate, ledger=ledger, snapshot=s,
                    strategy=None, checked=True, repeat=True, friction=FRICTION,
                    short_allowed=True) as (life, steps):
        tip = genesis(policy)
        positions = []
        for step in steps:
            if step.comparator.ready:
                proof = steps.statement.proof
                assert not proof.position
                snapshot = account(step.observation, 2, int(proof.cash * 100))
                life, history = steps.rotate(proof, snapshot, archive_tip=tip)
                tip = history.tip
                with gate._transaction() as db:
                    assert base_profile(db).trigger_seq == 15301
                    assert read_profile(db).trigger_seq == 15586
            else:
                positions.append(steps.match().position)
        assert positions[-3:] == [0, 2, 0]
        marks = steps.verified_marks()
        h = archive_cycle(life, steps.statement.proof, expected_tip=tip)
        result = reconcile_archive(gate, expected_tip=h.tip)
        assert len(h.cycles) == 2 and marks["last"] == str(result.cash)
        assert h.facts[-1].ticks == 412480
