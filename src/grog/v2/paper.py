"""Finite local paper exercise; synthetic only, no network or external account."""

import argparse
import os
import sqlite3
import sys
from dataclasses import asdict, replace
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from grog.domain.ids import canonical_json
from grog.v2 import research
from grog.v2.accounting import Book
from grog.v2.boundary import Contract, Manifest, Session
from grog.v2.domain import (
    EventStamp,
    InstrumentGrid,
    InstrumentIdentity,
    QuoteEvent,
    SourceStream,
    StreamRole,
    _digest,
)
from grog.v2.evaluation import Friction, Stress
from grog.v2.ledger import create_empty
from grog.v2.paired_operator import _bytes, _directory, _read_record, _write_record
from grog.v2.research_input import calendar_pin, contract_pin, scope_pin
from grog.v2.risk import Gate, Policy
from grog.v2.session import lease, release_identity
from grog.v2.strategy import HOUR, Rule, SessionWindow, Strategy
from grog.v2.trial_entry import simulator_pin
from grog.v2.trial_run import (
    _preflight_envelope,
    commit_trial,
    opening_snapshot,
    prepare_trial,
    read_receipt,
    recover_trial,
)

SCENARIOS = ("breakout", "quiet")
SCHEMA = "local-paper-fixture-v1"
CAPACITY = dict(attempts=1, cycles=4, bars=101, archive_bytes=2**20,
                terminal_bytes=research.ARTIFACT_BYTES - 1,
                claim_bytes=research.CLAIM_BYTES - 1)


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _configuration(scenario, *, series_sessions=None, index=0):
    """Generate known synthetic input, never read a provider or sealed partition."""
    _require(scenario in SCENARIOS, "synthetic scenario required")
    release = release_identity()
    series = series_sessions is not None
    sessions = series_sessions if series else (SessionWindow(0, 101 * HOUR, 100 * HOUR + 10),)
    selected = sessions[index]
    origin, end = selected.start, selected.end
    run = f"{SCHEMA}-{index}" if series else SCHEMA
    stream = SourceStream("paper-fixture", run, StreamRole.SYNTHETIC)
    grid = InstrumentGrid(
        InstrumentIdentity("SIM", "GOLD-FIXTURE", "PAPER-01", "fixture", "local"),
        "1", "USD", Decimal(".1"), Decimal(1), sessions[-1].end,
    )
    contract = Contract(
        grid, "PAPER-SYNTHETIC", "USD", "USD", Decimal(1), 1, 10, 1, 10_000,
        0, sessions[-1].end, 0, "aggregate-half-up-v1", "zero-v1", "fixed-v1", "variation-v1",
        "fixture", "bracket", "fixture", tuple(Session(s.start, s.end) for s in sessions),
    )
    points = [(origin + i * HOUR, 110 if scenario == "breakout" and i >= 99 else 100 + i % 2)
              for i in range(101)]
    tail = 110 if scenario == "breakout" else 100
    points.extend((origin + 100 * HOUR + offset, tail) for offset in (3, 4))
    close = 112 if scenario == "breakout" else 100
    points.extend((origin + 100 * HOUR + offset, close) for offset in (10, 12, 13))
    events, lines = [], []
    for seq, (at, bid) in enumerate(points, 1):
        raw = _bytes([SCHEMA, seq, at, bid, bid + 1, 2, 2])
        quote = QuoteEvent(
            EventStamp(stream, str(seq), at, at + 1, seq, sha256(raw).hexdigest(), seq, at),
            grid, bid, bid + 1, 2, 2,
        )
        events.append(quote)
        lines.append(_bytes([quote.canonical_record(), raw.hex(), quote.payload_hash]))
    data = b"".join(lines)
    source = Manifest(stream, contract, SCHEMA, 10, sha256(data).hexdigest())
    book = Book(contract, run, Decimal(100000), Decimal(".01"), Decimal(25), 10)
    policy = Policy(book, 10, 10, 400, 0, 10)
    friction = Friction(Stress.BASE, 2, 10, 0, 1, 1)
    strategy = Strategy(Rule.S2)
    # Unavailable development/holdout placeholders are distinct domain-separated pins.
    # No bytes are created for either; this is not the canonical G01 study or freeze.
    observed = research.Partition(research.Window(origin, end), source.input_sha256)
    if series:
        train = research.Partition(research.Window(0, HOUR),
                                   _digest([SCHEMA, "unavailable-train"]))
        forward = observed
        phase = research.Phase.FORWARD
    else:
        train = observed
        forward = research.Partition(research.Window(end + HOUR, end + 2 * HOUR),
                                     _digest([SCHEMA, "unavailable-forward"]))
        phase = research.Phase.TRAIN
    last = sessions[-1].end
    holdout = research.Partition(research.Window(last + 3 * HOUR, last + 4 * HOUR),
                                 _digest([SCHEMA, "unavailable-holdout"]))
    pins = dict(
        calendar=calendar_pin(source, sessions), cleaning=_digest([SCHEMA, "no-cleaning"]),
        contract=contract_pin(source), costs=_digest([SCHEMA, policy.round_trip_fee]),
        environment=_digest([release["python"], release["sqlite"]]), lock=release["lock"],
        policy=policy.key, report=_digest([SCHEMA, "checked-h1-result-v1"]),
        simulator=simulator_pin(friction, False, checked=True), strategy=strategy.key,
    )
    # The synthetic registry's 64-digit code identity binds actual local source hashes,
    # not a claimed Git tree or independent attestation.
    manifest = research.Manifest(
        "0" * 64, scenario, phase, 0, observed.digest,
        research.Evidence.SYNTHETIC, _digest(release["source"]),
        tuple((name, pins[name]) for name in research.PIN_NAMES), 4201,
    )
    plan = research.Plan(
        _digest([SCHEMA, "nonqualifying-paper-series" if series else
                 "nonqualifying-paper-exercise"]), scope_pin(source), pins["calendar"],
        HOUR, (research.Fold(train, forward),), holdout,
        (strategy.key,), (manifest.profile,), strategy.key,
    )
    manifest = replace(manifest, plan=plan.key)
    body = dict(schema=SCHEMA, scenario=scenario, mode="OFFLINE", qualified=False,
                external_entry_enabled=False, evidence="SYNTHETIC", release=release,
                plan=plan.key, attempt=manifest.key, input_sha256=source.input_sha256,
                opening_cash="100000", currency="USD", capacity=CAPACITY)
    return body, data, events[100], source, sessions, policy, strategy, friction, plan, manifest


