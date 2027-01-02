"""Prepared flat publication for LOCAL_TEST only. Never rearm or invent evidence."""

import json
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from fractions import Fraction
from math import ceil

from grog.domain.ids import canonical_json
from grog.v2.cycle_history import _load, _proof_body
from grog.v2.domain import _digest, _uint
from grog.v2.ledger import LIMIT, _body, append, read, read_facts
from grog.v2.lifecycle import Lifecycle, Proof
from grog.v2.marked_statement import _bound_marks, mark_payload
from grog.v2.market_binding import _cursor_audit, _initial, file_identity, verify_local_tip
from grog.v2.market_ingress import GENESIS
from grog.v2.risk import _require


@dataclass(frozen=True, slots=True)
class TerminalPublication:
    proof: Proof
    ledger_tip: str
    receipt_sequence: int
    receipt_chain: str
    marks_tip: str
    cycles: int
    archive_tip: str | None
    mode: str = "LOCAL_TEST"


@contextmanager
def read_local_gate(gate, source, ledger):
    """Read the original local account, without initializing any table."""
    file_identity(gate.path)
    marker = gate._quarantine_path()
    _require(not marker.exists() and not marker.is_symlink(), "session quarantine")
    uri = gate.path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=2)) as db:
        db.execute("BEGIN")
        _require(db.execute("PRAGMA application_id").fetchone() == (1196577585,)
                 and db.execute("PRAGMA user_version").fetchone() == (1,)
                 and db.execute("SELECT policy FROM control WHERE id=1").fetchone()
                 == (gate.policy.key,), "local risk schema or policy")
        data, _, _, _ = _initial(db)
        _require(data["source"] == source.identity()
                 and data["ledger"] == file_identity(ledger)
                 and gate.policy == source.economics.policy, "original local account required")
        yield db


def _active_token(db):
    row = db.execute("SELECT token FROM outbox").fetchone()
    _require(row is not None, "missing local active token")
    return row[0]


def _source_prefix(db, source, token, ledger):
    """Compare every consumed receipt with the risk-store lineage."""
    source.journal.verify_model_origin()
    seq, chain = verify_local_tip(db, source, token, ledger)
    data, _, _, _ = _initial(db)
    start, start_chain = data["trigger"]
    rotation = {}
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='local_market_rotations'").fetchone():
        for new, body in db.execute("SELECT token,body FROM local_market_rotations"):
            trigger = json.loads(body)["trigger"]
            _require(trigger[0] not in rotation, "duplicate local rotation trigger")
            rotation[trigger[0]] = (new, trigger[1])
    active = data["token"]
    cursor, tip = 0, GENESIS
    stream = source.stream_key
    quotes, seen, audit = [], [], []
    while cursor < seq:
        batch = source.journal.read_after(cursor, tip)
        _require(bool(batch), "missing original receipt prefix")
        for receipt in batch:
            _require(receipt.sequence <= seq, "source changed during inspection")
            cursor, tip = receipt.sequence, receipt.chain
            if cursor < start:
                continue
            if cursor == start:
                _require(tip == start_chain, "original trigger chain")
            if cursor in rotation:
                active, expected = rotation.pop(cursor)
                _require(tip == expected, "rotation trigger chain")
            q = receipt.quote
            stamp = q.stamp
            _require(receipt.status == "current" and receipt.mode.value == "CURRENT",
                     "invalid consumed receipt")
            quotes.append((cursor, _digest(q.canonical_record()), stamp.received_time_ms, stream))
            seen.append((q.event_id, q.payload_hash, stamp.source_sequence, stamp.event_time_ms))
            audit.append((_cursor_audit(active, receipt), stamp.received_time_ms))
    _require(not rotation and active == token and (cursor, tip) == (seq, chain)
             and quotes == db.execute(
                 "SELECT seq,digest,at,source FROM quotes ORDER BY seq"
             ).fetchall()
             and seen == db.execute(
                 "SELECT id,payload,number,stamp FROM seen ORDER BY number"
             ).fetchall()
             and audit == db.execute(
                 "SELECT reason,at FROM audit WHERE reason LIKE ? ORDER BY seq",
                 ('["local-paper-delivery-v1",%',),
             ).fetchall(), "local receipt history mismatch")
    _require(verify_local_tip(db, source, token, ledger) == (seq, chain),
             "source changed during inspection")
    return seq, chain


