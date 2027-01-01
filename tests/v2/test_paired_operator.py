"""Cold synthetic plan execution and independently pinned checkpoint inspection."""

import json
import subprocess
import sys
from dataclasses import replace
from datetime import datetime
from hashlib import sha256
from types import SimpleNamespace

import pytest
from test_paired_forward import _configuration, _tree_bytes

from grog.v2 import paired_forward, paired_operator, trial_run
from grog.v2.event_calendar import CalendarCoverage, EventCalendar, ScheduledRelease


def _plan(tmp, *, incident=False):
    epochs, _, header = _configuration(tmp, incident=incident)
    path, work = tmp / "plan.json", tmp / "operator"
    pin = paired_operator.write_plan(path, epochs, header=header)
    return epochs, path, work, pin["plan_sha256"]


def _cli(*args):
    proc = subprocess.run(
        [sys.executable, "-B", "-S", "-m", "grog.v2.paired_operator", *map(str, args)],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout), proc.stderr


def test_cold_cli_start_and_checked_inspection(tmp_path):
    epochs, path, work, pin = _plan(tmp_path)
    before = _tree_bytes(tmp_path)
    preflight, _ = _cli("preflight", path, work, "--sha256", pin)
    assert preflight["planned_cells"] == 2 * len(epochs) == 6
    assert preflight["entry_enabled"] is preflight["input_bytes_verified"] is False
    assert _tree_bytes(tmp_path) == before
    result, stderr = _cli("start", path, work, "--sha256", pin)
    observed = [json.loads(line) for line in stderr.splitlines()]
    assert [row["ordinal"] for row in observed] == list(range(7))
    checkpoint = observed[-1]
    assert checkpoint == result["checkpoint"]
    assert sha256((work / "plan.json").read_bytes()).hexdigest() == pin
    assert result["report"]["continuity_verified"] and not result["qualified"]
    (work / "result.json").write_text('{"qualified":true}')
    before = _tree_bytes(tmp_path)
    found, _ = _cli("inspect", work, checkpoint["path"], "--sha256", checkpoint["sha256"])
    assert found == result["report"] and not found["qualified"]
    assert _tree_bytes(tmp_path) == before
    with pytest.raises(FileExistsError):
        paired_operator.start(path, expected_sha256=pin, work_root=work)


def test_plan_digest_release_input_and_storage_checks(tmp_path, monkeypatch):
    epochs, path, work, pin = _plan(tmp_path)
    with pytest.raises(ValueError, match="record digest mismatch"):
        paired_operator.preflight(path, expected_sha256="0" * 64, work_root=work)
    with monkeypatch.context() as patch:
        patch.setattr(paired_operator, "release_identity", lambda: {"changed": True})
        with pytest.raises(ValueError, match="plan release drift"):
            paired_operator.start(path, expected_sha256=pin, work_root=work)
    with monkeypatch.context() as patch:
        patch.setattr(paired_operator.os, "statvfs", lambda _: SimpleNamespace(
            f_bavail=0, f_frsize=4096, f_favail=1))
        with pytest.raises(ValueError, match="storage preflight"):
            paired_operator.start(path, expected_sha256=pin, work_root=work)
    epoch = epochs[0]
    source = epoch.root / epoch.source.input_sha256
    source.rename(source.with_suffix(".retained"))
    with pytest.raises(FileNotFoundError):
        paired_operator.start(path, expected_sha256=pin, work_root=work)
    assert not work.exists()


def test_interruption_after_checkpoint_never_restarts_or_executes_suffix(tmp_path):
    _, path, work, pin = _plan(tmp_path)
    observed = []

    def stop(record):
        observed.append(record)
        if record["ordinal"] == 1:
            raise InterruptedError

    with pytest.raises(InterruptedError):
        paired_operator.start(path, expected_sha256=pin, work_root=work, announce=stop)
    first, last = observed
    before = _tree_bytes(tmp_path)
    assert not (work / "000-S1").exists() and not (work / "result.json").exists()
    prefix = paired_operator.inspect(work, work / "checkpoints/001.json",
                                     expected_sha256=last["sha256"])
    assert prefix["paths"]["H1"]["windows"][0]["status"] == "linked flat terminal"
    assert prefix["paths"]["S1"]["windows"][0]["status"] == "not started"
    assert not prefix["continuity_verified"] and prefix["observed_h1_minus_s1_net"] is None
    with pytest.raises(ValueError, match="stale chain tip"):
        paired_operator.inspect(work, work / "checkpoints/000.json",
                                expected_sha256=first["sha256"])
    with pytest.raises(ValueError, match="record digest mismatch"):
        paired_operator.inspect(work, work / "checkpoints/001.json", expected_sha256="0" * 64)
    with pytest.raises(FileExistsError):
        paired_operator.start(path, expected_sha256=pin, work_root=work)
    assert _tree_bytes(tmp_path) == before


