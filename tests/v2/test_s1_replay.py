"""Frozen S1 quote projection, original trace, and common timing boundary."""

from dataclasses import replace
from decimal import Decimal, localcontext
from hashlib import sha256

import pytest

from grog.domain.enums import GapKind, Timeframe
from grog.domain.ids import canonical_json
from grog.domain.models import DataHealthPolicy, MarketClosure
from grog.signals.engine import SignalPolicy
from grog.signals.pipeline import S1ResearchPipeline
from grog.strategies.s1_pullback import record_to_dict
from grog.v2 import research as r
from grog.v2.boundary import Contract, Manifest, Session
from grog.v2.domain import (
    EventStamp,
    InstrumentGrid,
    InstrumentIdentity,
    QuoteEvent,
    SourceStream,
    StreamRole,
    exact_units,
)
from grog.v2.evaluation import Friction, Stress
from grog.v2.research_input import calendar_pin, contract_pin, scope_pin
from grog.v2.s1_replay import _FrozenS1, _legacy_quote, _price, open_s1_replay, strategy_pin
from grog.v2.strategy import HOUR, SessionWindow
from quote_stream import T10, stress_stream

H = HOUR
DELAY = 60_000
AGE = 120_000
STREAM = SourceStream("syn-1", "frozen-s1", StreamRole.SYNTHETIC)
GRID = InstrumentGrid(InstrumentIdentity("SIM", "XAUUSD", "gold-fixture", "fake", "local"),
                      "1", "USD", Decimal(".01"), Decimal("1"), 100_000 * H + T10)
RAW = b"synthetic frozen S1 fixture"
RAW_HASH = sha256(RAW).hexdigest()
FRICTION = Friction(Stress.BASE, 1, AGE, 0, 1, 1)


def tick(n, at, *, received=None, source_seq=None, grid=GRID, key=None, bid=400_000,
         ask=400_020):
    stamp = EventStamp(STREAM, key or f"test#{n}", at, at if received is None else received,
                       n, RAW_HASH, n if source_seq is None else source_seq, at)
    return QuoteEvent(stamp, grid, bid, ask)


def source_for(sessions, *, data=b"", grid=GRID, age=AGE):
    contract = Contract(
        grid, "A", "USD", "USD", Decimal(1), 1, 10, 1, 1_000_000,
        0, grid.expiry_ms, 0, "fee", "tax", "margin", "daily", "limits", "caps",
        "calendar", tuple(Session(s.start, s.end) for s in sessions),
    )
    return Manifest(STREAM, contract, "s1-fixture", age, sha256(data).hexdigest())


def wire(q):
    return (canonical_json([q.canonical_record(), RAW.hex(), q.payload_hash]) + "\n").encode()


def registered(tmp_path, events, *, sessions, window, strategy=None, execution=None,
               event_calendar=None):
    data = b"".join(map(wire, events))
    source = source_for(sessions, data=data)
    if execution:
        source = replace(source, contract=execution[0].book.contract)
    root = tmp_path / "development"
    root.mkdir()
    (root / source.input_sha256).write_bytes(data)
    pins = dict.fromkeys(r.PIN_NAMES, "a" * 64)
    pins.update(calendar=calendar_pin(source, sessions, event_calendar=event_calendar),
                contract=contract_pin(source),
                strategy=strategy if strategy is not None else strategy_pin(DELAY))
    if execution:
        pins.update(policy=execution[0].key, simulator=execution[1])
    part = r.Partition(window, source.input_sha256)
    fold = r.Fold(part, r.Partition(r.Window(window.end + H, window.end + 2 * H), "1" * 64))
    holdout = r.Partition(r.Window(window.end + 3 * H, window.end + 4 * H), "2" * 64)
    m = r.Manifest("b" * 64, "s1", r.Phase.TRAIN, 0, part.digest, r.Evidence.SYNTHETIC,
                   "c" * 40, tuple((name, pins[name]) for name in r.PIN_NAMES), 4201)
    plan = r.Plan("d" * 64, scope_pin(source), pins["calendar"], H, (fold,), holdout,
                  (pins["strategy"],), (m.profile,), pins["strategy"])
    m = replace(m, plan=plan.key)
    registry = r.Registry.create(tmp_path / "registry.grogresearch", plan)
    tip = registry.begin(m, expected_tip=plan.key)
    return registry, m.key, dict(expected_tip=tip, root=root, max_bytes=len(data) + 1,
                                 source=source, sessions=sessions,
                                 first_postclose_delay_ms=DELAY,
                                 **({"event_calendar": event_calendar}
                                    if event_calendar is not None else {}))


