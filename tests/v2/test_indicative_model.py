"""Source-schema fixtures and isolated projection; no actual provider data or I/O."""

import json
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256

import pytest

from grog.v2.domain import QuoteEvent, StreamRole, _digest
from grog.v2.indicative_model import (
    BiquoteReference,
    IndicativePlan,
    capture_biquote,
    project_biquote,
)
from grog.v2.market_capture import PLAN_SCHEMA, capture_sample, inspect_capture
from grog.v2.market_ingress import Evidence, EvidenceClass, MarketPolicy
from grog.v2.market_review import EVIDENCE, SCHEMA
from grog.v2.paired_operator import _bytes

BASE = 1798800000000
REF = BiquoteReference("fixture.example", "test-epoch", Decimal(".001"))


def raw(second=0, **changes):
    row = dict(
        symbol="XAUUSD", source="fixture.example", timestamp=f"2027-01-01T10:40:{second:02d}Z",
        bid=4000.001, ask=4000.003, marketState="open", stale=False, quoteAgeSeconds=0,
        volume=99,
    )
    row.update(changes)
    return json.dumps(row).encode()


class Clock:
    def __init__(self):
        self.wall = BASE
        self.mono = 0

    def now_ms(self):
        return self.wall

    def elapsed_ms(self):
        return self.mono

    def frames(self, rows):
        for i, value in enumerate(rows):
            self.wall = BASE + i * 1000 + 100
            self.mono = i * 1000 + 100
            yield value


def setup(tmp_path):
    root = tmp_path / "plan"
    root.mkdir()
    pins = {}
    for name in EVIDENCE:
        data = f"TEST ONLY: {name}".encode()
        (root / (name + ".evidence")).write_bytes(data)
        pins[name] = sha256(data).hexdigest()
    body = dict(
        schema=PLAN_SCHEMA, clock_mode="INJECTED", max_rows=3, max_clock_drift_ms=2,
        review=dict(
            schema=SCHEMA, source_sha256=_digest(REF.stream.record()),
            grid_sha256=REF.grid.fingerprint, role="REFERENCE", first_source_sequence=0,
            start_ms=BASE, end_ms=BASE + 3000, min_rows=3, max_gap_ms=1200,
            max_age_ms=1500, max_spread_ticks=10, evidence=pins,
        ),
    )
    data = _bytes(body)
    (root / "capture-plan.json").write_bytes(data)
    plan = IndicativePlan(REF, sha256(data).hexdigest(), 2, Decimal(".01"))
    return root, tmp_path / "capture", plan


def capture(tmp_path, rows=None, *, mapper=None):
    root, output, plan = setup(tmp_path)
    clock = Clock()
    frames = clock.frames([raw(i) for i in range(3)] if rows is None else rows)
    kwargs = dict(expected_sha256=plan.capture_plan_sha256, frames=frames,
                  clock=clock, monotonic_ms=clock.elapsed_ms)
    if mapper is None:
        seal = capture_biquote(root, output, reference=REF, **kwargs)
    else:
        seal = capture_sample(root, output, stream=REF.stream, grid=REF.grid,
                              mapper=mapper, **kwargs)
    return output, plan, seal["seal_sha256"]


def project(output, plan, seal):
    return project_biquote(output, plan, expected_model_sha256=plan.key,
                           capture_seal_sha256=seal)


def test_reference_mapping_preserves_unknowns_and_exact_prices():
    quote = REF.map(raw())
    assert quote.event_ms == BASE
    assert (quote.bid_ticks, quote.ask_ticks) == (4000001, 4000003)
    assert quote.source_sequence is quote.available_ms is None
    assert quote.bid_size_steps is quote.ask_size_steps is None
    assert REF.stream.role is StreamRole.REFERENCE
    assert REF.grid.quantity_step is None
    assert REF.map(raw(volume=123)).event_key == quote.event_key
    assert REF.map(raw(stale=True, marketState="closed")).flags == {
        "provider-not-open", "provider-stale",
    }