def _pin(body):
    return sha256(_bytes(body)).hexdigest()


def preflight(path, scenario):
    body, data, *_ = _configuration(scenario)
    _require(not path.exists() and not path.is_symlink(), "new paper directory required")
    parent = _directory(path.parent)
    _require(os.access(parent, os.W_OK | os.X_OK), "paper parent not writable")
    space = os.statvfs(parent)
    declared = sum(CAPACITY[k] for k in ("archive_bytes", "terminal_bytes", "claim_bytes"))
    _require(space.f_bavail * space.f_frsize >= declared + len(data) + 8 * 2**20
             and space.f_favail >= 32, "storage preflight")
    research.require_study_capacity(1)
    return dict(body, plan_sha256=_pin(body), input_bytes=len(data), quota_verified=False,
                state="PREFLIGHT_ONLY")


def _paths(path):
    return path / "registry.grogresearch", path / "account.grogrisk", path / "artifacts"


def _load(path, expected_sha256):
    _directory(path)
    body, _ = _read_record(path / "plan.json", expected_sha256, 65536)
    setup = _configuration(body.get("scenario"))
    _require(body == setup[0], "paper release or plan drift")
    return setup


def _result(path, receipt):
    body, _ = _read_record(path / "artifacts" / receipt.artifact, receipt.artifact,
                           research.ARTIFACT_BYTES - 1)
    return dict(schema=SCHEMA, mode="OFFLINE", qualified=False,
                external_entry_enabled=False, receipt=asdict(receipt), report=body)


