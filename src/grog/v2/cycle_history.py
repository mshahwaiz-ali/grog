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
from grog.v2.execution_profile import base_profile, rotation_profile
from grog.v2.lifecycle import ClosedCycle, Lifecycle, Proof
from grog.v2.risk import (
    CarriedRisk,
    Gate,
    Policy,
    Request,
    Snapshot,
    _require,
    assess,
    check_anchored_opening,
)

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


def baseline_pair(policy, daily, weekly, cash_units, halted, prior_index, closed_before_end, now):
    """Daily and weekly bases reset only on a verified later risk-calendar boundary."""
    c = policy.book.contract
    current = c.session_index(now)
    _require(type(prior_index) is int and 0 <= prior_index <= current, "session continuity")
    if prior_index == current:
        return daily, weekly
    _require(policy.risk_periods and not halted and closed_before_end is True, "session continuity")
    day, week = policy.risk_periods[prior_index]
    new_day, new_week = policy.risk_periods[current]
    _require(type(cash_units) is int and cash_units > 0, "unreconciled reset cash")
    return (cash_units if day != new_day else daily,
            cash_units if week != new_week else weekly)


def _closed_baselines(policy, cycle, now):
    """Only for a verified flat cycle, never an inferred or requested exit."""
    c = policy.book.contract
    first = c.session_index(cycle.attempted_at)
    _require(first >= 0 and cycle.report_at >= cycle.attempted_at, "session continuity")
    s = cycle.snapshot
    if c.session_index(now) == first:
        return s.daily_base, s.weekly_base
    # A complete report history establishes when exposure became flat.
    # Subsequent idle quotes advance observation clocks, not the flat boundary.
    # Rotation still independently checks quote/control ordering.
    closed_before_end = cycle.report_at < c.sessions[first].end
    cash = Fraction(cycle.proof.cash) / Fraction(policy.book.quantum)
    _require(cash.denominator == 1 and cash > 0, "unreconciled reset cash")
    return baseline_pair(
        policy, s.daily_base, s.weekly_base, int(cash), cycle.halted, first,
        closed_before_end, now,
    )


def _baselines(policy, previous, now):
    """Only callable on a reconciled, flat archive. No cash flows or rearm."""
    return _closed_baselines(policy, previous.closed, now)


