"""Durable order evidence. Attempt counts are not enough to prove a dispatch."""

import json
import sqlite3

from grog.v2.lifecycle import Lifecycle, Proof
from grog.v2.risk import Request, Snapshot

_DISPATCH = ("reserved", "consumed", "simulated_attempt", "lost_reply")
_IDENTITY = (
    "attempts", "intents", "fills", "reports", "management", "quotes",
    "dispatch_audit", "outbox_token",
)


def _rows(db, name, sql):
    present = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone()
    if not present:
        return ()
    return tuple(db.execute(sql).fetchall())


def read_execution(path):
    """Read the committed order facts. Recovery may halt; it may not add one."""
    with sqlite3.connect(path) as db:
        outbox = _rows(
            db, "outbox", "SELECT token, reserved, notional, margin, state FROM outbox")
        clock, halted = db.execute("SELECT clock, halted FROM control WHERE id=1").fetchone()
        audit = _rows(db, "audit", "SELECT reason FROM audit ORDER BY seq")
        attempts = _rows(db, "attempts", "SELECT token, at FROM attempts ORDER BY token")
        intents = _rows(
            db, "intents", "SELECT token, request, snapshot, created FROM intents ORDER BY token")
        fills = _rows(db, "fills", "SELECT identity, body FROM fills ORDER BY seq")
        reports = _rows(db, "reports", "SELECT seq, body FROM reports ORDER BY seq")
        management = _rows(
            db, "management", "SELECT token, body, seal FROM management ORDER BY token")
        quotes = _rows(db, "quotes", "SELECT seq, digest, at FROM quotes ORDER BY seq")
    row = outbox[0] if outbox else None
    return {
        "attempts": attempts,
        "intents": intents,
        "fills": fills,
        "reports": reports,
        "management": management,
        "quotes": quotes,
        "dispatch_audit": tuple(reason[0] for reason in audit if reason[0] in _DISPATCH),
        "outbox_token": None if row is None else row[0],
        "reserved": None if row is None else row[1],
        "notional": None if row is None else row[2],
        "margin": None if row is None else row[3],
        "outbox_state": None if row is None else row[4],
        "clock": clock,
        "halted": halted,
    }


def report_actions(evidence):
    return tuple(json.loads(body)[3] for _seq, body in evidence["reports"])


def assert_no_new_dispatch(before, after):
    for key in _IDENTITY:
        if after[key] != before[key]:
            raise AssertionError(f"dispatch evidence changed: {key}")
    if len(before["intents"]) != 1 or not before["attempts"]:
        raise AssertionError("missing durable attempt")
    intent = before["intents"][0][0]
    attempts = {row[0] for row in before["attempts"]}
    if intent not in attempts or intent != after["outbox_token"]:
        raise AssertionError("attempt is not the intent")
    if not after["halted"]:
        raise AssertionError("halt cleared")


def reconcile_existing(gate, evidence):
    """Reconstruct the stored history. A mismatch stays unresolved and sends nothing."""
    token = evidence["intents"][0][0]
    life = Lifecycle(gate, token)
    try:
        view = life.view()
        proof = Proof(
            view.token, view.watermark, view.tip, view.phase, view.filled, view.position,
            view.stop, view.protected, view.cash)
        life.reconcile(proof)
    except ValueError as exc:
        return f"rejected:{exc}"
    return "reconciled"


def refuse_another_reserve(gate, evidence):
    """The halted store must reject the same order instead of writing another intent."""
    _token, request, snapshot, _created = evidence["intents"][0]
    try:
        gate.reserve(Request(**json.loads(request)), Snapshot(**json.loads(snapshot)),
                     evidence["clock"])
    except ValueError as exc:
        if str(exc) != "halted":
            raise
        return
    raise AssertionError("reserve dispatched after recovery")


def prove_contained_recovery(gate, before, now):
    """Recover twice, reconcile twice, then refuse a new reservation.

    Reconciliation may restore the reconstructed phase on the same outbox row.
    It must keep the same intent, reports and halt.
    """
    first = gate.recover(now)
    contained = read_execution(gate.path)
    assert_no_new_dispatch(before, contained)
    if contained["outbox_state"] != "UNKNOWN":
        raise AssertionError(contained["outbox_state"])
    second = gate.recover(contained["clock"])
    repeated = read_execution(gate.path)
    assert_no_new_dispatch(before, repeated)
    if (repeated["outbox_state"], repeated["reserved"], repeated["notional"],
            repeated["margin"]) != (
            "UNKNOWN", contained["reserved"], contained["notional"], contained["margin"]):
        raise AssertionError("repeated recovery changed the contained outbox")
    results = (reconcile_existing(gate, before), reconcile_existing(gate, before))
    after = read_execution(gate.path)
    assert_no_new_dispatch(before, after)
    refuse_another_reserve(gate, after)
    assert_no_new_dispatch(before, read_execution(gate.path))
    return first, second, results, after
