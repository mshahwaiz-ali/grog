"""I3b1: one bounded biquote SignalR reference transcript, never execution input."""

import argparse
import json
import ssl
import sys
from dataclasses import asdict
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from grog.domain.clock import SystemClock
from grog.domain.ids import canonical_json
from grog.v2.domain import _uint
from grog.v2.indicative_model import BiquoteReference, _constant, _price, _unique_pairs, _utc_ms
from grog.v2.market_capture import _append, _new_log, _system_elapsed_ms
from grog.v2.market_review import EVIDENCE, MAX_EVIDENCE_BYTES, MAX_SAMPLE_BYTES, _pin
from grog.v2.paired_operator import (
    _bytes,
    _directory,
    _read_record,
    _record_stream,
    _sync_directory,
    _write_record,
)
from grog.v2.risk import _require

SCHEMA = "biquote-stream-v1"
ENDPOINT = "wss://biquote.io/hubs/tick"
SEP = b"\x1e"
HANDSHAKE = b'{"protocol":"json","version":1}' + SEP
SUBSCRIBE = b'{"type":1,"invocationId":"1","target":"Subscribe","arguments":[["XAUUSD"]]}' + SEP
PING = b'{"type":6}' + SEP
MAX_MESSAGE = 16384
SEGMENT_ROWS = 256
MAX_RECORDS = 65536
PING_MS = 10000
MAX_END_LATENESS_MS = 1000


def _plan(directory, pin):
    root = _directory(directory)
    body, raw = _read_record(root / "stream-plan.json", pin, 65536)
    _require(set(body) == {
        "schema", "endpoint", "reference", "evidence", "start_ms", "end_ms",
        "max_records", "open_timeout_ms", "silence_ms", "max_age_ms", "max_clock_drift_ms",
    } and body["schema"] == SCHEMA and body["endpoint"] == ENDPOINT, "stream plan schema")
    ref = body["reference"]
    _require(type(ref) is dict and set(ref) == {"upstream", "epoch", "price_tick"}
             and type(ref["price_tick"]) is str, "stream reference schema")
    reference = BiquoteReference(ref["upstream"], ref["epoch"], Decimal(ref["price_tick"]))
    for name in ("start_ms", "end_ms", "max_clock_drift_ms"):
        _uint(name, body[name])
    for name in ("open_timeout_ms", "silence_ms", "max_age_ms"):
        _uint(name, body[name], 1)
    _uint("max_records", body["max_records"], 8)
    _require(body["max_records"] <= MAX_RECORDS
             and 1000 <= body["end_ms"] - body["start_ms"] <= 86400000
             and body["open_timeout_ms"] <= 10000
             and body["open_timeout_ms"] <= body["silence_ms"] <= 60000
             and body["max_age_ms"] <= body["silence_ms"]
             and body["max_clock_drift_ms"] <= 1000, "stream bounds")
    pins = body["evidence"]
    _require(type(pins) is dict and set(pins) == set(EVIDENCE), "stream evidence schema")
    evidence = {}
    for name in EVIDENCE:
        _pin(pins[name])
        with _record_stream(root / (name + ".evidence"), MAX_EVIDENCE_BYTES) as (_, data):
            _require(sha256(data).hexdigest() == pins[name], "stream evidence digest")
            evidence[name] = data
    return body, raw, reference, evidence


