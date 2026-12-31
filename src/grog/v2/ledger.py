"""Small, bounded synthetic statement journals. Rebuild every projection from ordered facts."""

import json
import sqlite3
from collections.abc import Iterable
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from grog.domain.ids import canonical_json
from grog.v2.accounting import Book, Fact, Kind, Statement, project
from grog.v2.boundary import FxFix
from grog.v2.domain import _digest

APP = 0x47524C31
LIMIT = 4096


@dataclass(frozen=True, slots=True)
class History:
    rows: tuple[Statement, ...]
    tip: str
    blocked: bool


def _body(fact: Fact) -> str:
    return canonical_json(fact.record())


def _decode(body: str) -> Fact:
    if type(body) is not str or len(body) > 32768:
        raise ValueError("invalid fact bytes")
    try:
        data = json.loads(body)
        data["kind"] = Kind(data["kind"])
        data["fee"] = Decimal(data["fee"])
        if data["fx"] is not None:
            data["fx"]["rate"] = Decimal(data["fx"]["rate"])
            data["fx"] = FxFix(**data["fx"])
        event = Fact(**data)
    except (KeyError, TypeError, InvalidOperation, RecursionError, ValueError) as exc:
        raise ValueError("invalid persisted fact") from exc
    if _body(event) != body:
        raise ValueError("noncanonical fact")
    return event


def _initialize(db, scope):
    db.execute(f"PRAGMA application_id={APP}")
    db.execute("PRAGMA user_version=1")
    db.execute("CREATE TABLE head(id INTEGER PRIMARY KEY CHECK(id=1),scope,tip)")
    db.execute("INSERT INTO head VALUES(1,?,?)", (scope, scope))
    db.execute("CREATE TABLE facts(seq INTEGER PRIMARY KEY,body,chain)")


def _load(db, book, expected_tip):
    if db.execute("PRAGMA application_id").fetchone() != (APP,) or db.execute(
        "PRAGMA user_version"
    ).fetchone() != (1,):
        raise ValueError("unknown journal")
    scope = book.scope
    tip = scope
    known = {}
    blocked = False
    for seq, body, chain in db.execute("SELECT seq,body,chain FROM facts ORDER BY seq"):
        if blocked or seq != len(known) + 1 or seq > LIMIT + 1:
            raise ValueError("invalid history")
        f = _decode(body)
        tip = _digest([tip, seq, body])
        if f.scope != scope or chain != tip:
            raise ValueError("invalid chain")
        if f.identity in known:
            if known[f.identity] == f:
                raise ValueError("unexpected repeated row")
            blocked = True
        else:
            known[f.identity] = f
    if len(known) > LIMIT or db.execute("SELECT scope,tip FROM head WHERE id=1").fetchone() != (
        scope,
        tip,
    ):
        raise ValueError("scope or tip mismatch")
    if expected_tip is not None and tip != expected_tip:
        raise ValueError("unexpected history")
    return known, tip, blocked


def read_facts(path: Path, book: Book, *, expected_tip: str | None = None):
    """Return the ordered facts behind a verified statement. A blocked journal stays unusable."""
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db, db:
        db.execute("BEGIN")
        known, tip, blocked = _load(db, book, expected_tip)
    if blocked:
        raise ValueError("unresolved conflict")
    return tuple(known.values()), tip


def read(path: Path, book: Book, *, expected_tip: str | None = None) -> History:
    """Supply the independently retained tip to detect rollback of an entire database."""
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db, db:
        db.execute("BEGIN")
        known, tip, blocked = _load(db, book, expected_tip)
        return History(project(book, known.values()), tip, blocked)


def _insert(db, seq, tip, f):
    body = _body(f)
    after = _digest([tip, seq, body])
    db.execute("INSERT INTO facts VALUES(?,?,?)", (seq, body, after))
    db.execute("UPDATE head SET tip=? WHERE id=1", (after,))
    return after


def append(
    path: Path, book: Book, batch: Iterable[Fact], *, expected_tip: str | None = None
) -> History:
    """Append a bounded batch. A conflicting redelivery persists an incident and freezes writes."""
    if path.suffix != ".grogledger" or path.is_symlink() or type(book) is not Book:
        raise ValueError("dedicated synthetic ledger required")
    with closing(sqlite3.connect(path, isolation_level=None, timeout=0)) as db, db:
        if db.execute("PRAGMA journal_mode").fetchone() != ("delete",):
            raise ValueError("unexpected journal mode")
        db.execute("PRAGMA synchronous=FULL")
        if db.execute("PRAGMA synchronous").fetchone() != (2,):
            raise ValueError("durability unavailable")
        db.execute("BEGIN IMMEDIATE")
        scope = book.scope
        if (
            db.execute("PRAGMA application_id").fetchone() == (0,)
            and not db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
        ):
            _initialize(db, scope)
        known, tip, blocked = _load(db, book, expected_tip)
        if blocked:
            raise ValueError("unresolved conflict")
        count = 0
        for count, f in enumerate(batch, 1):
            if count > LIMIT or type(f) is not Fact or f.scope != scope:
                raise ValueError("invalid batch")
            prior = known.get(f.identity)
            if prior == f:
                continue
            if prior is not None:
                blocked = True
                tip = _insert(db, len(known) + 1, tip, f)
                break
            if len(known) >= LIMIT:
                raise ValueError("statement fixture limit")
            tip = _insert(db, len(known) + 1, tip, f)
            known[f.identity] = f
        if not count:
            raise ValueError("empty batch")
        rows = project(book, known.values())
    if blocked:
        raise ValueError("conflicting fact retained, valid prefix committed, writes frozen")
    return History(rows, tip, False)


def create_empty(path: Path,book:Book)->History:
    """Create a new synthetic account at the declared opening balance without fake trades."""
    if path.suffix!=".grogledger" or type(book) is not Book:
        raise ValueError("dedicated synthetic ledger required")
    with path.open("xb"):
        pass
    with closing(sqlite3.connect(path,isolation_level=None)) as db,db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        _initialize(db,book.scope)
    return read(path,book,expected_tip=book.scope)
