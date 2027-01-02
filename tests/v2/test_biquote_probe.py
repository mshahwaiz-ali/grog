"""I3a: fixed HTTPS transport and bounded probe custody, without network I/O."""

import json
import subprocess
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256

import pytest

from grog.v2 import _biquote_http, biquote_probe, market_capture
from grog.v2.biquote_probe import ProbeError, inspect_probe, preflight_probe, run_probe
from grog.v2.domain import _digest
from grog.v2.indicative_model import REST_ENDPOINT, BiquoteReference
from grog.v2.market_capture import PLAN_SCHEMA
from grog.v2.market_review import EVIDENCE, SCHEMA
from grog.v2.market_supervisor import StepClock
from grog.v2.paired_operator import _bytes

BASE = 1798800000000
REF = BiquoteReference("fixture.example", "probe-fixture", Decimal(".001"))


def plan(tmp_path, *, change=None):
    root = tmp_path / "plan"
    root.mkdir()
    evidence = {}
    for name in EVIDENCE:
        raw = f"TEST ONLY: {name}".encode()
        (root / (name + ".evidence")).write_bytes(raw)
        evidence[name] = sha256(raw).hexdigest()
    capture = dict(
        schema=PLAN_SCHEMA, clock_mode="SYSTEM", max_rows=3, max_clock_drift_ms=1,
        review=dict(
            schema=SCHEMA, source_sha256=_digest(REF.stream.record()),
            grid_sha256=REF.grid.fingerprint, role="REFERENCE", first_source_sequence=0,
            start_ms=BASE, end_ms=BASE + 16000, min_rows=3, max_gap_ms=6000,
            max_age_ms=2000, max_spread_ticks=10, evidence=evidence,
        ),
    )
    raw = _bytes(capture)
    (root / "capture-plan.json").write_bytes(raw)
    body = dict(
        schema=biquote_probe.SCHEMA, endpoint=REST_ENDPOINT,
        capture_plan_sha256=sha256(raw).hexdigest(), rights_sha256=evidence["rights"],
        reference=dict(upstream=REF.upstream, epoch=REF.epoch, price_tick=".001"),
        requests=3, interval_ms=5000, timeout_ms=1000,
    )
    body.update(change or {})
    raw = _bytes(body)
    (root / "probe-plan.json").write_bytes(raw)
    return root, tmp_path / "capture", sha256(raw).hexdigest()


