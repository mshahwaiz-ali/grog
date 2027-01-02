"""Bounded registered synthetic H1 runs. No holdout route or qualification verdict."""

import fcntl
import json
import os
import sqlite3
import stat
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from fractions import Fraction
from hashlib import sha256
from math import ceil
from pathlib import Path
from tempfile import NamedTemporaryFile

from grog.domain.ids import canonical_json
from grog.v2.accounting import Book
from grog.v2.comparisons import PREDISPATCH_VETO, classify_terminal
from grog.v2.cycle_history import (
    MAX_CYCLES,
    _closed_baselines,
    archive_cycle,
    baseline_pair,
    genesis,
    read_history,
)
from grog.v2.cycle_statement import reconcile_archive
from grog.v2.domain import _digest, exact_units
from grog.v2.evaluation import Friction, RoundTrip, Stress, loss_excess, summarize
from grog.v2.execution_cost import (
    COST_SCHEMA,
    COST_SCHEMAS,
    MANAGEMENT_COST_SCHEMA,
    attribute_execution,
    collect_execution,
)
from grog.v2.lifecycle import Lifecycle
from grog.v2.missed_execution import archived_missed_entries, missed_entries, verify_missed_entries
from grog.v2.recovery_pin import idle_pin, recovery_pin
from grog.v2.research import (
    ARTIFACT_BYTES,
    CLAIM_BYTES,
    PREPARED_BYTES,
    Evidence,
    Outcome,
    Registry,
    require_study_capacity,
)
from grog.v2.risk import CarriedRisk, Gate, Snapshot, _require, carried_opening_bases, through_floor
from grog.v2.strategy import Action, decide
from grog.v2.trial_entry import (
    PAPER_OPERATOR_CONTROL,
    PAPER_OPERATOR_PROTOCOL,
    check_epoch_window,
    check_operator_control,
    open_first,
    s1_model,
    simulator_pin,
)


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
    gate: Gate


def _publish(root, body, *, name=None):
    data = canonical_json(body).encode("ascii") + b"\n"
    limit = ARTIFACT_BYTES
    if name is not None:
        limit = PREPARED_BYTES if name.endswith(".prepared") else CLAIM_BYTES
    _require(len(data) < limit, "explicit capacity stop")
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


@contextmanager
def _exclusive(registry):
    with registry.path.open("rb") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def _identity(path):
    stat = path.stat()
    return [stat.st_dev, stat.st_ino]


def _claim_data(registry, attempt, tip, gate, opening, accounts, artifacts, header):
    fixtures = _digest([asdict(opening), [asdict(a) for a in accounts]])
    return dict(schema="trial-claim-v2", header=header, gate=_identity(gate.path),
                folder=_identity(artifacts), attempt=attempt, plan=registry.plan.key,
                before=tip, policy=gate.policy.key, fixtures=fixtures)


def _claim(registry, attempt, tip, gate, opening, accounts, artifacts, header, expected=None):
    """Exclusive durable single-host claim. Never clear an interrupted attempt."""
    path = _claim_path(registry, attempt)
    body = _claim_data(registry, attempt, tip, gate, opening, accounts, artifacts, header)
    if "capacity" in header:
        _check_envelope(body)
    if expected is not None:
        _require(_digest_body(body) == expected, "opening binding")
    try:
        return _publish(path.parent, body, name=path.name)
    except FileExistsError as exc:
        raise ValueError("trial already claimed") from exc


def _read_local(path, limit, reason):
    """Read bounded single-link evidence from a pinned local directory descriptor."""
    try:
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                         dir_fd=directory)
        finally:
            os.close(directory)
        with os.fdopen(fd, "rb") as handle:
            info = os.fstat(handle.fileno())
            _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                     and 0 < info.st_size < limit, reason)
            data = handle.read(limit)
            _require(len(data) == info.st_size, reason)
            return data
    except OSError as exc:
        raise ValueError(reason) from exc


def _verify_claim(registry, key, body):
    path = _claim_path(registry, key)
    data = _read_local(path, CLAIM_BYTES, "trial claim mismatch")
    _require(sha256(data).hexdigest() == body["claim"], "trial claim mismatch")
    claim = json.loads(data)
    _require(type(claim) is dict and claim.get("schema") in ("trial-claim-v1", "trial-claim-v2")
             and claim.get("attempt") == key and claim.get("plan") == registry.plan.key
             and claim.get("before") == body.get("registry"), "claim contents")

    _require(claim.get("policy") == body.get("policy")
             and type(claim.get("fixtures")) is str and len(claim["fixtures"]) == 64
             and set(claim["fixtures"]) <= set("0123456789abcdef"), "claim provenance")
    if claim["schema"] == "trial-claim-v2":
        header = claim["header"]
        _require("friction" in header and "short_allowed" in header, "missing simulator")
        _require(all(body.get(k) == v for k, v in header.items() if k != "trips"),
                 "claimed header mismatch")
        marker = path.with_suffix(".prepared")
        selected = _read_local(marker, PREPARED_BYTES, "prepared evidence mismatch")
        _require(json.loads(selected) == _digest_body(body), "prepared evidence mismatch")
    return claim


def _carry_digest(gate):
    carried = gate.carried()
    data = asdict(carried) if carried else None
    # Keep the exact historical v1/v2 claim digest for unanchored carry records.
    if data is not None and data["risk_anchor_ms"] is None:
        data.pop("risk_anchor_ms")
    return _digest(["trial-carry-v1", data])


def _digest_body(body):
    return sha256(canonical_json(body).encode("ascii") + b"\n").hexdigest()


def _validate_terminal(body, manifest, plan):
    part = plan.partition(manifest.phase, manifest.fold)
    pins = dict(manifest.pins)
    complete = body["outcome"] == Outcome.COMPLETE
    criterion = "synthetic evidence only" if complete else body["reason"]
    _require(body.get("stress") in ("BASE", "ADVERSE", "SEVERE")
             and body.get("evidence") == "SYNTHETIC" and body.get("phase") == manifest.phase
             and type(body.get("fold")) is int and body["fold"] == manifest.fold
             and body.get("window") == asdict(part.window)
             and body.get("input_digest") == part.digest == manifest.input_digest
             and body.get("profile") == manifest.profile
             and body.get("strategy") == pins["strategy"]
             and body.get("policy") == pins["policy"]
             and body.get("verdict") == ("INSUFFICIENT" if complete else "REJECT")
             and body.get("criterion") == criterion
             and type(body.get("trips")) is list, "terminal provenance")
    if "friction" in body:
        values = dict(body["friction"])
        friction = Friction(**(values | {"case": Stress(values["case"])}))
        s1 = body["schema"] == "checked-s1-result-v1"
        model = body.get("simulator")
        event_bound = "event_calendar" in body
        allowed = tuple(s1_model(repeat=repeat, event_bound=event_bound)
                        for repeat in (False, True))
        _require((s1 and model in allowed) or (not s1 and model is None), "terminal model")
        if event_bound:
            _hex64(body["event_calendar"], "event calendar evidence")
            _require(body.get("calendar") == plan.calendar == pins["calendar"],
                     "event calendar provenance")
        else:
            _require("calendar" not in body, "incomplete calendar evidence")
        scoring = "common_scoring" in body
        linked = body.get("linked_scoring")
        if linked is not None:
            _require(type(linked) is dict and set(linked) == {"path", "cell"}
                     and scoring and manifest.phase.value == "FORWARD"
                     and "capacity" in body, "terminal linked scoring")
            for pin in linked.values():
                _hex64(pin, "terminal linked scoring")
        else:
            _require("linked_scoring" not in body, "terminal linked scoring")
        if scoring:
            _require(body["common_scoring"] == plan.protocol and (not s1 or model == allowed[1])
                     and (linked is not None or body.get("opening_carry")
                          == _digest(["trial-carry-v1", None])), "terminal common scoring")
            from grog.v2.s1_scored import validate_scored_terminal

            validate_scored_terminal(body, part.window, complete=complete)
        else:
            _require("scored_alignment" not in body, "unbound scored alignment")
        pin = simulator_pin(friction, body["short_allowed"], checked=True, s1=s1,
                            repeat=model == allowed[1], event_bound=event_bound,
                            common_scored=scoring)
        _require(pin == pins["simulator"] and friction.case == body["stress"],
                 "terminal simulator")
    if "operator_control" in body:
        _require(body["operator_control"] == PAPER_OPERATOR_CONTROL
                 and plan.protocol == PAPER_OPERATOR_PROTOCOL
                 and body["schema"] == "checked-h1-result-v1"
                 and manifest.phase.value == "FORWARD"
                 and "common_scoring" not in body, "paper operator provenance")
    if "contract_expiry_ms" in body:
        at = body["contract_expiry_ms"]
        _require(type(at) is int and at == part.window.end, "expiry boundary")
        if complete or body["reason"] == "unresolved contract expiry":
            state = body.get("expiry_state")
            _require(type(state) is dict and type(state.get("position")) is int
                     and type(state.get("pending")) is int and type(state.get("unknown")) is bool
                     and all(state[k] == body.get(k) for k in ("position", "pending", "unknown")),
                     "expiry evidence")
            if complete:
                _flat_terminal(body)
            else:
                _require(body.get("unresolved") is True, "expiry containment")
    if not complete:
        _require(body.get("halted") is True, "failed trial containment")
    elif body["reason"] == "no signal":
        _require(not body["trips"] and "economics" not in body
                 and not body.get("halted"), "no signal evidence")
    else:
        _flat_terminal(body)
        _require(body["reason"] == "reconciled synthetic replay" and body.get("halted") is False
                 and body["execution"]["closed"] == len(body["trips"]), "terminal execution")
    if "cost_schema" in body:
        _require(body["cost_schema"] in COST_SCHEMAS, "cost schema")
        if "economics" in body:
            _require("cost_explanation" in body, "missing cost explanation")
        elif body["cost_schema"] == MANAGEMENT_COST_SCHEMA:
            if complete and body["reason"] == "no signal":
                _require(body.get("missed_execution") == missed_entries(()), "idle missed entries")
            else:
                _require("missed_execution" not in body, "unreconciled missed entries")
    if "economics" in body:
        _reconcile_economics(body)
        if "cost_explanation" in body:
            _require_cost_explanation(body)
    if "capacity" in body:
        from grog.v2.path_exercise import window_capacity

        limits = window_capacity(body["capacity"])
        _require(_serialized_size(body) <= limits["terminal_bytes"], "terminal capacity")
    if "mark_schema" in body:
        _require(body["mark_schema"] == "mark-v2", "mark schema")
        if "economics" in body:
            _require("mark_evidence" in body, "mark evidence")
    if "mark_evidence" in body:
        evidence = body["mark_evidence"]
        marks = body.get("marks")
        _require(type(evidence) is dict and evidence.get("schema") == "mark-v2"
                 and evidence.get("bound") is True and type(marks) is dict
                 and type(evidence.get("count")) is int
                 and evidence["count"] > 0 and evidence["count"] == marks.get("count"),
                 "mark evidence")
        _hex64(evidence.get("tip"), "mark evidence")
    for key in ("fold", "position", "pending", "unfilled"):
        if key in body and body[key] is not None:
            _require(type(body[key]) is int, "non-integer evidence")
    if "terminal_class" in body:
        _require(body["terminal_class"] == classify_terminal(body), "terminal class")
    _nested_provenance(body)


