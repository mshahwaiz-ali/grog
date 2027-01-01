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

from grog.v2 import paired_operator
from grog.v2.event_calendar import CalendarCoverage, EventCalendar, ScheduledRelease


def _plan(tmp):
    epochs, _, header = _configuration(tmp)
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
