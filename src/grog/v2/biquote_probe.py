"""I3a: explicitly authorized, bounded REST reference-data qualification probe.

This is not a live price stream or a financial controller. No accounts, orders,
automatic reconnect, retry or promotion. Original upstream data-use rights
must be reviewed by the operator before acquisition; hashes are not a verdict.
"""

import argparse
import json
import re
import subprocess
import sys
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from time import sleep

from grog.domain.clock import SystemClock
from grog.domain.ids import canonical_json
from grog.v2 import _biquote_http
from grog.v2.domain import _digest, _uint
from grog.v2.indicative_model import REST_ENDPOINT, BiquoteReference, capture_biquote
from grog.v2.market_capture import (
    _append,
    _check_clock,
    _new_log,
    _plan,
    _system_elapsed_ms,
    inspect_capture,
)
from grog.v2.market_ingress import MAX_RAW
from grog.v2.market_review import EVIDENCE, MAX_SAMPLE_BYTES
from grog.v2.paired_operator import _bytes, _directory, _read_record, _record_stream, _write_record
from grog.v2.risk import _require

SCHEMA = "biquote-probe-v1"
MAX_REQUESTS = 60
MIN_INTERVAL_MS = 5000
MAX_WINDOW_MS = 600000


def _preflight(directory, pin):
    root = _directory(directory)
    body, original = _read_record(root / "probe-plan.json", pin, 65536)
    _require(set(body) == {
        "schema", "endpoint", "capture_plan_sha256", "rights_sha256", "reference",
        "requests", "interval_ms", "timeout_ms",
    } and body["schema"] == SCHEMA and body["endpoint"] == REST_ENDPOINT,
        "probe plan schema")
    ref = body["reference"]
    _require(type(ref) is dict and set(ref) == {"upstream", "epoch", "price_tick"}
             and type(ref["price_tick"]) is str, "probe reference schema")
    reference = BiquoteReference(ref["upstream"], ref["epoch"], Decimal(ref["price_tick"]))
    capture, _, _ = _plan(root, body["capture_plan_sha256"])
    spec = capture["review"]
    _require(capture["clock_mode"] == "SYSTEM"
             and spec["role"] == "REFERENCE" and spec["first_source_sequence"] == 0
             and spec["source_sha256"] == _digest(reference.stream.record())
             and spec["grid_sha256"] == reference.grid.fingerprint,
             "system reference capture required")
    _require(all(spec["evidence"][name] is not None for name in EVIDENCE)
             and body["rights_sha256"] == spec["evidence"]["rights"],
             "original review documents required")
    count, interval, timeout = (body[k] for k in ("requests", "interval_ms", "timeout_ms"))
    _uint("probe request count", count, 2)
    _uint("probe interval", interval, MIN_INTERVAL_MS)
    _uint("probe request deadline", timeout, 1)
    _require(count <= MAX_REQUESTS and spec["min_rows"] <= count <= capture["max_rows"]
             and interval <= 60000 and timeout <= min(interval, 10000)
             and interval + timeout <= spec["max_gap_ms"]
             and (count - 1) * interval + timeout < spec["end_ms"] - spec["start_ms"]
             <= MAX_WINDOW_MS, "probe bounds")
    return body, original, reference, capture


def preflight_probe(directory: Path, *, expected_sha256: str):
    body, _, _, capture = _preflight(directory, expected_sha256)
    return dict(
        schema=SCHEMA, plan_sha256=expected_sha256, endpoint=body["endpoint"],
        requests=body["requests"], interval_ms=body["interval_ms"],
        timeout_ms=body["timeout_ms"], start_ms=capture["review"]["start_ms"],
        end_ms=capture["review"]["end_ms"], rights_review_required=True,
        qualified=False, external_entry_enabled=False,
    )


class ProbeError(ValueError):
    """Bounded transport failed; no retry and no claim of a current quote."""