def test_checkpoint_storage_failure_retains_committed_cell(tmp_path, monkeypatch):
    _, path, work, pin = _plan(tmp_path)
    original = paired_operator._write_record
    observed = []

    def fail(destination, raw):
        if destination.name == "001.json":
            raise OSError("synthetic checkpoint storage failure")
        return original(destination, raw)

    with monkeypatch.context() as patch:
        patch.setattr(paired_operator, "_write_record", fail)
        with pytest.raises(OSError, match="checkpoint storage failure"):
            paired_operator.start(path, expected_sha256=pin, work_root=work,
                                  announce=observed.append)
    assert len(observed) == 1 and (work / "000-H1").is_dir()
    assert not (work / "000-S1").exists() and not (work / "result.json").exists()
    health = paired_operator.status(work, expected_sha256=pin)
    assert health["reconciliation_required"] is True
    assert health["observed_checkpoint_count_mismatch"]
    before = _tree_bytes(tmp_path)
    with pytest.raises(ValueError, match="stale chain tip"):
        paired_operator.inspect(work, work / "checkpoints/000.json",
                                expected_sha256=observed[0]["sha256"])
    assert _tree_bytes(tmp_path) == before


def test_explicit_epoch_codec_preserves_calendar_and_segments(tmp_path):
    epochs, _, _, _ = _plan(tmp_path)
    epoch = epochs[0]
    coverage = CalendarCoverage(1, 100, 0)
    release = ScheduledRelease("fixture", 0, 0, datetime(2026, 1, 2, 12), 1, 1, 1)
    calendar = EventCalendar((coverage,), (release,))
    segment = replace(epoch.source, input_sha256="3" * 64)
    revised = replace(epoch, event_calendar=calendar, segments=(epoch.source, segment))
    raw = paired_operator._bytes(paired_operator._epoch_wire(revised))
    restored = paired_operator._decode_epoch(json.loads(raw), epoch.root)
    assert restored == revised and restored.event_calendar.key == calendar.key
    assert paired_operator._bytes(paired_operator._epoch_wire(restored)) == raw


def test_plan_capacity_rejected_before_any_publication(tmp_path):
    epochs, _, header = _configuration(tmp_path)
    path = tmp_path / "oversize.json"
    with pytest.raises(ValueError, match="explicit capacity stop"):
        paired_operator.write_plan(path, epochs * 13, header=header)
    assert not path.exists()


@pytest.mark.parametrize("after_admission", [False, True])
def test_persistent_boundary_halt_from_separate_process(tmp_path, monkeypatch, after_admission):
    _, path, work, pin = _plan(tmp_path)
    observed = []

    def request_stop():
        state, _ = _cli("status", work, "--sha256", pin)
        assert state["writer_active"] and not state["halt_requested"]
        assert state["observed_admissions"] == int(after_admission)
        assert not state["exposure_verified"]
        result, _ = _cli("halt", work, "--sha256", pin)
        assert result["halt_requested"] and not result["flat_verified"]

    def announce(record):
        observed.append(record)
        if not after_admission and record["ordinal"] == 0:
            request_stop()

    original = paired_forward._execute_cell

    def interrupted(*args, **kwargs):
        request_stop()
        return original(*args, **kwargs)

    if after_admission:
        monkeypatch.setattr(paired_forward, "_execute_cell", interrupted)
    result = paired_operator.start(path, expected_sha256=pin, work_root=work, announce=announce)
    assert result["state"] == "STOPPED_AT_BOUNDARY"
    assert result["checkpoint"]["ordinal"] == int(after_admission)
    assert len(observed) == 1 + int(after_admission)
    assert (work / "000-H1").exists() is after_admission
    assert not (work / "000-S1").exists()
    assert not result["report"]["continuity_verified"]
    checkpoint = result["checkpoint"]
    before = _tree_bytes(tmp_path)
    state, _ = _cli("status", work, "--sha256", pin)
    assert not state["writer_active"] and state["halt_requested"]
    assert not state["exposure_verified"] and not state["integrity_verified"]
    found, _ = _cli("inspect", work, checkpoint["path"], "--sha256", checkpoint["sha256"])
    assert found == result["report"]
    _cli("halt", work, "--sha256", pin)
    assert _tree_bytes(tmp_path) == before
    with pytest.raises(FileExistsError):
        paired_operator.start(path, expected_sha256=pin, work_root=work)