def _hex64(value, reason):
    _require(type(value) is str and len(value) == 64
             and set(value) <= set("0123456789abcdef"), reason)


def _canonical_money(value, reason):
    _require(type(value) is str, reason)
    number = Fraction(value)
    _require(str(number) == value, reason)
    return number


def _nested_provenance(body):
    """Recompute nested evidence the summary readers consume. A mismatch is not evidence."""
    if "opening_carry" in body:
        _hex64(body["opening_carry"], "carry provenance")
    archive = body.get("archive")
    if archive is not None:
        _hex64(archive, "archive provenance")
    decisions = body.get("decisions")
    if decisions is not None:
        _require(type(decisions) is dict and all(
            type(key) is str and key and type(value) is int and value >= 0
            for key, value in decisions.items()), "decision provenance")
    cycles = body.get("cycles")
    if cycles is not None:
        _require(type(cycles) is list, "cycle provenance")
        for cycle in cycles:
            _require(type(cycle) is dict
                     and cycle.get("phase") in ("FILLED", "REJECTED", "CANCELLED", "EXPIRED")
                     and type(cycle.get("filled")) is int and type(cycle.get("quantity")) is int
                     and 0 <= cycle["filled"] <= cycle["quantity"]
                     and cycle.get("side") in ("BUY", "SELL")
                     and type(cycle.get("intent")) is str and cycle["intent"],
                     "cycle provenance")
        execution = body.get("execution")
        if type(execution) is dict and "cancelled" in execution:
            _require(execution["cancelled"] == sum(c["phase"] == "CANCELLED" for c in cycles)
                     and execution["expired"] == sum(c["phase"] == "EXPIRED" for c in cycles)
                     and execution["rejected"] == sum(c["phase"] == "REJECTED" for c in cycles),
                     "cycle provenance")
    counts = body.get("breached_mark_counts")
    if counts is not None:
        _require(type(counts) is dict and all(
            type(key) is str and type(value) is int and value >= 0
            for key, value in counts.items()), "breach provenance")
    if "marks" in body:
        marks = body["marks"]
        _require(type(marks) is dict, "mark provenance")
        _hex64(marks.get("tip"), "mark provenance")
        _require(type(marks.get("count")) is int and marks["count"] >= 0
                 and type(marks.get("duration_ms")) is int and marks["duration_ms"] >= 0,
                 "mark provenance")
        peak = _canonical_money(marks.get("peak"), "mark provenance")
        last = _canonical_money(marks.get("last"), "mark provenance")
        _canonical_money(marks.get("loss"), "mark provenance")
        _canonical_money(marks.get("fraction"), "mark provenance")
        _require(peak >= last, "mark provenance")
    if "economics" in body:
        _require("marks" in body and "execution" in body and type(body["trips"]) is list,
                 "nested economics")


def _registered(registry, tip, key):
    matches = [a for a in registry.view(tip).attempts if a.manifest.key == key]
    _require(len(matches) == 1 and matches[0].manifest.evidence is Evidence.SYNTHETIC,
             "registered synthetic attempt required")
    return matches[0]


_RESULT_SCHEMAS = frozenset({"checked-h1-result-v1", "checked-s1-result-v1"})


def _read_artifact(artifacts, digest, plan):
    _require(type(digest) is str and len(digest) == 64
             and set(digest) <= set("0123456789abcdef"), "artifact digest")
    _require(digest != plan.holdout.digest and all(
        digest not in (fold.train.digest, fold.forward.digest) for fold in plan.folds
    ), "partition cannot be a trial artifact")
    data = _read_local(artifacts / digest, ARTIFACT_BYTES, "invalid trial artifact")
    _require(sha256(data).hexdigest() == digest, "trial artifact mismatch")
    body = json.loads(data)
    _require(type(body) is dict and _digest_body(body) == digest, "noncanonical artifact")
    return body


def _verify_artifact(artifacts, attempt, receipt, plan):
    body = _read_artifact(artifacts, receipt.artifact, plan)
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
    _require("claim" in body, "missing claim")
    _verify_claim(registry, attempt, body)
    _require(registry.finish_predecessors(expected_tip)[attempt] == body["registry"],
             "terminal predecessor")
    _validate_terminal(body, record.manifest, registry.plan)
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


def _execution_evidence(db, gate, history, *, schema=COST_SCHEMA):
    """Use the original archive, receipt marks and frozen scenario."""
    from grog.v2.execution_profile import base_profile
    from grog.v2.lifecycle import Report

    profile = base_profile(db)
    _require(profile is not None, "missing cost profile")
    return collect_execution(db, history, gate.policy.book.tick_value,
                             profile.friction.spread, Report.decode, schema=schema)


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
    schema = body["cost_schema"]
    with gate._transaction() as db:
        attributed = attribute_execution(
            _execution_evidence(db, gate, history, schema=schema), schema=schema)
    _require(attributed["gross"] == str(metrics.gross)
             and attributed["turnover"] == str(metrics.turnover), "cost flow reconciliation")
    cycles = [row.closed for row in history.cycles]
    execution = dict(
        submitted=len(cycles), unfilled=result.unfilled,
        partial=sum(0 < c.proof.filled < c.request.quantity for c in cycles),
        full=sum(c.proof.filled == c.request.quantity for c in cycles),
        closed=metrics.trips, long=sum(trip.side == 1 for trip in result.trips),
        short=sum(trip.side == -1 for trip in result.trips),
    )
    missed = None
    if schema == MANAGEMENT_COST_SCHEMA:
        missed = archived_missed_entries(history)
        verify_missed_entries(missed, execution, attributed["rows"])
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
    # Actual fees and gap fills can take losses beyond the initial risk.
    body["loss_over_initial_risk"] = [
        str(max(Fraction(0), -trip.net - trip.initial_risk)) for trip in result.trips
    ]
    from grog.v2.cost_explain import extra_cost_headroom

    headroom = extra_cost_headroom(metrics.gross, metrics.costs)
    body["cost_explanation"] = {
        "executable_gross": str(metrics.gross), "explicit_charges": str(metrics.costs),
        "headroom": None if headroom["headroom"] is None else str(headroom["headroom"]),
        "reason": headroom["reason"], "shortfall": attributed["shortfall"],
        "attribution": attributed["rows"], "reconciliation_residual": str(
            result.cash - opening - metrics.net),
        "coverage": attributed["coverage"], "known_components": attributed["known_components"],
        "fx_basis": attributed["fx_basis"], "qualified": False,
    }
    body["execution"] = execution
    if missed is not None:
        body["missed_execution"] = missed


def _finish_replay(gate, life, steps, tip, body):
    if "contract_expiry_ms" in body:
        state = steps.contract_deadline(body["contract_expiry_ms"])
        body["expiry_state"] = dict(position=state.position, pending=state.pending,
                                    unknown=state.unknown, reduce_at=state.reduce_at)
    elif "event_calendar" in body:
        steps.calendar_deadline(body["window"]["end"])
    body["marks"] = steps.verified_marks()
    proof = steps.statement.proof
    view = life.view()
    body.update(report=proof.tip, position=view.position, pending=view.pending,
                unknown=view.unknown, halted=gate.status().halted, archive=tip)
    if view.position or view.pending or view.unknown or view.breach or view.replacement is not None:
        if "expiry_state" in body:
            body.update(store=recovery_pin(life), halted=True, unresolved=True)
            return Outcome.FAILED, "unresolved contract expiry", None
        _halt(gate, "unresolved trial EOF")
        body.update(store=recovery_pin(life), halted=True, unresolved=True)
        return Outcome.FAILED, "unresolved exposure", None
    history = archive_cycle(life, proof, expected_tip=tip,
                            archive_limit=body.get("capacity", {}).get("archive_bytes"))
    result = reconcile_archive(gate, expected_tip=history.tip)
    _require(result.cash == proof.cash, "closing cash mismatch")
    body.update(archive=history.tip, store=recovery_pin(life), cash=str(result.cash),
                unfilled=result.unfilled, trips=[_trip(t) for t in result.trips])
    _summarize(body, gate, history, result)
    from grog.v2.marked_statement import verify_bound_marks

    bound = verify_bound_marks(gate)
    if bound["bound"]:
        body["mark_evidence"] = bound
    if result.halted:
        return Outcome.FAILED, "halted", history
    return Outcome.COMPLETE, "reconciled synthetic replay", history


