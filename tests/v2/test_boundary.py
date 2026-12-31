import json
from dataclasses import replace
from decimal import Decimal, localcontext
from hashlib import sha256

import pytest

from grog.domain.ids import canonical_json
from grog.v2.boundary import Contract, Manifest, Session, decode_quote
from grog.v2.domain import (
    EventStamp,
    InstrumentGrid,
    InstrumentIdentity,
    QuoteEvent,
    SourceStream,
    StreamRole,
)

RAW = b"synthetic vector 1"
STREAM = SourceStream("fixture", "epoch", StreamRole.SYNTHETIC)
GRID = InstrumentGrid(
    InstrumentIdentity("SIM", "X", "C1", "fake", "local"),
    "1",
    "USD",
    Decimal("1E+1"),
    Decimal(".1"),
    10000000,
)
Q = QuoteEvent(EventStamp(STREAM, "1", 100, 105, 1, sha256(RAW).hexdigest(), 1, 101), GRID, 10, 11)
C = Contract(
    GRID,
    "A",
    "PKR",
    "USD",
    Decimal("100"),
    1,
    10,
    1,
    100,
    0,
    9000000,
    0,
    "fees",
    "tax",
    "margin",
    "daily",
    "limits",
    "capabilities",
    "calendar",
    (Session(0, 8000000),),
)
M = Manifest(STREAM, C, "adapter1", 10, sha256(RAW).hexdigest())


def test_roundtrip():
    assert decode_quote(Q.canonical_record(), RAW, Q.payload_hash) == Q
    M.check(Q)
    assert M.fingerprint != replace(M, contract=replace(C, fees="revision")).fingerprint


@pytest.mark.parametrize(
    "edit",
    [
        lambda d: d.update(schema_version=True),
        lambda d: d.update(schema_version=2),
        lambda d: d.update(kind="trade"),
        lambda d: d.update(extra=1),
        lambda d: d.pop("bid_size_steps"),
        lambda d: d.update(available_at_ms=100),
        lambda d: d.update(event_id="0" * 64),
        lambda d: d.update(ask_ticks=12),
        lambda d: d.update(source_flags=["A", "A"]),
        lambda d: d.update(source_flags=[{}]),
        lambda d: d["grid"].update(price_tick=10),
        lambda d: d["grid"].update(price_tick="xyz"),
        lambda d: d["grid"]["identity"].update(other=None),
        lambda d: d["stamp"].update(source_sequence=True),
        lambda d: d["stamp"]["stream"].update(role="UNKNOWN"),
    ],
)
def test_tamper(edit):
    d = json.loads(Q.canonical_record())
    edit(d)
    with pytest.raises(ValueError):
        decode_quote(canonical_json(d), RAW, Q.payload_hash)


@pytest.mark.parametrize(
    "record",
    ['{"a":0,"a":1}', "NaN", "[" * 2000, "{}", Q.canonical_record() + " ", "x" * 70000, None],
)
def test_malformed(record):
    with pytest.raises(ValueError):
        decode_quote(record, RAW, Q.payload_hash)


def test_lineage():
    with pytest.raises(ValueError):
        decode_quote(Q.canonical_record(), RAW + b"!", Q.payload_hash)
    with pytest.raises(ValueError):
        decode_quote(Q.canonical_record(), RAW, "0" * 64)


@pytest.mark.parametrize(
    "changes",
    [
        dict(account=""),
        dict(multiplier=Decimal("NaN")),
        dict(min_steps=0),
        dict(max_steps=True),
        dict(min_ticks=101),
        dict(sessions=()),
        dict(sessions=(Session(1, 10), Session(9, 12))),
        dict(valid_until=10000001),
        dict(grid=replace(GRID, quantity_step=None)),
        dict(grid=replace(GRID, identity=replace(GRID.identity, server=None))),
    ],
)
def test_invalid_contract(changes):
    with pytest.raises(ValueError):
        replace(C, **changes)


@pytest.mark.parametrize(
    "changes",
    [
        dict(source_available_ms=None),
        dict(source_available_ms=99),
        dict(event_time_ms=106),
        dict(received_time_ms=111),
        dict(source_sequence=None),
        dict(stream=replace(STREAM, role=StreamRole.EXECUTION)),
    ],
)
def test_clocks(changes):
    with pytest.raises(ValueError):
        M.check(replace(Q, stamp=replace(Q.stamp, **changes)))


def test_session_and_metadata():
    for contract in (
        replace(C, sessions=(Session(0, 105),)),
        replace(C, known_at=101),
        replace(C, grid=replace(GRID, version="v2")),
    ):
        with pytest.raises(ValueError):
            replace(M, contract=contract).check(Q)
    with pytest.raises(ValueError):
        M.check(replace(Q, ask_ticks=10))


def test_context():
    record = Q.canonical_record()
    with localcontext() as ctx:
        ctx.capitals = 0
        ctx.prec = 1
        assert Q.canonical_record() == record
        assert decode_quote(record, RAW, Q.payload_hash) == Q


@pytest.mark.parametrize(
    "change",
    [
        dict(base="PKR"),
        dict(counter="EUR"),
        dict(rate=Decimal("0")),
        dict(rate=Decimal("Infinity")),
        dict(observed_ms=107),
        dict(available_ms=106),
        dict(observed_ms=80),
    ],
)
def test_fx(change):
    from grog.v2.boundary import FxFix

    with pytest.raises(ValueError):
        replace(FxFix("USD", "PKR", Decimal("282"), 100, 101, "fix1"), **change).ratio(C, 105, 10)


def test_exact_fx():
    from grog.v2.boundary import FxFix

    with localcontext() as ctx:
        ctx.prec = 1
        assert FxFix("USD", "PKR", Decimal("282.125"), 100, 101, "fix1").ratio(C, 105, 5) == (
            2257,
            8,
        )


def test_calendar_scheduled_break_and_exact_expiration():
    calendar = replace(C, sessions=(Session(0, 106), Session(206, 300)))
    manifest = replace(M, contract=calendar)
    for time, ok in [
        (100, True),
        (101, False),
        (106, False),
        (200, False),
        (206, True),
        (295, False),
        (300, False),
    ]:
        event = replace(
            Q,
            stamp=replace(
                Q.stamp, event_time_ms=time, source_available_ms=time + 1, received_time_ms=time + 5
            ),
        )
        if ok:
            manifest.check(event)
        else:
            with pytest.raises(ValueError):
                manifest.check(event)


def test_grid_exponent_roundtrip_property():
    for power in range(-38, 39):
        tick = Decimal((0, (1, 2, 3), power))
        event = replace(Q, grid=replace(GRID, price_tick=tick))
        data = event.canonical_record()
        payload = event.payload_hash
        with localcontext(prec=1, capitals=0):
            assert decode_quote(data, RAW, payload) == event
            assert event.payload_hash == payload


def test_decimal_spelling_invariant_against_original_candidate():
    with localcontext(capitals=1):
        assert GRID.record()["price_tick"] == "1E+1"
        assert GRID.record()["quantity_step"] == "0.1"
        assert sha256(canonical_json(Q.source_record()).encode()).hexdigest() == Q.payload_hash


@pytest.mark.parametrize(
    "changes",
    [
        dict(stream=replace(STREAM, role=StreamRole.REFERENCE)),
        dict(max_age_ms=True),
        dict(adapter_version=""),
        dict(input_sha256="0" * 63),
        dict(input_sha256="A" * 64),
    ],
)
def test_manifest_rejects_unsupported_input(changes):
    with pytest.raises(ValueError):
        replace(M, **changes)