@pytest.mark.parametrize("changes", [
    {"source": "other.example"}, {"symbol": "XAGUSD"}, {"bid": True},
    {"bid": "4000.001"}, {"bid": 4000.0001}, {"ask": 3999},
    {"timestamp": "2027-01-01T10:40:00"}, {"stale": 0},
    {"quoteAgeSeconds": -1}, {"quoteAgeSeconds": True},
])
def test_malformed_or_drifted_reference_refused(changes):
    with pytest.raises(ValueError):
        REF.map(raw(**changes))


def test_duplicate_keys_and_nonfinite_json_refused():
    with pytest.raises(ValueError, match="duplicate"):
        REF.map(raw().replace(b'"bid":', b'"bid": 4000, "bid":'))
    with pytest.raises(ValueError, match="nonfinite"):
        REF.map(raw(bid=float("nan")))


def test_model_projection_is_separate_deterministic_and_read_only(tmp_path):
    output, plan, seal = capture(tmp_path)
    before = {p.name: p.read_bytes() for p in output.iterdir()}
    review = inspect_capture(output, plan_sha256=plan.capture_plan_sha256,
                             seal_sha256=seal)
    assert not review["quality_pass"]
    result = project(output, plan, seal)
    assert result == project(output, plan, seal)
    assert result.mode == "INDICATIVE_MODEL" and result.clock_mode == "INJECTED"
    assert not result.qualified and not result.external_entry_enabled
    assert len(result.observations) == 3
    for i, row in enumerate(result.observations):
        assert row.model_sequence == i + 1
        assert row.source_event_ms == BASE + i * 1000
        assert row.received_ms == BASE + i * 1000 + 100
        assert row.original_raw_sha256 == sha256(raw(i)).hexdigest()
        assert row.hypothetical_bid_steps == row.hypothetical_ask_steps == 2
        assert not isinstance(row, QuoteEvent)
    assert {p.name: p.read_bytes() for p in output.iterdir()} == before
    assert result.tip != project(output, replace(plan, depth_steps=3), seal).tip
    with pytest.raises(ValueError, match="external observation"):
        MarketPolicy(
            REF.stream, REF.grid, Evidence(EvidenceClass.AUTHORIZED_MARKET_DATA, "a" * 64,
                                           "b" * 64), 0, 1000, 1000, 3,
        )


@pytest.mark.parametrize("rows", [
    [raw(0), raw(1, stale=True), raw(2)],
    [raw(0), raw(0), raw(2)],
    [raw(0), raw(1, ask=4000.001), raw(2)],
])
def test_capture_faults_are_not_excused_by_hypothetical_model(tmp_path, rows):
    output, plan, seal = capture(tmp_path, rows)
    with pytest.raises(ValueError, match="quality veto"):
        project(output, plan, seal)


def test_changed_price_same_second_is_not_new_liquidity(tmp_path):
    output, plan, seal = capture(tmp_path, [raw(0), raw(0, bid=4000.002), raw(2)])
    with pytest.raises(ValueError, match="repeated biquote source second"):
        project(output, plan, seal)


def test_provider_claimed_age_is_not_ignored(tmp_path):
    output, plan, seal = capture(tmp_path, [raw(0), raw(1, quoteAgeSeconds=10), raw(2)])
    with pytest.raises(ValueError, match="provider age limit"):
        project(output, plan, seal)


def test_projection_regenerates_original_source_mapping(tmp_path):
    def false_mapper(data):
        return replace(REF.map(data), bid_ticks=4000002)

    output, plan, seal = capture(tmp_path, mapper=false_mapper)
    with pytest.raises(ValueError, match="original mapping mismatch"):
        project(output, plan, seal)


def test_wrong_model_pin_or_mutated_capture_refused(tmp_path):
    output, plan, seal = capture(tmp_path)
    with pytest.raises(ValueError, match="model pin"):
        project_biquote(output, replace(plan, depth_steps=4),
                        expected_model_sha256=plan.key, capture_seal_sha256=seal)
    file = output / "sample.jsonl"
    file.write_bytes(file.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="sample digest"):
        project(output, plan, seal)