def _no_signal(gate, body):
    if "contract_expiry_ms" in body:
        with gate._transaction() as db:
            _require(not db.execute("SELECT 1 FROM intents").fetchone(), "unexpected intent")
            gate._audit(db, "flat contract expiry", body["contract_expiry_ms"])
        body.update(position=0, pending=0, unknown=False,
                    expiry_state=dict(position=0, pending=0, unknown=False, reduce_at=None))
    with gate._transaction() as db:
        body["store"] = idle_pin(db, gate.policy.key)
    if body.get("cost_schema") == MANAGEMENT_COST_SCHEMA:
        body["missed_execution"] = missed_entries(())
    return Outcome.COMPLETE, "no signal"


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
    causal = options.pop("causal_rotations", False)
    _require(type(causal) is bool and (not causal or (repeat and not accounts)),
             "causal S1 rotations")
    stream = {key: value for key, value in options.items() if key not in ("repeat", "strategy")}
    with open_first(registry, attempt, expected_tip=expected_tip, strategy=None,
                    checked=True, repeat=repeat,
                    archive_limit=body.get("capacity", {}).get("archive_bytes"),
                    **stream) as (life, steps):
        if life is None:
            _require(not accounts, "unused account snapshots")
            reasons["no-signal"] += 1
            return _no_signal(gate, body)
        reasons["signal"] += 1
        for step in steps:
            ready = _s1_ready(step)
            state = life.view()
            flat = not (state.position or state.pending or state.unknown or state.breach)
            if ready and flat and repeat:
                if "capacity" in body:
                    _require(gate.status().attempts < body["capacity"]["cycles"],
                             "explicit capacity stop")
                proof = steps.statement.proof
                if causal:
                    account = rotation_snapshot(
                        gate.policy, read_history(gate, expected_tip=tip), step.observation,
                        step.observation.stamp.received_time_ms,
                        side=ready.signal.side.value, gate=gate, proof=proof)
                else:
                    if cursor >= len(accounts):
                        reasons["missing-account"] += 1
                        raise ValueError("missing account snapshot")
                    account = accounts[cursor]
                    cursor += 1
                life, history = steps.rotate(proof, account, archive_tip=tip)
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
    causal = options.pop("causal_rotations", None) is True
    if causal:
        _require(not accounts, "unused account snapshots")

    def trace(intent):
        reasons[intent.reason] += 1

    with open_first(registry, attempt, expected_tip=expected_tip, checked=True,
                    archive_limit=body.get("capacity", {}).get("archive_bytes"),
                    _trace=trace, **options) as (
        life, steps,
    ):
        if life is None:
            _require(not accounts, "unused account snapshots")
            return _no_signal(gate, body)
        for step in steps:
            p = steps.statement.proof
            if step.frame:
                occupied = bool(p.position or p.phase not in ("EXPIRED", "CANCELLED", "FILLED"))
                enabled = step.before_cutoff and not gate.status().halted
                proposal = decide(options["strategy"], step.frame, occupied=occupied,
                                  short_allowed=options["short_allowed"], entries_allowed=enabled)
                trace(proposal)
                if proposal.action is Action.ENTER:
                    if "capacity" in body:
                        _require(gate.status().attempts < body["capacity"]["cycles"],
                                 "explicit capacity stop")
                    if causal:
                        from grog.v2.cycle_history import read_history

                        archived = read_history(gate, expected_tip=tip)
                        account = rotation_snapshot(
                            gate.policy, archived, step.observation,
                            step.observation.stamp.received_time_ms,
                            side="BUY" if proposal.side == 1 else "SELL",
                            gate=gate, proof=p)
                    else:
                        _require(cursor < len(accounts), "missing account snapshot")
                        account = accounts[cursor]
                        cursor += 1
                    life, history = steps.rotate(p, account, archive_tip=tip)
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


def _prepare(registry, *args):
    with _exclusive(registry):
        return _prepare_locked(registry, *args)


def _trial_header(registry, attempt, expected_tip, record, gate, schema, options, *,
                  preflight=False):
    manifest = record.manifest
    part = registry.plan.partition(manifest.phase, manifest.fold)
    check_epoch_window(gate, part.window)
    body = dict(schema=schema, attempt=attempt, registry=expected_tip,
                evidence="SYNTHETIC", phase=manifest.phase, fold=manifest.fold,
                window=asdict(part.window), input_digest=part.digest, profile=manifest.profile,
                strategy=dict(manifest.pins)["strategy"], stress=options["friction"].case,
                friction=asdict(options["friction"]), short_allowed=options["short_allowed"],
                policy=gate.policy.key, opening_carry=_carry_digest(gate),
                qualified=False, trips=[], mark_schema="mark-v2",
                cost_schema=MANAGEMENT_COST_SCHEMA)
    event_calendar = options.get("event_calendar")
    s1 = schema == "checked-s1-result-v1"
    repeat = s1 and options["repeat"]
    scoring = options.get("scoring_design")
    operator_stop = options.get("_operator_stop")
    check_operator_control(registry, operator_stop, checked=True,
                           strategy=options.get("strategy"), scoring_design=scoring,
                           event_calendar=event_calendar)
    if operator_stop is not None:
        _require(not s1 and manifest.phase.value == "FORWARD", "paper operator phase")
        body["operator_control"] = PAPER_OPERATOR_CONTROL
    linked = options.get("_linked_scoring")
    _require("_alignment" not in options, "caller supplied alignment tracker")
    _require(linked is None or scoring is not None, "unbound linked scoring")
    if scoring is not None:
        from grog.v2.s1_scored import checked_design

        validated = checked_design(
            scoring, registry, expected_tip, attempt, gate,
            strategy=options.get("strategy"), friction=options["friction"],
            short_allowed=options["short_allowed"],
            delay_ms=options.get("first_postclose_delay_ms"),
            event_bound=event_calendar is not None, linked=linked, preflight=preflight)
        _require(not s1 or repeat, "common scoring requires repeated S1")
        body["common_scoring"] = scoring.key
        if validated is not None:
            cell, binding = validated
            _require("capacity" in options, "linked scoring capacity")
            if not preflight:
                _require(options.get("_expected_claim") == binding["trial_claim"],
                         "scored claim binding")
            body["linked_scoring"] = {"path": scoring.path_protocol, "cell": cell}
    else:
        scored_pin = simulator_pin(options["friction"], options["short_allowed"], checked=True,
                                   s1=s1, repeat=s1, event_bound=event_calendar is not None,
                                   common_scored=True)
        _require(dict(manifest.pins)["simulator"] != scored_pin,
                 "missing common scoring design")
    if event_calendar is not None:
        from grog.v2.event_calendar import EventCalendar
        from grog.v2.research_input import calendar_pin

        _require(type(event_calendar) is EventCalendar, "versioned event calendar required")
        pin = calendar_pin(options["source"], options["sessions"], event_calendar=event_calendar,
                           segments=options.get("segments"))
        _require(pin == registry.plan.calendar == dict(manifest.pins)["calendar"],
                 "event calendar differs from registered scope")
        _require(dict(manifest.pins)["simulator"] == simulator_pin(
            options["friction"], options["short_allowed"], checked=True, s1=s1,
            repeat=repeat, event_bound=True, common_scored=scoring is not None),
            "event calendar simulator pin")
        body.update(calendar=pin, event_calendar=event_calendar.key)
    else:
        event_model = simulator_pin(options["friction"], options["short_allowed"],
                                    checked=True, s1=s1, repeat=repeat, event_bound=True,
                                    common_scored=scoring is not None)
        _require(dict(manifest.pins)["simulator"] != event_model, "missing event calendar")
    if "capacity" in options:
        from grog.v2.path_exercise import window_capacity

        _require(not s1 or (repeat and linked is not None), "capacity model")
        body["capacity"] = window_capacity(options.pop("capacity"))
        _require(len(registry.view(expected_tip).attempts) <= body["capacity"]["attempts"],
                 "explicit capacity stop")
    if "contract_expiry_ms" in options:
        expiry = options.pop("contract_expiry_ms")
        contract = gate.policy.book.contract
        _require(type(expiry) is int and expiry == part.window.end == contract.valid_until
                 == contract.grid.expiry_ms, "contract deadline")
        body["contract_expiry_ms"] = expiry
    if s1:
        body["simulator"] = s1_model(repeat=repeat, event_bound=event_calendar is not None)
    return body


def _capacity_failure(header, digest):
    reason = "explicit capacity stop"
    return dict(header, claim=digest, trips=[], outcome=Outcome.FAILED, reason=reason,
                verdict="REJECT", criterion=reason, halted=True, unresolved=True,
                terminal_class="capacity_stop")


def _serialized_size(body):
    return len(canonical_json(body).encode("ascii")) + 1


def _check_envelope(claim):
    header = claim["header"]
    limits = header["capacity"]
    failure = _capacity_failure(header, _digest_body(claim))
    _require(_serialized_size(claim) <= limits["claim_bytes"]
             and _serialized_size(failure) <= limits["terminal_bytes"], "explicit capacity stop")


def _preflight_envelope(args, snapshot):
    registry, attempt, tip = args["registry"], args["attempt"], args["expected_tip"]
    record = _registered(registry, tip, attempt)
    gate = args["gate"]
    options = dict(args)
    s1 = options.get("strategy") is None
    if s1:
        options["repeat"] = True
    schema = "checked-s1-result-v1" if s1 else "checked-h1-result-v1"
    header = _trial_header(registry, attempt, tip, record, gate, schema, options, preflight=True)
    claim = _claim_data(registry, attempt, tip, gate, snapshot, args.get("accounts", ()),
                        args["artifacts"], header)
    _check_envelope(claim)
    return _digest_body(claim)