def _mark_check(db, gate, marks, bound):
    data, _, _, _ = _initial(db)
    tip = _digest(["fixture-marks-v1", data["token"]])
    count = 0
    last = None
    unit = Fraction(gate.policy.book.quantum)
    for at, raw in db.execute(
        "SELECT at,reason FROM audit WHERE reason LIKE ? ORDER BY seq", ('["mark-v1",%',),
    ):
        row = json.loads(raw)
        tip = _digest([tip, at, mark_payload(row, bind_reasons=False)])
        count += 1
        last = Fraction(row[8]) * unit
    _require(tip == marks["tip"] and count == marks["count"]
             and _bound_marks(db, gate.policy.key) == bound and bound["count"] == count
             and db.execute("SELECT peak FROM control").fetchone()
             == (ceil(Fraction(marks["peak"]) / unit),)
             and (last is None or last == Fraction(marks["last"])), "local terminal marks")


def _facts_tip(book, facts):
    _require(len(facts) <= LIMIT and len({f.identity for f in facts}) == len(facts),
             "local terminal fact bound")
    tip = book.scope
    for seq, fact in enumerate(facts, 1):
        tip = _digest([tip, seq, _body(fact)])
    return tip


def _validate(db, gate, source, ledger, plan):
    _require(type(plan) is dict and set(plan) == {
        "version", "proof", "seq", "chain", "marks", "bound", "cycles",
        "archive", "ledger_tip", "fact_count", "at",
    } and plan["version"] == 1, "local terminal plan format")
    _uint("terminal time", plan["at"])
    _uint("terminal cycles", plan["cycles"], 1)
    _uint("terminal facts", plan["fact_count"])
    proof = Proof(*plan["proof"][:-1], Fraction(*plan["proof"][-1]))
    _require(_proof_body(proof) == plan["proof"] and proof.token == _active_token(db),
             "local terminal proof")
    closed = Lifecycle(gate, proof.token)._closed_cycle(db, proof)
    _require(_source_prefix(db, source, proof.token, ledger) == (plan["seq"], plan["chain"]),
             "local terminal receipt changed")
    _mark_check(db, gate, plan["marks"], plan["bound"])
    _require(Fraction(plan["marks"]["last"]) == proof.cash, "local terminal mark cash")
    data, _, _, _ = _initial(db)
    maximum = data.get("max_cycles", 1)
    if maximum > 1:
        _require(plan["archive"] is not None, "local terminal archive required")
        archive = _load(db, gate, plan["archive"])
        _require(archive.cash == proof.cash
                 and archive.cycles[-1].closed.proof == proof
                 and len(archive.cycles) == plan["cycles"] <= maximum,
                 "local terminal archive mismatch")
        facts = archive.facts
    else:
        _require(plan["archive"] is None and plan["cycles"] == 1,
                 "unexpected local terminal archive")
        facts = closed.facts
    _require(len(facts) == plan["fact_count"]
             and _facts_tip(gate.policy.book, facts) == plan["ledger_tip"],
             "local terminal facts mismatch")
    return TerminalPublication(
        proof, plan["ledger_tip"], plan["seq"], plan["chain"],
        plan["marks"]["tip"], plan["cycles"], plan["archive"],
        mode=source.journal.policy.evidence.kind.value,
    ), facts


def _prepared(db):
    exists = db.execute("SELECT 1 FROM sqlite_master WHERE name='local_terminal'").fetchone()
    audit = db.execute(
        "SELECT reason FROM audit WHERE reason LIKE ?", ('["local-terminal-prepared-v1",%',),
    ).fetchall()
    _require(bool(exists) == bool(audit) and len(audit) <= 1, "missing local terminal preparation")
    if not exists:
        return None
    row = db.execute("SELECT body,seal FROM local_terminal WHERE id=1").fetchone()
    _require(row is not None, "missing local terminal row")
    body, seal = row
    plan = json.loads(body)
    _require(canonical_json(plan) == body and seal == _digest(["local-terminal-plan-v1", body])
             and audit == [(canonical_json(["local-terminal-prepared-v1", seal]),)],
             "local terminal seal")
    return plan