class Protocol:
    """Conservative JSON hub subset; preserve ambiguous ticks, never create fills."""

    def __init__(self, reference, max_age_ms):
        self.reference = reference
        self.max_age_ms = max_age_ms
        self.handshake_sent = self.handshake_ok = self.subscribed = self.ack = False
        self.last_tick_mono = None
        self.last_event = None
        self.ticks = self.same_second = self.regressions = self.unknown_freshness = 0
        self.stale = self.clock_conflicts = self.age_exceeded = self.locked = 0

    def send(self, raw):
        if raw == HANDSHAKE and not self.handshake_sent:
            self.handshake_sent = True
        elif raw == SUBSCRIBE and self.handshake_ok and not self.subscribed:
            self.subscribed = True
        elif raw == PING and self.subscribed:
            pass
        else:
            raise ValueError("unexpected outgoing hub message")

    def receive(self, raw, wall, mono):
        _require(self.handshake_sent and 1 <= len(raw) <= MAX_MESSAGE
                 and raw.endswith(SEP), "hub framing")
        ticks = []
        for part_index, part in enumerate(raw[:-1].split(SEP), 1):
            message = json.loads(
                part.decode("utf-8"), parse_float=Decimal, parse_constant=_constant,
                object_pairs_hook=_unique_pairs,
            )
            _require(type(message) is dict, "hub JSON object")
            if not self.handshake_ok:
                _require(message == {}, "hub handshake rejected")
                self.handshake_ok = True
                continue
            kind = message.get("type")
            _require(type(kind) is int, "hub message type")
            if kind == 6:
                continue
            if kind == 3:
                _require(self.subscribed and not self.ack and message.get("invocationId") == "1"
                         and "error" not in message, "hub subscription rejected")
                self.ack = True
                continue
            if kind == 7:
                raise ValueError("hub closed; no reconnect")
            args = message.get("arguments")
            _require(kind == 1 and self.subscribed and message.get("target") == "ReceiveTick"
                     and "invocationId" not in message and type(args) is list
                     and len(args) == 1 and type(args[0]) is dict, "unexpected hub invocation")
            self._tick(args[0], wall, mono)
            ticks.append((part_index, part, args[0]))
        return ticks

    def _tick(self, row, wall, mono):
        _require(row.get("symbol") == "XAUUSD" and row.get("source") == self.reference.upstream,
                 "stream source identity")
        at = _utc_ms(row.get("timestamp"))
        bid = _price(row.get("bid"), self.reference.price_tick)
        ask = _price(row.get("ask"), self.reference.price_tick)
        _require(ask >= bid, "crossed stream quote")
        self.locked += int(ask == bid)
        self.same_second += int(self.last_event == at)
        self.regressions += int(self.last_event is not None and at < self.last_event)
        self.clock_conflicts += int(at > wall)
        self.age_exceeded += int(wall - at > self.max_age_ms)
        state, stale, age = (row.get(k) for k in ("marketState", "stale", "quoteAgeSeconds"))
        if type(state) is not str or type(stale) is not bool or type(age) is not int or age < 0:
            self.unknown_freshness += 1
        elif state != "open" or stale or age * 1000 > self.max_age_ms:
            self.stale += 1
        self.last_event, self.last_tick_mono = at, mono
        self.ticks += 1

    def report(self):
        return dict(
            ticks=self.ticks, same_second=self.same_second, regressions=self.regressions,
            unknown_freshness=self.unknown_freshness, stale=self.stale,
            clock_conflicts=self.clock_conflicts, age_exceeded=self.age_exceeded,
            locked=self.locked, subscription_ack=self.ack,
        )


def _clock_check(body, previous, first, wall, mono, *, ending=False):
    _uint("stream UTC", wall)
    _uint("stream monotonic", mono)
    upper = body["end_ms"] + MAX_END_LATENESS_MS if ending else body["end_ms"] - 1
    _require(body["start_ms"] <= wall <= upper, "stream outside pinned window")
    if previous is not None:
        _require(wall >= previous[0] and mono >= previous[1], "stream clock regression")
        _require(abs((wall - first[0]) - (mono - first[1])) <= body["max_clock_drift_ms"],
                 "stream clock divergence")


class Transcript:
    """Create-only raw log segments; a fault leaves the last partial log untouched."""

    def __init__(self, root, body, pin):
        self.root, self.body, self.pin = root, body, pin
        self.first = self.previous = None
        self.rows = 0
        self.segments = []
        self.context = self.log = self.path = None
        self.clock = SystemClock()

    def add(self, direction, raw, *, stamp=None):
        _require(type(raw) is bytes and len(raw) <= MAX_MESSAGE
                 and self.rows < self.body["max_records"], "stream record capacity")
        if self.log is None:
            self.path = self.root / f"raw-{len(self.segments) + 1:04d}.jsonl"
            self.context = _new_log(self.path)
            self.log = self.context.__enter__()
        wall, mono = stamp if stamp is not None else (self.clock.now_ms(), _system_elapsed_ms())
        self.rows += 1
        _append(self.log, [self.rows, direction, wall, mono, raw.hex()])
        _clock_check(self.body, self.previous, self.first, wall, mono, ending=direction == "end")
        if self.first is None:
            self.first = wall, mono
        self.previous = wall, mono
        if self.rows % SEGMENT_ROWS == 0:
            self.seal_segment()
        return wall, mono

    def close(self):
        if self.context is not None:
            self.context.__exit__(None, None, None)
            self.context = self.log = None

    def seal_segment(self):
        self.close()
        with _record_stream(self.path, MAX_SAMPLE_BYTES) as (_, raw):
            digest = sha256(raw).hexdigest()
        index = len(self.segments) + 1
        seal = dict(schema=SCHEMA, plan_sha256=self.pin, segment=index,
                    previous=self.segments[-1] if self.segments else self.pin,
                    rows=self.rows, raw_sha256=digest)
        self.segments.append(_write_record(self.root / f"seal-{index:04d}.json", _bytes(seal)))

    def finish(self, reason, protocol, stamp):
        self.add("end", reason.encode("ascii"), stamp=stamp)
        if self.log is not None:
            self.seal_segment()
        result = dict(schema=SCHEMA, plan_sha256=self.pin, records=self.rows,
                      segment_sha256=self.segments, reason=reason, diagnostics=protocol.report())
        return _write_record(self.root / "stream-seal.json", _bytes(result))