def test_price_conversion_is_exact_under_hostile_decimal_context():
    step = Decimal("0.00000000000000000000000000123456789")
    ticks = 9_223_372_036_854_775_807
    expected = Decimal((0, tuple(map(int, str(ticks * 123456789))), -35))
    # The expected exponent is taken from the original literal, not multiplied in Decimal.
    assert step.as_tuple().exponent == -35
    with localcontext(prec=3):
        assert _price(ticks, step).as_tuple() == expected.as_tuple()
    q = replace(tick(7, T10, received=T10 + 2), bid_size_steps=0, ask_size_steps=None)
    with localcontext(prec=3):
        legacy = _legacy_quote(q)
    assert legacy.bid == Decimal("4000.00") and legacy.ask == Decimal("4000.20")
    assert legacy.ingest_order == 7 and legacy.source_event_key == q.stamp.source_event_key
    assert (legacy.provider_time_ms, legacy.received_time_ms) == (T10, T10 + 2)


def test_strategy_pin_rejects_unset_or_invalid_delay():
    assert strategy_pin(DELAY) == strategy_pin(DELAY)
    assert strategy_pin(DELAY) != strategy_pin(DELAY + 1)
    for invalid in (None, 0, -1, True, 1.5):
        with pytest.raises(ValueError):
            strategy_pin(invalid)


def test_verified_replay_preserves_duplicates_depth_and_open_bar(tmp_path):
    sessions = (SessionWindow(T10, T10 + 3 * H, T10 + 3 * H - 1),)
    window = r.Window(T10, T10 + 3 * H)
    q = replace(tick(1, T10), bid_size_steps=None, ask_size_steps=0)
    duplicate = replace(q, stamp=replace(q.stamp, arrival_sequence=2, received_time_ms=T10 + 1))
    same_time = replace(tick(3, T10, received=T10 + 1, source_seq=2, bid=400_010),
                        bid_size_steps=7, ask_size_steps=None)
    accepted = [q, same_time, tick(4, T10 + H, source_seq=3),
                tick(5, T10 + 2 * H, source_seq=4)]
    args = registered(tmp_path, [q, duplicate, *accepted[1:]], sessions=sessions, window=window)
    registry, attempt, options = args
    with open_s1_replay(registry, attempt, **options) as (epoch, steps):
        actual = tuple(steps)
        assert tuple(s.observation for s in actual) == tuple(accepted)
        assert [s.legacy.quote.ingest_order for s in actual] == [1, 3, 4, 5]
        assert all(not s.ready for s in actual)
        bars = [bar for s in actual for bar in s.legacy.bar_events
                if getattr(bar, "timeframe", None) is Timeframe.H1
                and hasattr(bar, "open_bid")]
        assert len(bars) == len(epoch.bars) == 2
        assert epoch.unfinalized_start == T10 + 2 * H
        assert bars[0].close_bid == Decimal("4000.10")
    assert tuple(steps) == ()
    with open_s1_replay(registry, attempt, **options) as (_, again):
        assert tuple(again) == actual
    with open_s1_replay(registry, attempt, **options) as (_, early):
        next(early)
    assert tuple(early) == ()
    with pytest.raises(ValueError, match="active frozen S1 attempt"):
        with open_s1_replay(registry, attempt,
                            **(options | {"first_postclose_delay_ms": DELAY + 1})):
            pytest.fail("unregistered comparator delay")