def _committed(db, result):
    terminal = [
        "local-paper-terminal-v1", result.proof.token, result.proof.tip, result.ledger_tip,
        result.receipt_sequence, result.receipt_chain, result.marks_tip, str(result.proof.cash),
    ]
    if result.archive_tip is not None:
        terminal[0] = "local-paper-terminal-v2"
        terminal.extend([result.cycles, result.archive_tip])
    rows = db.execute(
        "SELECT reason FROM audit WHERE reason LIKE ?", ('["local-paper-terminal-v%',),
    ).fetchall()
    _require(not rows or rows == [(canonical_json(terminal),)], "local terminal audit mismatch")
    return bool(rows), canonical_json(terminal)


def _ledger_state(gate, ledger, result, facts):
    book = gate.policy.book
    original, tip = read_facts(ledger, book)
    if not original and facts:
        _require(tip == book.scope, "local opening ledger tip")
        return False
    _require(original == facts and tip == result.ledger_tip, "local terminal ledger mismatch")
    history = read(ledger, book, expected_tip=tip)
    if history.rows:
        row = history.rows[-1]
        _require(not history.blocked and not row.position and not row.margin
                 and row.cash == result.proof.cash, "local terminal cash mismatch")
    else:
        _require(not facts and result.proof.cash == Fraction(book.initial),
                 "local opening cash mismatch")
    return True


def prepare_terminal(life, source, ledger, proof, marks, bound, *, cycles, archive, now):
    """Durably record an already independently reconciled publication, once."""
    gate = life.gate
    with gate._transaction() as db:
        _require(_prepared(db) is None, "local terminal already prepared")
        closed = life._closed_cycle(db, proof)
        seq, chain = verify_local_tip(db, source, proof.token, ledger)
        facts = closed.facts if archive is None else _load(db, gate, archive).facts
        book = gate.policy.book
        original, opening = read_facts(ledger, book, expected_tip=book.scope)
        _require(not original and opening == book.scope, "local opening ledger changed")
        plan = dict(
            version=1, proof=_proof_body(proof), seq=seq, chain=chain, marks=marks, bound=bound,
            cycles=cycles, archive=archive, ledger_tip=_facts_tip(book, facts),
            fact_count=len(facts), at=now,
        )
        result, _ = _validate(db, gate, source, ledger, plan)
        _require(not _committed(db, result)[0], "local terminal already committed")
        body = canonical_json(plan)
        seal = _digest(["local-terminal-plan-v1", body])
        db.execute("CREATE TABLE local_terminal(id INTEGER PRIMARY KEY CHECK(id=1),"
                   "body TEXT NOT NULL,seal TEXT NOT NULL)")
        db.execute("INSERT INTO local_terminal VALUES(1,?,?)", (body, seal))
        gate._audit(db, canonical_json(["local-terminal-prepared-v1", seal]), now)
    return result


def publication_state(db, gate, source, ledger):
    plan = _prepared(db)
    if plan is None:
        return None, False, False
    result, facts = _validate(db, gate, source, ledger, plan)
    committed, _ = _committed(db, result)
    published = _ledger_state(gate, ledger, result, facts)
    _require(not committed or published, "committed local terminal ledger missing")
    return result, published, committed


def publish_prepared(gate, source, ledger):
    """Repair only the exact original prepared flat publication under a held lease."""
    with gate._transaction() as db:
        plan = _prepared(db)
        _require(plan is not None, "no independently prepared local terminal")
        result, facts = _validate(db, gate, source, ledger, plan)
        committed, _ = _committed(db, result)
        published = _ledger_state(gate, ledger, result, facts)
        if committed:
            _require(published, "committed local terminal ledger missing")
            return result
    if not published:
        append(ledger, gate.policy.book, facts, expected_tip=gate.policy.book.scope)
    with gate._transaction() as db:
        _require(_prepared(db) == plan, "local terminal preparation changed")
        verified, facts = _validate(db, gate, source, ledger, plan)
        _require(result == verified and _ledger_state(gate, ledger, result, facts),
                 "local terminal ledger not published")
        committed, body = _committed(db, result)
        if not committed:
            clock = db.execute("SELECT clock FROM control").fetchone()[0]
            gate._audit(db, body, max(clock, plan["at"]))
    return result
