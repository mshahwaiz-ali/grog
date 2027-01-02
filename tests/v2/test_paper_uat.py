"""P5: native CLI/process UAT, crash containment and pinned adverse paper fixtures."""

import json
import multiprocessing
import signal
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import replace
from fractions import Fraction
from hashlib import sha256

import pytest
from execution_evidence import assert_no_new_dispatch, read_execution

from grog.v2 import paper, paper_report, paper_series, research
from grog.v2.ingest import _decode
from grog.v2.lifecycle import Lifecycle, Report
from grog.v2.risk import Gate


def _cli(path, action, *args, expected=0):
    completed = subprocess.run(
        [sys.executable, "-m", "grog.v2.paper_series", action, str(path), *args],
        capture_output=True, text=True, timeout=45, check=False)
    assert completed.returncode == expected, (completed.stdout, completed.stderr)
    return json.loads(completed.stdout) if completed.stdout else None, completed.stderr


def _receipt_args(pins):
    return [value for name, pin in pins.items() for value in ("--receipt-tip", f"{name}={pin}")]


def _linked(events):
    return {e["window"]: e["receipt"]["tip"] for e in events if e["event"] == "linked"}


def _snapshot(path):
    return {str(p.relative_to(path)): sha256(p.read_bytes()).hexdigest()
            for p in path.rglob("*") if p.is_file()}


def test_native_cli_complete_and_restart_inspection(tmp_path):
    path = tmp_path / "series"
    initial = _snapshot(tmp_path)
    preflight, _ = _cli(path, "preflight")
    pin = preflight["plan_sha256"]
    assert _snapshot(tmp_path) == initial
    _cli(path, "start", "--sha256", "0" * 64, expected=1)
    assert not path.exists()
    result, stderr = _cli(path, "start", "--sha256", pin)
    events = [json.loads(line) for line in stderr.splitlines()]
    pins = _linked(events)
    assert result["state"] == "COMPLETE" and len(pins) == 3
    assert not result["qualified"] and not result["external_entry_enabled"]
    before = _snapshot(path)
    checked, _ = _cli(path, "inspect", "--sha256", pin, "--chain-tip", result["chain_tip"],
                      *_receipt_args(pins))
    assert checked["state"] == "VERIFIED_COMPLETE"
    assert checked["verified_receipts"] == 3 and not checked["exposure_verified"]
    assert [Fraction(row["closing"]) for row in checked["statement"]] == [
        Fraction(499961, 5), Fraction(499961, 5), Fraction(499922, 5)]
    assert [row["trips"] for row in checked["statement"]] == [1, 0, 1]
    assert Fraction(checked["report"]["performance"]["totals"]["fees"]) == 16
    assert _snapshot(path) == before
    _cli(path, "start", "--sha256", pin, expected=1)
    _cli(path, "inspect", "--sha256", pin, "--chain-tip", result["chain_tip"],
         *_receipt_args({"epoch-01": pins["epoch-01"]}), expected=1)
    assert _snapshot(path) == before


def _worker(path, pin, stage, send, release):
    """Test-only barrier at a committed operation, never an alternative execution path."""
    paused = False

    def pause(name, **values):
        nonlocal paused
        if name != stage or paused:
            return
        paused = True
        send.send(dict(event="uat-barrier", stage=name, **values))
        if not release.wait(40):
            raise RuntimeError("UAT barrier timeout")

    dispatch, quote = Gate.dispatch, Lifecycle.quote

    def after_dispatch(gate, *args, **kwargs):
        result = dispatch(gate, *args, **kwargs)
        pause("dispatch")
        return result

    def after_quote(life, source, event, **kwargs):
        result = quote(life, source, event, **kwargs)
        if result.position:
            pause("position", position=result.position, protected=result.protected,
                  stop=result.stop, at=event.stamp.received_time_ms)
        return result

    def announce(event):
        send.send(event)
        if event["event"] == "linked":
            pause("linked")
        elif event["event"] == "receipt":
            pause("receipt")

    Gate.dispatch = after_dispatch
    Lifecycle.quote = after_quote
    try:
        result = paper_series.start(path, expected_sha256=pin, announce=announce)
        send.send(dict(event="uat-result", result=result))
    finally:
        send.close()


