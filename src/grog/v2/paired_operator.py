"""Persisted synthetic paired operator boundary. No external adapters or automatic resume."""

import argparse
import fcntl
import json
import os
import sqlite3
import stat
import sys
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from grog.domain.ids import canonical_json
from grog.v2.account_chain import ChainLog, make_template
from grog.v2.accounting import Book, _wire
from grog.v2.boundary import Contract, Session
from grog.v2.boundary import Manifest as SourceManifest
from grog.v2.domain import InstrumentGrid, InstrumentIdentity, SourceStream, StreamRole
from grog.v2.evaluation import Friction, Stress
from grog.v2.event_calendar import CalendarCoverage, EventCalendar, ScheduledRelease
from grog.v2.paired_forward import (
    PairedForwardEpoch,
    freeze_paired_forward,
    inspect_paired_forward,
    paired_template,
    reconcile_paired_checkpoint,
    recover_paired_receipt,
    resolve_paired_claim,
    run_paired_forward,
)
from grog.v2.research import (
    Fold,
    Partition,
    Phase,
    Plan,
    Window,
    _decode_manifest,
    _pin,
    require_study_capacity,
)
from grog.v2.risk import Policy, _require
from grog.v2.s1_comparison import S1ComparisonDesign
from grog.v2.session import lease, release_identity
from grog.v2.strategy import SessionWindow

MAX_PLAN_BYTES = 8 * 1024 * 1024
MAX_CHECKPOINT_BYTES = 64 * 1024


def _bytes(body):
    return (canonical_json(body) + "\n").encode("ascii")


@contextmanager
def _record_stream(path, limit, *, allow_empty=False):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        minimum = 0 if allow_empty else 1
        _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                 and minimum <= info.st_size <= limit, "record file")
        raw = stream.read(limit + 1)
        _require(len(raw) == info.st_size, "record digest mismatch")
        yield stream, raw


def _read_record(path, expected_sha256, limit):
    _pin(expected_sha256)
    with _record_stream(path, limit) as (_, raw):
        _require(sha256(raw).hexdigest() == expected_sha256, "record digest mismatch")
    body = json.loads(raw)
    _require(type(body) is dict and _bytes(body) == raw, "noncanonical record")
    return body, raw


def _sync_directory(path):
    parent = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(parent)
    finally:
        os.close(parent)


