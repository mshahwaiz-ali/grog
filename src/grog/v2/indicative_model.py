"""Bounded biquote reference capture and isolated hypothetical liquidity projection.

REST schema: https://biquote.io/docs/. No network transport or order authority.
A separately authorized caller owns acquisition and retention. Projection is
not a QuoteEvent or MarketPolicy and cannot enter the OMS.
"""

import json
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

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
    exact_units,
)
from grog.v2.market_capture import SourceQuote, capture_sample, inspect_capture
from grog.v2.market_ingress import MAX_RAW, _sha
from grog.v2.market_review import MAX_SAMPLE_BYTES, _quote
from grog.v2.paired_operator import _directory, _read_record, _record_stream
from grog.v2.risk import _require

SCHEMA = "indicative-paper-model-v1"
REST_ENDPOINT = "https://biquote.io/api/XAUUSD?allowStale=false"
_MAPPING = "biquote-xauusd-rest-v1"
_EXPECTED_UNKNOWN = (
    "missing_source_availability",
    "missing_source_sequence",
    "unknown_depth",
)


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result, "duplicate biquote JSON field")
        result[key] = value
    return result


def _constant(value):
    raise ValueError("nonfinite biquote JSON number")


def _decode_tick(raw):
    _require(type(raw) is bytes and 1 <= len(raw) <= MAX_RAW, "biquote raw size")
    row = json.loads(
        raw.decode("utf-8"), parse_float=Decimal, parse_constant=_constant,
        object_pairs_hook=_unique_pairs,
    )
    _require(type(row) is dict and {
        "symbol", "source", "timestamp", "bid", "ask",
        "marketState", "stale", "quoteAgeSeconds",
    } <= row.keys(), "biquote tick schema")
    return row


def _utc_ms(value):
    _require(type(value) is str and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value,
    ) is not None, "biquote UTC timestamp")
    delta = datetime.fromisoformat(value).astimezone(UTC) - datetime(1970, 1, 1, tzinfo=UTC)
    result = (delta.days * 86400 + delta.seconds) * 1000
    _uint("biquote timestamp", result)
    return result


def _price(value, tick):
    _require(type(value) in (int, Decimal), "biquote numeric price")
    return exact_units(Decimal(value), tick)


@dataclass(frozen=True, slots=True)
class BiquoteReference:
    """Exact upstream/epoch and normalization grid, not broker contract terms."""

    upstream: str
    epoch: str
    price_tick: Decimal

    def __post_init__(self):
        _text("biquote upstream", self.upstream)
        _text("capture epoch", self.epoch)
        object.__setattr__(self, "price_tick", _decimal("normalization tick", self.price_tick))

    @property
    def stream(self):
        return SourceStream(
            "biquote-xauusd", _digest([_MAPPING, self.upstream, self.epoch]),
            StreamRole.REFERENCE,
        )

    @property
    def grid(self):
        return InstrumentGrid(
            InstrumentIdentity("BIQUOTE", "XAUUSD", "INDICATIVE"),
            _MAPPING, "USD", self.price_tick,
        )

    def map(self, raw: bytes) -> SourceQuote:
        """Preserve unknown facts; a snapshot key is not a provider event ID."""
        row = _decode_tick(raw)
        _require(row["symbol"] == "XAUUSD" and row["source"] == self.upstream,
                 "biquote source identity")
        _require(type(row["marketState"]) is str and type(row["stale"]) is bool,
                 "biquote market state")
        _uint("biquote quote age seconds", row["quoteAgeSeconds"])
        at = _utc_ms(row["timestamp"])
        bid = _price(row["bid"], self.price_tick)
        ask = _price(row["ask"], self.price_tick)
        _require(ask >= bid, "crossed biquote quote")
        flags = set()
        if row["marketState"] != "open":
            flags.add("provider-not-open")
        if row["stale"]:
            flags.add("provider-stale")
        return SourceQuote(
            "snapshot-" + _digest([self.upstream, at, bid, ask]),
            at, None, None, bid, ask, flags=frozenset(flags),
        )


def capture_biquote(
    plan_directory: Path, output: Path, *, expected_sha256: str,
    reference: BiquoteReference, frames, clock=None, monotonic_ms=None,
):
    """Use M4b1 raw-first custody, without offering acquisition transport."""
    _require(type(reference) is BiquoteReference, "biquote reference required")
    root = _directory(plan_directory)
    body, _ = _read_record(root / "capture-plan.json", expected_sha256, 65536)
    # Required schema-1 placeholder for unknown first source sequence.
    # Never emitted as a provider sequence or used as model sequence.
    _require(body["review"]["first_source_sequence"] == 0,
             "biquote unknown source sequence placeholder")
    return capture_sample(
        root, output, expected_sha256=expected_sha256,
        stream=reference.stream, grid=reference.grid, frames=frames,
        mapper=reference.map, clock=clock, monotonic_ms=monotonic_ms,
    )