def _connect(body):
    # Separate optional acquisition dependency; no import during normal GROG use.
    import websockets
    from websockets.sync.client import connect

    _require(websockets.__version__ == "16.0", "stream requires reviewed websockets 16.0")
    return connect(
        ENDPOINT, ssl=ssl.create_default_context(), proxy=None, compression=None,
        open_timeout=body["open_timeout_ms"] / 1000, close_timeout=1,
        ping_interval=None, max_size=MAX_MESSAGE, max_queue=8,
    )


def _collect(connection, journal, protocol):
    def send(raw):
        journal.add("send", raw)
        protocol.send(raw)
        connection.send(raw.decode("ascii"))

    send(HANDSHAKE)
    first = journal.first
    deadline = first[1] + journal.body["end_ms"] - first[0]
    silence = journal.body["silence_ms"]
    next_ping = first[1] + PING_MS
    while True:
        wall, mono = journal.clock.now_ms(), _system_elapsed_ms()
        _clock_check(journal.body, journal.previous, first, wall, mono, ending=True)
        last = protocol.last_tick_mono if protocol.last_tick_mono is not None else first[1]
        _require(mono - last < silence, "stream quote silence")
        if mono >= deadline or wall >= journal.body["end_ms"]:
            return "window", (wall, mono)
        if journal.rows >= journal.body["max_records"] - 1:
            return "capacity", (wall, mono)
        if protocol.handshake_ok and not protocol.subscribed:
            send(SUBSCRIBE)
            continue
        if protocol.subscribed and mono >= next_ping:
            send(PING)
            next_ping = mono + PING_MS
            continue
        wait = min(deadline, last + silence,
                   next_ping if protocol.subscribed else deadline) - mono
        if wait <= 0:
            continue
        try:
            message = connection.recv(timeout=wait / 1000)
        except TimeoutError:
            continue
        stamp = journal.clock.now_ms(), _system_elapsed_ms()
        if type(message) is bytes:
            journal.add("binary", message, stamp=stamp)
            raise ValueError("binary hub message not supported")
        _require(type(message) is str, "hub message type")
        raw = message.encode("utf-8")
        # Persist before any JSON parsing, including malformed or unknown messages.
        receipt = journal.add("recv", raw, stamp=stamp)
        _require(receipt[1] - last < silence, "stream quote silence")
        protocol.receive(raw, *receipt)


def capture_stream(directory: Path, output: Path, *, expected_sha256: str, rights_reviewed=False):
    """Explicitly acknowledged, one connection only; never retries or reconnects."""
    _require(rights_reviewed is True, "explicit original rights review required")
    body, raw, reference, evidence = _plan(directory, expected_sha256)
    _require(body["start_ms"] <= SystemClock().now_ms() < body["end_ms"], "stream launch window")
    parent = _directory(output.parent)
    output = parent / output.name
    _require(not output.exists() and not output.is_symlink(), "new stream directory required")
    _require(not output.is_relative_to(_directory(directory)), "separate stream directory")
    output.mkdir(mode=0o700)
    _sync_directory(parent)
    _write_record(output / "stream-plan.json", raw)
    for name, data in evidence.items():
        _write_record(output / (name + ".evidence"), data)
    journal = Transcript(output, body, expected_sha256)
    protocol = Protocol(reference, body["max_age_ms"])
    try:
        journal.add("begin", b"")
        with _connect(body) as connection:
            reason, end_stamp = _collect(connection, journal, protocol)
        _require(protocol.ack and protocol.ticks > 0, "stream incomplete subscription")
        pin = journal.finish(reason, protocol, end_stamp)
    finally:
        journal.close()
    return inspect_stream(output, expected_sha256=expected_sha256, seal_sha256=pin)


def inspect_stream(directory: Path, *, expected_sha256: str, seal_sha256: str):
    """Verify every segment, raw application message, ordering and diagnostic result."""
    return _inspect_stream(directory, expected_sha256=expected_sha256, seal_sha256=seal_sha256)