def fake_runtime(monkeypatch, *, fail=False, stale=False, late=False):
    clock = StepClock(BASE)
    calls = []
    for module in (biquote_probe, market_capture):
        monkeypatch.setattr(module, "SystemClock", lambda: clock)
        monkeypatch.setattr(module, "_system_elapsed_ms", clock.elapsed_ms)

    def pause(seconds):
        clock.advance_to(clock.now_ms() + round(seconds * 1000))

    def request(timeout):
        assert timeout == 1000
        calls.append(clock.now_ms())
        if fail and len(calls) == 2:
            raise ProbeError("HTTP 429")
        clock.advance_to(clock.now_ms() + (1001 if late else 100))
        at = clock.now_ms() // 1000
        return json.dumps(dict(
            symbol="XAUUSD", source=REF.upstream,
            timestamp=datetime.fromtimestamp(at, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            bid=4000.001, ask=4000.003, marketState="open", stale=stale,
            quoteAgeSeconds=0,
        )).encode()

    monkeypatch.setattr(biquote_probe, "sleep", pause)
    monkeypatch.setattr(biquote_probe, "_request", request)
    return clock, calls


def test_probe_preserves_complete_response_and_actual_receipt_linkage(tmp_path, monkeypatch):
    root, output, pin = plan(tmp_path)
    _, calls = fake_runtime(monkeypatch)
    preview = preflight_probe(root, expected_sha256=pin)
    assert preview["rights_review_required"] and not calls and not output.exists()
    report = run_probe(root, output, expected_sha256=pin, rights_reviewed=True)
    assert calls == [BASE, BASE + 5000, BASE + 10000]
    assert report["transport_complete"] and report["transport_linkage_pass"]
    assert report["rows"] == 3 and report["capture_clock_mode"] == "SYSTEM"
    assert not report["qualified"] and not report["rights_verified"]
    assert not report["external_entry_enabled"]
    assert report["faults"] == {
        "missing_source_availability": 3, "missing_source_sequence": 3, "unknown_depth": 3,
    }
    before = {p.name: p.read_bytes() for p in output.iterdir()}
    assert inspect_probe(output, expected_sha256=pin,
                         seal_sha256=report["probe_seal_sha256"]) == report
    assert {p.name: p.read_bytes() for p in output.iterdir()} == before
    with pytest.raises(ValueError, match="new capture directory"):
        run_probe(root, output, expected_sha256=pin, rights_reviewed=True)
    assert len(calls) == 3
    file = output / "attempts.jsonl"
    file.write_bytes(file.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="probe attempt digest"):
        inspect_probe(output, expected_sha256=pin, seal_sha256=report["probe_seal_sha256"])


def test_probe_review_gate_and_window(tmp_path, monkeypatch):
    root, output, pin = plan(tmp_path)
    clock, calls = fake_runtime(monkeypatch)
    with pytest.raises(ValueError, match="explicit original rights review"):
        run_probe(root, output, expected_sha256=pin)
    clock.advance_to(BASE + 16000)
    with pytest.raises(ValueError, match="launch inside"):
        run_probe(root, output, expected_sha256=pin, rights_reviewed=True)
    assert not calls and not output.exists()


@pytest.mark.parametrize("change", [
    {"endpoint": "https://other.example/api/XAUUSD"},
    {"requests": 61}, {"interval_ms": 1000}, {"timeout_ms": 6000},
    {"rights_sha256": "a" * 64}, {"requests": True},
])
def test_probe_refuses_unpinned_scope_or_invalid_limits(tmp_path, monkeypatch, change):
    root, output, pin = plan(tmp_path, change=change)
    _, calls = fake_runtime(monkeypatch)
    with pytest.raises(ValueError):
        run_probe(root, output, expected_sha256=pin, rights_reviewed=True)
    assert not output.exists() and not calls


def test_throttle_is_durable_and_never_retried(tmp_path, monkeypatch):
    root, output, pin = plan(tmp_path)
    _, calls = fake_runtime(monkeypatch, fail=True)
    with pytest.raises(ProbeError, match="HTTP 429"):
        run_probe(root, output, expected_sha256=pin, rights_reviewed=True)
    assert len(calls) == 2
    attempts = [json.loads(row) for row in (output / "attempts.jsonl").read_bytes().splitlines()]
    assert attempts[-1][-1] == "HTTP 429" and attempts[-1][:2] == ["failed", 2]
    assert len((output / "raw.jsonl").read_bytes().splitlines()) == 1
    assert not (output / "capture-seal.json").exists()
    assert not (output / "probe-seal.json").exists()


def test_late_complete_response_retained_before_deadline_veto(tmp_path, monkeypatch):
    root, output, pin = plan(tmp_path)
    _, calls = fake_runtime(monkeypatch, late=True)
    with pytest.raises(ValueError, match="probe request deadline"):
        run_probe(root, output, expected_sha256=pin, rights_reviewed=True)
    attempts = [json.loads(row) for row in (output / "attempts.jsonl").read_bytes().splitlines()]
    assert len(calls) == 1 and attempts[-1][0] == "received"
    assert bytes.fromhex(attempts[-1][-1])
    assert not (output / "probe-seal.json").exists()


def test_stale_data_is_not_promoted_by_transport_success(tmp_path, monkeypatch):
    root, output, pin = plan(tmp_path)
    fake_runtime(monkeypatch, stale=True)
    report = run_probe(root, output, expected_sha256=pin, rights_reviewed=True)
    assert report["transport_complete"] and report["faults"]["source_flags"] == 3
    assert not report["quality_pass"] and not report["qualified"]


class Response:
    def __init__(self, status=200, body=b"{}", headers=None):
        self.status, self.body = status, body
        self.headers = headers or {"Content-Type": "application/json", "Content-Length": "2"}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def getheader(self, name, default=None):
        return self.headers.get(name, default)

    def read(self, size):
        return self.body[:size]


def fake_https(monkeypatch, response):
    calls = []

    class Connection:
        def __init__(self, host, *, timeout, context):
            assert host == "biquote.io" and timeout == 1
            assert context.check_hostname
            calls.append("connect")

        def request(self, method, path, *, headers):
            assert method == "GET"
            assert "https://" + _biquote_http.HOST + path == REST_ENDPOINT
            assert headers["Accept-Encoding"] == "identity"
            assert "Authorization" not in headers
            calls.append("request")

        def getresponse(self):
            return response

        def close(self):
            calls.append("close")

    monkeypatch.setattr(_biquote_http.http.client, "HTTPSConnection", Connection)
    return calls


def test_https_worker_exact_endpoint_and_verified_tls(monkeypatch):
    calls = fake_https(monkeypatch, Response())
    assert _biquote_http.read_tick(1000) == b"{}"
    assert calls == ["connect", "request", "close"]


@pytest.mark.parametrize("response", [
    Response(status=302), Response(status=429), Response(status=503),
    Response(headers={"Content-Type": "text/html"}),
    Response(headers={"Content-Type": "application/json", "Content-Encoding": "gzip"}),
    Response(headers={"Content-Type": "application/json", "Content-Length": "3"}),
    Response(body=b"x" * 16385, headers={"Content-Type": "application/json"}),
])
def test_https_worker_refuses_redirect_errors_and_invalid_body(monkeypatch, response):
    calls = fake_https(monkeypatch, response)
    with pytest.raises(ValueError):
        _biquote_http.read_tick(1000)
    assert calls == ["connect", "request", "close"]


def test_worker_total_deadline_and_no_retry(monkeypatch):
    calls = []

    def timeout(command, **kwargs):
        calls.append(command)
        assert "-I" in command and kwargs["timeout"] == 1
        assert kwargs["stdin"] == subprocess.DEVNULL
        raise subprocess.TimeoutExpired(command, 1)

    monkeypatch.setattr(biquote_probe.subprocess, "run", timeout)
    with pytest.raises(ProbeError, match="request deadline"):
        biquote_probe._request(1000)
    assert len(calls) == 1