@dataclass(frozen=True, slots=True)
class IndicativePlan:
    """Separate, predeclared hypothetical depth; not venue economics."""

    reference: BiquoteReference
    capture_plan_sha256: str
    depth_steps: int
    quantity_step: Decimal

    def __post_init__(self):
        _require(type(self.reference) is BiquoteReference, "biquote reference required")
        _sha(self.capture_plan_sha256)
        _require(self.capture_plan_sha256 != "0" * 64, "missing capture plan pin")
        _uint("hypothetical depth steps", self.depth_steps, 1)
        object.__setattr__(
            self, "quantity_step", _decimal("model quantity step", self.quantity_step),
        )

    @property
    def key(self):
        return _digest([
            SCHEMA, self.reference.stream.record(), self.reference.grid.record(),
            self.capture_plan_sha256, self.depth_steps, str(self.quantity_step),
        ])


@dataclass(frozen=True, slots=True)
class ModelObservation:
    """A modeled liquidity snapshot, deliberately not an executable QuoteEvent."""

    model_sequence: int
    original_event_id: str
    original_payload_sha256: str
    original_raw_sha256: str
    source_event_ms: int
    received_ms: int
    bid_ticks: int
    ask_ticks: int
    hypothetical_bid_steps: int
    hypothetical_ask_steps: int


@dataclass(frozen=True, slots=True)
class IndicativeSeries:
    """Finite independently pinned projection, not an order/admission capability."""

    plan_sha256: str
    capture_seal_sha256: str
    clock_mode: str
    observations: tuple[ModelObservation, ...]
    tip: str
    mode: str = "INDICATIVE_MODEL"
    qualified: bool = False
    external_entry_enabled: bool = False


def project_biquote(
    directory: Path, plan: IndicativePlan, *,
    expected_model_sha256: str, capture_seal_sha256: str,
) -> IndicativeSeries:
    """Regenerate mapping from sealed raw bytes before hypothetical projection.

    All capture checks remain mandatory except three explicitly unknown
    source facts. Refuse repeated source seconds rather than assume replenished
    liquidity. No actual market execution, economics or rights are certified.
    """
    _require(type(plan) is IndicativePlan and plan.key == expected_model_sha256,
             "indicative model pin mismatch")
    report = inspect_capture(
        directory, plan_sha256=plan.capture_plan_sha256,
        seal_sha256=capture_seal_sha256,
    )
    _require(report["role"] == StreamRole.REFERENCE and not report["qualified"],
             "indicative reference capture required")
    _require(report["faults"] == dict.fromkeys(_EXPECTED_UNKNOWN, report["rows"]),
             "indicative capture quality veto")
    root = _directory(directory)
    seal, _ = _read_record(root / "capture-seal.json", capture_seal_sha256, 65536)
    body, _ = _read_record(root / "capture-plan.json", plan.capture_plan_sha256, 65536)
    _require(body["review"]["first_source_sequence"] == 0,
             "biquote unknown source sequence placeholder")
    with _record_stream(root / "sample.jsonl", MAX_SAMPLE_BYTES) as (_, data):
        _require(sha256(data).hexdigest() == seal["sample_sha256"] == report["sample_sha256"],
                 "indicative sample digest mismatch")
    observations = []
    last_event_ms = None
    tip = _digest([SCHEMA, plan.key, capture_seal_sha256, report["capture_clock_mode"]])
    for index, line in enumerate(data.splitlines(keepends=True), 1):
        quote = _quote(line)
        raw = bytes.fromhex(json.loads(line)[1])
        facts = plan.reference.map(raw)
        _require(_decode_tick(raw)["quoteAgeSeconds"] * 1000 <= body["review"]["max_age_ms"],
                 "biquote provider age limit")
        stamp = quote.stamp
        expected = QuoteEvent(
            EventStamp(
                plan.reference.stream, facts.event_key, facts.event_ms,
                stamp.received_time_ms, index, sha256(raw).hexdigest(),
                facts.source_sequence, facts.available_ms,
            ),
            plan.reference.grid, facts.bid_ticks, facts.ask_ticks,
            facts.bid_size_steps, facts.ask_size_steps, facts.flags,
        )
        _require(quote == expected, "biquote original mapping mismatch")
        _require(last_event_ms is None or facts.event_ms > last_event_ms,
                 "ambiguous or repeated biquote source second")
        last_event_ms = facts.event_ms
        observation = ModelObservation(
            index, quote.event_id, quote.payload_hash, stamp.raw_sha256,
            facts.event_ms, stamp.received_time_ms, facts.bid_ticks, facts.ask_ticks,
            plan.depth_steps, plan.depth_steps,
        )
        observations.append(observation)
        tip = _digest([tip, asdict(observation)])
    _require(len(observations) == seal["rows"] == report["rows"],
             "indicative projection coverage")
    return IndicativeSeries(
        plan.key, capture_seal_sha256, report["capture_clock_mode"],
        tuple(observations), tip,
    )