def _prepare_locked(registry, attempt, expected_tip, artifacts, accounts, options, schema, replay):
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
    body = _trial_header(registry, attempt, expected_tip, record, gate, schema, options)
    header = dict(body)
    capacity_stop = False
    body["claim"] = _claim(registry, attempt, expected_tip, gate, options["snapshot"],
                           accounts, artifacts, body, expected=options.pop("_expected_claim", None))
    tracker = None
    if "common_scoring" in body:
        from grog.v2.s1_warmup import AlignmentTracker

        tracker = options["_alignment"] = AlignmentTracker()
    try:
        outcome, reason = replay(registry, attempt, expected_tip, accounts, options, body)
        if tracker is not None:
            body["scored_alignment"] = tracker.report()
    except (ValueError, TimeoutError) as exc:
        text = str(exc)
        capacity_stop = text == "explicit capacity stop"
        outcome, reason = Outcome.FAILED, (
            "replay timeout" if type(exc) is TimeoutError else "replay validation failed")
        body["error_digest"] = sha256(text.encode()).hexdigest()
        if type(exc) is ValueError and text in PREDISPATCH_VETO:
            body["veto"] = text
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
    body["terminal_class"] = classify_terminal(body)
    if "capacity" in header and (
            capacity_stop or _serialized_size(body) > header["capacity"]["terminal_bytes"]):
        body = _capacity_failure(header, body["claim"])
        outcome, reason = Outcome.FAILED, body["reason"]
        _halt(gate, reason)
    digest = _publish(artifacts, body)
    marker = _claim_path(registry, attempt).with_suffix(".prepared")
    _publish(marker.parent, digest, name=marker.name)
    tip = _terminal_tip(registry.view(expected_tip), attempt, outcome, digest, reason)
    return Prepared(attempt, expected_tip, Receipt(tip, digest, outcome, reason), gate)


def opening_from_terminal(*_args, **_kwargs):
    """A result dictionary is not authority to open an epoch."""
    raise ValueError("unauthenticated terminal")


def _require_cost_explanation(body):
    from grog.v2.cost_explain import attribute_fills, extra_cost_headroom

    shown = body["cost_explanation"]
    econ = body["economics"]
    found = extra_cost_headroom(Fraction(econ["gross"]), Fraction(econ["fees"]))
    expected = None if found["headroom"] is None else str(found["headroom"])
    _require(type(shown) is dict and shown.get("qualified") is False
             and shown.get("executable_gross") == econ["gross"]
             and shown.get("explicit_charges") == econ["fees"]
             and shown.get("reason") == found["reason"]
             and shown.get("headroom") == expected, "cost explanation")
    # Bodies written before attribution evidence keep the unknown shortfall.
    if "attribution" not in shown:
        _require("cost_schema" not in body and shown.get("shortfall") == "unknown",
                 "cost explanation")
        return
    if body.get("cost_schema") in COST_SCHEMAS:
        recomputed = attribute_execution(shown["attribution"], schema=body["cost_schema"])
        _require(recomputed["gross"] == econ["gross"] and recomputed["turnover"] == econ["turnover"]
                 and all(shown.get(k) == recomputed[k]
                         for k in ("coverage", "known_components", "fx_basis")),
                 "cost flow reconciliation")
        if body["cost_schema"] == MANAGEMENT_COST_SCHEMA:
            verify_missed_entries(body.get("missed_execution"), body["execution"],
                                  recomputed["rows"])
    else:
        recomputed = attribute_fills(shown["attribution"])
    opening = Fraction(econ["opening"])
    closing = Fraction(econ["closing"])
    _require(shown.get("reconciliation_residual") == "0"
             and opening + Fraction(econ["net"]) == closing
             and shown.get("shortfall") == recomputed["shortfall"]
             and shown.get("attribution") == recomputed["rows"], "cost explanation")


def _reconcile_economics(body):
    """Recompute trips, counts and cash. A summary that disagrees is not evidence."""
    _require("economics" in body and type(body["trips"]) is list, "terminal economics")
    trips = []
    last = -1
    for item in body["trips"]:
        _require(type(item) is dict, "trip")
        trip = RoundTrip(*(Fraction(item[key]) for key in (
            "gross", "costs", "initial_risk", "turnover")), item["side"], item["entry_ms"],
                         item["exit_ms"])
        _require(type(item["entry_ms"]) is int and trip.entry_ms >= last, "trip chronology")
        last = trip.exit_ms
        trips.append(trip)
    metrics = summarize(tuple(trips), unresolved=0, hard_violations=0)
    econ = body["economics"]
    _require(all(type(econ[key]) is str for key in ("gross", "fees", "net", "opening", "closing")),
             "noncanonical money")
    _require(Fraction(econ["gross"]) == metrics.gross, "gross")
    _require(Fraction(econ["fees"]) == metrics.costs, "fees")
    _require(Fraction(econ["net"]) == metrics.net, "net")
    _require(Fraction(econ["opening"]) + metrics.net == Fraction(econ["closing"])
             == Fraction(body["cash"]) == Fraction(body["marks"]["last"]), "terminal cash")
    excess = loss_excess(tuple(trips))
    _require(body.get("loss_over_initial_risk") == excess, "loss excess")
    execution = body["execution"]
    _require(all(type(value) is int for value in execution.values()), "execution counts")
    _require(execution["long"] == sum(trip.side == 1 for trip in trips)
             and execution["short"] == sum(trip.side == -1 for trip in trips)
             and execution["full"] + execution["partial"] == execution["closed"] == len(trips)
             and execution["submitted"] == len(trips) + execution["unfilled"]
             and execution["unfilled"] == body["unfilled"], "fill counts")


def _flat_terminal(body):
    _require(body.get("position") == 0 and not body.get("pending") and not body.get("unknown")
             and not body.get("unresolved"), "flat transition")


def authenticate_opening(registry, attempt, *, expected_tip, artifacts, book, prior_gate, now):
    """Carry a finished epoch only from its registry tip, artifact and prior gate.

    Initial account genesis stays on Gate.create without this record. A later
    directory, fold or contract does not replace the historical peak, and a
    hard-drawdown halt is not rearmed. External cash flows are rejected.
    """
    from grog.v2.domain import _uint
    from grog.v2.research_input import contract_boundary

    _uint("clock", now)
    _require(type(book) is Book and type(prior_gate) is Gate, "carried opening")
    _require(book.quantum == prior_gate.policy.book.quantum, "quantum")
    receipt = read_receipt(registry, attempt, expected_tip=expected_tip, artifacts=artifacts)
    body = _verify_artifact(artifacts, attempt, receipt, registry.plan)
    _require("claim" in body, "missing claim")
    claim = _verify_claim(registry, attempt, body)
    _require(claim.get("gate") == _identity(prior_gate.path), "prior gate identity")
    _require(claim["header"].get("opening_carry") == _carry_digest(prior_gate),
             "prior carry binding")
    _require(body.get("qualified") is False and body.get("evidence") == "SYNTHETIC",
             "synthetic evidence")
    record = _registered(registry, expected_tip, attempt)
    manifest = record.manifest
    _require(body.get("phase") == manifest.phase.value and body.get("fold") == manifest.fold
             and body.get("input_digest") == manifest.input_digest
             and body.get("profile") == manifest.profile
             and body.get("strategy") == dict(manifest.pins)["strategy"]
             and body.get("policy") == prior_gate.policy.key, "manifest identity")
    prior = prior_gate.policy
    contract = prior.book.contract
    nxt = book.contract
    _require(nxt.account == contract.account, "account")
    _require(nxt.account_currency == contract.account_currency == nxt.settlement_currency
             == book.contract.settlement_currency, "currency")
    _require(nxt.known_at <= now, "unknown metadata")
    same_contract = nxt.grid.identity.contract_id == contract.grid.identity.contract_id
    rewarm = False
    if same_contract:
        _require(nxt.grid == contract.grid and nxt.multiplier == contract.multiplier,
                 "changed contract identity")
    else:
        contract_boundary(contract, nxt)
        rewarm = True
    window = registry.plan.partition(manifest.phase, manifest.fold).window
    risk_anchor = None
    if prior.risk_periods:
        _require(nxt.session_index(now) >= 0, "unknown risk session")
        if same_contract:
            _require(nxt == contract, "changed risk calendar")
        risk_anchor = now
    history = None
    status = prior_gate.status()
    _require(status.state in ("EMPTY", "FILLED", "CANCELLED", "EXPIRED", "REJECTED"),
             "outstanding reservation")
    _require(bool(body.get("halted")) == bool(status.halted), "stale halt")
    if "economics" not in body:
        _require(receipt.reason == "no signal" and not body.get("trips"), "unreconciled terminal")
        cash = Fraction(prior.book.initial)
        _require(Fraction(book.initial) == cash and not body.get("halted"), "unsupported cash flow")
        with prior_gate._transaction() as db:
            control_peak = db.execute("SELECT peak FROM control WHERE id=1").fetchone()[0]
            intents = db.execute("SELECT 1 FROM intents").fetchone()
            _require(status.state == "EMPTY" and status.attempts == 0, "non-idle gate")
            if "store" in body or prior.risk_periods:
                _require(body.get("store") == idle_pin(db, prior.key), "idle store evidence")
        cash_units = exact_units(book.initial, book.quantum)
        inherited = prior_gate.carried()
        if inherited:
            _require(not intents and control_peak == inherited.peak
                     and cash_units == inherited.cash, "no-trade peak")
            peak, daily, weekly = inherited.peak, inherited.daily_base, inherited.weekly_base
        else:
            _require(not intents and control_peak in (0, cash_units), "no-trade peak")
            peak = daily = weekly = cash_units
        halted = False
        if same_contract and prior.risk_periods:
            # An idle result proves no exposure over the verified window, not a
            # new account genesis. Only explicit later risk periods may reset.
            if inherited is not None:
                _require(inherited.risk_anchor_ms == window.start, "unanchored idle calendar")
            first = contract.session_index(window.start)
            daily, weekly = baseline_pair(prior, daily, weekly, cash_units, False,
                                          first, True, now)
    else:
        _flat_terminal(body)
        cash = Fraction(body["cash"])
        closing = Fraction(body["economics"]["closing"])
        opening = Fraction(body["economics"]["opening"])
        net = Fraction(body["economics"]["net"])
        _require(opening + net == closing == cash == Fraction(body["marks"]["last"])
                 == Fraction(book.initial), "unsupported cash flow")
        history = read_history(prior_gate, expected_tip=body["archive"])
        _require(history.cash == cash and history.cycles, "altered archive")
        last = history.cycles[-1].closed
        _require(last.proof.position == 0 and last.proof.phase in
                 ("FILLED", "REJECTED", "CANCELLED", "EXPIRED"), "unresolved exposure")
        with prior_gate._transaction() as db:
            control_peak = db.execute("SELECT peak FROM control WHERE id=1").fetchone()[0]
        peak_units = Fraction(body["marks"]["peak"]) / Fraction(book.quantum)
        _require(ceil(peak_units) == control_peak >= last.snapshot.peak, "peak evidence")
        cash_units = exact_units(book.initial, book.quantum)
        _require(control_peak >= cash_units, "peak below equity")
        halted = bool(body["halted"])
        if through_floor(cash_units, 95, control_peak):
            _require(halted, "inconsistent drawdown")
        snap = last.snapshot
        daily, weekly = snap.daily_base, snap.weekly_base
        if same_contract and prior.risk_periods and not halted:
            daily, weekly = _closed_baselines(prior, last, now)
        peak = control_peak
    _chain_marks(prior_gate, prior.book, cash, window.start, window.end,
                 body=body, history=history)
    return CarriedRisk(
        cash_units, peak, daily, weekly, halted, contract.account, contract.account_currency,
        prior.max_age, prior.gap_ticks, prior.round_trip_fee, prior.buffer, prior.max_spread,
        prior.risk_periods, prior.key, attempt, expected_tip, receipt.artifact, rewarm,
        window.end, book.scope, risk_anchor,
    )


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
    claim = _verify_claim(registry, key, body)
    _validate_terminal(body, _registered(registry, before, key).manifest, registry.plan)
    predicted = _terminal_tip(view, key, receipt.outcome, receipt.artifact, receipt.reason)
    _require(predicted == receipt.tip, "incorrect terminal tip")
    with _prepared_guard(prepared, claim, body):
        tip = registry.finish(key, receipt.outcome, receipt.artifact, receipt.reason,
                              expected_tip=before)
    _require(tip == receipt.tip, "terminal divergence")
    return receipt