@contextmanager
def _paused_worker(path, pin, stage):
    ctx = multiprocessing.get_context("spawn")
    recv, send = ctx.Pipe(duplex=False)
    release = ctx.Event()
    child = ctx.Process(target=_worker, args=(path, pin, stage, send, release))
    child.start()
    send.close()
    try:
        events = []
        while True:
            assert recv.poll(30), "missing committed UAT barrier"
            event = recv.recv()
            if event["event"] == "uat-barrier":
                assert event["stage"] == stage
                yield child, recv, release, events, event
                break
            assert event["event"] != "uat-result", "worker finished before barrier"
            events.append(event)
    finally:
        if child.is_alive():
            child.kill()
        child.join(timeout=10)
        recv.close()
        assert not child.is_alive(), "UAT child failed to stop"


def _finish(child, recv, release):
    release.set()
    while True:
        assert recv.poll(30), "missing UAT result"
        event = recv.recv()
        if event["event"] == "uat-result":
            child.join(timeout=10)
            assert child.exitcode == 0
            return event["result"]


def _risk(path):
    return path / "epoch-01" / "account.grogrisk"


def _reports(path):
    return [Report.decode(raw) for _, raw in read_execution(_risk(path))["reports"]]


def test_independent_process_boundary_stop(tmp_path):
    path = tmp_path / "series"
    pin = paper_series.preflight(path)["plan_sha256"]
    with _paused_worker(path, pin, "linked") as (child, recv, release, events, _):
        observed, _ = _cli(path, "status", "--sha256", pin)
        assert observed["writer_active"] and observed["observed_admissions"] == 1
        _cli(path, "inspect", "--sha256", pin, "--chain-tip", events[-1]["chain_tip"],
             *_receipt_args(_linked(events)), expected=1)
        stop, _ = _cli(path, "halt", "--sha256", pin)
        assert stop["halt_requested"] and not stop["exposure_verified"]
        result = _finish(child, recv, release)
    assert result["state"] == "STOPPED_AT_BOUNDARY" and len(result["receipts"]) == 1
    assert not (path / "epoch-02").exists()
    final, _ = _cli(path, "inspect", "--sha256", pin, "--chain-tip", result["chain_tip"],
                    *_receipt_args(_linked(events)))
    assert final["state"] == "STOPPED_AT_BOUNDARY"
    assert final["statement"][0]["closing"] == "499961/5"


@pytest.mark.parametrize("stage", ["dispatch", "position"])
def test_independent_process_emergency_stop(tmp_path, stage):
    path = tmp_path / "series"
    pin = paper_series.preflight(path)["plan_sha256"]
    with _paused_worker(path, pin, stage) as (child, recv, release, _, barrier):
        before = read_execution(_risk(path))
        assert len(before["attempts"]) == 1 and len(before["intents"]) == 1
        if stage == "position":
            assert barrier["position"] == barrier["protected"] > 0 and barrier["stop"]
        else:
            assert not before["fills"]
        stop, _ = _cli(path, "emergency-halt", "--sha256", pin)
        assert stop["emergency_requested"] and not stop["exposure_verified"]
        assert read_execution(_risk(path)) == before
        result = _finish(child, recv, release)
    assert result["state"] == "BLOCKED" and result["emergency_requested"]
    assert result["receipts"][0]["reason"] == "halted"
    assert not (path / "epoch-02").exists()
    reports = _reports(path)
    if stage == "dispatch":
        assert [str(r.action) for r in reports] == ["ACK", "CANCEL_REQUEST", "CANCELLED"]
        assert all(r.deal is None for r in reports)
    else:
        reduce, = [r for r in reports if str(r.action) == "REDUCE"]
        exit_fill, = [r for r in reports if str(r.action) in ("EXIT", "STOP")]
        assert reduce.deal is None and exit_fill.deal is not None
        assert barrier["at"] == reduce.at < exit_fill.at
    assert len(read_execution(_risk(path))["attempts"]) == 1


