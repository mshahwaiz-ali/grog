"""Bounded registered synthetic H1 runs. No holdout route or qualification verdict."""

import json
import os
import sqlite3
from collections import Counter
from dataclasses import asdict, dataclass
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

from grog.domain.ids import canonical_json
from grog.v2.cycle_history import MAX_CYCLES, archive_cycle, genesis
from grog.v2.cycle_statement import reconcile_archive
from grog.v2.domain import _digest
from grog.v2.evaluation import summarize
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


@dataclass(frozen=True, slots=True)
class Prepared:
    """Retain independently before FINISH when crash recovery is required."""

    attempt: str
    before: str
    receipt: Receipt


def _publish(root, body, *, name=None):
    data = canonical_json(body).encode("ascii") + b"\n"
    digest = sha256(data).hexdigest()
    with NamedTemporaryFile(dir=root) as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
        os.link(out.name, root / (name or digest))
    fd = os.open(root, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return digest


def _claim_path(registry, attempt):
    # Registry keys have already been verified by _registered.
    path = registry.path.resolve()
    return path.with_name(f".{path.name}.{attempt}.claim")


def _claim(registry, attempt, tip, gate, opening, accounts):
    """Exclusive durable single-host claim. Never clear an interrupted attempt."""
    path = _claim_path(registry, attempt)
    fixtures = _digest([asdict(opening), [asdict(a) for a in accounts]])
    body = dict(schema="trial-claim-v1", attempt=attempt, plan=registry.plan.key,
                before=tip, policy=gate.policy.key, fixtures=fixtures)
    try:
        return _publish(path.parent, body, name=path.name)
    except FileExistsError as exc:
        raise ValueError("trial already claimed") from exc


def _verify_claim(registry, key, body):
    path = _claim_path(registry, key)
    _require(path.is_file() and not path.is_symlink() and path.stat().st_size < 4096
             and sha256(path.read_bytes()).hexdigest() == body["claim"], "trial claim mismatch")


def _registered(registry, tip, key):
    matches = [a for a in registry.view(tip).attempts if a.manifest.key == key]
    _require(len(matches) == 1 and matches[0].manifest.evidence is Evidence.SYNTHETIC,
             "registered synthetic attempt required")
    return matches[0]


_RESULT_SCHEMAS = frozenset({"checked-h1-result-v1", "checked-s1-result-v1"})


def _verify_artifact(artifacts, attempt, receipt, plan):
    _require(len(receipt.artifact) == 64 and set(receipt.artifact) <= set("0123456789abcdef"),
             "artifact digest")
    _require(receipt.artifact != plan.holdout.digest and all(
        receipt.artifact not in (fold.train.digest, fold.forward.digest) for fold in plan.folds
    ), "partition cannot be a trial artifact")
    path = artifacts / receipt.artifact
    _require(path.is_file() and not path.is_symlink() and path.stat().st_size < 2**20,
             "invalid trial artifact")
    data = path.read_bytes()
    _require(sha256(data).hexdigest() == receipt.artifact, "trial artifact mismatch")
    body = json.loads(data)
    _require(type(body) is dict and body.get("schema") in _RESULT_SCHEMAS
             and body.get("attempt") == attempt and body.get("qualified") is False
             and body.get("outcome") == receipt.outcome and body.get("reason") == receipt.reason,
             "terminal binding")
    return body


def read_receipt(registry: Registry, attempt: str, *, expected_tip: str, artifacts: Path):
    """Resolve a lost FINISH reply without submitting another trial or terminal event."""
    record = _registered(registry, expected_tip, attempt)
    _require(record.outcome is not None, "unfinished attempt")
    body = _verify_artifact(artifacts, attempt, record, registry.plan)
    if "claim" in body:
        _verify_claim(registry, attempt, body)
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


def _summarize(body, gate, history, result):
    with gate._transaction() as db:
        breaches = Counter(
            reason for (row,) in db.execute(
                """SELECT reason FROM audit WHERE reason LIKE '["mark-v1",%' ORDER BY seq"""
            ) for reason in json.loads(row)[-1]
        )
    body["breached_mark_counts"] = breaches
    metrics = summarize(result.trips, unresolved=0, hard_violations=breaches["hard"])
    opening = Fraction(gate.policy.book.initial)
    _require(opening + metrics.net == result.cash == Fraction(body["marks"]["last"]),
             "marked closing reconciliation")
    body["economics"] = dict(
        currency=gate.policy.book.contract.account_currency, opening=str(opening),
        closing=str(result.cash), gross=str(metrics.gross), fees=str(metrics.costs),
        net=str(metrics.net), turnover=str(metrics.turnover),
        expectancy=None if metrics.expectancy is None else str(metrics.expectancy),
        mean_r=None if metrics.mean_r is None else str(metrics.mean_r),
        hit_rate=None if metrics.hit_rate is None else str(metrics.hit_rate),
        profit_factor=None if metrics.profit_factor is None else str(metrics.profit_factor),
        break_even_cost_per_turnover=(str(metrics.gross / metrics.turnover)
                                      if metrics.turnover else None),
    )
    cycles = [row.closed for row in history.cycles]
    body["execution"] = dict(
        submitted=len(cycles), unfilled=result.unfilled,
        partial=sum(0 < c.proof.filled < c.request.quantity for c in cycles),
        full=sum(c.proof.filled == c.request.quantity for c in cycles),
        closed=metrics.trips, long=sum(trip.side == 1 for trip in result.trips),
        short=sum(trip.side == -1 for trip in result.trips),
    )


def _finish_replay(gate, life, steps, tip, body):
    body["marks"] = steps.verified_marks()
    proof = steps.statement.proof
    view = life.view()
    body.update(report=proof.tip, position=view.position, pending=view.pending,
                unknown=view.unknown, halted=gate.status().halted, archive=tip)
    if view.position or view.pending or view.unknown or view.breach or view.replacement is not None:
        _halt(gate, "unresolved trial EOF")
        body.update(store=recovery_pin(life), halted=True)
        return Outcome.FAILED, "unresolved exposure", None
    history = archive_cycle(life, proof, expected_tip=tip)
    result = reconcile_archive(gate, expected_tip=history.tip)
    _require(result.cash == proof.cash, "closing cash mismatch")
    body.update(archive=history.tip, store=recovery_pin(life), cash=str(result.cash),
                unfilled=result.unfilled, trips=[_trip(t) for t in result.trips])
    _summarize(body, gate, history, result)
    if result.halted:
        return Outcome.FAILED, "halted", history
    return Outcome.COMPLETE, "reconciled synthetic replay", history


def _s1_ready(step):
    """Return the one fresh READY, False when a READY is not admissible, else None."""
    current = step.comparator
    if current is None or not current.ready:
        return None
    if (step.before_cutoff and len(current.ready) == 1
            and current.ready[0] in current.unblocked):
        return current.ready[0]
    return False


def _replay_s1(registry, attempt, expected_tip, accounts, options, body):
    """Checked frozen S1 only. Cancellations and vetoes stay in the result."""
    gate = options["gate"]
    tip = genesis(gate.policy)
    cursor = 0
    reasons = Counter()
    body["decisions"] = reasons
    repeat = options["repeat"]
    stream = {key: value for key, value in options.items() if key != "repeat"}
    with open_first(registry, attempt, expected_tip=expected_tip, strategy=None,
                    checked=True, repeat=repeat, **stream) as (life, steps):
        if life is None:
            _require(not accounts, "unused account snapshots")
            reasons["no-signal"] += 1
            return Outcome.COMPLETE, "no signal"
        reasons["signal"] += 1
        for step in steps:
            ready = _s1_ready(step)
            state = life.view()
            flat = not (state.position or state.pending or state.unknown or state.breach)
            if ready and flat and repeat:
                if cursor >= len(accounts):
                    reasons["missing-account"] += 1
                    raise ValueError("missing account snapshot")
                life, history = steps.rotate(
                    steps.statement.proof, accounts[cursor], archive_tip=tip)
                cursor += 1
                tip = history.tip
                reasons["signal"] += 1
                continue
            if ready and flat:
                reasons["single-cycle"] += 1
            elif ready:
                reasons["occupied"] += 1
            elif ready is False:
                reasons["ambiguous-or-blocked"] += 1
            steps.match()
        _require(steps.exhausted and cursor == len(accounts), "trial coverage")
        outcome, reason, history = _finish_replay(gate, life, steps, tip, body)
        if history is not None:
            phases = [row.closed.proof.phase for row in history.cycles]
            body["cycles"] = [dict(phase=row.closed.proof.phase, filled=row.closed.proof.filled,
                                   quantity=row.closed.request.quantity,
                                   side=row.closed.request.side,
                                   intent=row.closed.request.intent)
                              for row in history.cycles]
            body["execution"].update(
                cancelled=phases.count("CANCELLED"), expired=phases.count("EXPIRED"),
                rejected=phases.count("REJECTED"))
        return outcome, reason


def _replay(registry, attempt, expected_tip, accounts, options, body):
    gate = options["gate"]
    tip = genesis(gate.policy)
    cursor = 0
    reasons = Counter()
    body["decisions"] = reasons

    def trace(intent):
        reasons[intent.reason] += 1

    with open_first(registry, attempt, expected_tip=expected_tip, checked=True,
                    _trace=trace, **options) as (
        life, steps,
    ):
        if life is None:
            _require(not accounts, "unused account snapshots")
            return Outcome.COMPLETE, "no signal"
        for step in steps:
            p = steps.statement.proof
            if step.frame:
                occupied = bool(p.position or p.phase not in ("EXPIRED", "CANCELLED", "FILLED"))
                enabled = step.before_cutoff and not gate.status().halted
                proposal = decide(options["strategy"], step.frame, occupied=occupied,
                                  short_allowed=options["short_allowed"], entries_allowed=enabled)
                trace(proposal)
                if proposal.action is Action.ENTER:
                    _require(cursor < len(accounts), "missing account snapshot")
                    life, history = steps.rotate(p, accounts[cursor], archive_tip=tip)
                    cursor += 1
                    tip = history.tip
                    continue
            steps.match()
        _require(steps.exhausted and cursor == len(accounts), "trial coverage")
        outcome, reason, _ = _finish_replay(gate, life, steps, tip, body)
        return outcome, reason


def _terminal_tip(view, attempt, outcome, digest, reason):
    # Each BEGIN contributes one row and each completed attempt one FINISH.
    seq = 1 + sum(1 + int(a.outcome is not None) for a in view.attempts)
    event = canonical_json(["FINISH", [attempt, outcome.value, digest, reason]])
    return _digest([view.tip, seq, event])


def _prepare(registry, attempt, expected_tip, artifacts, accounts, options, schema, replay):
    """Consume a fresh isolated fixture once. Caller retains registry and artifact tips."""
    record = _registered(registry, expected_tip, attempt)
    _require(record.outcome is None, "terminal attempt")
    _require(artifacts.is_dir() and not artifacts.is_symlink()
             and artifacts.resolve() != options["root"].resolve(), "separate artifact directory")
    _require(type(accounts) is tuple and len(accounts) < MAX_CYCLES
             and all(type(a) is Snapshot for a in accounts),
             "account fixtures")
    gate = options["gate"]
    with gate._transaction() as db:
        _require(not db.execute("SELECT 1 FROM audit").fetchone()
                 and not db.execute("SELECT 1 FROM intents").fetchone(), "fresh trial required")
    _require(type(options["snapshot"]) is Snapshot, "opening fixture")
    claim = _claim(registry, attempt, expected_tip, gate, options["snapshot"], accounts)
    manifest = record.manifest
    part = registry.plan.partition(manifest.phase, manifest.fold)
    body = dict(schema=schema, attempt=attempt, registry=expected_tip, claim=claim,
                evidence="SYNTHETIC", phase=manifest.phase, fold=manifest.fold,
                window=asdict(part.window), input_digest=part.digest, profile=manifest.profile,
                strategy=dict(manifest.pins)["strategy"], stress=options["friction"].case,
                policy=gate.policy.key, qualified=False, trips=[])
    if schema == "checked-s1-result-v1":
        body["simulator"] = ("checked-s1-repeat-v1" if options["repeat"]
                             else "checked-s1-first-v1")
    try:
        outcome, reason = replay(registry, attempt, expected_tip, accounts, options, body)
    except (ValueError, TimeoutError) as exc:
        outcome, reason = Outcome.FAILED, (
            "replay timeout" if type(exc) is TimeoutError else "replay validation failed")
        body["error_digest"] = sha256(str(exc).encode()).hexdigest()
        life = _halt(gate, reason)
        body.update(halted=True, unresolved=True)
        if life:
            try:
                body["store"] = recovery_pin(life)
            except (ValueError, sqlite3.OperationalError):
                body["store"] = None
    body.update(outcome=outcome, reason=reason,
                verdict="INSUFFICIENT" if outcome is Outcome.COMPLETE else "REJECT",
                criterion="synthetic evidence only" if outcome is Outcome.COMPLETE else reason)
    digest = _publish(artifacts, body)
    tip = _terminal_tip(registry.view(expected_tip), attempt, outcome, digest, reason)
    return Prepared(attempt, expected_tip, Receipt(tip, digest, outcome, reason))


def opening_from_terminal(body, book):
    """Carry flat terminal cash into the next epoch. The new baselines equal that cash."""
    from fractions import Fraction

    from grog.v2.accounting import Book

    _require(type(body) is dict and body.get("schema") in _RESULT_SCHEMAS, "terminal schema")
    _require(type(book) is Book and body.get("qualified") is False, "carried opening")
    _require(body.get("position") == 0 and not body.get("pending") and not body.get("unknown"),
             "flat transition")
    cash = Fraction(body["cash"])
    _require(Fraction(book.initial) == cash
             and Fraction(body["economics"]["closing"]) == cash
             and Fraction(body["marks"]["last"]) == cash, "cash continuity")
    return {"cash": str(cash), "flat": True, "rewarm": True, "baselines": "carried-cash",
            "prior_peak": body["marks"]["peak"]}


def prepare_trial(registry: Registry, attempt: str, *, expected_tip: str, artifacts: Path,
                  accounts: tuple[Snapshot, ...] = (), **options) -> Prepared:
    """Registered checked H1 result. An S1 attempt cannot use this schema."""
    _require(options.get("strategy") is not None, "H1 report required")
    return _prepare(registry, attempt, expected_tip, artifacts, accounts, options,
                    "checked-h1-result-v1", _replay)


def prepare_s1_trial(registry: Registry, attempt: str, *, expected_tip: str, artifacts: Path,
                     accounts: tuple[Snapshot, ...] = (), repeat=True, lose_reply=False,
                     **options) -> Prepared:
    """Registered checked S1 result. Failed, cancelled and unfilled cycles remain."""
    _require(options.get("strategy") is None and type(repeat) is bool, "S1 report required")
    _require(type(lose_reply) is bool, "reply mode")
    return _prepare(registry, attempt, expected_tip, artifacts, accounts,
                    {**options, "repeat": repeat, "lose_reply": lose_reply},
                    "checked-s1-result-v1", _replay_s1)


def commit_trial(registry: Registry, prepared: Prepared, *, artifacts: Path) -> Receipt:
    """Retry only the exact terminal write. Refuse changed or advanced history."""
    key, before, receipt = prepared.attempt, prepared.before, prepared.receipt
    body = _verify_artifact(artifacts, key, receipt, registry.plan)
    _require(body["registry"] == before, "wrong preparation")
    try:
        view = registry.view(before)
    except ValueError:
        observed = read_receipt(registry, key, expected_tip=receipt.tip, artifacts=artifacts)
        _require(observed == receipt, "terminal conflict")
        return observed
    _require(_registered(registry, before, key).outcome is None, "already terminal")
    _verify_claim(registry, key, body)
    predicted = _terminal_tip(view, key, receipt.outcome, receipt.artifact, receipt.reason)
    _require(predicted == receipt.tip, "incorrect terminal tip")
    tip = registry.finish(key, receipt.outcome, receipt.artifact, receipt.reason,
                          expected_tip=before)
    _require(tip == receipt.tip, "terminal divergence")
    return receipt


def run_trial(registry: Registry, attempt: str, *, expected_tip: str, artifacts: Path,
              accounts: tuple[Snapshot, ...] = (), **options) -> Receipt:
    prepared = prepare_trial(registry, attempt, expected_tip=expected_tip, artifacts=artifacts,
                             accounts=accounts, **options)
    return commit_trial(registry, prepared, artifacts=artifacts)
