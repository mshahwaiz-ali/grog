"""Cold synthetic plan execution and independently pinned checkpoint inspection."""

import json
import sqlite3
import stat
import subprocess
import sys
from contextlib import closing, contextmanager
from dataclasses import replace
from datetime import datetime
from hashlib import sha256
from types import SimpleNamespace

import pytest
from execution_evidence import assert_no_new_dispatch, read_execution, refuse_another_reserve
from test_linked_scoring import _h1_loss_events, _quiet
from test_paired_forward import _configuration, _later_h1, _tree_bytes

from grog.domain.ids import canonical_json
from grog.v2 import paired_forward, paired_operator, trial_run
from grog.v2.event_calendar import CalendarCoverage, EventCalendar, ScheduledRelease
from grog.v2.lifecycle import Action, Lifecycle, Report


def _plan(tmp, *, incident=False, streams=None):
    epochs, _, header = _configuration(tmp, incident=incident, streams=streams)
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


def test_cli_boundary_evidence_has_ordered_original_pins(tmp_path):
    _, path, work, pin = _plan(tmp_path)
    result, stderr = _cli("start", path, work, "--sha256", pin, "--boundary-evidence")
    rows = [json.loads(line) for line in stderr.splitlines()]
    assert len(rows) == 1 + 6 * 4
    previous = rows[0]
    for index in range(6):
        bound, receipt, linked, checkpoint = rows[1 + index * 4:5 + index * 4]
        assert [row["event"] for row in (bound, receipt, linked)] == [
            "bound", "receipt", "linked"]
        assert all(row["plan_sha256"] == pin for row in (bound, receipt, linked))
        assert receipt["chain_tip"] == bound["chain_tip"]
        assert receipt["attempt"] == bound["attempt"]
        assert bound["registry_tip"] != receipt["registry_tip"]
        role, window = bound["role"], bound["window"]
        assert linked["receipt_tips"][role][window] == receipt["registry_tip"]
        assert linked["chain_tip"] == checkpoint["chain_tip"]
        assert linked["ordinal"] == checkpoint["ordinal"] == previous["ordinal"] + 1
        previous = checkpoint
    assert result["checkpoint"] == previous


