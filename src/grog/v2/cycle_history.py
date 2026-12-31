"""Bounded reconciled cycle archive in the existing offline risk store.

An archive is historical evidence, not current exposure or permission to re-enter.
The single-entry outbox remains authoritative and is never recycled here.
"""

import json
from dataclasses import asdict, dataclass
from fractions import Fraction

from grog.domain.ids import canonical_json
from grog.v2.accounting import Fact
from grog.v2.domain import _digest, _uint
from grog.v2.lifecycle import ClosedCycle, Lifecycle, Proof
from grog.v2.risk import Gate, Policy, Request, Snapshot, _require, assess

MAX_CYCLES = 128
MAX_REPORTS = 4096
MAX_BODY = 8 * 1024 * 1024
MAX_ARCHIVE_BYTES = 16 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class ArchivedCycle:
    closed: ClosedCycle
    created_at: int
    control_clock: int
    control_peak: int
    reports: tuple[tuple[int, str], ...]
    chain: str


@dataclass(frozen=True, slots=True)
class History:
    tip: str
    cycles: tuple[ArchivedCycle, ...]
    facts: tuple[Fact, ...]
    cash: Fraction


def genesis(policy: Policy) -> str:
    return _digest(["cycle-archive-v1", policy.key, policy.book.scope])


def _proof_body(proof):
    cash = Fraction(proof.cash)
    return [proof.token, proof.watermark, proof.tip, proof.phase, proof.filled,
            proof.position, proof.stop, proof.protected, [cash.numerator, cash.denominator]]


def _body(db, cycle):
    request, snapshot, created = db.execute(
        "SELECT request,snapshot,created FROM intents WHERE token=?", (cycle.proof.token,)
    ).fetchone()
    clock, peak = db.execute("SELECT clock,peak FROM control WHERE id=1").fetchone()
    reports = db.execute("SELECT seq,body FROM reports ORDER BY seq").fetchall()
    return canonical_json(dict(
        request=request, snapshot=snapshot, created=created, attempted=cycle.attempted_at,
        proof=_proof_body(cycle.proof), report_at=cycle.report_at, last_quote=cycle.last_quote,
        halted=cycle.halted, clock=clock, peak=peak, reports=reports,
    ))


def _empty(gate):
    return History(genesis(gate.policy), (), (), Fraction(gate.policy.book.initial))


def _chain(tip, seq, token, body):
    return _digest(["cycle-archive-row-v1", tip, seq, token, body])


def _record(gate, history, token, body, chain):
    """Reconstruct archived reports using the existing OMS and exact B2 projector."""
    _require(type(body) is str and len(body) <= MAX_BODY, "archive record bound")
    try:
        d = json.loads(body)
        _require(canonical_json(d) == body and set(d) == {
            "request", "snapshot", "created", "attempted", "proof", "report_at",
            "last_quote", "halted", "clock", "peak", "reports",
        }, "noncanonical archive")
        o = Request(**json.loads(d["request"]))
        s = Snapshot(**json.loads(d["snapshot"]))
        _require(d["request"] == canonical_json(asdict(o))
                 and d["snapshot"] == canonical_json(asdict(s)), "archive intent bytes")
        raw = d["proof"]
        proof = Proof(*raw[:-1], Fraction(*raw[-1]))
        _require(_proof_body(proof) == raw, "archive proof bytes")
        rows = tuple((n, b) for n, b in d["reports"])
        last = None if d["last_quote"] is None else tuple(d["last_quote"])
    except (TypeError, KeyError, IndexError, ValueError, ArithmeticError, RecursionError) as exc:
        raise ValueError("invalid archive record") from exc
    created, at, clock, peak = (d[k] for k in ("created", "attempted", "clock", "peak"))
    for name, value in (("created", created), ("attempted", at), ("report", d["report_at"]),
                        ("clock", clock), ("peak", peak)):
        _uint(name, value)
    for n in (proof.watermark, proof.filled, proof.protected):
        _uint("archive proof", n)
    _require(type(proof.position) is int and proof.token == token, "archive proof identity")
    _require(type(d["halted"]) is bool and created <= at <= clock and peak >= s.peak,
             "archive controls")
    if last is not None:
        _require(len(last) == 2, "archive quote watermark")
        _uint("arrival sequence", last[0], 1)
        _uint("receipt", last[1])
        _require(last[1] >= at, "archive quote before attempt")
    _require(0 < len(rows) <= MAX_REPORTS and all(
        type(n) is int and n == i and type(b) is str
        for i, (n, b) in enumerate(rows, 1)
    ), "archive report sequence")
    p = gate.policy
    _require(token == _digest([p.key, d["request"], d["snapshot"], created]), "archive binding")
    assess(p, o, s, created)
    assess(p, o, s, at)
    _require(not s.margin_used and not s.other_risk and s.available_margin <= s.equity,
             "archive opening exposure")
    _require(all(token != c.closed.proof.token and o.intent != c.closed.request.intent
                 for c in history.cycles), "reused cycle identity")
    if history.cycles:
        prev = history.cycles[-1]
        ps = prev.closed.snapshot
        _require(not prev.closed.halted and created > max(
            prev.closed.report_at, prev.control_clock, (prev.closed.last_quote or (0, 0))[1]
        ) and s.revision > ps.revision and s.quote_observed > prev.closed.report_at
                 and s.observed >= prev.closed.report_at, "cycle continuity")
        _require(s.daily_base == ps.daily_base and s.weekly_base == ps.weekly_base
                 and s.peak >= prev.control_peak, "risk baseline continuity")
        _require(p.book.contract.session_index(at)
                 == p.book.contract.session_index(prev.closed.attempted_at), "session continuity")
    else:
        _require(s.equity == s.daily_base == s.weekly_base == s.peak,
                 "archive opening baselines")
    life = Lifecycle(gate, token)
    v, facts = life._replay((o, s, at), rows, False, prior_facts=history.facts)
    _require(v.watermark == len(rows) and not v.unknown and not v.breach and not v.pending
             and not v.position and v.stop is None and not v.protected and not v.triggered
             and v.replacement is None
             and v.phase in ("FILLED", "REJECTED", "CANCELLED", "EXPIRED"),
             "archived cycle not flat")
    _require(v.at == d["report_at"] and all(
        getattr(v, k) == getattr(proof, k) for k in Proof.__annotations__
    ), "archive proof mismatch")
    closed = ClosedCycle(p.book.scope, o, s, at, proof, v.at, last,
                         tuple(facts.values()), d["halted"])
    return ArchivedCycle(closed, created, clock, peak, rows, chain)