def _write_record(path, raw):
    """Create once; retain any interrupted output, never overwrite or delete it."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        if stream.write(raw) != len(raw):
            raise OSError("short record write")
        stream.flush()
        os.fsync(stream.fileno())
    _sync_directory(path.parent)
    return sha256(raw).hexdigest()


def _reconcile_checkpoint_record(path, raw):
    """Retain a torn prefix; never accept unrelated or overwritten evidence."""
    pin = sha256(raw).hexdigest()
    if path.exists() or path.is_symlink():
        with _record_stream(path, MAX_CHECKPOINT_BYTES, allow_empty=True) as (stream, found):
            _require(raw.startswith(found), "record digest mismatch")
            os.fsync(stream.fileno())
        if found == raw:
            _sync_directory(path.parent)
            return pin
        # The caller owns the exclusive run lease and has authenticated the link.
        retained = path.with_name(f"{path.stem}-{sha256(found).hexdigest()}-{uuid4().hex}.torn")
        _require(not retained.exists() and not retained.is_symlink(),
                 "checkpoint evidence collision")
        path.rename(retained)
    # The same-directory rename must be durable before creating the replacement.
    # Also sync on a retry after a previous rename or directory-sync failure.
    _sync_directory(path.parent)
    return _write_record(path, raw)


def _observed_checkpoint_complete(path):
    """Local readability only; this is not an independently pinned checkpoint."""
    try:
        with _record_stream(path, MAX_CHECKPOINT_BYTES) as (_, raw):
            body = json.loads(raw)
        return (type(body) is dict and body.get("schema") == "synthetic-paired-checkpoint-v1"
                and _bytes(body) == raw)
    except (OSError, ValueError, TypeError, RecursionError):
        return False


def _directory(path):
    _require(isinstance(path, Path) and path.is_dir() and not path.is_symlink(),
             "local directory")
    return path.resolve()


def _separate(left, right):
    _require(not left.is_relative_to(right) and not right.is_relative_to(left),
             "separate development and operator paths")


def _contract(body):
    data = dict(body)
    grid = dict(data["grid"])
    grid["identity"] = InstrumentIdentity(**grid["identity"])
    for name in ("price_tick", "quantity_step"):
        grid[name] = Decimal(grid[name])
    data["grid"] = InstrumentGrid(**grid)
    data["multiplier"] = Decimal(data["multiplier"])
    data["sessions"] = tuple(Session(**item) for item in data["sessions"])
    return Contract(**data)


def _source(body):
    data = dict(body)
    stream = dict(data["stream"])
    stream["role"] = StreamRole(stream["role"])
    data["stream"] = SourceStream(**stream)
    data["contract"] = _contract(data["contract"])
    return SourceManifest(**data)


def _policy(body):
    data = dict(body)
    book = dict(data["book"])
    book["contract"] = _contract(book["contract"])
    for name in ("initial", "quantum", "margin_per_step"):
        book[name] = Decimal(book[name])
    data["book"] = Book(**book)
    data["risk_periods"] = tuple(tuple(row) for row in data["risk_periods"])
    return Policy(**data)


def _partition(body):
    return Partition(Window(**body["window"]), body["digest"])


def _design(body):
    data = dict(body)
    base = dict(data["base"])
    base["folds"] = tuple(Fold(_partition(row["train"]), _partition(row["forward"]))
                          for row in base["folds"])
    base["holdout"] = _partition(base["holdout"])
    base["trials"] = tuple(base["trials"])
    base["profiles"] = tuple(base["profiles"])
    data["base"] = Plan(**base)
    data["phase"] = Phase(data["phase"])
    friction = dict(data["friction"])
    friction["case"] = Stress(friction["case"])
    data["friction"] = Friction(**friction)
    return S1ComparisonDesign(**data)


def _calendar(body):
    if body is None:
        return None
    revisions = tuple(ScheduledRelease(**(row | {"local": datetime.fromisoformat(row["local"])}))
                      for row in body["revisions"])
    return EventCalendar(tuple(CalendarCoverage(**row) for row in body["coverage"]), revisions)


def _epoch_wire(epoch):
    calendar = epoch.event_calendar
    return dict(
        name=epoch.name, design=_wire(asdict(epoch.design)), manifest=asdict(epoch.manifest),
        policy=_wire(asdict(epoch.policy)), source=_wire(asdict(epoch.source)),
        sessions=[asdict(row) for row in epoch.sessions],
        max_bytes=epoch.max_bytes, capacity=epoch.capacity,
        segments=None if epoch.segments is None else
        [_wire(asdict(row)) for row in epoch.segments],
        event_calendar=None if calendar is None else dict(
            coverage=[asdict(row) for row in calendar.coverage],
            revisions=[asdict(row) | {"local": row.local.isoformat()}
                       for row in calendar.revisions]),
    )


def _decode_epoch(body, root):
    data = dict(body)
    data["design"] = _design(data["design"])
    data["manifest"] = _decode_manifest(data["manifest"])
    data["policy"] = _policy(data["policy"])
    data["source"] = _source(data["source"])
    data["sessions"] = tuple(SessionWindow(**row) for row in data["sessions"])
    data["segments"] = (None if data["segments"] is None else
                        tuple(_source(row) for row in data["segments"]))
    data["event_calendar"] = _calendar(data["event_calendar"])
    return PairedForwardEpoch(root=root, **data)


def _plan_body(epochs, header):
    template = paired_template(epochs, header=header)
    root = _directory(epochs[0].root)
    _require(all(_directory(e.root) == root for e in epochs), "one development directory")
    return dict(schema="synthetic-paired-operator-plan-v1", mode="OFFLINE", qualified=False,
                entry_enabled=False, development_root=str(root), header=header,
                chain_genesis=make_template(template)[1], release=release_identity(),
                epochs=[_epoch_wire(epoch) for epoch in epochs])


def write_plan(path, epochs, *, header):
    """Freeze a canonical, content-pinned native plan without opening any input bytes."""
    body = _plan_body(epochs, header)
    _separate(path.resolve(), Path(body["development_root"]))
    _directory(path.parent)
    raw = _bytes(body)
    _require(len(raw) <= MAX_PLAN_BYTES, "plan record capacity")
    pin = _write_record(path, raw)
    return dict(plan_sha256=pin, chain_genesis=body["chain_genesis"],
                planned_cells=2 * len(epochs), mode="OFFLINE", qualified=False)


def _load_plan(path, expected_sha256):
    body, raw = _read_record(path, expected_sha256, MAX_PLAN_BYTES)
    _require(body.get("schema") == "synthetic-paired-operator-plan-v1"
             and body.get("mode") == "OFFLINE" and body.get("qualified") is False
             and body.get("entry_enabled") is False, "offline plan schema")
    _require(body.get("release") == release_identity(), "plan release drift")
    try:
        root = Path(body["development_root"])
        _require(_directory(root) == root, "noncanonical development directory")
        _require(type(body["epochs"]) is list, "plan epochs")
        require_study_capacity(2 * len(body["epochs"]))
        epochs = tuple(_decode_epoch(row, root) for row in body["epochs"])
        header = body["header"]
        _require(_bytes(_plan_body(epochs, header)) == raw, "changed native plan")
    except (TypeError, KeyError, ArithmeticError) as exc:
        raise ValueError("invalid native plan") from exc
    return body, raw, epochs, header


def _preflight(body, epochs, plan_sha256, work):
    if work.exists() or work.is_symlink():
        raise FileExistsError(work)
    parent = _directory(work.parent)
    root = Path(body["development_root"])
    _separate(work.resolve(), root)
    _require(os.access(parent, os.W_OK | os.X_OK), "run parent not writable")
    space = os.statvfs(parent)
    available = space.f_bavail * space.f_frsize
    declared = 2 * sum(sum(epoch.capacity[key] for key in
                           ("archive_bytes", "terminal_bytes", "claim_bytes"))
                       for epoch in epochs)
    _require(available >= declared and space.f_favail > 0, "storage preflight")
    for epoch in epochs:
        for source in epoch.segments or (epoch.source,):
            info = (root / source.input_sha256).lstat()
            _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                     and 0 < info.st_size <= epoch.max_bytes, "development input metadata")
    return dict(schema="synthetic-paired-preflight-v1", mode="OFFLINE",
                plan_sha256=plan_sha256, chain_genesis=body["chain_genesis"],
                account=epochs[0].policy.book.contract.account,
                planned_cells=2 * len(epochs), declared_artifact_bytes=declared,
                available_bytes=available, available_inodes=space.f_favail,
                quota_verified=False, input_bytes_verified=False,
                entry_enabled=False, qualified=False)


def preflight(plan_path, *, expected_sha256, work_root):
    body, _, epochs, _ = _load_plan(plan_path, expected_sha256)
    return _preflight(body, epochs, expected_sha256, work_root)


class _BoundaryHalt(Exception):
    """A persistent operator stop, observed before another cell is admitted."""


@contextmanager
def _control(work):
    """Short admission/stop serialization, independent of the long writer lease."""
    path = work / "control"
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield path
    finally:
        os.close(fd)


def _halt_present(control):
    marker = control / "halt.json"
    return marker.exists() or marker.is_symlink()


def _control_plan(work, plan_sha256):
    _directory(work)
    body, _ = _read_record(work / "plan.json", plan_sha256, MAX_PLAN_BYTES)
    _require(body.get("schema") == "synthetic-paired-operator-plan-v1"
             and body.get("mode") == "OFFLINE" and body.get("entry_enabled") is False
             and body.get("qualified") is False, "offline control plan")
    return body


def halt(work_root, *, expected_sha256):
    """Persist a stop for subsequent admissions; do not flatten or alter risk stores."""
    _control_plan(work_root, expected_sha256)
    record = dict(schema="synthetic-paired-halt-v1", plan_sha256=expected_sha256,
                  reason="operator halt")
    raw = _bytes(record)
    with _control(work_root) as control:
        marker = control / "halt.json"
        if _halt_present(control):
            _read_record(marker, sha256(raw).hexdigest(), MAX_CHECKPOINT_BYTES)
        else:
            _write_record(marker, raw)
    return dict(mode="OFFLINE", plan_sha256=expected_sha256, halt_requested=True,
                scope="subsequent cell admissions", flat_verified=False, entry_enabled=False)


def status(work_root, *, expected_sha256):
    """Observe local writer/stop metadata, not an authenticated exposure statement."""
    body = _control_plan(work_root, expected_sha256)
    try:
        with lease(work_root):
            active = False
    except BlockingIOError:
        active = True
    with _control(work_root) as control:
        halted = _halt_present(control)
        admitted = sum(p.name.startswith("admitted-") and p.suffix == ".json"
                       for p in control.iterdir())
    checkpoints = _directory(work_root / "checkpoints")
    records = tuple(p for p in checkpoints.iterdir() if p.suffix == ".json")
    observed = len(records)
    incomplete = sum(not _observed_checkpoint_complete(p) for p in records)
    return dict(schema="synthetic-paired-status-v1", mode="OFFLINE",
                plan_sha256=expected_sha256, account=body["header"]["account"],
                writer_active=active, halt_requested=halted, observed_admissions=admitted,
                observed_checkpoints=observed, planned_cells=2 * len(body["epochs"]),
                exposure_verified=False, integrity_verified=False,
                observed_checkpoint_count_mismatch=(observed != admitted + 1),
                observed_incomplete_checkpoints=incomplete,
                reconciliation_required=(
                    True if not active and (observed != admitted + 1 or incomplete) else None),
                entry_enabled=False, qualified=False)


def _admission_bytes(plan_sha256, prior_tip, role, window, ordinal):
    return _bytes(dict(schema="synthetic-paired-admission-v1", plan_sha256=plan_sha256,
                       prior_tip=prior_tip, role=role, window=window, ordinal=ordinal))


def _retain_checkpoint(work, plan_sha256, tip, pins, *, allow_existing=False):
    ordinal = sum(len(cells) for cells in pins.values())
    record = dict(schema="synthetic-paired-checkpoint-v1", plan_sha256=plan_sha256,
                  chain_tip=tip, receipt_tips=pins, ordinal=ordinal)
    path = work / "checkpoints" / f"{ordinal:03d}.json"
    raw = _bytes(record)
    _require(len(raw) <= MAX_CHECKPOINT_BYTES, "checkpoint capacity")
    if allow_existing:
        pin = _reconcile_checkpoint_record(path, raw)
    else:
        pin = _write_record(path, raw)
    return dict(path=str(path), sha256=pin, chain_tip=tip, ordinal=ordinal)


def _emit_boundary(announce, plan_sha256, event):
    if announce is not None:
        announce(dict(event, schema="synthetic-paired-boundary-v1", plan_sha256=plan_sha256))


def start(plan_path, *, expected_sha256, work_root, announce=None, announce_boundary=None):
    """Start exactly once in a new directory. Retain pins before the next cell."""
    _require(announce is None or callable(announce), "checkpoint announcer")
    _require(announce_boundary is None or callable(announce_boundary), "boundary announcer")
    body, raw, epochs, header = _load_plan(plan_path, expected_sha256)
    _preflight(body, epochs, expected_sha256, work_root)
    work_root.mkdir(mode=0o700)
    with lease(work_root):
        _write_record(work_root / "plan.json", raw)
        chain = freeze_paired_forward(work_root / "chain.sqlite", epochs, header=header)
        genesis = body["chain_genesis"]
        _require(chain.tip() == genesis, "plan genesis")
        (work_root / "checkpoints").mkdir(mode=0o700)
        (work_root / "control").mkdir(mode=0o700)
        last = None
        latest_pins = None

        def emit(event):
            _emit_boundary(announce_boundary, expected_sha256, event)

        def retain(tip, pins):
            nonlocal last, latest_pins
            if last is not None:
                emit(dict(event="linked", chain_tip=tip,
                          receipt_tips={role: cells.copy() for role, cells in pins.items()},
                          ordinal=sum(len(cells) for cells in pins.values())))
            last = _retain_checkpoint(work_root, expected_sha256, tip, pins)
            latest_pins = {role: cells.copy() for role, cells in pins.items()}
            if announce is not None:
                announce(dict(last))

        def admit(tip, role, name):
            with _control(work_root) as control:
                if _halt_present(control):
                    raise _BoundaryHalt
                _require(last["chain_tip"] == tip, "unretained previous checkpoint")
                ordinal = last["ordinal"] + 1
                raw_admission = _admission_bytes(expected_sha256, tip, role, name, ordinal)
                _write_record(control / f"admitted-{ordinal:03d}.json", raw_admission)

        retain(genesis, {"H1": {}, "S1": {}})
        state = "REPORT_READY"
        try:
            tip, _, report = run_paired_forward(
                chain, expected_tip=genesis, epochs=epochs, work_root=work_root,
                on_commit=retain, before_cell=admit,
                on_boundary=emit if announce_boundary is not None else None)
        except _BoundaryHalt:
            state = "STOPPED_AT_BOUNDARY"
            tip = last["chain_tip"]
            report = inspect_paired_forward(
                chain, expected_tip=tip, epochs=epochs, work_root=work_root,
                receipt_tips=latest_pins)
        _require(last["chain_tip"] == tip, "missing final checkpoint")
        result = dict(schema="synthetic-paired-operator-result-v1", mode="OFFLINE",
                      state=state, checkpoint=last, report=report,
                      entry_enabled=False, qualified=False)
        _write_record(work_root / "result.json", _bytes(result))
        return result


def _checkpoint_context(work_root, checkpoint_path, expected_sha256):
    record, _ = _read_record(checkpoint_path, expected_sha256, MAX_CHECKPOINT_BYTES)
    _require(set(record) == {"schema", "plan_sha256", "chain_tip", "receipt_tips", "ordinal"}
             and record["schema"] == "synthetic-paired-checkpoint-v1", "checkpoint schema")
    _pin(record["chain_tip"])
    pins = record["receipt_tips"]
    _require(type(pins) is dict and set(pins) == {"H1", "S1"}
             and all(type(cells) is dict for cells in pins.values()), "checkpoint receipts")
    for cells in pins.values():
        for tip in cells.values():
            _pin(tip)
    ordinal = sum(len(cells) for cells in pins.values())
    _require(type(record["ordinal"]) is int and record["ordinal"] == ordinal,
             "checkpoint ordinal")
    body, _, epochs, header = _load_plan(work_root / "plan.json", record["plan_sha256"])
    _separate(work_root.resolve(), Path(body["development_root"]))
    _require(ordinal <= 2 * len(epochs), "checkpoint capacity")
    path = work_root / "chain.sqlite"
    _require(path.is_file() and not path.is_symlink(), "missing original chain")
    chain = ChainLog(path)
    _require(chain.template() == paired_template(epochs, header=header),
             "changed frozen plan template")
    return record, epochs, chain


def inspect(work_root, checkpoint_path, *, expected_sha256):
    """Inspect a retained checkpoint; never execute, reconcile, or trust result.json."""
    _directory(work_root)
    with lease(work_root):
        record, epochs, chain = _checkpoint_context(work_root, checkpoint_path, expected_sha256)
        return inspect_paired_forward(
            chain, expected_tip=record["chain_tip"], epochs=epochs,
            work_root=work_root, receipt_tips=record["receipt_tips"])


def _verify_admission(work_root, record, role, window):
    ordinal = record["ordinal"] + 1
    raw = _admission_bytes(record["plan_sha256"], record["chain_tip"], role, window, ordinal)
    with _control(work_root) as control:
        _read_record(control / f"admitted-{ordinal:03d}.json",
                     sha256(raw).hexdigest(), MAX_CHECKPOINT_BYTES)
    return _directory(work_root / "checkpoints") / f"{ordinal:03d}.json"


def resolve_claim(work_root, checkpoint_path, *, expected_sha256, chain_tip, role, window,
                  registry_tip):
    """Resolve an original unfinished claim without creating an account link."""
    _directory(work_root)
    with lease(work_root):
        record, epochs, chain = _checkpoint_context(work_root, checkpoint_path, expected_sha256)
        _pin(chain_tip)
        chain.verified_trace(chain_tip)
        halt(work_root, expected_sha256=record["plan_sha256"])
        next_checkpoint = _verify_admission(work_root, record, role, window)
        if next_checkpoint.exists() or next_checkpoint.is_symlink():
            raise FileExistsError(next_checkpoint)
        receipt = resolve_paired_claim(
            chain, expected_tip=chain_tip, prior_tip=record["chain_tip"], epochs=epochs,
            work_root=work_root, receipt_tips=record["receipt_tips"], role=role,
            window=window, registry_tip=registry_tip)
        _require(chain.tip() == chain_tip, "unexpected recovery link")
        return dict(mode="OFFLINE", state="RECEIPT_READY_STOPPED", chain_tip=chain_tip,
                    role=role, window=window, receipt_tip=receipt.tip,
                    artifact=receipt.artifact, outcome=receipt.outcome.value,
                    reason=receipt.reason, entry_enabled=False, qualified=False)


def recover(work_root, checkpoint_path, *, expected_sha256, chain_tip, role, window,
            terminal_tip, kind, announce=None, announce_boundary=None):
    """Explicitly link a committed receipt and retain a stopped checkpoint.

    No quote replay, automatic resume or risk reset.
    A checkpoint publication failure leaves the original linked result retained.
    """
    _require(announce is None or callable(announce), "checkpoint announcer")
    _require(announce_boundary is None or callable(announce_boundary), "boundary announcer")
    _directory(work_root)
    with lease(work_root):
        record, epochs, chain = _checkpoint_context(work_root, checkpoint_path, expected_sha256)
        _pin(chain_tip)
        chain.verified_trace(chain_tip)
        halt(work_root, expected_sha256=record["plan_sha256"])
        next_checkpoint = _verify_admission(work_root, record, role, window)
        if next_checkpoint.exists() or next_checkpoint.is_symlink():
            raise FileExistsError(next_checkpoint)
        after, pins = recover_paired_receipt(
            chain, expected_tip=chain_tip, prior_tip=record["chain_tip"], epochs=epochs,
            work_root=work_root, receipt_tips=record["receipt_tips"], role=role,
            window=window, terminal_tip=terminal_tip, kind=kind)
        _emit_boundary(announce_boundary, record["plan_sha256"], dict(
            event="linked", chain_tip=after, receipt_tips={r: c.copy() for r, c in pins.items()},
            ordinal=record["ordinal"] + 1))
        checkpoint = _retain_checkpoint(work_root, record["plan_sha256"], after, pins)
        if announce is not None:
            announce(dict(checkpoint))
        report = inspect_paired_forward(
            chain, expected_tip=after, epochs=epochs, work_root=work_root, receipt_tips=pins)
        return dict(mode="OFFLINE", state="RECOVERED_STOPPED", checkpoint=checkpoint,
                    report=report, entry_enabled=False, qualified=False)


def reconcile_checkpoint(work_root, checkpoint_path, *, expected_sha256, chain_tip,
                         role, window, terminal_tip):
    """Reconstruct a missing or torn checkpoint from one independently pinned existing link."""
    _directory(work_root)
    with lease(work_root):
        record, epochs, chain = _checkpoint_context(work_root, checkpoint_path, expected_sha256)
        _pin(chain_tip)
        chain.verified_trace(chain_tip)
        _verify_admission(work_root, record, role, window)
        pins, report = reconcile_paired_checkpoint(
            chain, expected_tip=chain_tip, prior_tip=record["chain_tip"], epochs=epochs,
            work_root=work_root, receipt_tips=record["receipt_tips"], role=role,
            window=window, terminal_tip=terminal_tip)
        halt(work_root, expected_sha256=record["plan_sha256"])
        checkpoint = _retain_checkpoint(
            work_root, record["plan_sha256"], chain_tip, pins, allow_existing=True)
        return dict(mode="OFFLINE", state="CHECKPOINT_RECONCILED_STOPPED",
                    checkpoint=checkpoint, report=report, entry_enabled=False, qualified=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for action in ("preflight", "start"):
        sub = commands.add_parser(action, allow_abbrev=False)
        sub.add_argument("plan", type=Path)
        sub.add_argument("work", type=Path)
        sub.add_argument("--sha256", required=True)
        if action == "start":
            sub.add_argument("--boundary-evidence", action="store_true")
    for action in ("status", "halt"):
        sub = commands.add_parser(action, allow_abbrev=False)
        sub.add_argument("work", type=Path)
        sub.add_argument("--sha256", required=True)
    for action in ("inspect", "recover", "resolve-claim", "reconcile-checkpoint"):
        sub = commands.add_parser(action, allow_abbrev=False)
        sub.add_argument("work", type=Path)
        sub.add_argument("checkpoint", type=Path)
        sub.add_argument("--sha256", required=True)
        if action != "inspect":
            sub.add_argument("--chain-tip", required=True)
            sub.add_argument("--role", required=True, choices=("H1", "S1"))
            sub.add_argument("--window", required=True)
            pin = "--registry-tip" if action == "resolve-claim" else "--receipt-tip"
            sub.add_argument(pin, required=True)
        if action == "recover":
            sub.add_argument("--kind", required=True, choices=("terminal", "incident"))
            sub.add_argument("--boundary-evidence", action="store_true")
    args = parser.parse_args()

    def announce(record):
        print(canonical_json(record), file=sys.stderr, flush=True)

    boundary = announce if getattr(args, "boundary_evidence", False) else None
    try:
        if args.command == "inspect":
            result = inspect(args.work, args.checkpoint, expected_sha256=args.sha256)
        elif args.command in ("status", "halt"):
            result = {"status": status, "halt": halt}[args.command](
                args.work, expected_sha256=args.sha256)
        elif args.command == "recover":
            result = recover(
                args.work, args.checkpoint, expected_sha256=args.sha256,
                chain_tip=args.chain_tip, role=args.role, window=args.window,
                terminal_tip=args.receipt_tip, kind=args.kind,
                announce=announce, announce_boundary=boundary)
        elif args.command == "resolve-claim":
            result = resolve_claim(
                args.work, args.checkpoint, expected_sha256=args.sha256,
                chain_tip=args.chain_tip, role=args.role, window=args.window,
                registry_tip=args.registry_tip)
        elif args.command == "reconcile-checkpoint":
            result = reconcile_checkpoint(
                args.work, args.checkpoint, expected_sha256=args.sha256,
                chain_tip=args.chain_tip, role=args.role, window=args.window,
                terminal_tip=args.receipt_tip)
        elif args.command == "preflight":
            result = preflight(args.plan, expected_sha256=args.sha256, work_root=args.work)
        else:
            result = start(
                args.plan, expected_sha256=args.sha256, work_root=args.work,
                announce=announce, announce_boundary=boundary)
    except (ValueError, OSError, sqlite3.Error, TypeError, KeyError, ArithmeticError) as exc:
        print(f"Offline paired operation blocked: {exc}", file=sys.stderr)
        return 1
    print(canonical_json(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