def _interrupt_checkpoint_write(monkeypatch, target, fault):
    """Interrupt the actual create/write/flush/sync path of one checkpoint."""
    original = paired_operator._write_record
    fdopen = paired_operator.os.fdopen
    fsync = paired_operator.os.fsync

    @contextmanager
    def broken_stream(fd, mode):
        with fdopen(fd, mode) as stream:
            def write(raw):
                if fault == "created":
                    raise OSError("checkpoint fault after creation")
                if fault in ("partial", "short"):
                    written = stream.write(raw[:len(raw) // 2])
                    stream.flush()
                    if fault == "partial":
                        raise OSError("checkpoint fault after partial write")
                    return written
                return stream.write(raw)

            def flush():
                stream.flush()
                if fault == "flushed":
                    raise OSError("checkpoint fault after flush")

            yield SimpleNamespace(write=write, flush=flush, fileno=stream.fileno)

    def broken_sync(fd):
        directory = stat.S_ISDIR(paired_operator.os.fstat(fd).st_mode)
        if fault == ("directory_sync" if directory else "file_sync"):
            raise OSError("checkpoint fault during sync")
        return fsync(fd)

    def fail(destination, raw):
        if destination != target:
            return original(destination, raw)
        with monkeypatch.context() as patch:
            patch.setattr(paired_operator.os, "fdopen", broken_stream)
            patch.setattr(paired_operator.os, "fsync", broken_sync)
            return original(destination, raw)

    monkeypatch.setattr(paired_operator, "_write_record", fail)


@pytest.mark.parametrize("fault", [
    "created", "partial", "short", "flushed", "file_sync", "directory_sync",
])
def test_torn_checkpoint_publication_reconciles_original_link(tmp_path, monkeypatch, fault):
    _, path, work, pin = _plan(tmp_path)
    observed, boundaries = [], []
    target = work / "checkpoints/001.json"
    with monkeypatch.context() as patch:
        _interrupt_checkpoint_write(patch, target, fault)
        with pytest.raises(OSError, match="checkpoint fault|short record write"):
            paired_operator.start(path, expected_sha256=pin, work_root=work,
                                  announce=observed.append, announce_boundary=boundaries.append)
    prior, = observed
    bound, receipt, linked = boundaries
    assert bound["event"] == "bound" and linked["event"] == "linked"
    original = target.read_bytes()
    expected = paired_operator._bytes(dict(
        schema="synthetic-paired-checkpoint-v1", plan_sha256=pin,
        chain_tip=linked["chain_tip"], receipt_tips=linked["receipt_tips"], ordinal=1))
    assert expected.startswith(original)
    torn = fault in ("created", "partial", "short")
    assert (original != expected) is torn
    assert (original == b"") is (fault == "created")
    health = paired_operator.status(work, expected_sha256=pin)
    assert health["observed_incomplete_checkpoints"] == int(torn)
    assert health["reconciliation_required"] is (True if torn else None)
    assert not health["integrity_verified"] and not health["writer_active"]
    cell = _tree_bytes(work / "000-H1")
    chain = (work / "chain.sqlite").read_bytes()
    checkpoint = work / "checkpoints/000.json"
    options = dict(expected_sha256=prior["sha256"], chain_tip=linked["chain_tip"],
                   role=receipt["role"], window=receipt["window"],
                   terminal_tip=receipt["registry_tip"])

    def forbidden(*args, **kwargs):
        pytest.fail("checkpoint reconciliation entered execution")

    monkeypatch.setattr(paired_forward, "_execute_cell", forbidden)
    monkeypatch.setattr(trial_run, "_execute_linked", forbidden)
    with pytest.raises(ValueError):
        paired_operator.reconcile_checkpoint(
            work, checkpoint, **(options | {"terminal_tip": "0" * 64}))
    assert target.read_bytes() == original
    assert not list(target.parent.glob("*.torn"))
    retained = [original] if torn else []
    if fault == "partial":
        # A second failed publication must retain the first artifact and remain retryable.
        with monkeypatch.context() as patch:
            _interrupt_checkpoint_write(patch, target, "created")
            with pytest.raises(OSError, match="checkpoint fault after creation"):
                paired_operator.reconcile_checkpoint(work, checkpoint, **options)
        retained.append(b"")
        assert target.read_bytes() == b""
        assert paired_operator.status(work, expected_sha256=pin)["halt_requested"]
        assert [p.read_bytes() for p in target.parent.glob("*.torn")] == [original]
        # A rename followed by a directory-sync failure must also be retryable.
        sync = paired_operator._sync_directory

        def fail_sync(directory):
            if directory == target.parent:
                assert not target.exists()
                raise OSError("checkpoint evidence directory sync")
            return sync(directory)

        with monkeypatch.context() as patch:
            patch.setattr(paired_operator, "_sync_directory", fail_sync)
            with pytest.raises(OSError, match="checkpoint evidence directory sync"):
                paired_operator.reconcile_checkpoint(work, checkpoint, **options)
        assert not target.exists()
        assert sorted(p.read_bytes() for p in target.parent.glob("*.torn")) == sorted(retained)
        assert paired_operator.status(work, expected_sha256=pin)["halt_requested"]
    repaired = paired_operator.reconcile_checkpoint(work, checkpoint, **options)
    assert repaired["state"] == "CHECKPOINT_RECONCILED_STOPPED"
    assert not repaired["entry_enabled"] and not repaired["qualified"]
    assert target.read_bytes() == expected
    assert sorted(p.read_bytes() for p in target.parent.glob("*.torn")) == sorted(retained)
    assert _tree_bytes(work / "000-H1") == cell
    assert (work / "chain.sqlite").read_bytes() == chain
    assert not (work / "000-S1").exists() and not (work / "result.json").exists()
    health = paired_operator.status(work, expected_sha256=pin)
    assert health["halt_requested"] and not health["writer_active"]
    assert health["observed_incomplete_checkpoints"] == 0
    assert health["reconciliation_required"] is None and not health["integrity_verified"]
    assert paired_operator.inspect(
        work, target, expected_sha256=repaired["checkpoint"]["sha256"]) == repaired["report"]
    before = _tree_bytes(tmp_path)
    assert paired_operator.reconcile_checkpoint(work, checkpoint, **options) == repaired
    assert _tree_bytes(tmp_path) == before
    with pytest.raises(FileExistsError):
        paired_operator.start(path, expected_sha256=pin, work_root=work)


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "directory", "oversize"])
def test_checkpoint_repair_refuses_unsafe_original_file(tmp_path, kind):
    target = tmp_path / "001.json"
    raw = b'{"checkpoint":"authenticated"}\n'
    other = tmp_path / "other"
    other.write_bytes(raw[:8])
    if kind == "symlink":
        target.symlink_to(other)
    elif kind == "hardlink":
        target.hardlink_to(other)
    elif kind == "directory":
        target.mkdir()
    else:
        target.write_bytes(b"x" * (paired_operator.MAX_CHECKPOINT_BYTES + 1))
    before = _tree_bytes(tmp_path)
    with pytest.raises((ValueError, OSError)):
        paired_operator._reconcile_checkpoint_record(target, raw)
    assert _tree_bytes(tmp_path) == before
    assert not list(tmp_path.glob("*.torn"))