def start(path, scenario, *, expected_sha256, announce):
    """One create-only run. Announce independent recovery pins before first replay."""
    _require(callable(announce), "independent pin announcer required")
    checked = preflight(path, scenario)
    _require(checked["plan_sha256"] == expected_sha256, "paper plan digest mismatch")
    setup = _configuration(scenario)
    body, data, trigger, source, sessions, policy, strategy, friction, plan, manifest = setup
    _require(_pin(body) == expected_sha256, "paper release drift")
    path.mkdir(mode=0o700)
    with lease(path):
        _write_record(path / "plan.json", _bytes(body))
        root = path / "development"
        root.mkdir(mode=0o700)
        _write_record(root / source.input_sha256, data)
        registry_path, gate_path, artifacts = _paths(path)
        artifacts.mkdir(mode=0o700)
        registry = research.Registry.create(registry_path, plan)
        tip = registry.begin(manifest, expected_tip=plan.key)
        gate = Gate.create(gate_path, policy)
        ledger = path / "opening.grogledger"
        create_empty(ledger, policy.book)
        snapshot = opening_snapshot(policy, ledger, trigger, trigger.stamp.received_time_ms,
                                    side="BUY")
        args = dict(registry=registry, attempt=manifest.key, expected_tip=tip,
                    artifacts=artifacts, root=root, max_bytes=len(data) + 1, source=source,
                    sessions=sessions, strategy=strategy, friction=friction, short_allowed=False,
                    gate=gate, ledger=ledger, snapshot=snapshot, capacity=dict(CAPACITY),
                    causal_rotations=True)
        claim = _preflight_envelope(args, snapshot)
        announce(dict(event="before-replay", plan_sha256=expected_sha256,
                      registry_tip=tip, claim_sha256=claim, attempt=manifest.key))
        prepared = prepare_trial(**args, _expected_claim=claim)
        announce(dict(event="prepared", plan_sha256=expected_sha256,
                      receipt=asdict(prepared.receipt)))
        receipt = commit_trial(registry, prepared, artifacts=artifacts)
        _require(read_receipt(registry, manifest.key, expected_tip=receipt.tip,
                              artifacts=artifacts) == receipt, "paper receipt mismatch")
        return _result(path, receipt)


def status(path, *, expected_sha256, registry_tip):
    """Read pinned registry evidence only; never report unverified current exposure."""
    *_, plan, manifest = _load(path, expected_sha256)
    registry_path, _, artifacts = _paths(path)
    registry = research.Registry(registry_path, plan)
    view = registry.view(registry_tip)
    _require(len(view.attempts) == 1 and view.attempts[0].manifest == manifest,
             "paper attempt mismatch")
    if view.attempts[0].outcome is None:
        return dict(schema=SCHEMA, state="UNFINISHED", registry_tip=registry_tip,
                    current_exposure="UNVERIFIED", qualified=False,
                    external_entry_enabled=False)
    receipt = read_receipt(registry, manifest.key, expected_tip=registry_tip, artifacts=artifacts)
    return _result(path, receipt)


def recover(path, *, expected_sha256, registry_tip, claim_sha256):
    """Recover an exact original claim under the writer lease. Never replay or rearm."""
    _, _, _, _, _, policy, _, _, plan, manifest = _load(path, expected_sha256)
    _require(type(claim_sha256) is str and len(claim_sha256) == 64
             and set(claim_sha256) <= set("0123456789abcdef"), "independent claim pin required")
    with lease(path):
        registry_path, gate_path, artifacts = _paths(path)
        registry = research.Registry(registry_path, plan)
        receipt = recover_trial(registry, manifest.key, expected_tip=registry_tip,
                                artifacts=artifacts, gate=Gate(gate_path, policy),
                                expected_claim=claim_sha256)
        return _result(path, receipt)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("preflight", "start", "status", "recover"):
        command = sub.add_parser(action, allow_abbrev=False)
        command.add_argument("path", type=Path)
        if action in ("preflight", "start"):
            command.add_argument("--scenario", required=True, choices=SCENARIOS)
        if action != "preflight":
            command.add_argument("--sha256", required=True)
        if action in ("status", "recover"):
            command.add_argument("--registry-tip", required=True)
        if action == "recover":
            command.add_argument("--claim-sha256", required=True)
    args = parser.parse_args()
    try:
        if args.action == "preflight":
            result = preflight(args.path, args.scenario)
        elif args.action == "start":
            result = start(args.path, args.scenario, expected_sha256=args.sha256,
                           announce=lambda row: print(canonical_json(row), file=sys.stderr,
                                                      flush=True))
        else:
            options = dict(expected_sha256=args.sha256, registry_tip=args.registry_tip)
            if args.action == "recover":
                result = recover(args.path, **options, claim_sha256=args.claim_sha256)
            else:
                result = status(args.path, **options)
    except (ValueError, OSError, sqlite3.Error, TypeError, KeyError, ArithmeticError) as exc:
        print(f"Local paper exercise blocked: {exc}", file=sys.stderr)
        return 1
    print(canonical_json(result))
    receipt = result.get("receipt")
    return int(receipt is not None and receipt["outcome"] != research.Outcome.COMPLETE)


if __name__ == "__main__":
    raise SystemExit(main())
