"""B1.1: independent exact-unit, identity, immutable quote and arrival vectors."""

from __future__ import annotations

import hashlib
import json
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal, localcontext

import pytest

from grog.v2.domain import (
    MAX_INT64,
    ArrivalCursor,
    EventStamp,
    InstrumentGrid,
    InstrumentIdentity,
    QuoteEvent,
    SourceStream,
    StreamRole,
    exact_units,
)


def quote() -> QuoteEvent:
    grid = InstrumentGrid(
        InstrumentIdentity("fixture-venue", "GOLD", "contract-1"),
        "fixture-v1", "USD", Decimal("0.0100"), Decimal("0.1"),
    )
    stamp = EventStamp(
        SourceStream("fixture", "epoch-1", StreamRole.SYNTHETIC),
        "event-1", 1000, 1003, 1, "a" * 64, 7, 1001,
    )
    return QuoteEvent(stamp, grid, 250001, 250003, 0, None, frozenset({"B", "A"}))


@pytest.mark.parametrize(("value", "step", "expected"), [
    ("2500.01", "0.01", 250001), ("1.25", "0.25", 5),
    ("0.000000000000000001", "0.000000000000000001", 1),
    ("9223372036854775807", "1", MAX_INT64),
    ("0", "0.1", 0),
])
def test_exact_units_ignore_decimal_context(value: str, step: str, expected: int) -> None:
    with localcontext() as context:
        context.prec = 2
        assert exact_units(Decimal(value), Decimal(step), allow_zero=True) == expected


@pytest.mark.parametrize(("value", "step"), [
    (Decimal("1.001"), Decimal("0.01")), (Decimal("0"), Decimal("1")),
    (Decimal("-1"), Decimal("1")), (Decimal("NaN"), Decimal("1")),
    (Decimal("Infinity"), Decimal("1")), (Decimal("1"), Decimal("0")),
    (Decimal("1"), Decimal("NaN")), (Decimal("1"), Decimal("-1")),
    (1.0, Decimal("1")), (True, Decimal("1")),
    (Decimal("9223372036854775808"), Decimal("1")),
    (Decimal("1e999999"), Decimal("1")), (Decimal("1"), Decimal("1e-999999")),
])
def test_invalid_units_fail_closed(value: Decimal, step: Decimal) -> None:
    with pytest.raises(ValueError):
        exact_units(value, step)


def test_instrument_grid_hash_is_exact_and_versioned() -> None:
    grid = quote().grid
    with localcontext() as context:
        context.prec = 1
        assert replace(grid, price_tick=Decimal("0.01")).fingerprint == grid.fingerprint
    assert replace(grid, version="v2").fingerprint != grid.fingerprint
    assert replace(grid, identity=replace(grid.identity, contract_id="contract-2")).fingerprint != (
        grid.fingerprint
    )
    assert grid.record()["price_tick"] == "0.01"
    with pytest.raises(FrozenInstanceError):
        grid.version = "changed"
    with pytest.raises(ValueError):
        replace(grid.identity, contract_id="")
    with pytest.raises(ValueError):
        replace(grid, quantity_step=Decimal("0"))


def test_quote_canonical_record_and_identity() -> None:
    q = quote()
    record = json.loads(q.canonical_record())
    assert record["schema_version"] == 1 and record["kind"] == "quote"
    assert record["source_flags"] == ["A", "B"]
    assert record["bid_size_steps"] == 0 and record["ask_size_steps"] is None
    assert record["available_at_ms"] == 1003
    expected_id = (
        '{"instrument":{"broker":null,"contract_id":"contract-1","server":null,'
        '"symbol":"GOLD","venue":"fixture-venue"},"kind":"quote","schema_version":1,'
        '"source_event_key":"event-1","stream":{"role":"SYNTHETIC",'
        '"source_id":"fixture","stream_id":"epoch-1"}}'
    )
    assert q.event_id == hashlib.sha256(expected_id.encode("ascii")).hexdigest()
    assert q.payload_hash == hashlib.sha256(
        json.dumps(q.source_record(), sort_keys=True, separators=(",", ":")).encode("ascii")
    ).hexdigest()
    assert not q.stamp.clock_conflict
    with pytest.raises(FrozenInstanceError):
        q.bid_ticks = 1
    assert replace(q, ask_ticks=q.bid_ticks).ask_ticks == q.bid_ticks