def test_checkpoint_reconciliation_after_link_and_storage_failure(tmp_path, monkeypatch):
    _, path, work, pin = _plan(tmp_path)
    original = paired_operator._write_record
    observed, boundaries = [], []

    def fail(destination, raw):
        if destination.name == "001.json":
            raise OSError("checkpoint publication failed")
        return original(destination, raw)

    with monkeypatch.context() as patch:
        patch.setattr(paired_operator, "_write_record", fail)
        with pytest.raises(OSError, match="checkpoint publication failed"):
            paired_operator.start(path, expected_sha256=pin, work_root=work,
                                  announce=observed.append, announce_boundary=boundaries.append)
    assert len(observed) == 1
    bound, receipt, linked = boundaries
    prior = observed[0]
    assert bound["event"] == "bound" and linked["event"] == "linked"
    assert not (work / "000-S1").exists()
    original_cell = _tree_bytes(work / "000-H1")
    options = dict(expected_sha256=prior["sha256"], chain_tip=linked["chain_tip"],
                   role=receipt["role"], window=receipt["window"],
                   terminal_tip=receipt["registry_tip"])
    checkpoint = work / "checkpoints/000.json"

    def forbidden(*args, **kwargs):
        pytest.fail("checkpoint repair entered execution")

    monkeypatch.setattr(paired_forward, "_execute_cell", forbidden)
    with pytest.raises(ValueError):
        paired_operator.reconcile_checkpoint(
            work, checkpoint, **(options | {"terminal_tip": "0" * 64}))
    with pytest.raises(ValueError):
        paired_operator.reconcile_checkpoint(
            work, checkpoint, **(options | {"chain_tip": bound["chain_tip"]}))
    assert not (work / "checkpoints/001.json").exists()
    repaired, _ = _cli(
        "reconcile-checkpoint", work, checkpoint, "--sha256", prior["sha256"],
        "--chain-tip", linked["chain_tip"], "--role", receipt["role"],
        "--window", receipt["window"], "--receipt-tip", receipt["registry_tip"])
    assert repaired["state"] == "CHECKPOINT_RECONCILED_STOPPED"
    assert repaired["report"]["paths"]["H1"]["windows"][0]["status"] == "linked flat terminal"
    assert not repaired["report"]["continuity_verified"]
    assert _tree_bytes(work / "000-H1") == original_cell
    assert not (work / "000-S1").exists()
    before = _tree_bytes(tmp_path)
    assert paired_operator.reconcile_checkpoint(work, checkpoint, **options) == repaired
    assert _tree_bytes(tmp_path) == before
    assert paired_operator.inspect(
        work, work / "checkpoints/001.json",
        expected_sha256=repaired["checkpoint"]["sha256"]) == repaired["report"]
    assert paired_operator.status(work, expected_sha256=pin)["halt_requested"]
    # Preserve a conflicting record rather than silently replacing historical evidence.
    damaged = work / "checkpoints/001.json"
    damaged.write_bytes(b"partial")
    before = _tree_bytes(tmp_path)
    with pytest.raises(ValueError, match="record digest mismatch"):
        paired_operator.reconcile_checkpoint(work, checkpoint, **options)
    assert _tree_bytes(tmp_path) == before