def test_calendar_is_explicit_and_incompatible_anchors_rejected():
    sessions = (SessionWindow(T10, T10 + H, T10 + H - 1),
                SessionWindow(T10 + 2 * H, T10 + 3 * H, T10 + 3 * H - 1))
    window = r.Window(T10, T10 + 3 * H)
    source = source_for(sessions)
    adapter = _FrozenS1(source, "a" * 64, window, sessions, DELAY)
    assert adapter._pipe.policy.health.market_closures == (MarketClosure(T10 + H, T10 + 2 * H),)
    adapter.step(tick(1, T10))
    result = adapter.step(tick(2, T10 + 2 * H))
    gaps = [x for x in result.legacy.bar_events
            if getattr(x, "kind", None) is not None and x.timeframe is Timeframe.H1]
    assert len(gaps) == 1 and gaps[0].kind is GapKind.MARKET_CLOSED
    with pytest.raises(ValueError, match="aligned partition"):
        _FrozenS1(source, "a" * 64, r.Window(T10 + 1, window.end), sessions, DELAY)
    bad = (SessionWindow(T10 + 1, T10 + H + 1, T10 + H),)
    with pytest.raises(ValueError, match="aligned sessions"):
        _FrozenS1(source_for(bad), "a" * 64, window, bad, DELAY)
    wrong_grid = replace(GRID, identity=replace(GRID.identity, symbol="OTHER"))
    with pytest.raises(ValueError, match="XAUUSD identity"):
        _FrozenS1(source_for(sessions, grid=wrong_grid), "a" * 64, window, sessions, DELAY)


def test_prefix_and_fail_closed_on_bad_sequence():
    sessions = (SessionWindow(T10, T10 + 3 * H, T10 + 3 * H - 1),)
    window = r.Window(T10, T10 + 3 * H)
    a = _FrozenS1(source_for(sessions), "a" * 64, window, sessions, DELAY)
    b = _FrozenS1(source_for(sessions, data=b"different future bytes"),
                  "a" * 64, window, sessions, DELAY)
    for q in (tick(1, T10), tick(2, T10 + H)):
        assert a.step(q) == b.step(q)
    b.step(tick(3, T10 + 2 * H))
    with pytest.raises(ValueError, match="sequence regression"):
        a.step(tick(2, T10 + H))
    with pytest.raises(ValueError, match="failed S1 comparator"):
        a.step(tick(3, T10 + 2 * H))