def run_trial(registry: Registry, attempt: str, *, expected_tip: str, artifacts: Path,
              accounts: tuple[Snapshot, ...] = (), **options) -> Receipt:
    prepared = prepare_trial(registry, attempt, expected_tip=expected_tip, artifacts=artifacts,
                             accounts=accounts, **options)
    return commit_trial(registry, prepared, artifacts=artifacts)


def _contract_trials(factories, *, s1=False, before=None):
    """Yield each receipt before opening the next authenticated window."""
    _require(type(s1) is bool, "contract strategy mode")
    previous = None
    seen = set()
    open_id = None
    for build in factories:
        args = build(None if previous is None else dict(previous))
        gate = args["gate"]
        book = gate.policy.book
        identity = book.contract.grid.identity.contract_id
        same = previous is not None and identity == open_id
        if not same:
            _require(identity not in seen, "reused contract")
        expected = None
        if previous:
            if gate.policy.risk_periods:
                record = _registered(args["registry"], args["expected_tip"], args["attempt"])
                part = args["registry"].plan.partition(record.manifest.phase, record.manifest.fold)
                now = part.window.start
            elif same:
                with gate._transaction() as db:
                    now, = db.execute("SELECT clock FROM control WHERE id=1").fetchone()
            else:
                now = book.contract.valid_from
            expected = authenticate_opening(
                previous["registry"], previous["attempt"], expected_tip=previous["receipt"].tip,
                artifacts=previous["artifacts"], book=book, prior_gate=previous["gate"],
                now=now)
            _require(not expected.halted, "halted account")
            if same:
                _require(not expected.rewarm, "session transition")
            else:
                _require(expected.rewarm, "contract transition")
        _require(gate.carried() == expected, "contract opening mismatch")
        if not same:
            seen.add(identity)
            open_id = identity
        if before is not None:
            before(args, previous)
        if s1:
            prepared = prepare_s1_trial(**args)
            receipt = commit_trial(args["registry"], prepared, artifacts=args["artifacts"])
        else:
            receipt = run_trial(**args)
        yield args, receipt
        if receipt.outcome is not Outcome.COMPLETE:
            break
        previous = dict(registry=args["registry"], attempt=args["attempt"],
                        artifacts=args["artifacts"], receipt=receipt, gate=gate)


def run_contracts(factories, *, s1=False):
    """Carry same-contract sessions and later rolls; stop on any failed terminal."""
    receipts = tuple(receipt for _, receipt in _contract_trials(factories, s1=s1))
    _require(bool(receipts), "empty contract sequence")
    return receipts


def run_registered_forward(chain, factories):
    """Bind and finish each registered synthetic forward window before the next.

    Each factory still supplies a synthetic opening snapshot and creates its
    resolved registry after the prior cash is known. The binding is committed
    before checked replay, not reconstructed after the controller finishes.
    """
    from grog.v2.account_chain import ChainLog

    _require(type(chain) is ChainLog and type(factories) is list and factories, "forward study")
    tip = chain.tip()
    state = chain.verify()
    _require(chain.tip() == tip, "stale chain tip")
    _require(len(state["chains"]) == 1, "forward study")
    (strategy, scenario, account), row = next(iter(state["chains"].items()))
    windows = row["windows"]
    _require(len(windows) == len(factories) and row["index"] == 0 and not row["slots"]
             and row["open"] is None, "forward study")
    _require(all(window["phase"] == "FORWARD" for window in windows), "forward phase")
    _forecast_roster(state)
    made, receipts = [], []
    predecessor = None
    spec = None

    def bind(args, previous):
        nonlocal tip, spec
        window = windows[len(made)]
        gate = args["gate"]
        book = gate.policy.book
        identity = book.contract.grid.identity.contract_id
        registry = args["registry"]
        record = _registered(registry, args["expected_tip"], args["attempt"])
        manifest = record.manifest
        part = registry.plan.partition(manifest.phase, manifest.fold)
        pins = dict(manifest.pins)
        _require(record.outcome is None and manifest.phase.value == "FORWARD", "forward phase")
        _require((part.window.start, part.window.end) == (window["start"], window["end"]),
                 "forward window")
        _require(args["strategy"].key == pins["strategy"] == strategy, "forward strategy")
        _require(args["friction"].case.value == scenario, "forward scenario")
        _require(book.contract.account == account, "forward account")
        _require(identity == window["contract"], "forward contract")
        _require(pins["policy"] == gate.policy.key, "forward policy")
        _require(pins["simulator"] == simulator_pin(
            args["friction"], args["short_allowed"], checked=True,
            event_bound=args.get("event_calendar") is not None), "forward simulator")
        snapshot = args["snapshot"]
        _require(type(snapshot) is Snapshot and snapshot.scope == book.scope
                 and type(snapshot.observed) is int and type(snapshot.quote_observed) is int
                 and 0 <= snapshot.quote_observed <= snapshot.observed, "forward snapshot")
        prior = None if previous is None else previous["gate"].policy.book.contract
        if prior is not None and prior.grid.identity.contract_id == identity:
            prior = None
        spec = {"strategy": strategy, "scenario": scenario, "account": account,
                "window": window["id"], "phase": "FORWARD", "start": window["start"],
                "end": window["end"], "book_scope": book.scope, "policy_key": gate.policy.key,
                "predecessor": predecessor, "observed": snapshot.observed}
        args["capacity"] = _forecast_window(window, spec, args, part)
        spec["trial_claim"] = _preflight_envelope(args, snapshot)
        args["_expected_claim"] = spec["trial_claim"]
        tip = chain.bind(spec, expected_tip=tip, book=book, quote={
            "available": snapshot.observed, "bid": snapshot.bid, "ask": snapshot.ask,
        }, previous=prior)
        made.append(args)

    for args, receipt in _contract_trials(factories, before=bind):
        receipts.append(receipt)
        if receipt.outcome is not Outcome.COMPLETE:
            # A committed unresolved receipt is sufficient for containment, never cash.
            failed = _verify_artifact(args["artifacts"], args["attempt"], receipt,
                                      args["registry"].plan)
            if failed.get("unresolved") is True:
                tip = record_linked_incident(
                    chain, spec, chain_tip=tip, registry=args["registry"], attempt=args["attempt"],
                    expected_tip=receipt.tip, artifacts=args["artifacts"], gate=args["gate"])
            break
        gate = args["gate"]
        book = gate.policy.book
        registry = args["registry"]
        _require(read_receipt(registry, args["attempt"], expected_tip=receipt.tip,
                              artifacts=args["artifacts"]) == receipt, "forward receipt")
        body = _read_artifact(args["artifacts"], receipt.artifact, registry.plan)
        history = None
        if receipt.reason == "no signal":
            closing, facts = Fraction(book.initial), ()
        else:
            history = read_history(gate, expected_tip=body["archive"])
            closing = Fraction(body["cash"])
            _require(history.cash == closing, "forward cash")
            facts = history.facts
        marks = _chain_marks(gate, book, closing, spec["start"], spec["end"],
                             body=body, history=history)
        tip = chain.finish(
            {**spec, "halted": False, "reason": body["reason"], "external_flow": "0"},
            expected_tip=tip, book=book, facts=facts, marks=marks, authenticated=gate.carried())
        predecessor = tip
    _require(len(made) == len(receipts), "controller trace")
    return tuple(receipts), tuple(made), tip


def opening_snapshot(policy, ledger, quote, now, *, side, carried=None):
    """Build the decision account from the ledger and carry. A caller snapshot is not an input."""
    from grog.v2.domain import QuoteEvent
    from grog.v2.ledger import read

    _require(type(quote) is QuoteEvent and side in ("BUY", "SELL"), "opening quote")
    _require(type(now) is int and quote.stamp.available_at_ms <= now, "opening clock")
    history = read(ledger, policy.book, expected_tip=policy.book.scope)
    _require(not history.blocked and not history.rows, "opening ledger")
    initial = exact_units(policy.book.initial, policy.book.quantum)
    if carried is None:
        equity = daily = weekly = peak = initial
    else:
        _require(type(carried) is CarriedRisk and carried.cash == initial, "cash continuity")
        equity, peak = carried.cash, carried.peak
        if carried.halted or through_floor(equity, 95, peak):
            raise ValueError("carried drawdown halt")
        daily, weekly = carried_opening_bases(policy, carried, now)
    depth = quote.ask_size_steps if side == "BUY" else quote.bid_size_steps
    _require(type(depth) is int and depth > 0, "missing depth")
    return Snapshot(
        policy.book.scope, 1, now, quote.stamp.event_time_ms, True, True, True, True,
        False, False, equity, daily, weekly, peak, 0, 0, equity, depth,
        quote.bid_ticks, quote.ask_ticks)