@pytest.mark.parametrize("stage", ["dispatch", "position"])
def test_real_worker_kill_preserves_unknown_and_never_resends(tmp_path, stage):
    path = tmp_path / "series"
    pin = paper_series.preflight(path)["plan_sha256"]
    with _paused_worker(path, pin, stage) as (child, _, _, events, barrier):
        before = read_execution(_risk(path))
        if stage == "position":
            assert barrier["position"] == barrier["protected"] > 0 and barrier["stop"]
        child.kill()
        child.join(timeout=10)
        assert child.exitcode == -signal.SIGKILL
    bound = events[-1]
    assert bound["event"] == "bound"
    prior, chain = events[0]["chain_tip"], bound["chain_tip"]
    inspected, _ = _cli(path, "inspect", "--sha256", pin, "--chain-tip", chain)
    assert inspected["state"] == "RECOVERY_REQUIRED" and inspected["statement"] == []
    assert inspected["report"]["performance"] is None and not inspected["exposure_verified"]
    resolved, _ = _cli(path, "resolve-claim", "--sha256", pin, "--prior-tip", prior,
                       "--chain-tip", chain, "--registry-tip", bound["registry_tip"],
                       "--claim-sha256", bound["claim"])
    assert resolved["state"] == "RECEIPT_READY_STOPPED"
    assert resolved["receipt"]["outcome"] == research.Outcome.FAILED
    after = read_execution(_risk(path))
    assert_no_new_dispatch(before, after)
    assert after["outbox_state"] == "UNKNOWN" and after["reserved"] >= before["reserved"] > 0
    terminal = resolved["receipt"]["tip"]
    recovered, _ = _cli(path, "recover-link", "--sha256", pin, "--prior-tip", prior,
                        "--chain-tip", chain, "--registry-tip", terminal, "--kind", "incident")
    assert recovered["state"] == "RECOVERED_STOPPED"
    assert recovered["report"]["windows"][0]["risk_at_record"]["state"] == "UNKNOWN"
    assert recovered["report"]["performance"] is None
    assert_no_new_dispatch(before, read_execution(_risk(path)))
    final, _ = _cli(path, "inspect", "--sha256", pin, "--chain-tip", recovered["chain_tip"],
                    "--receipt-tip", f"epoch-01={terminal}")
    assert final["state"] == "INCIDENT_RETAINED" and final["incident_stores_verified"] == 1
    assert not final["exposure_verified"] and final["statement"] == []
    assert not (path / "epoch-02").exists()
    _cli(path, "start", "--sha256", pin, expected=1)


def test_real_worker_kill_after_receipt_recovers_without_replay(tmp_path):
    path = tmp_path / "series"
    pin = paper_series.preflight(path)["plan_sha256"]
    with _paused_worker(path, pin, "receipt") as (child, _, _, events, _):
        before = read_execution(_risk(path))
        child.kill()
        child.join(timeout=10)
        assert child.exitcode == -signal.SIGKILL
    receipt = events[-1]
    assert receipt["event"] == "receipt" and receipt["outcome"] == "COMPLETE"
    result, _ = _cli(
        path, "recover-link", "--sha256", pin, "--prior-tip", events[0]["chain_tip"],
        "--chain-tip", receipt["chain_tip"], "--registry-tip", receipt["registry_tip"],
        "--kind", "terminal")
    assert result["state"] == "RECOVERED_STOPPED" and result["report"]["linked_windows"] == 1
    assert result["report"]["performance"]["closing"] == "499961/5"
    assert read_execution(_risk(path)) == before
    assert not (path / "epoch-02").exists()


