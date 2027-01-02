"""I3b1: bounded reference stream custody; every network call is replaced."""

import json
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from types import ModuleType

import pytest

from grog.v2 import biquote_stream as stream
from grog.v2 import biquote_supervisor as supervisor
from grog.v2.indicative_history import HistorySegment, WarmupHistory
from grog.v2.indicative_model import BiquoteReference
from grog.v2.indicative_replay import IndicativeReplay
from grog.v2.market_ingress import DeliveryMode, MarketJournal
from grog.v2.market_review import EVIDENCE
from grog.v2.market_supervisor import StepClock
from grog.v2.paired_operator import _bytes
from grog.v2.strategy import HOUR, SessionWindow
from grog.v2.stream_model import StreamModelPlan, project_stream

BASE = 1798800000000
UPSTREAM = "fixture.example"


def hub(body):
    return json.dumps(body, separators=(",", ":")) + "\x1e"


def tick(bid=4000.001, **changes):
    row = dict(
        symbol="XAUUSD", source=UPSTREAM,
        timestamp=datetime.fromtimestamp(BASE // 1000, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        bid=bid, ask=4000.003,
    )
    row.update(changes)
    return hub(dict(type=1, target="ReceiveTick", arguments=[row]))


def plan(tmp_path, **changes):
    root = tmp_path / "plan"
    root.mkdir()
    pins = {}
    for name in EVIDENCE:
        raw = f"FIXTURE ONLY: {name}".encode()
        (root / (name + ".evidence")).write_bytes(raw)
        pins[name] = sha256(raw).hexdigest()
    body = dict(
        schema=stream.SCHEMA, endpoint=stream.ENDPOINT,
        reference=dict(upstream=UPSTREAM, epoch="fixture", price_tick=".001"),
        evidence=pins, start_ms=BASE, end_ms=BASE + 6000,
        max_records=8, open_timeout_ms=1000, silence_ms=10000,
        max_age_ms=2000, max_clock_drift_ms=1,
    )
    body.update(changes)
    raw = _bytes(body)
    (root / "stream-plan.json").write_bytes(raw)
    return root, tmp_path / "capture", sha256(raw).hexdigest()


class Socket:
    def __init__(self, clock, messages):
        self.clock = clock
        self.messages = iter(messages)
        self.sent = []
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.closed = True

    def send(self, value):
        self.sent.append(value)

    def recv(self, *, timeout):
        try:
            message = next(self.messages)
        except StopIteration:
            self.clock.advance_to(self.clock.now_ms() + round(timeout * 1000))
            raise TimeoutError from None
        delay, message = message if isinstance(message, tuple) else (100, message)
        self.clock.advance_to(self.clock.now_ms() + delay)
        return message


def fake(monkeypatch, messages, *, clock=None):
    clock = clock if clock is not None else StepClock(BASE)
    socket = Socket(clock, messages)
    monkeypatch.setattr(stream, "SystemClock", lambda: clock)
    monkeypatch.setattr(stream, "_system_elapsed_ms", clock.elapsed_ms)
    monkeypatch.setattr(stream, "_connect", lambda body: socket)
    monkeypatch.setattr(stream, "SEGMENT_ROWS", 4)
    return socket


def handshake():
    return [hub({}), hub(dict(type=3, invocationId="1"))]


def capture(root, output, pin):
    return stream.capture_stream(root, output, expected_sha256=pin, rights_reviewed=True)


def test_segmented_stream_preserves_all_same_second_ticks(tmp_path, monkeypatch):
    root, output, pin = plan(tmp_path)
    socket = fake(monkeypatch, [*handshake(), tick(), tick(4000.002)])
    report = capture(root, output, pin)
    assert socket.sent == [stream.HANDSHAKE.decode(), stream.SUBSCRIBE.decode()]
    assert socket.closed and report["reason"] == "capacity"
    assert report["records"] == 8 and len(report["segment_sha256"]) == 2
    assert report["diagnostics"]["ticks"] == 2
    assert report["diagnostics"]["same_second"] == 1
    assert report["diagnostics"]["unknown_freshness"] == 2
    assert report["diagnostics"]["subscription_ack"]
    assert not report["qualified"] and not report["external_entry_enabled"]
    assert not report["rights_verified"] and report["transport_linkage_pass"]
    rows = [
        json.loads(line) for path in sorted(output.glob("raw-*.jsonl"))
        for line in path.read_bytes().splitlines()
    ]
    originals = [bytes.fromhex(row[4]) for row in rows if row[1] == "recv"]
    assert originals == [m.encode() for m in [*handshake(), tick(), tick(4000.002)]]
    before = {p.name: p.read_bytes() for p in output.iterdir()}
    assert stream.inspect_stream(
        output, expected_sha256=pin, seal_sha256=report["seal_sha256"],
    ) == report
    assert {p.name: p.read_bytes() for p in output.iterdir()} == before
    raw = output / "raw-0002.jsonl"
    raw.write_bytes(raw.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="stream raw digest"):
        stream.inspect_stream(output, expected_sha256=pin, seal_sha256=report["seal_sha256"])


def test_window_shutdown_without_fabricated_quote(tmp_path, monkeypatch):
    root, output, pin = plan(tmp_path, max_records=16)
    socket = fake(monkeypatch, [*handshake(), tick()])
    report = capture(root, output, pin)
    assert socket.closed and report["reason"] == "window"
    assert report["diagnostics"]["ticks"] == 1 and report["records"] == 7


def test_stream_ping_does_not_count_as_quote(tmp_path, monkeypatch):
    root, output, pin = plan(tmp_path, max_records=16, silence_ms=2000)
    socket = fake(monkeypatch, [*handshake(), hub(dict(type=6))])
    with pytest.raises(ValueError, match="stream quote silence"):
        capture(root, output, pin)
    assert socket.closed and not (output / "stream-seal.json").exists()
    assert any(p.name.startswith("raw-") for p in output.iterdir())


@pytest.mark.parametrize("message,reason", [
    (b"binary", "binary hub message"),
    ('{"type":1,"type":1}\x1e', "duplicate biquote JSON field"),
    (hub(dict(type=7, allowReconnect=True)), "hub closed"),
    (tick(source="other.example"), "stream source identity"),
    (tick(4000.004), "crossed stream quote"),
    (hub(dict(type=1, target="ReceiveTrade", arguments=[{}])), "unexpected hub invocation"),
])
def test_invalid_received_message_is_retained_without_seal(
    tmp_path, monkeypatch, message, reason,
):
    root, output, pin = plan(tmp_path, max_records=16)
    socket = fake(monkeypatch, [*handshake(), message])
    with pytest.raises(ValueError, match=reason):
        capture(root, output, pin)
    assert socket.closed and not (output / "stream-seal.json").exists()
    raw = message if isinstance(message, bytes) else message.encode()
    rows = [
        json.loads(line) for path in sorted(output.glob("raw-*.jsonl"))
        for line in path.read_bytes().splitlines()
    ]
    assert bytes.fromhex(rows[-1][4]) == raw


def test_stale_and_future_ticks_remain_diagnostic(tmp_path, monkeypatch):
    root, output, pin = plan(tmp_path)
    future = datetime.fromtimestamp(BASE // 1000 + 5, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    fake(monkeypatch, [
        *handshake(),
        tick(marketState="closed", stale=True, quoteAgeSeconds=5),
        tick(timestamp=future, marketState="open", stale=False, quoteAgeSeconds=0),
    ])
    report = capture(root, output, pin)
    assert report["diagnostics"]["stale"] == 1
    assert report["diagnostics"]["clock_conflicts"] == 1
    assert not report["qualified"]


