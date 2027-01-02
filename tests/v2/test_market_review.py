"""M4a sample review: test envelopes only, never provider or licensing evidence."""

from dataclasses import replace
from decimal import Decimal
from hashlib import sha256

import pytest

from grog.v2 import market_review
from grog.v2.domain import (
    EventStamp,
    InstrumentGrid,
    InstrumentIdentity,
    QuoteEvent,
    SourceStream,
    StreamRole,
    _digest,
)
from grog.v2.market_ingress import Evidence, EvidenceClass, MarketPolicy
from grog.v2.market_review import EVIDENCE, SCHEMA, assess_sample
from grog.v2.paired_operator import _bytes


def fixture_rows(role=StreamRole.EXECUTION):
    stream = SourceStream("test-provider", "sample", role)
    grid = InstrumentGrid(
        InstrumentIdentity("test", "GOLD", "test-contract"), "1", "USD",
        Decimal(".1"), Decimal(1),
    )
    rows = []
    for i in range(3):
        raw = f"test row {i}".encode()
        stamp = EventStamp(stream, str(i), 100 + i * 10, 101 + i * 10, i + 1,
                           sha256(raw).hexdigest(), 10 + i, 100 + i * 10)
        rows.append((QuoteEvent(stamp, grid, 100, 101, 2, 2), raw))
    return rows


def setup(path, rows=None, **changes):
    rows = rows if rows is not None else fixture_rows()
    data = b"".join(_bytes([q.canonical_record(), raw.hex(), q.payload_hash]) for q, raw in rows)
    (path / "sample.jsonl").write_bytes(data)
    pins = {}
    for name in EVIDENCE:
        raw = f"TEST ONLY: {name}".encode()
        (path / (name + ".evidence")).write_bytes(raw)
        pins[name] = sha256(raw).hexdigest()
    q = rows[0][0]
    body = dict(schema=SCHEMA, sample_sha256=sha256(data).hexdigest(),
                source_sha256=_digest(q.stamp.stream.record()), grid_sha256=q.grid.fingerprint,
                role=q.stamp.stream.role.value, first_source_sequence=10, start_ms=100,
                end_ms=130, min_rows=3, max_gap_ms=12, max_age_ms=5,
                max_spread_ticks=3, evidence=pins)
    body.update(changes)
    return write_manifest(path, body), body


def write_manifest(path, body):
    raw = _bytes(body)
    (path / "review.json").write_bytes(raw)
    return sha256(raw).hexdigest()


def test_clean_sample_never_grants_runtime_permission(tmp_path):
    sample = tmp_path / "sample"
    sample.mkdir()
    pin, body = setup(sample)
    before = {p.name: p.read_bytes() for p in sample.iterdir()}
    report = assess_sample(sample, expected_sha256=pin)
    assert report["quality_pass"] and report["rows"] == report["unique_events"] == 3
    assert report["max_internal_gap_ms"] == 10 and report["max_observed_age_ms"] == 1
    assert report["max_spread_ticks"] == 1 and not report["faults"]
    assert report["evidence_files_verified"] == list(EVIDENCE)
    assert not report["qualified"] and not report["rights_verified"]
    assert not report["mapping_verified"] and not report["external_entry_enabled"]
    assert {p.name: p.read_bytes() for p in sample.iterdir()} == before
    q, _ = fixture_rows()[0]
    with pytest.raises(ValueError, match="external observation admission"):
        MarketPolicy(q.stamp.stream, q.grid,
                     Evidence(EvidenceClass.AUTHORIZED_MARKET_DATA,
                              body["evidence"]["provenance"], body["evidence"]["rights"]),
                     10, 5, 12, 3)


def test_reference_role_is_not_relabelled(tmp_path):
    pin, _ = setup(tmp_path, fixture_rows(StreamRole.REFERENCE))
    report = assess_sample(tmp_path, expected_sha256=pin)
    assert report["quality_pass"] and report["role"] == "REFERENCE"
    assert any("reference-only" in reason for reason in report["blockers"])