def _request(timeout_ms):
    # A disposable child bounds DNS, TLS and slow response reads together.
    # The worker independently limits response size. No shell or proxy handling.
    worker = Path(_biquote_http.__file__).resolve()
    try:
        result = subprocess.run(
            [sys.executable, "-I", str(worker), str(timeout_ms)],
            stdin=subprocess.DEVNULL, capture_output=True, check=False,
            timeout=timeout_ms / 1000,
        )
    except subprocess.TimeoutExpired as exc:
        raise ProbeError("request deadline") from exc
    except OSError as exc:
        raise ProbeError("request worker unavailable") from exc
    if result.returncode:
        error = result.stderr.strip()
        if re.fullmatch(rb"HTTP [1-5][0-9]{2}", error):
            raise ProbeError(error.decode("ascii"))
        raise ProbeError("request rejected")
    if result.stderr or not 1 <= len(result.stdout) <= MAX_RAW:
        raise ProbeError("invalid worker response")
    return result.stdout


def _frames(output, body, original, capture):
    """Persist each request attempt and complete response before normalization."""
    clock = SystemClock()
    _write_record(output / "probe-plan.json", original)
    first = previous = None
    last_begin = None
    with _new_log(output / "attempts.jsonl") as log:
        for seq in range(1, body["requests"] + 1):
            if last_begin is not None:
                wait = last_begin + body["interval_ms"] - _system_elapsed_ms()
                if wait > 0:
                    sleep(wait / 1000)
            wall, mono = clock.now_ms(), _system_elapsed_ms()
            _check_clock(capture, previous, first, wall, mono)
            _require(last_begin is None or mono - last_begin >= body["interval_ms"],
                     "probe pacing")
            _require(wall + body["timeout_ms"] < capture["review"]["end_ms"],
                     "insufficient capture window")
            if first is None:
                first = wall, mono
            last_begin = mono
            _append(log, ["begin", seq, wall, mono])
            try:
                raw = _request(body["timeout_ms"])
            except ProbeError as exc:
                _append(log, ["failed", seq, clock.now_ms(), _system_elapsed_ms(), str(exc)])
                raise
            received, elapsed = clock.now_ms(), _system_elapsed_ms()
            _append(log, ["received", seq, received, elapsed, raw.hex()])
            _check_clock(capture, (wall, mono), first, received, elapsed)
            _require(elapsed - mono <= body["timeout_ms"], "probe request deadline")
            previous = received, elapsed
            yield raw


def run_probe(directory: Path, output: Path, *, expected_sha256: str, rights_reviewed=False):
    """One create-only probe. Explicit rights acknowledgement, never legal approval.

    Errors leave original partial logs; no automatic resume, deletion or retry.
    A completed transport seal is not evidence of market quality or authority.
    """
    _require(rights_reviewed is True, "explicit original rights review required")
    body, original, reference, capture = _preflight(directory, expected_sha256)
    output = _directory(output.parent) / output.name
    now = SystemClock().now_ms()
    _require(capture["review"]["start_ms"] <= now < capture["review"]["end_ms"],
             "launch inside pinned capture window")
    seal = capture_biquote(
        directory, output, expected_sha256=body["capture_plan_sha256"],
        reference=reference, frames=_frames(output, body, original, capture),
    )
    with _record_stream(output / "attempts.jsonl", MAX_SAMPLE_BYTES) as (_, attempts):
        attempts_sha256 = sha256(attempts).hexdigest()
    result = dict(
        schema=SCHEMA, plan_sha256=expected_sha256,
        capture_seal_sha256=seal["seal_sha256"], attempts_sha256=attempts_sha256,
        requests=body["requests"],
    )
    pin = _write_record(output / "probe-seal.json", _bytes(result))
    return inspect_probe(output, expected_sha256=expected_sha256, seal_sha256=pin)