def test_review_pin_and_no_overwrite(tmp_path, monkeypatch):
    root, output, pin = plan(tmp_path)
    socket = fake(monkeypatch, [*handshake(), tick(), tick()])
    with pytest.raises(ValueError, match="explicit original rights review"):
        stream.capture_stream(root, output, expected_sha256=pin)
    with pytest.raises(ValueError, match="record digest"):
        capture(root, output, "a" * 64)
    assert not socket.sent and not output.exists()
    capture(root, output, pin)
    with pytest.raises(ValueError, match="new stream directory"):
        capture(root, output, pin)


def test_sealed_run_rejects_unaccounted_files(tmp_path, monkeypatch):
    root, output, pin = plan(tmp_path)
    fake(monkeypatch, [*handshake(), tick(), tick()])
    report = capture(root, output, pin)
    (output / "raw-0003.jsonl").write_bytes(b"partial")
    with pytest.raises(ValueError, match="unexpected stream files"):
        stream.inspect_stream(output, expected_sha256=pin, seal_sha256=report["seal_sha256"])


def test_transport_dependency_and_fixed_verified_endpoint(monkeypatch):
    ws = ModuleType("websockets")
    ws.__version__ = "16.0"
    sync = ModuleType("websockets.sync")
    client = ModuleType("websockets.sync.client")
    calls = []

    def connect(endpoint, **kwargs):
        calls.append((endpoint, kwargs))
        return "fixture connection"

    client.connect = connect
    for module in (ws, sync, client):
        monkeypatch.setitem(sys.modules, module.__name__, module)
    assert stream._connect({"open_timeout_ms": 1000}) == "fixture connection"
    endpoint, kwargs = calls[0]
    assert endpoint == stream.ENDPOINT
    assert kwargs["ssl"].check_hostname and kwargs["proxy"] is None
    assert kwargs["compression"] is None and kwargs["max_size"] == stream.MAX_MESSAGE
    assert kwargs["open_timeout"] == 1 and kwargs["close_timeout"] == 1
    ws.__version__ = "15.0"
    with pytest.raises(ValueError, match="reviewed websockets"):
        stream._connect({"open_timeout_ms": 1000})
    assert len(calls) == 1