def test_redelivery_conflict_and_distinct_same_time_events() -> None:
    q = quote()
    repeated = replace(q, stamp=replace(q.stamp, arrival_sequence=2, received_time_ms=1009))
    assert repeated.event_id == q.event_id and repeated.payload_hash == q.payload_hash
    assert repeated.canonical_record() != q.canonical_record()
    assert replace(q, ask_ticks=q.ask_ticks + 1).payload_hash != q.payload_hash
    assert replace(q, grid=replace(q.grid, version="v2")).event_id == q.event_id
    assert replace(q, grid=replace(q.grid, version="v2")).payload_hash != q.payload_hash
    distinct = replace(q, stamp=replace(q.stamp, source_event_key="event-2"))
    assert distinct.event_id != q.event_id and distinct.stamp.event_time_ms == q.stamp.event_time_ms
    for stream in (
        replace(q.stamp.stream, stream_id="epoch-2"),
        replace(q.stamp.stream, role=StreamRole.REFERENCE),
    ):
        assert replace(q, stamp=replace(q.stamp, stream=stream)).event_id != q.event_id
    other = replace(q.grid.identity, broker="fixture-broker", server="fixture-server")
    assert replace(q, grid=replace(q.grid, identity=other)).event_id != q.event_id


@pytest.mark.parametrize("changes", [
    {"bid_ticks": 0}, {"bid_ticks": True}, {"ask_ticks": 250000},
    {"ask_ticks": MAX_INT64 + 1}, {"bid_size_steps": -1},
    {"ask_size_steps": 1.0}, {"source_flags": {"A"}},
    {"source_flags": frozenset({"\n"})},
])
def test_invalid_quote(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        replace(quote(), **changes)


@pytest.mark.parametrize("changes", [
    {"source_event_key": ""}, {"raw_sha256": "bad"}, {"event_time_ms": True},
    {"received_time_ms": -1}, {"source_sequence": -1}, {"arrival_sequence": 0},
    {"source_available_ms": MAX_INT64 + 1},
])
def test_invalid_stamp(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        replace(quote().stamp, **changes)


def test_unknown_size_grid_and_stream_inputs() -> None:
    q = quote()
    grid = replace(q.grid, quantity_step=None)
    with pytest.raises(ValueError):
        replace(q, grid=grid)
    assert replace(q, grid=grid, bid_size_steps=None).bid_size_steps is None
    with pytest.raises(ValueError):
        replace(q.stamp.stream, source_id="../escape")
    with pytest.raises(ValueError):
        replace(q.stamp.stream, role="EXECUTION")


def test_arrival_order_never_sorts_by_provider_time() -> None:
    stamp = quote().stamp
    cursor = ArrivalCursor().advance(stamp)
    late = replace(stamp, arrival_sequence=2, event_time_ms=999, source_sequence=6)
    assert cursor.advance(late) == ArrivalCursor(2)
    assert cursor.last_sequence == 1
    for seq in (1, 3):
        with pytest.raises(ValueError):
            cursor.advance(replace(stamp, arrival_sequence=seq))
    assert ArrivalCursor(1).advance(late) == ArrivalCursor(2)


def test_clock_faults_remain_visible() -> None:
    stamp = quote().stamp
    assert replace(stamp, source_available_ms=None).available_at_ms == 1003
    for bad in (
        replace(stamp, event_time_ms=1004),
        replace(stamp, source_available_ms=999),
        replace(stamp, source_available_ms=1004),
    ):
        assert bad.clock_conflict
    assert replace(stamp, source_available_ms=1004).available_at_ms == 1004
