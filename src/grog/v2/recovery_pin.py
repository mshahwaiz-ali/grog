"""Streaming whole-store evidence for offline research backups. Retain tip separately."""

import sqlite3
from contextlib import closing

from grog.v2.domain import _digest
from grog.v2.execution_profile import read_profile
from grog.v2.risk import _require

# Fixed identifiers and stable primary-key order. No file-page or WAL dependencies.
_TABLES = (
    "control", "intents", "outbox", "fills", "attempts", "audit", "execution_profile",
    "quotes", "seen", "reports", "uncertainty", "management", "cycle_archive",
    "cycle_head", "cycle_bindings",
)


def _checkpoint(life, db):
    _require(db.execute("PRAGMA application_id").fetchone() == (1196577585,)
             and db.execute("PRAGMA user_version").fetchone() == (1,), "risk schema")
    _require(db.execute("SELECT policy FROM control").fetchall() == [(life.gate.policy.key,)],
             "checkpoint policy")
    profile = read_profile(db)
    view = life.inspect(db)
    tip = _digest(["recovery-v1", life.token, view.tip, profile.key if profile else None])
    return _store_digest(db, tip)


def idle_pin(db, policy_key):
    """Bind an unused gate without inventing a lifecycle token."""
    _require(not db.execute("SELECT 1 FROM intents").fetchone()
             and not db.execute("SELECT 1 FROM outbox").fetchone()
             and db.execute("SELECT policy,halted FROM control").fetchall() == [(policy_key, 0)],
             "idle gate")
    return _store_digest(db, _digest(["idle-recovery-v1", policy_key]))


def _store_digest(db, tip):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    _require(tables.issubset(_TABLES), "unrecognized risk table")
    for table in _TABLES:
        tip = _digest([tip, table, table in tables])
        if table in tables:
            for row in db.execute(f"SELECT * FROM {table} ORDER BY 1"):
                tip = _digest([tip, row])
    return tip


def recovery_pin(life):
    """Read one consistent SQLite snapshot, including marks with no report event."""
    with closing(sqlite3.connect(life.gate.path.resolve().as_uri() + "?mode=ro",
                                 uri=True)) as db, db:
        db.execute("BEGIN")
        return _checkpoint(life, db)