def test_failed_admission_write_stops_before_execution(tmp_path, monkeypatch):
    _, path, work, pin = _plan(tmp_path)
    original = paired_operator._write_record

    def fail(destination, raw):
        if destination.name.startswith("admitted-"):
            raise OSError("synthetic admission fault")
        return original(destination, raw)

    monkeypatch.setattr(paired_operator, "_write_record", fail)
    with pytest.raises(OSError, match="admission fault"):
        paired_operator.start(path, expected_sha256=pin, work_root=work)
    assert not (work / "000-H1").exists() and not (work / "result.json").exists()
    state = paired_operator.status(work, expected_sha256=pin)
    assert not state["writer_active"] and not state["exposure_verified"]
    assert state["observed_checkpoints"] == 1 and state["observed_admissions"] == 0


def test_invalid_halt_record_cannot_allow_new_admission(tmp_path):
    _, path, work, pin = _plan(tmp_path)

    def announce(record):
        if record["ordinal"] == 0:
            (work / "control/halt.json").write_bytes(b"partial")

    result = paired_operator.start(path, expected_sha256=pin, work_root=work, announce=announce)
    assert result["state"] == "STOPPED_AT_BOUNDARY"
    assert not (work / "000-H1").exists()
    before = _tree_bytes(tmp_path)
    with pytest.raises(ValueError, match="record digest mismatch"):
        paired_operator.halt(work, expected_sha256=pin)
    assert _tree_bytes(tmp_path) == before


@pytest.mark.parametrize("kind", ["terminal", "incident"])
def test_explicit_receipt_recovery_without_replay(tmp_path, monkeypatch, kind):
    incident = kind == "incident"
    _, path, work, pin = _plan(tmp_path, incident=incident)
    captured, observed = {}, []
    finish = trial_run._finish_link
    window = "C1" if incident else "C0"

    def interrupt(chain, spec, trial, book, bound, *, retain_incident=False):
        if spec["window"] == window:
            captured.update(chain_tip=bound, terminal_tip=trial["result_tip"])
            raise InterruptedError
        return finish(chain, spec, trial, book, bound, retain_incident=retain_incident)

    with monkeypatch.context() as patch:
        patch.setattr(trial_run, "_finish_link", interrupt)
        with pytest.raises(InterruptedError):
            paired_operator.start(path, expected_sha256=pin, work_root=work,
                                  announce=observed.append)
    prior = observed[-1]
    index = 1 if incident else 0
    active = work / f"{index:03d}-H1"
    original = _tree_bytes(active)
    options = dict(expected_sha256=prior["sha256"], role="H1", window=window,
                   kind=kind, **captured)

    def forbidden(*args, **kwargs):
        pytest.fail("recovery entered execution")

    monkeypatch.setattr(paired_forward, "_execute_cell", forbidden)
    with pytest.raises(ValueError, match="stale chain tip"):
        paired_operator.recover(work, work / "checkpoints" / f'{prior["ordinal"]:03d}.json',
                                **(options | {"chain_tip": prior["chain_tip"]}))
    checkpoint_path = work / "checkpoints" / f'{prior["ordinal"]:03d}.json'
    with pytest.raises(ValueError):
        paired_operator.recover(work, checkpoint_path, **(options | {"terminal_tip": "0" * 64}))
    assert _tree_bytes(active) == original
    admission = work / "control" / f'admitted-{prior["ordinal"] + 1:03d}.json'
    original_admission = admission.read_bytes()
    admission.write_bytes(b"changed")
    with pytest.raises(ValueError, match="record digest mismatch"):
        paired_operator.recover(work, checkpoint_path, **options)
    assert _tree_bytes(active) == original
    admission.write_bytes(original_admission)
    recovered = paired_operator.recover(work, checkpoint_path, **options)
    assert recovered["state"] == "RECOVERED_STOPPED" and not recovered["qualified"]
    assert recovered["report"]["incident"] is incident
    status = recovered["report"]["paths"]["H1"]["windows"][index]["status"]
    assert status == ("recorded unresolved incident" if incident else "linked flat terminal")
    assert _tree_bytes(active) == original
    assert not (work / f"{index:03d}-S1").exists()
    checkpoint = recovered["checkpoint"]
    assert checkpoint["ordinal"] == prior["ordinal"] + 1
    observed_state = paired_operator.status(work, expected_sha256=pin)
    assert observed_state["halt_requested"] and not observed_state["writer_active"]
    assert not observed_state["observed_checkpoint_count_mismatch"]
    assert observed_state["reconciliation_required"] is None
    assert paired_operator.inspect(work, work / "checkpoints" / f'{checkpoint["ordinal"]:03d}.json',
                                   expected_sha256=checkpoint["sha256"]) == recovered["report"]
    before = _tree_bytes(tmp_path)
    with pytest.raises(ValueError, match="stale chain tip"):
        paired_operator.recover(work, checkpoint_path, **options)
    assert _tree_bytes(tmp_path) == before