def rotation_snapshot(policy, history, quote, now, *, side, gate=None, proof=None):
    """Next flat cycle account from the archive, or from the live flat proof."""
    from grog.v2.accounting import project
    from grog.v2.cycle_history import _baselines
    from grog.v2.domain import QuoteEvent
    from grog.v2.lifecycle import Proof

    _require(type(quote) is QuoteEvent and side in ("BUY", "SELL"), "rotation quote")
    _require(type(now) is int and quote.stamp.available_at_ms <= now, "rotation quote")
    unit = Fraction(policy.book.quantum)
    if proof is None:
        _require(history.cycles, "rotation history")
        previous = history.cycles[-1]
        cash = history.cash
        revision = previous.closed.snapshot.revision + 1
        daily, weekly = _baselines(policy, previous, now)
        control_peak = previous.control_peak
    else:
        _require(type(proof) is Proof and proof.position == 0
                 and proof.phase in ("FILLED", "REJECTED", "CANCELLED", "EXPIRED")
                 and gate is not None, "rotation proof")
        cash = Fraction(proof.cash)
        _require(gate.policy == policy, "rotation policy")
        life = Lifecycle(gate, proof.token)
        with gate._transaction() as db:
            closed = life._closed_cycle(db, proof)
            control_peak, clock = db.execute(
                "SELECT peak,clock FROM control WHERE id=1"
            ).fetchone()
            _require(not closed.halted and now > max(
                clock, closed.report_at, (closed.last_quote or (0, 0))[1]),
                "rotation decision continuity")
            revision = closed.snapshot.revision + 1
            daily, weekly = _closed_baselines(policy, closed, now)
            control_peak = max(control_peak, closed.snapshot.peak)
    quanta = cash / unit
    _require(quanta.denominator == 1 and quanta > 0, "rotation cash")
    equity = int(quanta)
    known = max([Fraction(policy.book.initial), cash,
                 *(row.cash for row in project(policy.book, history.facts))])
    peak = max(control_peak, ceil(known / unit))
    depth = quote.ask_size_steps if side == "BUY" else quote.bid_size_steps
    _require(type(depth) is int and depth > 0, "missing depth")
    return Snapshot(
        policy.book.scope, revision, now, quote.stamp.event_time_ms, True, True, True, True,
        False, False, equity, daily, weekly, peak, 0, 0, equity, depth,
        quote.bid_ticks, quote.ask_ticks)


def _chain_marks(gate, book, cash, start, end, *, body, history):
    """Verify retained timed evidence and add known flat window boundaries."""
    from grog.v2.marked_statement import read_verified_marks, verify_bound_marks

    opening = Fraction(book.initial)
    if history is None:
        _require(body["reason"] == "no signal" and cash == opening
                 and verify_bound_marks(gate)["count"] == 0, "idle marks")
        found = ()
    else:
        _require(bool(history.cycles), "mark archive")
        token = history.cycles[0].closed.proof.token
        found = read_verified_marks(gate, body, token=token, start=start, end=end)
        _require((found[-1][1] if found else opening) == cash, "mark cash")
    return ((start, opening), *found, (end - 1, cash))


def _linked_body(body, binding, window):
    """The frozen linked cell, if present, is mandatory for both model schemas."""
    cell = window.get("scoring_cell")
    linked = body.get("linked_scoring")
    if cell is None:
        return (linked is None and binding.get("scoring_cell") is None
                and body["schema"] == "checked-h1-result-v1")
    return (type(linked) is dict and linked.get("cell") == cell == binding.get("scoring_cell")
            and body["schema"] in _RESULT_SCHEMAS)


def _incident_receipt(registry, attempt, expected_tip, artifacts, gate, *, binding, key, window):
    """Verify the original failed receipt; this does not establish closing financial state."""
    receipt = read_receipt(registry, attempt, expected_tip=expected_tip, artifacts=artifacts)
    body = _verify_artifact(artifacts, attempt, receipt, registry.plan)
    claim = _verify_claim(registry, attempt, body)
    _require(receipt.outcome is Outcome.FAILED and body.get("unresolved") is True
             and body.get("halted") is True, "unresolved failed receipt required")
    book = gate.policy.book
    _require(_linked_body(body, binding, window) and body["phase"] == "FORWARD"
             and body["strategy"] == key[0] and body["stress"] == key[1]
             and book.contract.account == key[2]
             and book.contract.grid.identity.contract_id == binding["contract"]
             and binding["contract"] == window["contract"]
             and binding["window"] == window["id"] and binding["phase"] == "FORWARD"
             and body["window"] == {"start": window["start"], "end": window["end"]}
             and binding["start"] == window["start"] and binding["book_scope"] == book.scope
             and body["policy"] == binding["policy_key"] == gate.policy.key
             and body.get("capacity") == binding.get("capacity") == window.get("capacity")
             and body["claim"] == binding.get("trial_claim") and claim["schema"] == "trial-claim-v2"
             and not artifacts.is_symlink() and claim["folder"] == _identity(artifacts)
             and not gate.path.is_symlink() and claim["gate"] == _identity(gate.path),
             "incident original receipt binding")
    return dict(attempt=attempt, registry=receipt.tip, artifact=receipt.artifact,
                claim=body["claim"], outcome="FAILED", reason=receipt.reason)


def record_linked_incident(chain, spec, *, chain_tip, registry, attempt, expected_tip,
                           artifacts, gate):
    """Contain a committed unresolved result and block its frozen descendants atomically."""
    from grog.v2.account_chain import ChainLog
    from grog.v2.recovery_pin import _store_digest

    _require(type(chain) is ChainLog and type(gate) is Gate, "linked incident")
    state, _ = chain.verified_trace(chain_tip)
    _forecast_roster(state)
    key = (spec["strategy"], spec["scenario"], spec["account"])
    _require(key in state["chains"] and not state["placeholders"], "linked incident")
    row = state["chains"][key]
    binding = row["open"]
    _require(binding is not None and binding["window"] == spec["window"]
             and row["index"] < len(row["windows"]), "missing incident binding")
    window = row["windows"][row["index"]]
    _require(spec["phase"] == "FORWARD" and spec["predecessor"] == binding["predecessor"]
             and (spec["start"], spec["end"]) == (window["start"], window["end"])
             and spec["book_scope"] == binding["book_scope"]
             and spec["policy_key"] == binding["policy_key"], "incident specification")
    with _exclusive(registry), gate._transaction() as db:
        receipt = _incident_receipt(registry, attempt, expected_tip, artifacts, gate,
                                    binding=binding, key=key, window=window)
        _require(db.execute("SELECT halted FROM control").fetchone() == (1,),
                 "durable incident halt required")
        order = db.execute("SELECT state,reserved FROM outbox").fetchone()
        status, reserved = order or ("EMPTY", 0)
        risk = dict(state="UNKNOWN" if status == "SEND_PENDING" else status,
                    reserved_units=reserved, attempts=db.execute(
                        "SELECT count(*) FROM attempts").fetchone()[0], halted=True,
                    store=_store_digest(db, _digest(["study-incident-store-v1", gate.policy.key])))
        return chain._record_incident(spec, expected_tip=chain_tip, receipt=receipt, risk=risk)


def _finish_link(chain, spec, trial, book, chain_tip, *, retain_incident=False):
    registry = trial["registry"]
    receipt = read_receipt(registry, trial["attempt"], expected_tip=trial["result_tip"],
                           artifacts=trial["artifacts"])
    _require(receipt.artifact == trial["artifact"], "linked artifact")
    body = _verify_artifact(trial["artifacts"], trial["attempt"], receipt, registry.plan)
    if "scoring_cell" in spec:
        state, _ = chain.verified_trace(chain_tip)
        row = state["chains"][spec["strategy"], spec["scenario"], spec["account"]]
        binding = row["open"]
        _require(binding is not None and body["claim"] == binding["trial_claim"]
                 and _linked_body(body, binding, row["windows"][row["index"]]),
                 "linked scored terminal")
        _verify_claim(registry, trial["attempt"], body)
    history = None
    if body["outcome"] == Outcome.FAILED and body.get("unresolved") is True:
        incident = record_linked_incident(
            chain, spec, chain_tip=chain_tip, registry=trial["registry"], attempt=trial["attempt"],
            expected_tip=trial["result_tip"], artifacts=trial["artifacts"], gate=trial["gate"])
        if retain_incident:
            return incident
    _require(body["reason"] != "explicit capacity stop", "explicit capacity stop")
    if body["reason"] == "no signal":
        cash = Fraction(book.initial)
        halted = False
        facts = ()
    elif "economics" in body and body.get("position") == 0 and not body.get("unresolved"):
        history = read_history(trial["gate"], expected_tip=body["archive"])
        cash = Fraction(body["cash"])
        _require(history.cash == cash and history.cycles, "archive cash")
        halted = bool(body["halted"])
        facts = history.facts
    else:
        raise ValueError("unresolved link")
    marks = _chain_marks(trial["gate"], book, cash, spec["start"], spec["end"],
                         body=body, history=history)
    return chain.finish(
        {**spec, "halted": halted, "reason": body["reason"], "external_flow": "0"},
        expected_tip=chain_tip, book=book, facts=facts, marks=marks, contain_halt=halted,
        authenticated=trial["gate"].carried() if "scoring_cell" in spec else None)


