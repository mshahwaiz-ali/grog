"""M4b1: bounded raw-first capture of caller-supplied quote messages.

No network, acquisition permission, provider protocol or trading authority.
A separately reviewed adapter must supply the original message bytes and map
only source facts. Local receipt is sampled at the iterable yield boundary,
not claimed to be exchange or socket arrival time.
"""

import argparse
import json
import os
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from time import monotonic_ns

from grog.domain.clock import SystemClock
from grog.domain.ids import canonical_json
from grog.v2.domain import EventStamp, InstrumentGrid, QuoteEvent, SourceStream, _digest, _uint
from grog.v2.market_ingress import MAX_DELIVERIES, MAX_RAW
from grog.v2.market_review import (
    EVIDENCE,
    MAX_EVIDENCE_BYTES,
    MAX_SAMPLE_BYTES,
    _quote,
    _spec,
    assess_sample,
)
from grog.v2.paired_operator import (
    _bytes,
    _directory,
    _read_record,
    _record_stream,
    _sync_directory,
    _write_record,
)
from grog.v2.risk import _require

PLAN_SCHEMA = "market-capture-plan-v1"
SEAL_SCHEMA = "market-capture-seal-v1"


@dataclass(frozen=True, slots=True)
class SourceQuote:
    """Adapter-provided source facts; no local sequence, clock or receipt override."""

    event_key: str
    event_ms: int
    source_sequence: int | None
    available_ms: int | None
    bid_ticks: int
    ask_ticks: int
    bid_size_steps: int | None = None
    ask_size_steps: int | None = None
    flags: frozenset[str] = frozenset()


def _plan(root, pin):
    body, raw = _read_record(root / "capture-plan.json", pin, 65536)
    _require(set(body) == {
        "schema", "review", "max_rows", "max_clock_drift_ms", "clock_mode",
    } and body["schema"] == PLAN_SCHEMA, "capture plan schema")
    spec = _spec(body["review"], sample_required=False)
    _uint("capture row bound", body["max_rows"], spec["min_rows"])
    _uint("capture clock drift", body["max_clock_drift_ms"])
    _require(body["max_rows"] <= MAX_DELIVERIES
             and body["clock_mode"] in ("SYSTEM", "INJECTED"), "capture plan bounds")
    for name in ("rights", "provenance", "mapping", "clock"):
        _require(spec["evidence"][name] is not None, "capture documentation required")
    evidence = {}
    for name in EVIDENCE:
        expected = spec["evidence"][name]
        if expected is not None:
            with _record_stream(root / (name + ".evidence"), MAX_EVIDENCE_BYTES) as (_, data):
                _require(sha256(data).hexdigest() == expected, "capture evidence digest mismatch")
                evidence[name] = data
    return body, raw, evidence


@contextmanager
def _new_log(path):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        _sync_directory(path.parent)
        yield stream


def _append(stream, body):
    data = _bytes(body)
    _require(stream.tell() + len(data) <= MAX_SAMPLE_BYTES, "capture byte capacity")
    if stream.write(data) != len(data):
        raise OSError("short capture write")
    stream.flush()
    os.fsync(stream.fileno())


def _check_clock(body, previous, first, wall, mono):
    _uint("capture receipt UTC", wall)
    _uint("capture monotonic", mono)
    spec = body["review"]
    _require(spec["start_ms"] <= wall < spec["end_ms"], "capture outside pinned window")
    if previous is not None:
        _require(wall >= previous[0] and mono >= previous[1], "capture clock regression")
        _require(abs((wall - first[0]) - (mono - first[1])) <= body["max_clock_drift_ms"],
                 "capture clock divergence")


def _system_elapsed_ms():
    return monotonic_ns() // 1_000_000


