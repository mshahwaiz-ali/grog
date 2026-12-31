"""Bounded registered synthetic H1 runs. No holdout route or qualification verdict."""

import json
import os
from dataclasses import asdict, dataclass
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

from grog.domain.ids import canonical_json
from grog.v2.cycle_history import archive_cycle, genesis
from grog.v2.cycle_statement import reconcile_archive
from grog.v2.lifecycle import Lifecycle
from grog.v2.recovery_pin import recovery_pin
from grog.v2.research import Evidence, Outcome, Registry
from grog.v2.risk import Snapshot, _require
from grog.v2.strategy import Action, decide
from grog.v2.trial_entry import open_first


@dataclass(frozen=True, slots=True)
class Receipt:
    tip: str
    artifact: str
    outcome: Outcome
    reason: str


def _publish(root, body):
    data = canonical_json(body).encode("ascii") + b"\n"
    digest = sha256(data).hexdigest()
    with NamedTemporaryFile(dir=root) as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
        os.link(out.name, root / digest)
    fd = os.open(root, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return digest


def _registered(registry, tip, key):
    matches = [a for a in registry.view(tip).attempts if a.manifest.key == key]
    _require(len(matches) == 1 and matches[0].manifest.evidence is Evidence.SYNTHETIC,
             "registered synthetic attempt required")
    return matches[0]


def read_receipt(registry: Registry, attempt: str, *, expected_tip: str, artifacts: Path):
    """Resolve a lost FINISH reply without submitting another trial or terminal event."""
    record = _registered(registry, expected_tip, attempt)
    _require(record.outcome is not None, "unfinished attempt")
    path = artifacts / record.artifact
    _require(path.is_file() and not path.is_symlink() and path.stat().st_size < 2**20,
             "invalid trial artifact")
    data = path.read_bytes()
    _require(sha256(data).hexdigest() == record.artifact, "trial artifact mismatch")
    body = json.loads(data)
    _require(body["schema"] == "checked-h1-result-v1" and body["attempt"] == attempt
             and body["outcome"] == record.outcome and body["reason"] == record.reason,
             "terminal binding")
    return Receipt(expected_tip, record.artifact, record.outcome, record.reason)


def _trip(trip):
    return {key: str(value) if isinstance(value, Fraction) else value
            for key, value in asdict(trip).items()}


def _halt(gate, reason):
    """Persist a veto without claiming cancellation, flatness or an observed fill."""
    with gate._transaction() as db:
        clock = db.execute("SELECT clock FROM control").fetchone()[0]
        receipt = db.execute("SELECT max(at) FROM audit").fetchone()[0]
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='quotes'").fetchone():
            clock = max(clock, db.execute("SELECT max(at) FROM quotes").fetchone()[0] or 0)
        db.execute("UPDATE control SET halted=1")
        gate._audit(db, reason, max(clock, receipt or 0))
        row = db.execute("SELECT token FROM outbox").fetchone()
    return Lifecycle(gate, row[0]) if row else None


def _replay(registry, attempt, expected_tip, accounts, options, body):
    gate = options["gate"]
    tip = genesis(gate.policy)
    cursor = 0
    with open_first(registry, attempt, expected_tip=expected_tip, checked=True, **options) as (
        life, steps,
    ):
        if life is None:
            _require(not accounts, "unused account snapshots")
            return Outcome.COMPLETE, "no signal"
        for step in steps:
            p = steps.statement.proof
            if (step.frame and not p.position and p.phase in ("EXPIRED", "CANCELLED", "FILLED")
                    and not gate.status().halted):
                proposal = decide(options["strategy"], step.frame, occupied=False,
                                  short_allowed=options["short_allowed"],
                                  entries_allowed=step.before_cutoff)
                if proposal.action is Action.ENTER:
                    _require(cursor < len(accounts), "missing account snapshot")
                    life, history = steps.rotate(p, accounts[cursor], archive_tip=tip)
                    cursor += 1
                    tip = history.tip
                    continue
            steps.match()
        _require(steps.exhausted and cursor == len(accounts), "trial coverage")
        proof = steps.statement.proof
        v = life.view()
        body.update(report=proof.tip, position=v.position, pending=v.pending,
                    unknown=v.unknown, halted=gate.status().halted, archive=tip)
        if v.position or v.pending or v.unknown or v.breach or v.replacement is not None:
            _halt(gate, "unresolved trial EOF")
            body.update(store=recovery_pin(life), halted=True)
            return Outcome.FAILED, "unresolved exposure"
        h = archive_cycle(life, proof, expected_tip=tip)
        result = reconcile_archive(gate, expected_tip=h.tip)
        _require(result.cash == proof.cash, "closing cash mismatch")
        body.update(archive=h.tip, store=recovery_pin(life), cash=str(result.cash),
                    unfilled=result.unfilled, trips=[_trip(t) for t in result.trips])
        if result.halted:
            return Outcome.FAILED, "halted"
        return Outcome.COMPLETE, "reconciled synthetic replay"


def run_trial(registry: Registry, attempt: str, *, expected_tip: str, artifacts: Path,
              accounts: tuple[Snapshot, ...] = (), **options) -> Receipt:
    """Consume a fresh isolated fixture once. Caller retains registry and artifact tips."""
    record = _registered(registry, expected_tip, attempt)
    _require(record.outcome is None, "terminal attempt")
    _require(artifacts.is_dir() and not artifacts.is_symlink()
             and artifacts.resolve() != options["root"].resolve(), "separate artifact directory")
    _require(type(accounts) is tuple and all(type(a) is Snapshot for a in accounts),
             "account fixtures")
    gate = options["gate"]
    with gate._transaction() as db:
        _require(not db.execute("SELECT 1 FROM audit").fetchone()
                 and not db.execute("SELECT 1 FROM intents").fetchone(), "fresh trial required")
    body = dict(schema="checked-h1-result-v1", attempt=attempt, registry=expected_tip,
                policy=gate.policy.key, qualified=False, trips=[])
    try:
        outcome, reason = _replay(registry, attempt, expected_tip, accounts, options, body)
    except ValueError as exc:
        outcome, reason = Outcome.FAILED, "replay validation failed"
        body["error_digest"] = sha256(str(exc).encode()).hexdigest()
        life = _halt(gate, reason)
        body.update(halted=True, unresolved=True)
        if life:
            try:
                body["store"] = recovery_pin(life)
            except ValueError:
                body["store"] = None
    body.update(outcome=outcome, reason=reason)
    digest = _publish(artifacts, body)
    tip = registry.finish(attempt, outcome, digest, reason, expected_tip=expected_tip)
    return Receipt(tip, digest, outcome, reason)