def _inspect_stream(directory, *, expected_sha256, seal_sha256, consume=None):
    # Internal projection visitor. Discard provisional state on any failure.
    root = _directory(directory)
    body, _, reference, _ = _plan(root, expected_sha256)
    seal, _ = _read_record(root / "stream-seal.json", seal_sha256, 65536)
    _require(set(seal) == {
        "schema", "plan_sha256", "records", "segment_sha256", "reason", "diagnostics",
    } and seal["schema"] == SCHEMA and seal["plan_sha256"] == expected_sha256
        and seal["reason"] in ("window", "capacity"), "stream seal schema")
    pins = seal["segment_sha256"]
    _uint("stream sealed records", seal["records"], 1)
    _require(seal["records"] <= body["max_records"] and type(pins) is list
             and len(pins) == (seal["records"] + SEGMENT_ROWS - 1) // SEGMENT_ROWS,
             "stream seal bounds")
    protocol = Protocol(reference, body["max_age_ms"])
    first = previous = None
    seq = 0
    prior = expected_sha256
    for index, pin in enumerate(pins, 1):
        segment, _ = _read_record(root / f"seal-{index:04d}.json", pin, 65536)
        end = min(index * SEGMENT_ROWS, seal["records"])
        _require(set(segment) == {"schema", "plan_sha256", "segment", "previous",
                                  "rows", "raw_sha256"}
                 and segment["schema"] == SCHEMA and segment["plan_sha256"] == expected_sha256
                 and segment["segment"] == index and segment["previous"] == prior
                 and segment["rows"] == end, "stream segment chain")
        with _record_stream(root / f"raw-{index:04d}.jsonl", MAX_SAMPLE_BYTES) as (_, data):
            _require(sha256(data).hexdigest() == segment["raw_sha256"], "stream raw digest")
            for line in data.splitlines(keepends=True):
                seq += 1
                row = json.loads(line)
                _require(type(row) is list and len(row) == 5 and type(row[0]) is int
                         and row[0] == seq and _bytes(row) == line, "stream record schema")
                _, direction, wall, mono, hex_data = row
                _require(type(hex_data) is str and len(hex_data) <= 2 * MAX_MESSAGE,
                         "stream record size")
                raw = bytes.fromhex(hex_data)
                _require(raw.hex() == hex_data, "stream raw encoding")
                _clock_check(body, previous, first, wall, mono, ending=direction == "end")
                if seq == 1:
                    _require(direction == "begin" and not raw, "stream begin")
                    first = wall, mono
                else:
                    last = protocol.last_tick_mono
                    _require(mono - (first[1] if last is None else last) < body["silence_ms"],
                             "stream quote silence")
                    if seq == seal["records"]:
                        _require(direction == "end" and raw == seal["reason"].encode("ascii"),
                                 "stream end")
                    elif direction == "send":
                        protocol.send(raw)
                    elif direction == "recv":
                        ticks = protocol.receive(raw, wall, mono)
                        if consume is not None:
                            for part_index, part, tick in ticks:
                                consume(seq, part_index, raw, part, tick, wall, mono)
                    else:
                        raise ValueError("unexpected stream direction")
                previous = wall, mono
        _require(seq == end, "stream segment row coverage")
        prior = pin
    _require(protocol.ack and protocol.ticks > 0
             and protocol.report() == seal["diagnostics"], "stream diagnostics mismatch")
    expected_files = {"stream-plan.json", "stream-seal.json"}
    expected_files.update(name + ".evidence" for name in EVIDENCE)
    for i in range(1, len(pins) + 1):
        expected_files.update((f"raw-{i:04d}.jsonl", f"seal-{i:04d}.json"))
    _require({p.name for p in root.iterdir()} == expected_files, "unexpected stream files")
    if seal["reason"] == "capacity":
        _require(seq == body["max_records"], "stream capacity mismatch")
    else:
        _require(previous[0] >= body["end_ms"] or
                 previous[1] - first[1] >= body["end_ms"] - first[0], "stream window mismatch")
    return dict(
        seal, seal_sha256=seal_sha256, reference=asdict(reference) | {
            "price_tick": str(reference.price_tick),
        }, transport_linkage_pass=True, rights_verified=False,
        qualified=False, external_entry_enabled=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("capture", "inspect"):
        p = commands.add_parser(name, allow_abbrev=False)
        p.add_argument("directory", type=Path)
        p.add_argument("--plan-sha256", required=True)
        if name == "capture":
            p.add_argument("output", type=Path)
            p.add_argument("--rights-reviewed", action="store_true")
        else:
            p.add_argument("--seal-sha256", required=True)
    args = parser.parse_args()
    try:
        if args.command == "capture":
            result = capture_stream(args.directory, args.output, expected_sha256=args.plan_sha256,
                                    rights_reviewed=args.rights_reviewed)
        else:
            result = inspect_stream(args.directory, expected_sha256=args.plan_sha256,
                                    seal_sha256=args.seal_sha256)
    except (ValueError, OSError, KeyError, TypeError, ArithmeticError, ImportError) as exc:
        print(f"Reference stream blocked: {type(exc).__name__}", file=sys.stderr)
        return 1
    print(canonical_json(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