def fresh_tick(at=BASE, bid=4000.001, **changes):
    fields = dict(
        timestamp=datetime.fromtimestamp(at // 1000, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        marketState="open", stale=False, quoteAgeSeconds=0,
    )
    fields.update(changes)
    return tick(bid, **fields)


def modeled(root, output, pin, report):
    model = StreamModelPlan(
        BiquoteReference(UPSTREAM, "fixture", Decimal(".001")), pin,
        2, Decimal(".01"), 2, 6000, 10,
    )
    return model, report["seal_sha256"]


def test_sealed_stream_model_uses_first_received_price_and_original_hashes(tmp_path, monkeypatch):
    root, output, pin = plan(tmp_path, max_records=16)
    first, second = fresh_tick(), fresh_tick(bid=4000.002)
    third = fresh_tick(BASE + 1000, bid=4000.002)
    fake(monkeypatch, [*handshake(), first, second, (900, third)])
    report = capture(root, output, pin)
    model, seal = modeled(root, output, pin, report)
    before = {p.name: p.read_bytes() for p in output.iterdir()}
    result = project_stream(output, model, expected_model_sha256=model.key,
                            capture_seal_sha256=seal)
    rows = result.series.observations
    assert result.observed_ticks == 3 and result.sampled_out == 1
    assert [r.source_event_ms for r in rows] == [BASE, BASE + 1000]
    assert [r.received_ms for r in rows] == [BASE + 300, BASE + 1300]
    assert [r.bid_ticks for r in rows] == [4000001, 4000002]
    assert rows[0].original_raw_sha256 == sha256(first.encode()).hexdigest()
    assert rows[0].original_payload_sha256 == sha256(first[:-1].encode()).hexdigest()
    assert rows[0].hypothetical_bid_steps == rows[1].hypothetical_ask_steps == 2
    assert not result.series.qualified and not result.series.external_entry_enabled
    assert {p.name: p.read_bytes() for p in output.iterdir()} == before

    replay = IndicativeReplay(output, model, model.key, seal, 1, 2000, 6000)
    clock = StepClock()
    journal = MarketJournal.create(
        tmp_path / "modeled.grogmarket", replay.policy, clock, clock.elapsed_ms, model=replay,
    )
    for frame in replay.frames:
        clock.advance_to(frame.quote.stamp.received_time_ms)
        receipt = journal.append(*frame.delivery, DeliveryMode.CURRENT)
        assert receipt.status == "current"
    assert journal.verify().sequence == 2
    with pytest.raises(ValueError, match="original indicative model"):
        MarketJournal(journal.path, replay.policy, clock, clock.elapsed_ms)
    file = output / "raw-0002.jsonl"
    file.write_bytes(file.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="stream raw digest"):
        replay.verify_origin()


@pytest.mark.parametrize("bad,reason", [
    (tick(), "explicit fresh open quote"),
    (fresh_tick(stale=True), "explicit fresh open quote"),
    (fresh_tick(marketState="closed"), "explicit fresh open quote"),
    (fresh_tick(quoteAgeSeconds=3), "explicit fresh open quote"),
    (fresh_tick(bid=4000.003), "stream model spread"),
    (fresh_tick(ask=4000.020), "stream model spread"),
])
def test_stream_model_vetoes_even_sampled_out_faults(tmp_path, monkeypatch, bad, reason):
    root, output, pin = plan(tmp_path, max_records=16)
    fake(monkeypatch, [*handshake(), fresh_tick(), bad, (900, fresh_tick(BASE + 1000))])
    report = capture(root, output, pin)
    model, seal = modeled(root, output, pin, report)
    with pytest.raises(ValueError, match=reason):
        project_stream(output, model, expected_model_sha256=model.key, capture_seal_sha256=seal)


def test_stream_model_rejects_bad_pin_and_early_capacity_cutoff(tmp_path, monkeypatch):
    root, output, pin = plan(tmp_path, max_records=8, end_ms=BASE + 10000)
    fake(monkeypatch, [*handshake(), fresh_tick(), (900, fresh_tick(BASE + 1000))])
    report = capture(root, output, pin)
    model, seal = modeled(root, output, pin, report)
    with pytest.raises(ValueError, match="stream model pin"):
        project_stream(output, model, expected_model_sha256="a" * 64, capture_seal_sha256=seal)
    with pytest.raises(ValueError, match="stream model closing coverage"):
        project_stream(output, model, expected_model_sha256=model.key, capture_seal_sha256=seal)


def test_stream_history_rebuild_keeps_active_receipt_bound(tmp_path, monkeypatch):
    clock = StepClock(BASE)
    originals = []
    for i in range(2):
        parent = tmp_path / str(i)
        parent.mkdir()
        at = BASE + i * 6000
        root, output, pin = plan(
            parent, start_ms=at, end_ms=at + 6000, max_records=16,
        )
        fake(monkeypatch, [*handshake(), fresh_tick(at), (900, fresh_tick(at + 1000))],
             clock=clock)
        report = capture(root, output, pin)
        model, seal = modeled(root, output, pin, report)
        originals.append(HistorySegment(output, model, model.key, seal))
    previous, active = originals
    history = WarmupHistory(
        (previous,), (SessionWindow(BASE, BASE + HOUR, BASE + HOUR),),
        BASE, 6000, 2000, 1,
    )
    replay = IndicativeReplay(
        active.directory, active.plan, active.model_sha256, active.seal_sha256,
        1, 2000, 6000, history=history,
    )
    assert replay.history_proof.rows == 2
    assert len(replay.frames) == 2 and replay.frames[0].quote.stamp.arrival_sequence == 1
    assert replay.history_proof.last_event_ms == BASE + 1000
    wrong = replace(history, max_gap_ms=4000)
    with pytest.raises(ValueError, match="history quality bounds"):
        replace(replay, history=wrong)


def supervised_fixture(tmp_path, monkeypatch):
    root, output, pin = plan(tmp_path)
    socket = fake(monkeypatch, [*handshake(), tick(), tick(4000.002)])
    monkeypatch.setattr(supervisor, "SystemClock", lambda: socket.clock)
    monkeypatch.setattr(supervisor, "_system_elapsed_ms", socket.clock.elapsed_ms)
    return root, output, pin, socket


@pytest.mark.parametrize("fault", [
    None, "outcome-pin", "launch", "plan", "transcript", "extra-file", "missing-outcome",
])
def test_supervised_acquisition_rechecks_original_child_transcript(tmp_path, monkeypatch, fault):
    root, output, pin, socket = supervised_fixture(tmp_path, monkeypatch)
    preview = supervisor.preflight(root, expected_sha256=pin)
    assert preview["rights_review_required"] and not output.exists()
    commands = []

    def child(command, **kwargs):
        commands.append(command)
        assert command[:5] == [sys.executable, "-I", "-m", "grog.v2.biquote_stream", "capture"]
        assert command[-3:] == ["--plan-sha256", pin, "--rights-reviewed"]
        assert kwargs["timeout"] == 16
        assert kwargs["stdin"] == subprocess.DEVNULL and kwargs["capture_output"]
        result = capture(output / "plan", output / "transcript", pin)
        return subprocess.CompletedProcess(command, 0, stdout=_bytes(result), stderr=b"")

    monkeypatch.setattr(supervisor.subprocess, "run", child)
    report = supervisor.supervise(root, output, expected_sha256=pin, rights_reviewed=True)
    assert report["status"] == "COMPLETED" and len(commands) == 1 and socket.closed
    assert not report["qualified"] and not report["external_entry_enabled"]
    launch = (output / "launch.json").read_bytes()
    assert sha256(launch).hexdigest() == report["launch_sha256"]
    assert sha256((output / "outcome.json").read_bytes()).hexdigest() == report["outcome_sha256"]
    assert stream.inspect_stream(
        output / "transcript", expected_sha256=pin, seal_sha256=report["stream_seal_sha256"],
    )["transport_linkage_pass"]
    assert (root / "stream-plan.json").read_bytes() == (
        output / "plan" / "stream-plan.json"
    ).read_bytes()

    outcome_pin = report["outcome_sha256"]
    if fault == "outcome-pin":
        outcome_pin = "a" * 64
    elif fault == "launch":
        (output / "launch.json").write_bytes(launch + b"\n")
    elif fault == "plan":
        (output / "plan" / "rights.evidence").write_bytes(b"changed")
    elif fault == "transcript":
        raw = output / "transcript" / "raw-0001.jsonl"
        raw.write_bytes(raw.read_bytes() + b"\n")
    elif fault == "extra-file":
        (output / "unexpected").write_bytes(b"not part of the attempt")
    elif fault == "missing-outcome":
        (output / "outcome.json").unlink()

    before = {p.relative_to(output): p.read_bytes()
              for p in output.rglob("*") if p.is_file()}
    if fault is None:
        checked = supervisor.inspect_attempt(
            output, expected_sha256=pin, outcome_sha256=outcome_pin,
        )
        assert checked["attempt_linkage_pass"] is True
        assert checked["transcript"]["transport_linkage_pass"] is True
        assert not checked["qualified"] and not checked["external_entry_enabled"]
    else:
        with pytest.raises(ValueError, match={
            "outcome-pin": "record digest",
            "launch": "record digest",
            "plan": "stream evidence digest",
            "transcript": "stream raw digest",
            "extra-file": "unexpected or incomplete supervision files",
            "missing-outcome": "unexpected or incomplete supervision files",
        }[fault]):
            supervisor.inspect_attempt(
                output, expected_sha256=pin, outcome_sha256=outcome_pin,
            )
    assert len(commands) == 1
    assert {p.relative_to(output): p.read_bytes()
            for p in output.rglob("*") if p.is_file()} == before


def test_supervisor_timeout_keeps_partial_transcript_and_refuses_repeat(tmp_path, monkeypatch):
    root, output, pin, socket = supervised_fixture(tmp_path, monkeypatch)
    calls = []

    def timeout(command, **kwargs):
        calls.append(command)
        transcript = output / "transcript"
        transcript.mkdir()
        (transcript / "raw-0001.jsonl").write_bytes(b"interrupted")
        socket.clock.advance_to(BASE + 16000)
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(supervisor.subprocess, "run", timeout)
    report = supervisor.supervise(root, output, expected_sha256=pin, rights_reviewed=True)
    assert report["status"] == "TIMED_OUT" and report["stream_seal_sha256"] is None
    assert report["child_returncode"] is None and not report["qualified"]
    assert (output / "transcript" / "raw-0001.jsonl").read_bytes() == b"interrupted"
    with pytest.raises(ValueError, match="supervision outcome not completed"):
        supervisor.inspect_attempt(
            output, expected_sha256=pin, outcome_sha256=report["outcome_sha256"],
        )
    with pytest.raises(ValueError, match="new supervision directory"):
        supervisor.supervise(root, output, expected_sha256=pin, rights_reviewed=True)
    assert len(calls) == 1


@pytest.mark.parametrize("code,stdout", [(1, b""), (0, b"{}\n"), (0, b"not JSON")])
def test_supervisor_failed_child_cannot_certify_capture(
    tmp_path, monkeypatch, code, stdout,
):
    root, output, pin, _ = supervised_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(
        supervisor.subprocess, "run",
        lambda command, **kwargs: subprocess.CompletedProcess(
            command, code, stdout=stdout, stderr=b"",
        ),
    )
    report = supervisor.supervise(root, output, expected_sha256=pin, rights_reviewed=True)
    assert report["status"] == "FAILED" and report["stream_seal_sha256"] is None
    assert report["child_returncode"] == code


def test_supervisor_gates_before_any_child_or_output(tmp_path, monkeypatch):
    root, output, pin, socket = supervised_fixture(tmp_path, monkeypatch)

    def forbidden(*args, **kwargs):
        pytest.fail("unexpected subprocess")

    monkeypatch.setattr(supervisor.subprocess, "run", forbidden)
    with pytest.raises(ValueError, match="explicit original rights review"):
        supervisor.supervise(root, output, expected_sha256=pin)
    with pytest.raises(ValueError, match="record digest"):
        supervisor.supervise(root, output, expected_sha256="a" * 64, rights_reviewed=True)
    socket.clock.advance_to(BASE + 6000)
    with pytest.raises(ValueError, match="supervisor launch window"):
        supervisor.supervise(root, output, expected_sha256=pin, rights_reviewed=True)
    assert not output.exists()