def test_missing_or_changed_evidence(tmp_path):
    pin, body = setup(tmp_path)
    with pytest.raises(ValueError, match="record digest mismatch"):
        assess_sample(tmp_path, expected_sha256="f" * 64)
    (tmp_path / "mapping.evidence").write_bytes(b"changed")
    with pytest.raises(ValueError, match="evidence digest mismatch"):
        assess_sample(tmp_path, expected_sha256=pin)
    body["evidence"]["mapping"] = None
    report = assess_sample(tmp_path, expected_sha256=write_manifest(tmp_path, body))
    assert report["missing_evidence"] == ["mapping"] and not report["qualified"]
    body["evidence"]["rights"] = None
    with pytest.raises(ValueError, match="rights and provenance"):
        assess_sample(tmp_path, expected_sha256=write_manifest(tmp_path, body))


@pytest.mark.parametrize("change,reason", [
    ({"source_available_ms": None}, "missing_source_availability"),
    ({"source_sequence": None}, "missing_source_sequence"),
    ({"source_sequence": 999}, "source_sequence_discontinuity"),
    ({"arrival_sequence": 8}, "arrival_sequence"),
    ({"event_time_ms": 112}, "clock_conflict"),
    ({"received_time_ms": 109}, "clock_conflict"),
])
def test_stamp_defects_are_reported(tmp_path, change, reason):
    rows = fixture_rows()
    q, raw = rows[1]
    rows[1] = replace(q, stamp=replace(q.stamp, **change)), raw
    pin, _ = setup(tmp_path, rows)
    report = assess_sample(tmp_path, expected_sha256=pin)
    assert not report["quality_pass"] and report["faults"][reason]


@pytest.mark.parametrize("change,reason", [
    ({"bid_size_steps": None}, "unknown_depth"),
    ({"ask_size_steps": 0}, "zero_depth"),
    ({"ask_ticks": 110}, "spread_limit"),
    ({"ask_ticks": 100}, "spread_limit"),
    ({"source_flags": frozenset({"DELAYED"})}, "source_flags"),
])
def test_depth_spread_and_flag_defects(tmp_path, change, reason):
    rows = fixture_rows()
    q, raw = rows[1]
    rows[1] = replace(q, **change), raw
    pin, _ = setup(tmp_path, rows)
    report = assess_sample(tmp_path, expected_sha256=pin)
    assert not report["quality_pass"] and report["faults"][reason]


def test_duplicates_conflicts_and_coverage(tmp_path):
    rows = fixture_rows()
    q, raw = rows[0]
    rows[1] = replace(q, stamp=replace(q.stamp, arrival_sequence=2, received_time_ms=111)), raw
    other = replace(q, bid_ticks=99)
    rows[2] = replace(other, stamp=replace(q.stamp, arrival_sequence=3, received_time_ms=121)), raw
    pin, _ = setup(tmp_path, rows, end_ms=150, max_gap_ms=5)
    faults = assess_sample(tmp_path, expected_sha256=pin)["faults"]
    assert faults["duplicate"] == faults["conflict"] == 1
    assert faults["capture_gap"] == 2 and faults["closing_coverage_gap"] == 1
    assert faults["age_limit"] == 2


def test_mixed_source_and_tampering_refused(tmp_path):
    rows = fixture_rows()
    q, raw = rows[1]
    rows[1] = replace(q, stamp=replace(q.stamp, stream=replace(q.stamp.stream,
                                                            stream_id="other"))), raw
    pin, _ = setup(tmp_path, rows)
    with pytest.raises(ValueError, match="source or grid mismatch"):
        assess_sample(tmp_path, expected_sha256=pin)
    pin, body = setup(tmp_path)
    sample = tmp_path / "sample.jsonl"
    sample.write_bytes(sample.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="sample digest mismatch"):
        assess_sample(tmp_path, expected_sha256=pin)
    body["sample_sha256"] = sha256(sample.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="invalid sample row"):
        assess_sample(tmp_path, expected_sha256=write_manifest(tmp_path, body))


def test_synthetic_label_refused(tmp_path):
    pin, _ = setup(tmp_path, fixture_rows(StreamRole.SYNTHETIC))
    with pytest.raises(ValueError, match="non-synthetic source role"):
        assess_sample(tmp_path, expected_sha256=pin)


def test_cli_only_technical_result(tmp_path, monkeypatch, capsys):
    pin, _ = setup(tmp_path)
    monkeypatch.setattr("sys.argv", ["market_review", str(tmp_path), "--sha256", pin])
    assert market_review.main() == 0
    assert '"qualified":false' in capsys.readouterr().out