def _linked_snapshot(spec, trial, book, quote, now, side):
    if any(k in trial for k in ("snapshot", "accounts", "causal_rotations", "_linked_scoring",
                                 "_expected_claim", "repeat")):
        raise ValueError("fixture account")
    registry, attempt = trial["registry"], trial["attempt"]
    record = _registered(registry, trial["expected_tip"], attempt)
    part = registry.plan.partition(record.manifest.phase, record.manifest.fold)
    _require(spec["phase"] == record.manifest.phase.value, "linked phase")
    _require((spec["start"], spec["end"]) == (part.window.start, part.window.end),
             "linked window")
    _require(spec["strategy"] == dict(record.manifest.pins)["strategy"], "linked strategy")
    _require(spec["policy_key"] == trial["gate"].policy.key, "linked policy")
    _require(spec["account"] == book.contract.account, "linked account")
    _require(book.contract.grid.identity.contract_id == spec["contract"], "linked contract")
    _require(book.scope == trial["gate"].policy.book.scope, "linked book")
    snapshot = opening_snapshot(
        trial["gate"].policy, trial["ledger"], quote, now, side=side,
        carried=trial["gate"].carried())
    if "oracle" in spec:
        _require(spec["oracle"] == asdict(snapshot), "snapshot oracle")
    return snapshot


def _forecast_roster(state):
    from grog.v2.path_exercise import window_capacity

    # Count the entire frozen roster, including completed and training slots.
    # A resumed prefix does not reduce the qualification requirement.
    require_study_capacity(sum(len(row["windows"]) for row in state["chains"].values()))
    for row in state["chains"].values():
        for window in row["windows"]:
            if window["phase"] == "FORWARD":
                window_capacity(window.get("capacity"))


def _forecast_window(window, spec, trial, partition):
    """Check the pinned budget against the actual schedule before binding."""
    from grog.v2.path_exercise import window_capacity
    from grog.v2.research_input import _schedule

    budget = window_capacity(window.get("capacity"))
    for source in (spec, trial):
        if "capacity" in source:
            _require(window_capacity(source["capacity"]) == budget, "capacity binding")
    supplied = {k.removeprefix("forecast_"): v for k, v in spec.items()
                if k.startswith("forecast_")}
    _require(set(supplied) <= set(budget), "unknown capacity field")
    _require(window_capacity(budget | supplied) == budget, "capacity binding")
    _, starts = _schedule(partition.window, trial["sessions"])
    _require(len(starts) <= budget["bars"] and len(trial.get("accounts", ())) + 1
             <= budget["cycles"], "explicit capacity stop")
    return budget


def _linked_capacity(state, spec, trial):
    _forecast_roster(state)
    row = state["chains"][spec["strategy"], spec["scenario"], spec["account"]]
    _require(row["index"] < len(row["windows"]), "roster complete")
    window = row["windows"][row["index"]]
    registry = trial["registry"]
    manifest = _registered(registry, trial["expected_tip"], trial["attempt"]).manifest
    part = registry.plan.partition(manifest.phase, manifest.fold)
    return _forecast_window(window, spec, trial, part)


def _require_linked_carry(state, trace, spec, gate, previous_evidence):
    """Authenticate the actual immediate predecessor before any new exposure."""
    from grog.v2.account_chain import _marks
    from grog.v2.continuous_performance import WindowEvidence, _bind_window, _events
    from grog.v2.window_performance import _performance_evidence

    key = (spec["strategy"], spec["scenario"], spec["account"])
    row = state["chains"][key]
    _require(spec["phase"] == "FORWARD" and not row["halted"] and not row["blocked"],
             "halted or nonforward path")
    parent = row["last_forward"]
    _require(spec["predecessor"] == parent, "stale parent")
    carry = gate.carried()
    if parent is None:
        _require(carry is None and previous_evidence is None, "linked genesis carry")
        return None
    _require(type(previous_evidence) is WindowEvidence, "original predecessor evidence required")
    _require(carry is not None, "missing linked carry")
    item = previous_evidence
    completed = [(tip, event) for tip, event in trace
                 if tuple(event["chain"]) == key and event["schema"] == "study-terminal-v1"
                 and event["phase"] == "FORWARD"]
    _require(completed and completed[-1][0] == parent, "linked predecessor terminal")
    final = completed[-1][1]
    prior_parent, prior = completed[-2] if len(completed) > 1 else (None, None)
    window = next(w for w in row["windows"] if w["id"] == final["window"])
    _require(spec["start"] >= window["end"], "overlapping forward evidence")
    binding = _events(trace, key)[window["id"]].get("study-child-v1")
    _require(binding is not None and not final["halted"]
             and _identity(gate.path) != _identity(item.gate.path), "linked predecessor store")
    report, proof = _performance_evidence(
        item.registry, item.attempt, expected_tip=item.expected_tip, artifacts=item.artifacts,
        gate=item.gate, source=item.source, sessions=item.sessions,
        event_calendar=item.event_calendar, segments=item.segments)
    _bind_window(window, binding[1], proof, item, key, prior_parent)
    _require(report["outcome"] == Outcome.COMPLETE
             and report["coverage"] == "verified flat terminal", "linked predecessor not flat")
    opening, cash = proof["opening"], proof["cash"]
    _require(opening == (state["genesis"] if prior is None else Fraction(prior["cash"])),
             "predecessor opening cash")
    timed = ((window["start"], opening), *proof["marks"], (window["end"] - 1, cash))
    peak, peak_at, underwater = _marks(
        state["genesis"] if prior is None else Fraction(prior["peak"]),
        None if prior is None else prior["peak_at"],
        0 if prior is None else prior["underwater_ms"],
        window["start"], timed, cash, opening=opening)
    _require(final["cash"] == str(cash) and row["cash"] == cash
             and final["peak"] == str(peak) and row["peak"] == peak
             and final["peak_at"] == peak_at and final["underwater_ms"] == underwater
             and final["mark_clock"] == "longest-v2" and final["external_flow"] == "0"
             and final["reason"] == report["reason"] and final["contract"] == window["contract"],
             "linked predecessor financial mismatch")
    book = gate.policy.book
    if window["contract"] != spec["contract"]:
        _require(spec.get("previous") == item.gate.policy.book.contract, "linked roll predecessor")
    expected = authenticate_opening(
        item.registry, item.attempt, expected_tip=item.expected_tip, artifacts=item.artifacts,
        book=book, prior_gate=item.gate, now=spec["start"])
    _require(carry == expected and not carry.halted
             and carry.peak == ceil(peak / Fraction(book.quantum)),
             "linked carry mismatch")
    _require(all(getattr(gate.policy, field) == getattr(carry, field) for field in (
        "max_age", "gap_ticks", "round_trip_fee", "buffer", "max_spread", "risk_periods",
    )), "linked carry policy")
    return carry


def _scored_link(chain, spec, tip, previous, quote, now, side, trial):
    design = trial.get("scoring_design")
    if design is None or design.path_protocol is None:
        _require(trial.get("strategy") is not None and "scoring_cell" not in spec,
                 "linked S1 requires a paired scored cell")
        return
    from grog.v2.linked_scoring import ScoredLink

    trial["_linked_scoring"] = ScoredLink(chain, tip, dict(spec), previous, quote, side, now)


def _execute_linked(trial, snapshot):
    if trial.get("strategy") is not None:
        return run_trial(**trial, snapshot=snapshot, accounts=(), causal_rotations=True)
    prepared = prepare_s1_trial(**trial, snapshot=snapshot, accounts=(), causal_rotations=True)
    return commit_trial(trial["registry"], prepared, artifacts=trial["artifacts"])


def run_linked_forward(chain, spec, *, book, quote, now, side="BUY", chain_tip,
                       previous_evidence=None, retain_incident=False, on_boundary=None, **trial):
    """Bind the forward window, derive its opening, run the registered trial, then carry cash."""
    from grog.v2.account_chain import ChainLog

    _require(type(chain) is ChainLog and type(retain_incident) is bool, "linked chain")
    _require(on_boundary is None or callable(on_boundary), "linked boundary observer")
    state, trace = chain.verified_trace(chain_tip)
    trial["capacity"] = _linked_capacity(state, spec, trial)
    key = (spec["strategy"], spec["scenario"], spec["account"])
    _require(state["chains"][key]["open"] is None, "open binding")
    carry = _require_linked_carry(state, trace, spec, trial["gate"], previous_evidence)
    snapshot = _linked_snapshot(spec, trial, book, quote, now, side)
    _scored_link(chain, spec, chain_tip, previous_evidence, quote, now, side, trial)
    trial["_expected_claim"] = _preflight_envelope(trial, snapshot)
    _require(trial["gate"].carried() == carry, "linked carry changed")
    bound = chain.bind(
        {**spec, "observed": now, "trial_claim": trial["_expected_claim"],
         "opening_quote": _digest([side, quote.canonical_record()])},
        expected_tip=chain_tip, book=book, quote={
            "available": quote.stamp.available_at_ms, "bid": quote.bid_ticks,
            "ask": quote.ask_ticks}, previous=spec.get("previous"))
    if "_linked_scoring" in trial:
        trial["_linked_scoring"] = replace(trial["_linked_scoring"], tip=bound)
    if on_boundary is not None:
        on_boundary(dict(event="bound", chain_tip=bound, registry_tip=trial["expected_tip"],
                         attempt=trial["attempt"], claim=trial["_expected_claim"]))
    receipt = _execute_linked(trial, snapshot)
    if on_boundary is not None:
        on_boundary(dict(event="receipt", chain_tip=bound, registry_tip=receipt.tip,
                         attempt=trial["attempt"], artifact=receipt.artifact,
                         outcome=receipt.outcome.value, reason=receipt.reason))
    trial = {**trial, "result_tip": receipt.tip, "artifact": receipt.artifact,
             "expected_tip": receipt.tip}
    link = _finish_link(chain, spec, trial, book, bound, retain_incident=retain_incident)
    return receipt, link


