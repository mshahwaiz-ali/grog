"""I3b2: strict offline projection of a sealed reference transcript.

First observed snapshot per source second, never new liquidity for every
same-second update. Every original update remains retained and is checked.
No live matching, provider freshness inference or execution qualification.
"""

from dataclasses import asdict, dataclass
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from grog.v2.biquote_stream import _inspect_stream, _plan
from grog.v2.domain import _decimal, _digest, _uint
from grog.v2.indicative_model import (
    BiquoteReference,
    IndicativeSeries,
    ModelObservation,
    _price,
    _utc_ms,
)
from grog.v2.market_ingress import MAX_DELIVERIES
from grog.v2.market_review import _pin
from grog.v2.risk import _require

SCHEMA = "biquote-stream-model-v1"


@dataclass(frozen=True, slots=True)
class StreamModelPlan:
    reference: BiquoteReference
    capture_plan_sha256: str
    depth_steps: int
    quantity_step: Decimal
    min_rows: int
    max_gap_ms: int
    max_spread_ticks: int

    def __post_init__(self):
        _require(type(self.reference) is BiquoteReference, "stream model reference")
        _pin(self.capture_plan_sha256)
        _uint("hypothetical depth steps", self.depth_steps, 1)
        _uint("stream model minimum rows", self.min_rows, 2)
        _uint("stream model maximum gap", self.max_gap_ms, 1)
        _uint("stream model maximum spread", self.max_spread_ticks, 1)
        _require(self.min_rows <= MAX_DELIVERIES, "stream model row capacity")
        object.__setattr__(
            self, "quantity_step", _decimal("model quantity step", self.quantity_step),
        )

    @property
    def key(self):
        return _digest([
            SCHEMA, self.reference.stream.record(), self.reference.grid.record(),
            self.capture_plan_sha256, self.depth_steps, str(self.quantity_step),
            self.min_rows, self.max_gap_ms, self.max_spread_ticks,
        ])


@dataclass(frozen=True, slots=True)
class StreamProjection:
    series: IndicativeSeries
    spec: dict
    first_mono: int
    last_mono: int
    min_offset: int
    max_offset: int
    observed_ticks: int

    @property
    def sampled_out(self):
        return self.observed_ticks - len(self.series.observations)


def stream_review(directory, plan):
    """Read original pinned source envelope and narrower model policy."""
    _require(type(plan) is StreamModelPlan, "stream model plan")
    body, _, reference, _ = _plan(directory, plan.capture_plan_sha256)
    _require(reference == plan.reference and plan.max_gap_ms <= body["silence_ms"],
             "stream model source or health bounds")
    return dict(
        start_ms=body["start_ms"], end_ms=body["end_ms"], evidence=body["evidence"],
        max_age_ms=body["max_age_ms"], max_gap_ms=plan.max_gap_ms,
        max_spread_ticks=plan.max_spread_ticks, min_rows=plan.min_rows,
    )


def project_stream(
    directory: Path, plan: StreamModelPlan, *,
    expected_model_sha256: str, capture_seal_sha256: str,
) -> StreamProjection:
    """Verify the entire original transcript before returning a model.

    Veto unknown freshness, stale/closed/aged/crossed/locked quotes, event
    regressions and coverage gaps, including on sampled-out updates.
    Local transcript identifiers are not provider event IDs.
    """
    _require(type(plan) is StreamModelPlan and expected_model_sha256 == plan.key,
             "stream model pin mismatch")
    spec = stream_review(directory, plan)
    _pin(capture_seal_sha256)
    observations = []
    first_mono = last_mono = low = high = last_event = None
    count = 0
    tip = _digest([SCHEMA, plan.key, capture_seal_sha256, "SYSTEM"])

    def consume(seq, part_index, raw, part, row, wall, mono):
        nonlocal first_mono, last_mono, low, high, last_event, count, tip
        at = _utc_ms(row["timestamp"])
        bid = _price(row["bid"], plan.reference.price_tick)
        ask = _price(row["ask"], plan.reference.price_tick)
        age = row.get("quoteAgeSeconds")
        _require(row.get("marketState") == "open" and row.get("stale") is False
                 and type(age) is int and 0 <= age * 1000 <= spec["max_age_ms"],
                 "stream model requires explicit fresh open quote")
        _require(spec["start_ms"] <= at <= wall < spec["end_ms"]
                 and wall - at <= spec["max_age_ms"], "stream model age or window")
        _require(0 < ask - bid <= plan.max_spread_ticks, "stream model spread")
        _require(last_event is None or at >= last_event, "stream model event regression")
        count += 1
        offset = wall - mono
        low = offset if low is None else min(low, offset)
        high = offset if high is None else max(high, offset)
        if last_event == at:
            return  # First received snapshot; never select using later price.
        last_event = at
        if observations:
            previous = observations[-1]
            _require(at - previous.source_event_ms <= plan.max_gap_ms
                     and wall - previous.received_ms <= plan.max_gap_ms,
                     "stream model observation gap")
        else:
            _require(at - spec["start_ms"] <= plan.max_gap_ms
                     and wall - spec["start_ms"] <= plan.max_gap_ms,
                     "stream model opening coverage")
            first_mono = mono
        _require(len(observations) < MAX_DELIVERIES, "stream model row capacity")
        last_mono = mono
        raw_hash = sha256(raw).hexdigest()
        observation = ModelObservation(
            len(observations) + 1,
            _digest([SCHEMA, capture_seal_sha256, seq, part_index, raw_hash]),
            sha256(part).hexdigest(), raw_hash, at, wall, bid, ask,
            plan.depth_steps, plan.depth_steps,
        )
        observations.append(observation)
        tip = _digest([tip, asdict(observation)])

    report = _inspect_stream(
        directory, expected_sha256=plan.capture_plan_sha256,
        seal_sha256=capture_seal_sha256, consume=consume,
    )
    _require(count == report["diagnostics"]["ticks"] and len(observations) >= plan.min_rows,
             "stream model observation coverage")
    _require(spec["end_ms"] - observations[-1].source_event_ms <= plan.max_gap_ms
             and spec["end_ms"] - observations[-1].received_ms <= plan.max_gap_ms,
             "stream model closing coverage")
    tip = _digest([tip, count, len(observations)])
    series = IndicativeSeries(plan.key, capture_seal_sha256, "SYSTEM", tuple(observations), tip)
    return StreamProjection(series, spec, first_mono, last_mono, low, high, count)
