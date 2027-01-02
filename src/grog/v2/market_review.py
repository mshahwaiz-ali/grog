"""M4a: read-only assessment of a separately obtained, locally retained quote sample.

The report is technical evidence only. Hashes authenticate bytes, not data rights,
provider semantics, actual timestamps, executable liquidity or trade authority.
Never admits observations into the runtime or opens a network connection.
"""

import argparse
import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

from grog.domain.ids import canonical_json
from grog.v2.domain import StreamRole, _digest, _uint
from grog.v2.market_ingress import MAX_DELIVERIES, MAX_RAW, _decode, _sha
from grog.v2.paired_operator import _bytes, _directory, _read_record, _record_stream
from grog.v2.risk import _require

SCHEMA = "market-sample-review-v1"
MAX_SAMPLE_BYTES = 16 * 1024 * 1024
MAX_EVIDENCE_BYTES = 4 * 1024 * 1024
EVIDENCE = ("rights", "provenance", "mapping", "clock", "calendar", "economics")
FIELDS = {
    "schema", "sample_sha256", "source_sha256", "grid_sha256", "role",
    "first_source_sequence", "start_ms", "end_ms", "min_rows", "max_gap_ms",
    "max_age_ms", "max_spread_ticks", "evidence",
}


def _pin(value):
    _sha(value)
    _require(value != "0" * 64, "empty review pin")


def _spec(body, *, sample_required=True):
    fields = FIELDS if sample_required else FIELDS - {"sample_sha256"}
    _require(type(body) is dict and set(body) == fields and body["schema"] == SCHEMA,
             "sample review schema")
    for key in ("sample_sha256", "source_sha256", "grid_sha256"):
        if key in fields:
            _pin(body[key])
    _require(type(body["role"]) is str
             and body["role"] in (StreamRole.REFERENCE, StreamRole.EXECUTION),
             "non-synthetic source role required")
    for key in ("first_source_sequence", "start_ms", "end_ms"):
        _uint(key, body[key])
    for key in ("min_rows", "max_gap_ms", "max_age_ms", "max_spread_ticks"):
        _uint(key, body[key], 1)
    _require(body["end_ms"] > body["start_ms"]
             and 2 <= body["min_rows"] <= MAX_DELIVERIES, "sample review bounds")
    pins = body["evidence"]
    _require(type(pins) is dict and set(pins) == set(EVIDENCE), "sample evidence envelope")
    for name in EVIDENCE:
        if pins[name] is not None:
            _pin(pins[name])
    # Require original access/usage and custody material before examining bytes.
    # It still needs human review; no claim of legal validity is made by code.
    _require(pins["rights"] is not None and pins["provenance"] is not None,
             "original rights and provenance records required")
    return body


def _quote(line):
    try:
        row = json.loads(line)
        _require(type(row) is list and len(row) == 3
                 and all(type(v) is str for v in row)
                 and len(row[1]) <= MAX_RAW * 2, "sample envelope")
        raw = bytes.fromhex(row[1])
        _require(row[1] == raw.hex() and _bytes(row) == line, "noncanonical sample row")
        return _decode(row[0], raw, row[2])
    except (TypeError, RecursionError, ValueError) as exc:
        raise ValueError("invalid sample row") from exc


