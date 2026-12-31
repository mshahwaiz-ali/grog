"""Offline schema-1 records and synthetic research eligibility. No execution authority."""

import json
from bisect import bisect_right
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from operator import attrgetter

from grog.domain.ids import sha256_hex
from grog.v2.domain import (
    EventStamp,
    InstrumentGrid,
    InstrumentIdentity,
    QuoteEvent,
    SourceStream,
    StreamRole,
    _decimal,
    _digest,
    _text,
    _uint,
    _wire_decimal,
)


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate field")
    return result


def _number(value):
    if type(value) is not str or len(value) > 80 or not value.isascii():
        raise ValueError("invalid decimal encoding")
    return Decimal(value)


def decode_quote(record: str, raw: bytes, expected_payload: str) -> QuoteEvent:
    """Require canonical storage, original source bytes and a separately pinned source hash."""
    if type(record) is not str or len(record) > 65536 or type(raw) is not bytes or not raw:
        raise ValueError("invalid envelope")
    try:
        row = json.loads(record, object_pairs_hook=_unique)
        if type(row) is not dict or row.pop("schema_version") != 1 or row.pop("kind") != "quote":
            raise ValueError("unsupported schema")
        row.pop("available_at_ms")
        row.pop("event_id")
        grid = row.pop("grid")
        grid["identity"] = InstrumentIdentity(**grid["identity"])
        grid["price_tick"] = _number(grid["price_tick"])
        if grid["quantity_step"] is not None:
            grid["quantity_step"] = _number(grid["quantity_step"])
        stamp = row.pop("stamp")
        stream = stamp["stream"]
        stream["role"] = StreamRole(stream["role"])
        stamp["stream"] = SourceStream(**stream)
        stamp["received_time_ms"] = row.pop("received_time_ms")
        stamp["arrival_sequence"] = row.pop("arrival_sequence")
        row["source_flags"] = frozenset(row["source_flags"])
        event = QuoteEvent(EventStamp(**stamp), InstrumentGrid(**grid), **row)
    except (
        KeyError,
        TypeError,
        AttributeError,
        InvalidOperation,
        RecursionError,
        ValueError,
    ) as exc:
        raise ValueError("invalid quote record") from exc
    if (
        event.canonical_record() != record
        or event.payload_hash != expected_payload
        or sha256_hex(raw) != event.stamp.raw_sha256
    ):
        raise ValueError("quote integrity mismatch")
    return event


@dataclass(frozen=True, slots=True)
class Session:
    start: int
    end: int

    def __post_init__(self):
        _uint("start", self.start)
        _uint("end", self.end, self.start + 1)


@dataclass(frozen=True, slots=True)
class Contract:
    """One immutable synthetic specification. Policy fields identify versioned rules only."""

    grid: InstrumentGrid
    account: str
    account_currency: str
    settlement_currency: str
    multiplier: Decimal
    min_steps: int
    max_steps: int
    min_ticks: int
    max_ticks: int
    valid_from: int
    valid_until: int
    known_at: int
    fees: str
    tax: str
    margin: str
    settlement: str
    limits: str
    capabilities: str
    calendar: str
    sessions: tuple[Session, ...]

    def __post_init__(self):
        g = self.grid
        if (
            not isinstance(g, InstrumentGrid)
            or g.quantity_step is None
            or g.expiry_ms is None
            or not g.identity.server
            or not g.identity.broker
        ):
            raise ValueError("incomplete contract")
        for field in (
            "account",
            "account_currency",
            "settlement_currency",
            "fees",
            "tax",
            "margin",
            "settlement",
            "limits",
            "capabilities",
            "calendar",
        ):
            _text(field, getattr(self, field))
        object.__setattr__(self, "multiplier", _decimal("multiplier", self.multiplier))
        _uint("min_steps", self.min_steps, 1)
        _uint("max_steps", self.max_steps, self.min_steps)
        _uint("min_ticks", self.min_ticks, 1)
        _uint("max_ticks", self.max_ticks, self.min_ticks)
        _uint("valid_from", self.valid_from)
        _uint("known_at", self.known_at)
        _uint("valid_until", self.valid_until, max(self.valid_from, self.known_at) + 1)
        if self.valid_until > g.expiry_ms or type(self.sessions) is not tuple or not self.sessions:
            raise ValueError("invalid coverage")
        last = self.valid_from
        for session in self.sessions:
            if (
                not isinstance(session, Session)
                or session.start < last
                or session.end > self.valid_until
            ):
                raise ValueError("invalid session")
            last = session.end

    def session_index(self, timestamp: int) -> int:
        _uint("timestamp", timestamp)
        index = bisect_right(self.sessions, timestamp, key=attrgetter("start")) - 1
        if index < 0 or timestamp >= self.sessions[index].end:
            return -1
        return index


@dataclass(frozen=True, slots=True)
class Manifest:
    stream: SourceStream
    contract: Contract
    adapter_version: str
    max_age_ms: int
    input_sha256: str

    def __post_init__(self):
        if (
            not isinstance(self.stream, SourceStream)
            or self.stream.role is not StreamRole.SYNTHETIC
            or not isinstance(self.contract, Contract)
        ):
            raise ValueError("synthetic only")
        _text("adapter", self.adapter_version)
        _uint("max_age_ms", self.max_age_ms)
        if (
            type(self.input_sha256) is not str
            or len(self.input_sha256) != 64
            or set(self.input_sha256) - set("0123456789abcdef")
        ):
            raise ValueError("invalid input digest")

    @property
    def fingerprint(self) -> str:
        data = asdict(self)
        data["contract"]["grid"] = self.contract.grid.record()
        data["contract"]["multiplier"] = _wire_decimal(self.contract.multiplier)
        return _digest({"schema": 1, "manifest": data})

    def check(self, event: QuoteEvent) -> None:
        c = self.contract
        s = event.stamp
        if event.grid != c.grid or s.stream != self.stream or s.source_sequence is None:
            raise ValueError("metadata mismatch")
        if (
            s.source_available_ms is None
            or s.clock_conflict
            or s.received_time_ms - s.event_time_ms > self.max_age_ms
        ):
            raise ValueError("untrusted time")
        index = c.session_index(s.event_time_ms)
        if s.event_time_ms < c.known_at or index < 0 or s.received_time_ms >= c.sessions[index].end:
            raise ValueError("outside known session")
        if (
            not c.min_ticks <= event.bid_ticks < event.ask_ticks <= c.max_ticks
            or event.source_flags
        ):
            raise ValueError("unsupported market state")


@dataclass(frozen=True, slots=True)
class FxFix:
    """Dated account units per settlement unit, without implicit inversion or rounding."""

    base: str
    counter: str
    rate: Decimal
    observed_ms: int
    available_ms: int
    version: str

    def __post_init__(self):
        for field in ("base", "counter", "version"):
            _text(field, getattr(self, field))
        object.__setattr__(self, "rate", _decimal("rate", self.rate))
        _uint("observation", self.observed_ms)
        _uint("availability", self.available_ms, self.observed_ms)

    def ratio(self, contract: Contract, as_of: int, max_age_ms: int) -> tuple[int, int]:
        _uint("valuation", as_of, self.available_ms)
        _uint("age", max_age_ms)
        if (
            (self.base, self.counter) != (contract.settlement_currency, contract.account_currency)
            or self.base == self.counter
            or as_of - self.observed_ms > max_age_ms
            or not max(contract.valid_from, contract.known_at) <= as_of < contract.valid_until
        ):
            raise ValueError("ineligible FX fix")
        return self.rate.as_integer_ratio()