@pytest.mark.parametrize("torn_checkpoint", [False, True])
def test_unfinished_filled_claim_recovery_contains_original_exposure(
        tmp_path, monkeypatch, torn_checkpoint):
    _, path, work, pin = _plan(
        tmp_path, streams=(lambda _: _h1_loss_events(), _quiet, _quiet))
    observed, boundaries, original = [], [], {}
    quote = Lifecycle.quote

    def interrupt(self, *args, **kwargs):
        # Synthetic fills are committed inside quote(), not via public apply().
        view = quote(self, *args, **kwargs)
        if view.position and view.protected:
            assert view.protected == abs(view.position) and view.filled > 0 and view.stop
            original.update(gate=self.gate, token=self.token, view=view,
                            execution=read_execution(self.gate.path))
            raise InterruptedError
        return view

    with monkeypatch.context() as patch:
        patch.setattr(Lifecycle, "quote", interrupt)
        with pytest.raises(InterruptedError):
            paired_operator.start(path, expected_sha256=pin, work_root=work,
                                  announce=observed.append, announce_boundary=boundaries.append)
    assert len(observed) == len(boundaries) == 1
    bound, = boundaries
    prior, = observed
    gate = original["gate"]
    assert gate.status().attempts == 1
    checkpoint = work / "checkpoints/000.json"
    options = dict(expected_sha256=prior["sha256"], chain_tip=bound["chain_tip"],
                   role=bound["role"], window=bound["window"])

    def forbidden(*args, **kwargs):
        pytest.fail("claim recovery entered execution")

    monkeypatch.setattr(paired_forward, "_execute_cell", forbidden)
    monkeypatch.setattr(trial_run, "_execute_linked", forbidden)
    with pytest.raises(ValueError):
        paired_operator.resolve_claim(work, checkpoint, registry_tip="0" * 64, **options)
    assert gate.status().attempts == 1
    claim, = tuple((work / "000-H1").glob(".*.claim"))
    raw_claim = claim.read_bytes()
    before = gate.status()
    claim.write_bytes(raw_claim + b" ")
    with pytest.raises(ValueError, match="recovery claim pin"):
        paired_operator.resolve_claim(work, checkpoint, registry_tip=bound["registry_tip"],
                                      **options)
    assert gate.status() == before
    claim.write_bytes(raw_claim)
    resolved, _ = _cli(
        "resolve-claim", work, checkpoint, "--sha256", prior["sha256"],
        "--chain-tip", bound["chain_tip"], "--role", bound["role"], "--window",
        bound["window"], "--registry-tip", bound["registry_tip"])
    assert resolved["state"] == "RECEIPT_READY_STOPPED"
    assert resolved["outcome"] == "FAILED" and resolved["reason"] == "interrupted trial"
    status = gate.status()
    assert status.halted and status.state == "UNKNOWN"
    assert status.reserved > 0 and status.attempts == 1
    recovered = read_execution(gate.path)
    assert_no_new_dispatch(original["execution"], recovered)
    for name in ("reserved", "notional", "margin"):
        assert recovered[name] >= original["execution"][name]
    view = Lifecycle(gate, original["token"]).view()
    assert view.position == original["view"].position
    assert view.protected == original["view"].protected
    assert view.stop == original["view"].stop and view.unknown
    assert not (work / "000-S1").exists()
    if torn_checkpoint:
        target = work / "checkpoints/001.json"
        links = []
        with monkeypatch.context() as patch:
            _interrupt_checkpoint_write(patch, target, "partial")
            with pytest.raises(OSError, match="checkpoint fault after partial write"):
                paired_operator.recover(
                    work, checkpoint, terminal_tip=resolved["receipt_tip"], kind="incident",
                    announce_boundary=links.append, **options)
        linked, = links
        torn = target.read_bytes()
        assert torn and linked["event"] == "linked"
        assert gate.status() == status
        assert_no_new_dispatch(original["execution"], read_execution(gate.path))
        original_cell = _tree_bytes(work / "000-H1")
        contained = paired_operator.reconcile_checkpoint(
            work, checkpoint, terminal_tip=resolved["receipt_tip"],
            **(options | {"chain_tip": linked["chain_tip"]}))
        assert contained["state"] == "CHECKPOINT_RECONCILED_STOPPED"
        assert _tree_bytes(work / "000-H1") == original_cell
        assert [p.read_bytes() for p in target.parent.glob("*.torn")] == [torn]
        assert Lifecycle(gate, original["token"]).view() == view
    else:
        contained = paired_operator.recover(
            work, checkpoint, terminal_tip=resolved["receipt_tip"], kind="incident", **options)
        assert contained["state"] == "RECOVERED_STOPPED"
    assert contained["report"]["incident"]
    assert contained["report"]["paths"]["H1"]["performance"] is None
    assert gate.status() == status and not (work / "000-S1").exists()
    assert_no_new_dispatch(original["execution"], read_execution(gate.path))
    assert all(row["status"] == "blocked"
               for row in contained["report"]["paths"]["H1"]["windows"][1:])
    assert paired_operator.status(work, expected_sha256=pin)["halt_requested"]