def _record(gate, history, token, body, chain, opening_bases):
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
        _require((s.daily_base, s.weekly_base) == _baselines(p, prev, at)
                 and s.peak >= prev.control_peak, "risk baseline continuity")
    else:
        if type(opening_bases) is CarriedRisk:
            check_anchored_opening(p, opening_bases, s, created)
        else:
            daily, weekly = opening_bases
            if daily is None:
                _require(s.equity == s.daily_base == s.weekly_base == s.peak,
                         "archive opening baselines")
            else:
                _require(s.daily_base == daily and s.weekly_base == weekly and s.peak >= s.equity,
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


def _extend(gate, history, seq, token, body, chain, opening_bases):
    _require(type(body) is str and len(body) <= MAX_BODY, "archive record bound")
    _require(seq == len(history.cycles) + 1 and seq <= MAX_CYCLES
             and chain == _chain(history.tip, seq, token, body), "archive chain")
    cycle = _record(gate, history, token, body, chain, opening_bases)
    _require(sum(len(c.reports) for c in history.cycles) + len(cycle.reports) <= MAX_REPORTS,
             "archive total report bound")
    return History(chain, (*history.cycles, cycle), (*history.facts, *cycle.closed.facts),
                   Fraction(cycle.closed.proof.cash))


def _opening_bases(db, gate):
    carry = gate._anchored_carry(db)
    if carry is not None:
        return carry
    return db.execute("SELECT daily_base, weekly_base FROM control WHERE id=1").fetchone()


def _load(db, gate, expected_tip):
    history = _empty(gate)
    opening_bases = _opening_bases(db, gate)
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
            history = _extend(gate, history, seq, token, body, chain, opening_bases)
        _require(db.execute("SELECT id,policy,tip FROM cycle_head").fetchall()
                 == [(1, gate.policy.key, history.tip)], "archive head mismatch")
    _require(expected_tip == history.tip, "unexpected archive tip")
    return history


def read_history(gate: Gate, *, expected_tip: str) -> History:
    """Verify the pinned historical prefix; never infer current account state."""
    with gate._transaction() as db:
        return _load(db, gate, expected_tip)


def archive_cycle(life: Lifecycle, proof: Proof, *, expected_tip: str,
                  archive_limit=None) -> History:
    """Copy the current proven flat cycle atomically; no order state is cleared.

    A later observation can make this historical checkpoint stale. Never use it
    for re-entry without revalidating the active lifecycle in the rotation txn.
    """
    gate = life.gate
    with gate._transaction() as db:
        history = _load(db, gate, expected_tip)
        return _archive(db, life, proof, history, archive_limit=archive_limit)


def _archive(db, life, proof, history, *, archive_limit=None):
    gate = life.gate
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
    if archive_limit is not None:
        _require(type(archive_limit) is int and size + len(body) <= archive_limit,
                 "explicit capacity stop")
    _require(size + len(body) <= MAX_ARCHIVE_BYTES, "archive storage bound")
    seq = len(history.cycles) + 1
    chain = _chain(history.tip, seq, life.token, body)
    after = _extend(gate, history, seq, life.token, body, chain, _opening_bases(db, gate))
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


def _exists(db, name):
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def _binding_evidence(tip, manifest, quote_row, seen_row):
    return _digest(["rotation-evidence-v1", tip, manifest, quote_row, seen_row])


def _check_binding(db, token, tip, snapshot, created, base, signals, policy, order, *,
                   local=False):
    row = db.execute(
        "SELECT prior_tip,manifest,quote_body,seen_body FROM cycle_bindings WHERE token=?",
        (token,),
    ).fetchone()
    _require(row is not None, "missing cycle binding")
    prior, manifest, qbody, sbody = row
    try:
        qrow, srow = json.loads(qbody), json.loads(sbody)
        _require(
            type(qrow) is list and len(qrow) == 4 and type(srow) is list and len(srow) == 4
            and canonical_json(qrow) == qbody and canonical_json(srow) == sbody,
            "invalid cycle binding bytes",
        )
        for pin in (prior, manifest, qrow[1], qrow[3], srow[0], srow[1]):
            _require(type(pin) is str and len(pin) == 64 and not set(pin) - set("0123456789abcdef"),
                     "invalid cycle binding digest")
        _uint("rotation arrival", qrow[0], 1)
        _uint("rotation receipt", qrow[2])
        _uint("rotation source sequence", srow[2])
        _uint("rotation source time", srow[3])
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError("invalid cycle binding") from exc
    evidence = snapshot.evidence
    if base and base.repeat:
        profile, evidence, signal = rotation_profile(base, evidence)
        _require(profile.trigger_seq == qrow[0] and signal not in signals,
                 "S1 trigger or signal reuse")
        signals.add(signal)
        profile.check_request(policy, order, snapshot, created)
    _require(
        prior == tip and qrow[2] == created and srow[3] == snapshot.quote_observed
        and evidence == _binding_evidence(tip, manifest, qrow, srow),
        "rotation evidence mismatch",
    )
    _require(
        db.execute("SELECT seq,digest,at,source FROM quotes WHERE seq=?", (qrow[0],)).fetchone()
        == tuple(qrow)
        and db.execute("SELECT id,payload,number,stamp FROM seen WHERE id=?", (srow[0],)).fetchone()
        == tuple(srow),
        "rotation quote history mismatch",
    )
    if local:
        from grog.v2.market_binding import rotation_pin

        rotation_pin(db, token, tip, manifest, qrow, order.intent, base)


def _active_prefix(db, gate, token):
    """Verify retired history and the active token's binding before replay/send.

    A legacy single-cycle store keeps its original accounting path. The external
    archive pin is supplied at rotation; ongoing checks use the durable binding.
    """
    if not _exists(db, "cycle_bindings"):
        _require(
            not db.execute("SELECT 1 FROM attempts WHERE token<>?", (token,)).fetchone()
            and (not _exists(db, "cycle_archive") or not db.execute(
                "SELECT 1 FROM cycle_archive WHERE token<>?", (token,)
            ).fetchone()),
            "missing cycle binding",
        )
        carry = gate._anchored_carry(db)
        if carry is not None:
            row = db.execute(
                "SELECT snapshot,created FROM intents WHERE token=?", (token,)
            ).fetchone()
            _require(row is not None, "missing opening intent")
            snapshot, created = row
            check_anchored_opening(gate.policy, carry, Snapshot(**json.loads(snapshot)), created)
        return None
    head = db.execute("SELECT tip FROM cycle_head WHERE id=1").fetchone() if _exists(
        db, "cycle_head"
    ) else None
    _require(head is not None, "missing rotation archive")
    history = _load(db, gate, head[0])
    cycles = history.cycles
    if cycles and cycles[-1].closed.proof.token == token:
        # The active cycle can already have a historical checkpoint. Do not
        # count its facts twice or treat that checkpoint as current exposure.
        cycles = cycles[:-1]
    _require(cycles and all(c.closed.proof.token != token for c in cycles), "rotation prefix")
    prefix = History(
        cycles[-1].chain, cycles, tuple(f for c in cycles for f in c.closed.facts),
        Fraction(cycles[-1].closed.proof.cash),
    )
    rows = db.execute("SELECT token,request,snapshot,created FROM intents").fetchall()
    _require(len(rows) == 1 and rows[0][0] == token, "rotation active intent")
    _, request, body, created = rows[0]
    _require(
        token == _digest([gate.policy.key, request, body, created])
        and db.execute("SELECT token FROM outbox").fetchall() == [(token,)],
        "rotation active token",
    )
    snapshot = Snapshot(**json.loads(body))
    attempts = dict(db.execute("SELECT token,at FROM attempts"))
    active_attempt = attempts.pop(token, None)
    _require(
        attempts == {c.closed.proof.token: c.closed.attempted_at for c in cycles}
        and (active_attempt is None or active_attempt == created),
        "rotation attempt history",
    )
    tokens = {c.closed.proof.token for c in cycles[1:]} | {token}
    _require({r[0] for r in db.execute("SELECT token FROM cycle_bindings")} == tokens,
             "rotation binding history")
    from grog.v2.market_binding import has_local_binding

    local = has_local_binding(db)
    if local:
        _require(_exists(db, "local_market_rotations")
                 and {r[0] for r in db.execute("SELECT token FROM local_market_rotations")}
                 == tokens, "local rotation proof history")
    base = base_profile(db)
    signals = set()
    if base and base.s1:
        _require(base.repeat, "single S1 cycle only")
        first = cycles[0]
        base.check_request(gate.policy, first.closed.request, first.closed.snapshot,
                           first.created_at)
        signals.add(base.repeat[3])
    for previous, cycle in zip(cycles, cycles[1:], strict=False):
        _check_binding(db, cycle.closed.proof.token, previous.chain, cycle.closed.snapshot,
                       cycle.created_at, base, signals, gate.policy, cycle.closed.request,
                       local=local)
    _check_binding(db, token, prefix.tip, snapshot, created, base, signals, gate.policy,
                   Request(**json.loads(request)), local=local)
    return prefix


def _retired_report(db, gate, event):
    """Classify reports for an already rotated token without changing active exposure."""
    active = db.execute("SELECT token FROM outbox").fetchone()
    if not active or active[0] == event.token or not _exists(db, "cycle_bindings"):
        return None
    prefix = _active_prefix(db, gate, active[0])
    for cycle in prefix.cycles:
        if cycle.closed.proof.token != event.token:
            continue
        if (event.seq, event.body()) in cycle.reports:
            return "retired duplicate report"
        db.execute("UPDATE control SET halted=1")
        gate._audit(db, canonical_json(["retired report conflict", event.body()]), event.at)
        return "retired report conflict"
    return None