def recover_linked_forward(chain, spec, *, book, quote, now, side="BUY",
                           previous_evidence=None, **trial):
    """Reuse one open binding. A started gate is not sent again."""
    from grog.v2.account_chain import ChainLog

    _require(type(chain) is ChainLog, "linked chain")
    tip = chain.tip()
    state, trace = chain.verified_trace(tip)
    key = (spec["strategy"], spec["scenario"], spec["account"])
    binding = state["chains"][key]["open"]
    _require(binding is not None and binding["window"] == spec["window"]
             and binding["book_scope"] == book.scope, "missing binding")
    trial["capacity"] = _linked_capacity(state, spec, trial)
    _require(binding.get("capacity") == trial["capacity"], "capacity binding")
    record = _registered(trial["registry"], trial["expected_tip"], trial["attempt"])
    if record.outcome is not None:
        raise ValueError("interrupted execution")
    with trial["gate"]._transaction() as db:
        _require(not db.execute("SELECT 1 FROM intents").fetchone(), "interrupted execution")
    snapshot = _linked_snapshot(spec, trial, book, quote, now, side)
    _scored_link(chain, spec, tip, previous_evidence, quote, now, side, trial)
    trial["_expected_claim"] = _preflight_envelope(trial, snapshot)
    _require(binding.get("trial_claim") == trial["_expected_claim"]
             and binding.get("opening_quote") == _digest([side, quote.canonical_record()])
             and binding["observed"] == now and binding["predecessor"] == spec["predecessor"],
             "opening binding")
    _require_linked_carry(state, trace, spec, trial["gate"], previous_evidence)
    receipt = _execute_linked(trial, snapshot)
    trial = {**trial, "result_tip": receipt.tip, "artifact": receipt.artifact,
             "expected_tip": receipt.tip}
    link = _finish_link(chain, spec, trial, book, tip)
    return receipt, link


def recover_linked_terminal(chain, spec, *, chain_tip, registry, attempt, expected_tip,
                            artifacts, gate, source, sessions, event_calendar=None,
                            segments=None):
    """Finish an interrupted account link using only its original committed flat result.

    A reconciled protective halt retains the actual loss and atomically blocks its
    remaining roster. Unresolved and other failed receipts are not flat terminals.
    A retained terminal registry tip and current chain tip are required. This path
    never opens development quotes, resumes an order, clears a halt, or reruns a trial.
    """
    from grog.v2.account_chain import ChainLog
    from grog.v2.window_performance import _performance_evidence

    _require(type(chain) is ChainLog and type(gate) is Gate, "linked recovery")
    state, _ = chain.verified_trace(chain_tip)
    _forecast_roster(state)
    key = (spec["strategy"], spec["scenario"], spec["account"])
    _require(key in state["chains"] and not state["placeholders"], "linked recovery")
    row = state["chains"][key]
    binding = row["open"]
    _require(binding is not None and binding["window"] == spec["window"],
             "missing binding")
    _require(not row["halted"] and not row["blocked"]
             and row["index"] < len(row["windows"]), "halted or complete path")
    window = row["windows"][row["index"]]
    book = gate.policy.book
    _require(binding["phase"] == spec["phase"] == "FORWARD"
             and (spec["start"], spec["end"]) == (window["start"], window["end"])
             and binding["predecessor"] == spec["predecessor"]
             and binding["contract"] == spec["contract"] == book.contract.grid.identity.contract_id
             and binding["book_scope"] == spec["book_scope"] == book.scope
             and binding["policy_key"] == spec["policy_key"] == gate.policy.key
             and key[2] == book.contract.account, "terminal recovery binding")
    _hex64(binding.get("opening_quote"), "terminal opening quote binding")
    with _exclusive(registry), gate._transaction() as db:
        receipt = read_receipt(registry, attempt, expected_tip=expected_tip, artifacts=artifacts)
        halted = receipt.outcome is Outcome.FAILED and receipt.reason == "halted"
        _require(receipt.outcome is Outcome.COMPLETE or halted,
                 "complete linked terminal required or reconciled flat halt")
        report, proof = _performance_evidence(
            registry, attempt, expected_tip=expected_tip, artifacts=artifacts, gate=gate,
            source=source, sessions=sessions, event_calendar=event_calendar, segments=segments)
        body, claim = proof["body"], proof["claim"]
        _require(_linked_body(body, binding, window)
                 and body["strategy"] == key[0] and body["stress"] == key[1]
                 and body["phase"] == "FORWARD" and body["profile"] == spec["profile"]
                 and body["window"] == {"start": window["start"], "end": window["end"]}
                 and body.get("capacity") == binding.get("capacity") == window["capacity"]
                 and body["claim"] == binding.get("trial_claim")
                 and claim.get("schema") == "trial-claim-v2"
                 and not artifacts.is_symlink() and claim["folder"] == _identity(artifacts)
                 and claim["gate"] == _identity(gate.path), "terminal recovery binding")
        _require(report["coverage"] == "verified flat terminal"
                 and body.get("halted", False) is halted and not body.get("unresolved")
                 and db.execute("SELECT halted FROM control").fetchone() == (int(halted),),
                 "unreconciled linked terminal or inconsistent halt")
        # Recheck the whole-store pin and economic attribution under the original
        # gate lock. The independent reader supplies the archive and timed marks.
        _check_prepared_store(db, gate, body)
        history = proof["history"]
        facts = () if history is None else history.facts
        cash, opening = proof["cash"], proof["opening"]
        marks = ((window["start"], opening), *proof["marks"], (window["end"] - 1, cash))
        _require(opening == Fraction(book.initial) == row["cash"], "terminal opening cash")
        tip = chain.finish(
            {**spec, "halted": halted, "reason": body["reason"], "external_flow": "0"},
            expected_tip=chain_tip, book=book, facts=facts, marks=marks, contain_halt=halted,
            authenticated=proof["carry"] if "scoring_cell" in window else None)
    return receipt, tip


@contextmanager
def _prepared_guard(prepared, claim, body):
    """Guard first publication only. A lost reply resolves from the registry."""
    if prepared.receipt.outcome != Outcome.COMPLETE:
        yield
        return
    gate = prepared.gate
    _require(type(gate) is Gate and claim["gate"] == _identity(gate.path)
             and gate.policy.key == claim["policy"], "prepared store identity")
    with gate._transaction() as db:
        try:
            _check_prepared_store(db, gate, body)
        except ValueError:
            clock, halted = db.execute("SELECT clock,halted FROM control").fetchone()
            if not halted:
                last = db.execute("SELECT max(at) FROM audit").fetchone()[0]
                db.execute("UPDATE control SET halted=1")
                gate._audit(db, "prepared store mismatch", max(clock, last or 0))
        else:
            yield
            return
    # Raise after the transaction commits the halt.
    raise ValueError("prepared store mismatch")


def _check_prepared_store(db, gate, body):
    """Keep the risk store locked through publication of a recovered success."""
    from grog.v2.recovery_pin import _checkpoint

    if body["reason"] == "no signal":
        _require(body.get("store") == idle_pin(db, gate.policy.key), "prepared store")
        return
    rows = db.execute("SELECT token FROM outbox").fetchall()
    _require(len(rows) == 1 and body.get("store") == _checkpoint(
        Lifecycle(gate, rows[0][0]), db), "prepared store")
    if body.get("cost_schema") in COST_SCHEMAS and "economics" in body:
        from grog.v2.cycle_history import _load

        history = _load(db, gate, body["archive"])
        schema = body["cost_schema"]
        attributed = attribute_execution(
            _execution_evidence(db, gate, history, schema=schema), schema=schema)
        _require(body["cost_explanation"]["attribution"] == attributed["rows"],
                 "prepared cost evidence")
        if schema == MANAGEMENT_COST_SCHEMA:
            _require(body["missed_execution"] == archived_missed_entries(history),
                     "prepared missed entry evidence")


def recover_trial(registry, attempt, *, expected_tip, artifacts, gate, expected_claim=None):
    """Recover an unfinished local v2 claim. Never enter the replay engine."""
    if expected_claim is not None:
        _hex64(expected_claim, "recovery claim pin")
    with _exclusive(registry):
        record = _registered(registry, expected_tip, attempt)
        _require(record.outcome is None, "terminal attempt")
        path = _claim_path(registry, attempt)
        raw = _read_local(path, CLAIM_BYTES, "missing claim")
        if expected_claim is not None:
            _require(sha256(raw).hexdigest() == expected_claim, "recovery claim pin")
        claim = json.loads(raw)
        _require(claim["schema"] == "trial-claim-v2" and claim["attempt"] == attempt
                 and claim["before"] == expected_tip and claim["plan"] == registry.plan.key
                 and claim["policy"] == gate.policy.key and claim["gate"] == _identity(gate.path)
                 and claim["header"].get("opening_carry") == _carry_digest(gate)
                 and not artifacts.is_symlink() and claim["folder"] == _identity(artifacts),
                 "recovery binding")
        marker = path.with_suffix(".prepared")
        _require(not marker.is_symlink(), "invalid preparation")
        if marker.exists():
            digest = json.loads(_read_local(marker, PREPARED_BYTES, "invalid preparation"))
            body = _read_artifact(artifacts, digest, registry.plan)
        else:
            reason = "interrupted trial"
            life = _halt(gate, reason)
            if life is not None:
                # A committed send or fill may have lost its reply. Keep all
                # reports and protection, and restore the full risk reservation.
                with gate._transaction() as db:
                    now = db.execute("SELECT max(at) FROM audit").fetchone()[0]
                gate.recover(now)
            body = dict(claim["header"], claim=sha256(raw).hexdigest(), halted=True,
                        unresolved=True, outcome=Outcome.FAILED, verdict="REJECT",
                        reason=reason, criterion=reason)
            digest = _digest_body(body)
            if not (artifacts / digest).exists():
                _publish(artifacts, body)
            _publish(marker.parent, digest, name=marker.name)
        outcome, reason = Outcome(body["outcome"]), body["reason"]
        tip = _terminal_tip(registry.view(expected_tip), attempt, outcome, digest, reason)
        prepared = Prepared(attempt, expected_tip, Receipt(tip, digest, outcome, reason), gate)
        return commit_trial(registry, prepared, artifacts=artifacts)