def test_combined_operational_recovery_preserves_carried_risk(tmp_path, monkeypatch):
    """One carried, protected H1 position across market, storage and operator faults."""
    _, plan, work, pin = _plan(
        tmp_path, streams=(lambda _: _h1_loss_events(), _later_h1, _quiet))
    observed, boundaries, original = [], [], {}
    active = work / "001-H1"
    quote = Lifecycle.quote

    def controls(gate):
        uri = gate.path.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            return db.execute(
                "SELECT peak,daily_base,weekly_base,carried FROM control WHERE id=1"
            ).fetchone()

    def unchanged_exposure(before, after):
        for name in ("position", "protected", "stop", "filled", "cash"):
            assert getattr(after, name) == getattr(before, name)

    def interrupt(self, *args, **kwargs):
        view = quote(self, *args, **kwargs)
        if self.gate.path.parent != active or not view.position:
            return view
        assert view.protected == abs(view.position) and view.stop and not view.unknown
        carry = self.gate.carried()
        assert carry is not None and 0 < carry.cash < carry.peak
        bases = controls(self.gate)
        assert bases[0] >= carry.peak
        assert bases[1:3] == (carry.daily_base, carry.weekly_base)
        initial = read_execution(self.gate.path)
        assert not initial["halted"]
        now = max(view.at, initial["clock"], *(row[2] for row in initial["quotes"]))
        stop = view.stop + (1 if view.position > 0 else -1)
        requested = self.apply(Report(
            self.token, view.watermark + 1, now, Action.REPLACE_REQUEST, stop=stop))
        assert requested.replacement == stop
        unchanged_exposure(view, requested)
        stale = self.supervise_clock(now + self.gate.policy.max_age + 1)
        assert stale.reduce_at is not None and self.gate.status().halted
        unchanged_exposure(view, stale)
        rejected = self.apply(Report(
            self.token, stale.watermark + 1, max(stale.at, now + self.gate.policy.max_age + 1),
            Action.REPLACE_REJECTED))
        assert rejected.breach and rejected.replacement is None
        unchanged_exposure(view, rejected)
        evidence = read_execution(self.gate.path)
        prefix = initial["reports"]
        assert evidence["reports"][:len(prefix)] == prefix
        actions = tuple(json.loads(body)[3] for _, body in evidence["reports"][len(prefix):])
        assert actions[0] == "REPLACE_REQUEST" and actions[-1] == "REPLACE_REJECTED"
        assert actions.count("REDUCE") == 1
        assert set(actions[1:-1]) <= {"EXPIRED", "CANCEL_REQUEST", "REDUCE"}
        # Only the explicitly injected observations/timer reports may extend history.
        assert_no_new_dispatch(initial | {"reports": evidence["reports"]}, evidence)
        assert controls(self.gate) == bases
        prior, bound = observed[-1], boundaries[-1]
        assert prior["ordinal"] == 2
        assert (bound["event"], bound["role"], bound["window"]) == ("bound", "H1", "C1")
        health, _ = _cli("status", work, "--sha256", pin)
        assert health["writer_active"] and not health["halt_requested"]
        before = _tree_bytes(work)
        competitor = subprocess.run(
            [sys.executable, "-B", "-S", "-m", "grog.v2.paired_operator",
             "resolve-claim", str(work), prior["path"], "--sha256", prior["sha256"],
             "--chain-tip", bound["chain_tip"], "--role", "H1", "--window", "C1",
             "--registry-tip", bound["registry_tip"]],
            capture_output=True, text=True, timeout=60)
        assert competitor.returncode == 1
        assert "Offline paired operation blocked" in competitor.stderr
        assert _tree_bytes(work) == before
        stopped, _ = _cli("halt", work, "--sha256", pin)
        assert stopped["halt_requested"] and not stopped["flat_verified"]
        original.update(gate=self.gate, token=self.token, view=rejected, evidence=evidence,
                        bases=bases, carry=carry, prior=prior, bound=bound)
        raise InterruptedError

    with monkeypatch.context() as patch:
        patch.setattr(Lifecycle, "quote", interrupt)
        with pytest.raises(InterruptedError):
            paired_operator.start(plan, expected_sha256=pin, work_root=work,
                                  announce=observed.append, announce_boundary=boundaries.append)

    gate = original["gate"]
    prior, bound = original["prior"], original["bound"]
    checkpoint = work / "checkpoints/002.json"
    options = dict(expected_sha256=prior["sha256"], chain_tip=bound["chain_tip"],
                   role="H1", window="C1")
    claim, = tuple(active.glob(".*.claim"))
    claim_bytes = claim.read_bytes()
    prior_cells = {name: _tree_bytes(work / name) for name in ("000-H1", "000-S1")}

    def forbidden(*args, **kwargs):
        pytest.fail("combined recovery entered execution")

    monkeypatch.setattr(paired_forward, "_execute_cell", forbidden)
    monkeypatch.setattr(trial_run, "_execute_linked", forbidden)

    def no_artifact_storage(*args, **kwargs):
        assert kwargs["dir"] == active / "artifacts"
        raise OSError("synthetic recovery artifact storage fault")

    # Native recovery has already contained risk before opening its artifact output.
    with monkeypatch.context() as patch:
        patch.setattr(trial_run, "NamedTemporaryFile", no_artifact_storage)
        with pytest.raises(OSError, match="recovery artifact storage fault"):
            paired_operator.resolve_claim(
                work, checkpoint, registry_tip=bound["registry_tip"], **options)

    failed = read_execution(gate.path)
    assert_no_new_dispatch(original["evidence"], failed)
    assert failed["outbox_state"] == "UNKNOWN" and failed["reserved"] > 0
    for name in ("reserved", "notional", "margin"):
        assert failed[name] >= original["evidence"][name]
    assert controls(gate) == original["bases"] and gate.carried() == original["carry"]
    life = Lifecycle(gate, original["token"])
    unknown = life.view()
    assert unknown.unknown and unknown.breach
    unchanged_exposure(original["view"], unknown)
    refuse_another_reserve(gate, failed)
    assert claim.read_bytes() == claim_bytes
    assert not claim.with_suffix(".prepared").exists()
    assert not (work / "checkpoints/003.json").exists()
    assert not (work / "001-S1").exists()

    resolved, _ = _cli(
        "resolve-claim", work, checkpoint, "--sha256", prior["sha256"],
        "--chain-tip", bound["chain_tip"], "--role", "H1", "--window", "C1",
        "--registry-tip", bound["registry_tip"])
    assert resolved["state"] == "RECEIPT_READY_STOPPED" and resolved["outcome"] == "FAILED"
    status = gate.status()
    assert status.halted and status.state == "UNKNOWN" and status.attempts == 1
    assert_no_new_dispatch(original["evidence"], read_execution(gate.path))
    assert controls(gate) == original["bases"] and gate.carried() == original["carry"]

    target = work / "checkpoints/003.json"
    links = []
    with monkeypatch.context() as patch:
        _interrupt_checkpoint_write(patch, target, "partial")
        with pytest.raises(OSError, match="checkpoint fault after partial write"):
            paired_operator.recover(
                work, checkpoint, terminal_tip=resolved["receipt_tip"], kind="incident",
                announce_boundary=links.append, **options)
    linked, = links
    torn = target.read_bytes()
    original_cell = _tree_bytes(active)
    chain = (work / "chain.sqlite").read_bytes()
    repaired = paired_operator.reconcile_checkpoint(
        work, checkpoint, terminal_tip=resolved["receipt_tip"],
        **(options | {"chain_tip": linked["chain_tip"]}))
    assert repaired["state"] == "CHECKPOINT_RECONCILED_STOPPED"
    assert not repaired["qualified"] and not repaired["entry_enabled"]
    assert repaired["report"]["incident"] and not repaired["report"]["continuity_verified"]
    assert [row["status"] for row in repaired["report"]["paths"]["H1"]["windows"]] == [
        "linked flat terminal", "recorded unresolved incident", "blocked"]
    assert [p.read_bytes() for p in target.parent.glob("*.torn")] == [torn]
    assert _tree_bytes(active) == original_cell
    assert (work / "chain.sqlite").read_bytes() == chain
    assert all(_tree_bytes(work / name) == hashes for name, hashes in prior_cells.items())
    assert gate.status() == status and controls(gate) == original["bases"]
    assert gate.carried() == original["carry"] and life.view() == unknown
    assert_no_new_dispatch(original["evidence"], read_execution(gate.path))
    assert not (work / "001-S1").exists() and not (work / "002-H1").exists()
    assert not (work / "002-S1").exists() and not (work / "result.json").exists()
    health, _ = _cli("status", work, "--sha256", pin)
    assert health["halt_requested"] and not health["writer_active"]
    assert not health["entry_enabled"] and not health["integrity_verified"]
    before = _tree_bytes(work)
    found, _ = _cli("inspect", work, target, "--sha256", repaired["checkpoint"]["sha256"])
    # The matched comparison includes tuples (e.g. deviations); CLI JSON has arrays.
    # Compare the complete canonical wire report, not Python container types.
    assert canonical_json(found) == canonical_json(repaired["report"])
    with pytest.raises(FileExistsError):
        paired_operator.start(plan, expected_sha256=pin, work_root=work)
    assert _tree_bytes(work) == before