def _fault_setup(setup, fault):
    """Build new pinned test-only input before preflight, never mutate consumed quotes."""
    body, data, trigger, source, sessions, policy, strategy, friction, plan, manifest = setup
    lines = data.splitlines(keepends=True)
    assert len(lines) == 106
    if fault == "silence":
        lines = lines[:103]
    else:
        # First entry still has liquidity. Later close observations have zero bid depth,
        # except the last receipt in the delayed-liquidity fixture.
        for index in range(103, 106 if fault == "no-depth" else 105):
            q, _, _ = _decode(lines[index])
            raw = paper._bytes(["uat-depth-v1", q.stamp.arrival_sequence,
                                q.stamp.event_time_ms, q.bid_ticks, q.ask_ticks, 0, 2])
            stamp = replace(q.stamp, raw_sha256=sha256(raw).hexdigest())
            q = replace(q, stamp=stamp, bid_size_steps=0)
            lines[index] = paper._bytes([q.canonical_record(), raw.hex(), q.payload_hash])
    data = b"".join(lines)
    digest = sha256(data).hexdigest()
    source = replace(source, input_sha256=digest)
    fold = plan.folds[0]
    plan = replace(plan, folds=(replace(fold, forward=replace(fold.forward, digest=digest)),))
    manifest = replace(manifest, plan=plan.key, input_digest=digest)
    body = dict(body, plan=plan.key, attempt=manifest.key, input_sha256=digest)
    return body, data, trigger, source, sessions, policy, strategy, friction, plan, manifest


@pytest.mark.parametrize("fault", ["delayed-depth", "no-depth", "silence"])
def test_emergency_never_invents_missing_close_liquidity(tmp_path, monkeypatch, fault):
    path = tmp_path / "series"
    original_config = paper._configuration

    def configured(name, **options):
        setup = original_config(name, **options)
        if options.get("index") == 0 and options.get("series_sessions") is not None:
            return _fault_setup(setup, fault)
        return setup

    monkeypatch.setattr(paper, "_configuration", configured)
    pin = paper_series.preflight(path)["plan_sha256"]
    original_quote = Lifecycle.quote
    stop_times = []
    events = []

    def quote(life, source, event, **kwargs):
        result = original_quote(life, source, event, **kwargs)
        if result.position and not stop_times:
            stop_times.append(event.stamp.received_time_ms)
            paper_series.emergency_halt(path, expected_sha256=pin)
        return result

    monkeypatch.setattr(Lifecycle, "quote", quote)
    result = paper_series.start(path, expected_sha256=pin, announce=events.append)
    assert result["state"] == "BLOCKED" and result["emergency_requested"]
    assert not (path / "epoch-02").exists()
    reports = _reports(path)
    entry, = [r for r in reports if str(r.action) == "ENTRY"]
    reduction, = [r for r in reports if str(r.action) == "REDUCE"]
    assert entry.at == reduction.at == stop_times[0] and reduction.deal is None
    exits = [r for r in reports if str(r.action) in ("EXIT", "STOP")]
    receipt = result["receipts"][0]
    inspected = paper_report.inspect_series(path, expected_sha256=pin,
                                           chain_tip=result["chain_tip"],
                                           receipt_tips=_linked(events))
    if fault == "delayed-depth":
        exit_fill, = exits
        # The final event is at +13, and is delivered at +14; entry at +5.
        assert exit_fill.at == entry.at + 9 and exit_fill.deal is not None
        assert receipt["reason"] == "halted" and len(inspected["statement"]) == 1
    else:
        assert not exits
        assert receipt["reason"] == "unresolved exposure"
        assert inspected["state"] == "INCIDENT_RETAINED"
        assert inspected["statement"] == [] and inspected["report"]["performance"] is None
        assert inspected["incident_stores_verified"] == 1
    assert not inspected["exposure_verified"]
    assert len(read_execution(_risk(path))["attempts"]) == 1