def test_original_full_multitimeframe_trace_and_m5_expiry():
    """Independent original pipeline on the existing 11-day positive READY fixture."""
    stream = stress_stream()
    end = T10 + 11 * 24 * H
    sessions = (SessionWindow(T10, end, end - 1),)
    window = r.Window(T10, end)
    adapter = _FrozenS1(source_for(sessions), "a" * 64, window, sessions, DELAY)
    direct = S1ResearchPipeline(STREAM.source_id, SignalPolicy(
        health=DataHealthPolicy(max_quote_age_ms=AGE, max_first_postclose_delay_ms=DELAY),
        price_step=Decimal(".01")))
    ready = []
    for old in stream.quotes:
        quote = tick(old.ingest_order, old.provider_time_ms, received=old.received_time_ms,
                     key=old.source_event_key, bid=exact_units(old.bid, GRID.price_tick),
                     ask=exact_units(old.ask, GRID.price_tick))
        expected = direct.on_quote(old)
        actual = adapter.step(quote)
        assert record_to_dict(actual.legacy) == record_to_dict(expected)
        unblocked = {sid for sid in direct.signals.live_signal_ids()
                     if not direct.signals.status[sid].blocked
                     and old.received_time_ms < min(direct.signals.signals[sid].expiry_ms, end - 1)}
        assert {x.signal.signal_id for x in actual.unblocked} == unblocked
        for proposal in actual.ready:
            assert direct.aggregator.history.count(Timeframe.H1) >= 250
            sig = direct.signals.signals[proposal.signal.signal_id]
            assert record_to_dict(proposal.signal) == record_to_dict(sig)
            assert sig.expiry_ms == (old.provider_time_ms // 300_000 + 1) * 300_000
            assert sig.first_ready_ms == old.received_time_ms
            assert proposal.observation == quote and proposal.tip == actual.tip
            assert not proposal.timing_eligible(FRICTION, quote)
            ready.append(proposal)
    assert ready and len(ready) == len(direct.signals.signals)
    assert record_to_dict(adapter._pipe.detector.events) == record_to_dict(direct.detector.events)
    assert record_to_dict(adapter._pipe.signals.events) == record_to_dict(direct.signals.events)
    # Positive and negative timing controls from an actually emitted READY record.
    proposal = next(p for p in ready if p.signal.expiry_ms > p.signal.first_ready_ms + 2)
    at = proposal.signal.first_ready_ms
    seq = proposal.observation.stamp.arrival_sequence + 1
    assert not proposal.timing_eligible(FRICTION, tick(seq, at + 1))
    assert not proposal.timing_eligible(FRICTION, tick(seq, at + 2, source_seq=seq - 1))
    assert proposal.timing_eligible(FRICTION, tick(seq, at + 2))
    assert not proposal.timing_eligible(FRICTION, tick(seq, proposal.signal.expiry_ms))
    assert not proposal.timing_eligible(FRICTION, tick(seq, at + 2, received=at + 2 + AGE + 1))
    assert not replace(proposal, cutoff_ms=at + 2).timing_eligible(FRICTION, tick(seq, at + 2))
    assert not replace(proposal, cutoff_ms=at).timing_eligible(FRICTION, tick(seq, at + 2))
    other = replace(tick(seq, at + 2), stamp=replace(tick(seq, at + 2).stamp,
                    stream=replace(STREAM, stream_id="other")))
    assert not proposal.timing_eligible(FRICTION, other)


def test_later_eligible_then_block_and_expire_original_ready():
    end = T10 + 11 * 24 * H
    sessions = (SessionWindow(T10, end, end - 1),)
    adapter = _FrozenS1(source_for(sessions), "a" * 64, r.Window(T10, end), sessions, DELAY)
    for old in stress_stream().quotes:
        q = tick(old.ingest_order, old.provider_time_ms, received=old.received_time_ms,
                 key=old.source_event_key, bid=exact_units(old.bid, GRID.price_tick),
                 ask=exact_units(old.ask, GRID.price_tick))
        step = adapter.step(q)
        if step.ready and step.ready[0].signal.expiry_ms > old.received_time_ms + 10:
            break
    else:
        pytest.fail("missing frozen READY")
    ready = step.ready[0]
    sig = ready.signal
    assert not step.candidates(FRICTION)

    def later(offset, at, shift=0):
        observation = tick(q.stamp.arrival_sequence + offset, at,
                           bid=q.bid_ticks + shift, ask=q.ask_ticks + shift)
        return adapter.step(replace(observation, bid_size_steps=2, ask_size_steps=2))

    at = sig.first_ready_ms
    assert not later(1, at + 1).candidates(FRICTION)
    eligible = later(2, at + 2)
    assert ready in eligible.candidates(FRICTION)
    assert not eligible.candidates(replace(FRICTION, depth_num=0))
    assert not eligible.candidates(replace(FRICTION, residual_ticks=10000))
    shift = 10000 if sig.side.value == "BUY" else -10000
    assert ready not in later(3, at + 3, shift).unblocked
    assert ready in later(4, at + 4).candidates(FRICTION)
    assert ready not in later(5, sig.expiry_ms).unblocked
