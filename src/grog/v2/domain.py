"""Versioned instrument grids and immutable quote events; no trading authority."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, localcontext
from enum import StrEnum

from grog.domain.ids import canonical_json, is_valid_source_id, sha256_hex

SCHEMA_VERSION = 1
MAX_INT64 = (1 << 63) - 1


def _text(name: str, value: object) -> None:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 256
        or value != value.strip()
        or not value.isprintable()
    ):
        raise ValueError(f"invalid {name}")


def _uint(name: str, value: object, minimum: int = 0) -> None:
    if type(value) is not int or not minimum <= value <= MAX_INT64:
        raise ValueError(f"invalid {name}: expected integer in [{minimum}, {MAX_INT64}]")


def _decimal(name: str, value: Decimal, *, allow_zero: bool = False) -> Decimal:
    """Canonical finite Decimal, without context-dependent normalization or arithmetic."""
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
        raise ValueError(f"invalid {name}: expected nonnegative finite Decimal")
    if value.is_zero():
        if not allow_zero:
            raise ValueError(f"invalid {name}: zero")
        return Decimal(0)
    sign, digits, exponent = value.as_tuple()
    end = len(digits)
    while digits[end - 1] == 0:
        end -= 1
    exponent += len(digits) - end
    # Explicit storage/normalization bounds, not venue precision assumptions.
    if end > 38 or not -38 <= exponent <= 38:
        raise ValueError(f"invalid {name}: outside supported Decimal bounds")
    return Decimal((sign, digits[:end], exponent))


def _wire_decimal(value: Decimal) -> str:
    """Preserve default schema-1 spelling regardless of the caller’s exponent setting."""
    with localcontext(capitals=1):
        return str(value)


def exact_units(value: Decimal, step: Decimal, *, allow_zero: bool = False) -> int:
    """Return exact signed-int64-compatible units; never round an off-grid value."""
    value = _decimal("value", value, allow_zero=allow_zero)
    step = _decimal("step", step)
    numerator, denominator = value.as_integer_ratio()
    step_numerator, step_denominator = step.as_integer_ratio()
    units, remainder = divmod(numerator * step_denominator, denominator * step_numerator)
    if remainder:
        raise ValueError("value is not aligned to step")
    _uint("units", units, 0 if allow_zero else 1)
    return units


def _digest(value: object) -> str:
    return sha256_hex(canonical_json(value).encode("ascii"))


@dataclass(frozen=True, slots=True)
class InstrumentIdentity:
    """Exact contract identity. Missing broker/server remains unknown, not authorized."""

    venue: str
    symbol: str
    contract_id: str
    broker: str | None = None
    server: str | None = None

    def __post_init__(self) -> None:
        for name in ("venue", "symbol", "contract_id", "broker", "server"):
            value = getattr(self, name)
            if value is None and name in ("broker", "server"):
                continue
            _text(name, value)

    def record(self) -> dict[str, str | None]:
        return {
            "venue": self.venue,
            "symbol": self.symbol,
            "contract_id": self.contract_id,
            "broker": self.broker,
            "server": self.server,
        }


@dataclass(frozen=True, slots=True)
class InstrumentGrid:
    """Known normalization metadata only; not a qualified executable contract."""

    identity: InstrumentIdentity
    version: str
    price_currency: str
    price_tick: Decimal
    quantity_step: Decimal | None = None
    expiry_ms: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.identity, InstrumentIdentity):
            raise ValueError("invalid instrument identity")
        _text("metadata version", self.version)
        _text("price currency", self.price_currency)
        object.__setattr__(self, "price_tick", _decimal("price tick", self.price_tick))
        if self.quantity_step is not None:
            object.__setattr__(
                self, "quantity_step", _decimal("quantity step", self.quantity_step)
            )
        if self.expiry_ms is not None:
            _uint("expiry_ms", self.expiry_ms)

    def record(self) -> dict[str, object]:
        return {
            "identity": self.identity.record(),
            "version": self.version,
            "price_currency": self.price_currency,
            "price_tick": _wire_decimal(self.price_tick),
            "quantity_step": (
                None if self.quantity_step is None else _wire_decimal(self.quantity_step)
            ),
            "expiry_ms": self.expiry_ms,
        }

    @property
    def fingerprint(self) -> str:
        return _digest({"schema_version": SCHEMA_VERSION, "grid": self.record()})


class StreamRole(StrEnum):
    REFERENCE = "REFERENCE"
    EXECUTION = "EXECUTION"
    SYNTHETIC = "SYNTHETIC"
    MODELED = "MODELED"


@dataclass(frozen=True, slots=True)
class SourceStream:
    """Stable feed identity; stream_id changes only for a documented identity reset."""

    source_id: str
    stream_id: str
    role: StreamRole

    def __post_init__(self) -> None:
        if not is_valid_source_id(self.source_id):
            raise ValueError("invalid source_id")
        _text("stream_id", self.stream_id)
        if not isinstance(self.role, StreamRole):
            raise ValueError("invalid stream role")

    def record(self) -> dict[str, str]:
        return {"source_id": self.source_id, "stream_id": self.stream_id, "role": self.role.value}


@dataclass(frozen=True, slots=True)
class EventStamp:
    """Separate source facts from local arrival; all wall times are UTC epoch ms."""

    stream: SourceStream
    source_event_key: str
    event_time_ms: int
    received_time_ms: int
    arrival_sequence: int
    raw_sha256: str
    source_sequence: int | None = None
    source_available_ms: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.stream, SourceStream):
            raise ValueError("invalid source stream")
        _text("source_event_key", self.source_event_key)
        _uint("event_time_ms", self.event_time_ms)
        _uint("received_time_ms", self.received_time_ms)
        _uint("arrival_sequence", self.arrival_sequence, 1)
        if not isinstance(self.raw_sha256, str) or not re.fullmatch(
            "[0-9a-f]{64}", self.raw_sha256
        ):
            raise ValueError("invalid raw payload SHA-256")
        for name in ("source_sequence", "source_available_ms"):
            value = getattr(self, name)
            if value is not None:
                _uint(name, value)

    @property
    def available_at_ms(self) -> int:
        return max(self.received_time_ms, self.source_available_ms or 0)

    @property
    def clock_conflict(self) -> bool:
        # Preserve the contradictory clocks for audit; never repair them silently.
        return self.event_time_ms > self.received_time_ms or (
            self.source_available_ms is not None
            and not self.event_time_ms <= self.source_available_ms <= self.received_time_ms
        )

    def source_record(self) -> dict[str, object]:
        return {
            "stream": self.stream.record(),
            "source_event_key": self.source_event_key,
            "source_sequence": self.source_sequence,
            "event_time_ms": self.event_time_ms,
            "source_available_ms": self.source_available_ms,
            "raw_sha256": self.raw_sha256,
        }


@dataclass(frozen=True, slots=True)
class QuoteEvent:
    """Exact bid/ask ticks and optional displayed sizes; zero size is not missing size."""

    stamp: EventStamp
    grid: InstrumentGrid
    bid_ticks: int
    ask_ticks: int
    bid_size_steps: int | None = None
    ask_size_steps: int | None = None
    source_flags: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if not isinstance(self.stamp, EventStamp) or not isinstance(self.grid, InstrumentGrid):
            raise ValueError("invalid quote envelope")
        _uint("bid_ticks", self.bid_ticks, 1)
        _uint("ask_ticks", self.ask_ticks, 1)
        if self.ask_ticks < self.bid_ticks:
            raise ValueError("crossed quote")
        for name in ("bid_size_steps", "ask_size_steps"):
            value = getattr(self, name)
            if value is not None:
                if self.grid.quantity_step is None:
                    raise ValueError("size without known quantity step")
                _uint(name, value)
        if not isinstance(self.source_flags, frozenset):
            raise ValueError("source_flags must be a frozenset")
        for flag in self.source_flags:
            _text("source flag", flag)

    @property
    def event_id(self) -> str:
        # Stable across local redelivery and metadata corrections; conflicts remain detectable.
        return _digest({
            "schema_version": SCHEMA_VERSION,
            "kind": "quote",
            "stream": self.stamp.stream.record(),
            "instrument": self.grid.identity.record(),
            "source_event_key": self.stamp.source_event_key,
        })

    def source_record(self) -> dict[str, object]:
        return {
            "schema_version": SCHEMA_VERSION,
            "kind": "quote",
            "event_id": self.event_id,
            "stamp": self.stamp.source_record(),
            "grid": self.grid.record(),
            "bid_ticks": self.bid_ticks,
            "ask_ticks": self.ask_ticks,
            "bid_size_steps": self.bid_size_steps,
            "ask_size_steps": self.ask_size_steps,
            "source_flags": sorted(self.source_flags),
        }

    @property
    def payload_hash(self) -> str:
        """Hash immutable source facts, excluding local arrival time/sequence."""
        return _digest(self.source_record())

    def canonical_record(self) -> str:
        return canonical_json({
            **self.source_record(),
            "received_time_ms": self.stamp.received_time_ms,
            "arrival_sequence": self.stamp.arrival_sequence,
            "available_at_ms": self.stamp.available_at_ms,
        })


@dataclass(frozen=True, slots=True)
class ArrivalCursor:
    """Pure contiguous local log cursor; does not pretend to be durable deduplication."""

    last_sequence: int = 0

    def __post_init__(self) -> None:
        _uint("last_sequence", self.last_sequence)

    def advance(self, stamp: EventStamp) -> ArrivalCursor:
        if not isinstance(stamp, EventStamp) or stamp.arrival_sequence != self.last_sequence + 1:
            raise ValueError("noncontiguous local arrival sequence")
        return ArrivalCursor(stamp.arrival_sequence)
