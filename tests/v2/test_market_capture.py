"""M4b1 raw-first local capture tests; no real provider or permission evidence."""

from dataclasses import replace
from decimal import Decimal
from hashlib import sha256

import pytest

from grog.v2.domain import InstrumentGrid, InstrumentIdentity, SourceStream, StreamRole, _digest
from grog.v2.market_capture import PLAN_SCHEMA, SourceQuote, capture_sample, inspect_capture
from grog.v2.market_review import EVIDENCE, SCHEMA
from grog.v2.paired_operator import _bytes


class Clock:
    def __init__(self):
        self.wall = 100
        self.mono = 0

    def now_ms(self):
        return self.wall

    def elapsed_ms(self):
        return self.mono

    def frames(self, times=((101, 1), (111, 11), (121, 21))):
        for index, (self.wall, self.mono) in enumerate(times):
            yield str(index).encode()


def mapper(raw):
    i = int(raw)
    return SourceQuote(str(i), 100 + 10 * i, 10 + i, 100 + 10 * i, 100, 101, 2, 2)


def setup(tmp_path, **changes):
    root = tmp_path / "plan"
    root.mkdir()
    stream = SourceStream("test-source", "capture", StreamRole.EXECUTION)
    grid = InstrumentGrid(
        InstrumentIdentity("fixture", "GOLD", "test-contract"), "1", "USD",
        Decimal(".1"), Decimal(1),
    )
    pins = {}
    for name in EVIDENCE:
        data = f"TEST ONLY: {name}".encode()
        (root / (name + ".evidence")).write_bytes(data)
        pins[name] = sha256(data).hexdigest()
    body = dict(
        schema=PLAN_SCHEMA, clock_mode="INJECTED", max_rows=3, max_clock_drift_ms=2,
        review=dict(
            schema=SCHEMA, source_sha256=_digest(stream.record()), grid_sha256=grid.fingerprint,
            role=stream.role.value, first_source_sequence=10, start_ms=100, end_ms=130,
            min_rows=3, max_gap_ms=12, max_age_ms=5, max_spread_ticks=3, evidence=pins,
        ),
    )
    body.update(changes)
    raw = _bytes(body)
    (root / "capture-plan.json").write_bytes(raw)
    return root, tmp_path / "capture", stream, grid, sha256(raw).hexdigest()


def run(tmp_path, *, transform=mapper, times=((101, 1), (111, 11), (121, 21)), **changes):
    root, output, stream, grid, pin = setup(tmp_path, **changes)
    clock = Clock()
    result = capture_sample(
        root, output, expected_sha256=pin, stream=stream, grid=grid, frames=clock.frames(times),
        mapper=transform, clock=clock, monotonic_ms=clock.elapsed_ms,
    )
    return output, result


def test_capture_and_inspection_preserve_original_receipts(tmp_path):
    output, seal = run(tmp_path)
    before = {p.name: p.read_bytes() for p in output.iterdir()}
    report = inspect_capture(
        output, plan_sha256=seal["plan_sha256"], seal_sha256=seal["seal_sha256"],
    )
    assert report["quality_pass"] and report["local_receipt_linkage_pass"]
    assert report["rows"] == 3 and report["first_receipt_ms"] == 101
    assert report["max_observed_age_ms"] == 1 and report["capture_clock_mode"] == "INJECTED"
    assert not report["qualified"] and not report["external_entry_enabled"]
    assert {p.name: p.read_bytes() for p in output.iterdir()} == before


def test_raw_durable_before_mapper_failure(tmp_path):
    def broken(raw):
        assert (tmp_path / "capture" / "raw.jsonl").read_bytes() == _bytes([1, 101, 1, "30"])
        raise ValueError("provider decoder fault")

    with pytest.raises(ValueError, match="decoder fault"):
        run(tmp_path, transform=broken)
    output = tmp_path / "capture"
    assert (output / "raw.jsonl").read_bytes() == _bytes([1, 101, 1, "30"])
    assert (output / "sample.jsonl").read_bytes() == b""
    assert not (output / "capture-seal.json").exists()
    assert not (output / "review.json").exists()


@pytest.mark.parametrize("times,reason", [
    (((101, 1), (111, 4)), "clock divergence"),
    (((101, 1), (100, 2)), "clock regression"),
    (((101, 1), (130, 30)), "outside pinned window"),
])
def test_clock_fault_retains_raw_but_refuses_seal(tmp_path, times, reason):
    with pytest.raises(ValueError, match=reason):
        run(tmp_path, times=times)
    output = tmp_path / "capture"
    assert len((output / "raw.jsonl").read_bytes().splitlines()) == 2
    assert len((output / "sample.jsonl").read_bytes().splitlines()) == 1
    assert not (output / "capture-seal.json").exists()


def test_mapping_unknowns_are_not_invented(tmp_path):
    output, seal = run(tmp_path, transform=lambda raw: replace(
        mapper(raw), source_sequence=None, available_ms=None, bid_size_steps=None,
    ))
    report = inspect_capture(
        output, plan_sha256=seal["plan_sha256"], seal_sha256=seal["seal_sha256"],
    )
    assert report["faults"] == {
        "missing_source_availability": 3, "missing_source_sequence": 3, "unknown_depth": 3,
    }
    assert not report["quality_pass"] and not report["qualified"]


def test_tampered_raw_or_sample_refused(tmp_path):
    output, seal = run(tmp_path)
    kwargs = dict(plan_sha256=seal["plan_sha256"], seal_sha256=seal["seal_sha256"])
    for name, reason in (("raw.jsonl", "raw digest"), ("sample.jsonl", "sample digest")):
        path = output / name
        original = path.read_bytes()
        path.write_bytes(original + b"\n")
        with pytest.raises(ValueError, match=reason):
            inspect_capture(output, **kwargs)
        path.write_bytes(original)


def test_capacity_no_silent_truncation(tmp_path):
    with pytest.raises(ValueError, match="row capacity"):
        run(tmp_path, times=((101, 1), (111, 11), (121, 21), (125, 25)))
    output = tmp_path / "capture"
    assert len((output / "raw.jsonl").read_bytes().splitlines()) == 3
    assert not (output / "capture-seal.json").exists()


def test_bad_plan_or_evidence_never_consumes_input(tmp_path):
    root, output, stream, grid, pin = setup(tmp_path)

    def forbidden():
        pytest.fail("unapproved input consumed")
        yield b""

    clock = Clock()
    kwargs = dict(stream=stream, grid=grid, frames=forbidden(), mapper=mapper,
                  clock=clock, monotonic_ms=clock.elapsed_ms)
    with pytest.raises(ValueError, match="record digest mismatch"):
        capture_sample(root, output, expected_sha256="f" * 64, **kwargs)
    (root / "rights.evidence").write_bytes(b"changed")
    with pytest.raises(ValueError, match="evidence digest mismatch"):
        capture_sample(root, output, expected_sha256=pin, **kwargs)
    assert not output.exists()