def assess_sample(directory: Path, *, expected_sha256: str):
    """Inspect a bounded, original capture; no write, order, or admission side effects.

    The independently retained manifest digest pins the window, limits, stream,
    grid and original documentation. Input is canonical schema-1 envelope JSONL,
    with the actual captured source bytes and source-fact hash per observation.
    No source sequence, availability, depth or local receipt time is synthesized.
    """
    root = _directory(directory)
    spec, _ = _read_record(root / "review.json", expected_sha256, 65536)
    _spec(spec)
    missing = []
    for name in EVIDENCE:
        pin = spec["evidence"][name]
        if pin is None:
            missing.append(name)
            continue
        with _record_stream(root / (name + ".evidence"), MAX_EVIDENCE_BYTES) as (_, raw):
            _require(sha256(raw).hexdigest() == pin, "sample evidence digest mismatch")

    with _record_stream(root / "sample.jsonl", MAX_SAMPLE_BYTES) as (_, data):
        _require(sha256(data).hexdigest() == spec["sample_sha256"], "sample digest mismatch")
    _require(data.endswith(b"\n") and data.count(b"\n") <= MAX_DELIVERIES,
             "sample row capacity")
    faults = Counter()
    seen = {}
    first = previous = None
    source_seq = spec["first_source_sequence"]
    max_gap = max_age = max_spread = 0
    rows = 0
    for line in data.splitlines(keepends=True):
        rows += 1
        q = _quote(line)
        s = q.stamp
        _require(_digest(s.stream.record()) == spec["source_sha256"]
                 and s.stream.role.value == spec["role"]
                 and q.grid.fingerprint == spec["grid_sha256"],
                 "sample source or grid mismatch")
        if s.arrival_sequence != rows:
            faults["arrival_sequence"] += 1
        if s.clock_conflict:
            faults["clock_conflict"] += 1
        if s.source_available_ms is None:
            faults["missing_source_availability"] += 1
        if s.source_sequence is None:
            faults["missing_source_sequence"] += 1
        elif s.source_sequence != source_seq:
            faults["source_sequence_discontinuity"] += 1
        if q.event_id in seen:
            faults["duplicate" if seen[q.event_id] == q.payload_hash else "conflict"] += 1
        else:
            seen[q.event_id] = q.payload_hash
        source_seq += 1
        at = s.received_time_ms
        if not spec["start_ms"] <= at < spec["end_ms"]:
            faults["outside_capture_window"] += 1
        age = at - s.event_time_ms
        max_age = max(max_age, age)
        if age > spec["max_age_ms"]:
            faults["age_limit"] += 1
        spread = q.ask_ticks - q.bid_ticks
        max_spread = max(max_spread, spread)
        if not 0 < spread <= spec["max_spread_ticks"]:
            faults["spread_limit"] += 1
        if q.bid_size_steps is None or q.ask_size_steps is None:
            faults["unknown_depth"] += 1
        elif not q.bid_size_steps or not q.ask_size_steps:
            faults["zero_depth"] += 1
        if q.source_flags:
            faults["source_flags"] += 1
        if q.grid.expiry_ms is not None and at >= q.grid.expiry_ms:
            faults["expired_instrument"] += 1
        if first is None:
            first = at
            if at - spec["start_ms"] > spec["max_gap_ms"]:
                faults["opening_coverage_gap"] += 1
        if previous is not None:
            gap = at - previous[0]
            if gap < 0:
                faults["receipt_regression"] += 1
            if s.event_time_ms < previous[1]:
                faults["event_regression"] += 1
            max_gap = max(max_gap, gap)
            if gap > spec["max_gap_ms"]:
                faults["capture_gap"] += 1
        previous = at, s.event_time_ms

    _require(previous is not None, "empty quote sample")
    last = previous[0]
    if spec["end_ms"] - last > spec["max_gap_ms"]:
        faults["closing_coverage_gap"] += 1
    if rows < spec["min_rows"]:
        faults["insufficient_rows"] += 1
    blockers = ["independent rights and semantic review required", "runtime admission disabled"]
    if missing:
        blockers.append("missing evidence: " + ", ".join(missing))
    if spec["role"] == StreamRole.REFERENCE:
        blockers.append("reference-only source; no execution-depth authority")
    if faults:
        blockers.append("sample quality defects")
    return {
        "schema": SCHEMA, "manifest_sha256": expected_sha256,
        "sample_sha256": spec["sample_sha256"], "role": spec["role"],
        "rows": rows, "unique_events": len(seen),
        "first_receipt_ms": first, "last_receipt_ms": last,
        "max_internal_gap_ms": max_gap, "max_observed_age_ms": max_age,
        "max_spread_ticks": max_spread, "faults": dict(sorted(faults.items())),
        "quality_pass": not faults, "evidence_files_verified": [
            name for name in EVIDENCE if name not in missing
        ], "missing_evidence": missing, "blockers": blockers,
        "rights_verified": False, "mapping_verified": False, "qualified": False,
        "external_entry_enabled": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    try:
        result = assess_sample(args.directory, expected_sha256=args.sha256)
    except (ValueError, OSError, KeyError, TypeError, RecursionError) as exc:
        print(f"Market sample review blocked: {exc}", file=sys.stderr)
        return 1
    print(canonical_json(result))
    # Zero means the technical report passed its pinned checks, not admission.
    return 0 if result["quality_pass"] and not result["missing_evidence"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