def inspect_probe(directory: Path, *, expected_sha256: str, seal_sha256: str):
    """Read-only transport/capture linkage and actual retained quote quality."""
    root = _directory(directory)
    body, _, _, capture = _preflight(root, expected_sha256)
    seal, _ = _read_record(root / "probe-seal.json", seal_sha256, 65536)
    _require(set(seal) == {
        "schema", "plan_sha256", "capture_seal_sha256", "attempts_sha256", "requests",
    } and seal["schema"] == SCHEMA and seal["plan_sha256"] == expected_sha256
        and seal["requests"] == body["requests"], "probe seal schema")
    report = inspect_capture(
        root, plan_sha256=body["capture_plan_sha256"], seal_sha256=seal["capture_seal_sha256"],
    )
    capture_seal, _ = _read_record(root / "capture-seal.json", seal["capture_seal_sha256"], 65536)
    with _record_stream(root / "attempts.jsonl", MAX_SAMPLE_BYTES) as (_, raw):
        _require(sha256(raw).hexdigest() == seal["attempts_sha256"], "probe attempt digest")
        attempts = raw.splitlines(keepends=True)
    with _record_stream(root / "raw.jsonl", MAX_SAMPLE_BYTES) as (_, raw):
        _require(sha256(raw).hexdigest() == capture_seal["raw_sha256"], "probe raw digest")
        rows = raw.splitlines(keepends=True)
    count = body["requests"]
    _require(len(attempts) == 2 * count and len(rows) == report["rows"] == count,
             "probe row coverage")
    first = previous = last_begin = None
    for seq, raw_row in enumerate(rows, 1):
        start, end = attempts[2 * (seq - 1):2 * seq]
        a, b, row = json.loads(start), json.loads(end), json.loads(raw_row)
        _require(type(a) is list and len(a) == 4 and type(b) is list and len(b) == 5
                 and a[:2] == ["begin", seq] and b[:2] == ["received", seq]
                 and _bytes(a) == start and _bytes(b) == end
                 and row[0] == seq and row[3] == b[4], "probe attempt linkage")
        _, _, wall, mono = a
        _, _, received, elapsed, _ = b
        _check_clock(capture, previous, first, wall, mono)
        if first is None:
            first = wall, mono
        _check_clock(capture, (wall, mono), first, received, elapsed)
        _check_clock(capture, (received, elapsed), first, row[1], row[2])
        _require((last_begin is None or mono - last_begin >= body["interval_ms"])
                 and elapsed - mono <= body["timeout_ms"]
                 and wall + body["timeout_ms"] < capture["review"]["end_ms"],
                 "probe timing linkage")
        last_begin, previous = mono, (row[1], row[2])
    return dict(
        report, probe_schema=SCHEMA, probe_plan_sha256=expected_sha256,
        probe_seal_sha256=seal_sha256, transport_complete=True,
        transport_linkage_pass=True, rights_verified=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("preflight", "capture", "inspect"):
        p = commands.add_parser(name, allow_abbrev=False)
        p.add_argument("directory", type=Path)
        p.add_argument("--plan-sha256", required=True)
        if name == "capture":
            p.add_argument("output", type=Path)
            p.add_argument("--rights-reviewed", action="store_true")
        elif name == "inspect":
            p.add_argument("--seal-sha256", required=True)
    args = parser.parse_args()
    try:
        if args.command == "capture":
            result = run_probe(args.directory, args.output, expected_sha256=args.plan_sha256,
                               rights_reviewed=args.rights_reviewed)
        elif args.command == "inspect":
            result = inspect_probe(args.directory, expected_sha256=args.plan_sha256,
                                   seal_sha256=args.seal_sha256)
        else:
            result = preflight_probe(args.directory, expected_sha256=args.plan_sha256)
    except (ValueError, OSError, KeyError, TypeError, ArithmeticError, RecursionError) as exc:
        print(f"Reference probe blocked: {exc}", file=sys.stderr)
        return 1
    print(canonical_json(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