def capture_sample(
    plan_directory: Path, output: Path, *, expected_sha256: str,
    stream: SourceStream, grid: InstrumentGrid, frames, mapper,
    clock=None, monotonic_ms=None,
):
    """Create one private capture from a finite, separately authorized input iterable.

    Every bounded message is written and fsynced before mapping. Any failure
    leaves the original partial logs without a completed seal. No resume or
    automatic input retry. The producer owns its read timeout and cancellation;
    this function cannot interrupt a blocked iterator or adapter.
    """
    root = _directory(plan_directory)
    body, raw_plan, evidence = _plan(root, expected_sha256)
    spec = body["review"]
    _require(type(stream) is SourceStream and type(grid) is InstrumentGrid
             and _digest(stream.record()) == spec["source_sha256"]
             and stream.role.value == spec["role"] and grid.fingerprint == spec["grid_sha256"],
             "capture source or grid mismatch")
    _require(callable(mapper), "source mapping required")
    injected = clock is not None or monotonic_ms is not None
    _require(body["clock_mode"] == ("INJECTED" if injected else "SYSTEM"),
             "capture clock mode mismatch")
    if injected:
        _require(clock is not None and callable(getattr(clock, "now_ms", None))
                 and callable(monotonic_ms), "both injected clocks required")
    else:
        clock, monotonic_ms = SystemClock(), _system_elapsed_ms

    _require(not output.exists() and not output.is_symlink(), "new capture directory required")
    parent = _directory(output.parent)
    _require(not parent.is_relative_to(root), "separate capture directory required")
    output = parent / output.name
    output.mkdir(mode=0o700)
    _sync_directory(parent)
    _write_record(output / "capture-plan.json", raw_plan)
    for name, data in evidence.items():
        _write_record(output / (name + ".evidence"), data)

    previous = first = None
    rows = 0
    with _new_log(output / "raw.jsonl") as original, _new_log(
        output / "sample.jsonl"
    ) as normalized:
        for raw in frames:
            wall, mono = clock.now_ms(), monotonic_ms()
            _require(rows < body["max_rows"], "capture row capacity")
            _require(type(raw) is bytes and 1 <= len(raw) <= MAX_RAW, "capture raw size")
            _uint("capture receipt UTC", wall)
            _uint("capture monotonic", mono)
            rows += 1
            _append(original, [rows, wall, mono, raw.hex()])
            _check_clock(body, previous, first, wall, mono)
            if first is None:
                first = wall, mono
            previous = wall, mono
            facts = mapper(raw)
            _require(type(facts) is SourceQuote, "source mapping result")
            stamp = EventStamp(
                stream, facts.event_key, facts.event_ms, wall, rows,
                sha256(raw).hexdigest(), facts.source_sequence, facts.available_ms,
            )
            quote = QuoteEvent(
                stamp, grid, facts.bid_ticks, facts.ask_ticks,
                facts.bid_size_steps, facts.ask_size_steps, facts.flags,
            )
            _append(normalized, [quote.canonical_record(), raw.hex(), quote.payload_hash])

    _require(rows > 0, "empty capture")
    with _record_stream(output / "raw.jsonl", MAX_SAMPLE_BYTES) as (_, data):
        raw_pin = sha256(data).hexdigest()
    with _record_stream(output / "sample.jsonl", MAX_SAMPLE_BYTES) as (_, data):
        sample_pin = sha256(data).hexdigest()
    review_pin = _write_record(output / "review.json", _bytes(
        dict(spec, sample_sha256=sample_pin)
    ))
    seal = dict(schema=SEAL_SCHEMA, plan_sha256=expected_sha256, raw_sha256=raw_pin,
                sample_sha256=sample_pin, review_sha256=review_pin, rows=rows)
    seal_pin = _write_record(output / "capture-seal.json", _bytes(seal))
    return dict(seal, seal_sha256=seal_pin, qualified=False, external_entry_enabled=False)


def inspect_capture(directory: Path, *, plan_sha256: str, seal_sha256: str):
    """Verify capture clocks/raw-to-envelope linkage before the M4a quality review."""
    root = _directory(directory)
    body, _, _ = _plan(root, plan_sha256)
    seal, _ = _read_record(root / "capture-seal.json", seal_sha256, 65536)
    _require(set(seal) == {
        "schema", "plan_sha256", "raw_sha256", "sample_sha256", "review_sha256", "rows",
    } and seal["schema"] == SEAL_SCHEMA and seal["plan_sha256"] == plan_sha256,
             "capture seal schema")
    _uint("sealed rows", seal["rows"], 1)
    _require(seal["rows"] <= body["max_rows"], "capture row capacity")
    with _record_stream(root / "raw.jsonl", MAX_SAMPLE_BYTES) as (_, data):
        _require(sha256(data).hexdigest() == seal["raw_sha256"], "capture raw digest mismatch")
        raw_rows = data.splitlines(keepends=True)
    with _record_stream(root / "sample.jsonl", MAX_SAMPLE_BYTES) as (_, data):
        _require(sha256(data).hexdigest() == seal["sample_sha256"],
                 "capture sample digest mismatch")
        samples = data.splitlines(keepends=True)
    _require(len(samples) == len(raw_rows) == seal["rows"], "capture row mismatch")
    spec, _ = _read_record(root / "review.json", seal["review_sha256"], 65536)
    _require(spec == dict(body["review"], sample_sha256=seal["sample_sha256"]),
             "capture review mismatch")

    previous = first = None
    for seq, (raw_row, sample) in enumerate(zip(raw_rows, samples, strict=True), 1):
        row = json.loads(raw_row)
        _require(type(row) is list and len(row) == 4
                 and type(row[0]) is int and row[0] == seq
                 and type(row[3]) is str and 2 <= len(row[3]) <= MAX_RAW * 2
                 and _bytes(row) == raw_row, "capture raw row")
        _, wall, mono, hex_data = row
        raw = bytes.fromhex(hex_data)
        _require(raw.hex() == hex_data, "capture raw encoding")
        _check_clock(body, previous, first, wall, mono)
        if first is None:
            first = wall, mono
        previous = wall, mono
        q = _quote(sample)
        _require(q.stamp.arrival_sequence == seq and q.stamp.received_time_ms == wall
                 and q.stamp.raw_sha256 == sha256(raw).hexdigest()
                 and json.loads(sample)[1] == hex_data, "capture receipt binding")
    report = assess_sample(root, expected_sha256=seal["review_sha256"])
    return dict(report, capture_seal_sha256=seal_sha256, capture_plan_sha256=plan_sha256,
                capture_clock_mode=body["clock_mode"], local_receipt_linkage_pass=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--plan-sha256", required=True)
    parser.add_argument("--seal-sha256", required=True)
    args = parser.parse_args()
    try:
        report = inspect_capture(
            args.directory, plan_sha256=args.plan_sha256, seal_sha256=args.seal_sha256,
        )
    except (ValueError, OSError, KeyError, TypeError, RecursionError) as exc:
        print(f"Market capture review blocked: {exc}", file=sys.stderr)
        return 1
    print(canonical_json(report))
    return 0 if report["quality_pass"] and not report["missing_evidence"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