def _extend(gate, history, seq, token, body, chain):
    _require(type(body) is str and len(body) <= MAX_BODY, "archive record bound")
    _require(seq == len(history.cycles) + 1 and seq <= MAX_CYCLES
             and chain == _chain(history.tip, seq, token, body), "archive chain")
    cycle = _record(gate, history, token, body, chain)
    _require(sum(len(c.reports) for c in history.cycles) + len(cycle.reports) <= MAX_REPORTS,
             "archive total report bound")
    return History(chain, (*history.cycles, cycle), (*history.facts, *cycle.closed.facts),
                   Fraction(cycle.closed.proof.cash))


def _load(db, gate, expected_tip):
    history = _empty(gate)
    tables = {n for (n,) in db.execute(
        "SELECT name FROM sqlite_master WHERE name IN ('cycle_archive','cycle_head')"
    )}
    if tables:
        _require(tables == {"cycle_archive", "cycle_head"}, "incomplete archive")
        count, size = db.execute(
            "SELECT count(*),coalesce(sum(length(body)),0) FROM cycle_archive"
        ).fetchone()
        _require(count <= MAX_CYCLES and size <= MAX_ARCHIVE_BYTES, "archive storage bound")
        for seq, token, body, chain in db.execute(
            "SELECT seq,token,body,chain FROM cycle_archive ORDER BY seq"
        ):
            history = _extend(gate, history, seq, token, body, chain)
        _require(db.execute("SELECT id,policy,tip FROM cycle_head").fetchall()
                 == [(1, gate.policy.key, history.tip)], "archive head mismatch")
    _require(expected_tip == history.tip, "unexpected archive tip")
    return history


def read_history(gate: Gate, *, expected_tip: str) -> History:
    """Verify the pinned historical prefix; never infer current account state."""
    with gate._transaction() as db:
        return _load(db, gate, expected_tip)


def archive_cycle(life: Lifecycle, proof: Proof, *, expected_tip: str) -> History:
    """Copy the current proven flat cycle atomically; no order state is cleared.

    A later observation can make this historical checkpoint stale. Never use it
    for re-entry without revalidating the active lifecycle in the rotation txn.
    """
    gate = life.gate
    with gate._transaction() as db:
        history = _load(db, gate, expected_tip)
        cycle = life._closed_cycle(db, proof)
        body = _body(db, cycle)
        prior = db.execute(
            "SELECT body FROM cycle_archive WHERE token=?", (life.token,)
        ).fetchone() if history.cycles else None
        if prior is not None:
            _require(prior == (body,), "archived cycle changed")
            return history
        size = db.execute(
            "SELECT coalesce(sum(length(body)),0) FROM cycle_archive"
        ).fetchone()[0] if history.cycles else 0
        _require(size + len(body) <= MAX_ARCHIVE_BYTES, "archive storage bound")
        seq = len(history.cycles) + 1
        chain = _chain(history.tip, seq, life.token, body)
        after = _extend(gate, history, seq, life.token, body, chain)
        if not history.cycles:
            db.execute("CREATE TABLE IF NOT EXISTS cycle_archive("
                       "seq INTEGER PRIMARY KEY,token TEXT UNIQUE,body TEXT NOT NULL,chain TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS cycle_head("
                       "id INTEGER PRIMARY KEY CHECK(id=1),policy,tip)")
            db.execute("INSERT OR IGNORE INTO cycle_head VALUES(1,?,?)",
                       (gate.policy.key, history.tip))
        db.execute("INSERT INTO cycle_archive VALUES(?,?,?,?)", (seq, life.token, body, chain))
        db.execute("UPDATE cycle_head SET tip=? WHERE id=1", (chain,))
        return after
