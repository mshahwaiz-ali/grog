"""One scripted offline session. No credentials, plugins, external inputs or order adapters."""

import argparse
import fcntl
import os
import sqlite3
import sys
from contextlib import closing, contextmanager
from dataclasses import asdict
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from grog.domain.ids import canonical_json
from grog.v2.accounting import Book
from grog.v2.boundary import Contract, Manifest, Session, decode_quote
from grog.v2.domain import (
    EventStamp,
    InstrumentGrid,
    InstrumentIdentity,
    QuoteEvent,
    SourceStream,
    StreamRole,
    _digest,
)
from grog.v2.ingest import ingest, verify
from grog.v2.ledger import create_empty
from grog.v2.lifecycle import Action, Lifecycle, Proof, Report
from grog.v2.risk import Gate, Policy, Request, Snapshot, reconcile

SCENARIOS = ("gap", "trail")
STREAM = SourceStream("script", "offline-v1", StreamRole.SYNTHETIC)
GRID = InstrumentGrid(
    InstrumentIdentity("SIM", "GOLD", "FIXTURE-01", "fixture", "local"),
    "v1",
    "USD",
    Decimal(".01"),
    Decimal(1),
    100000,
)
CONTRACT = Contract(
    GRID,
    "SIM-ONLY",
    "USD",
    "USD",
    Decimal(10),
    1,
    100,
    1,
    100000,
    0,
    90000,
    0,
    "aggregate-half-up-v1",
    "zero-v1",
    "fixed-v1",
    "variation-v1",
    "fixture",
    "bracket",
    "UTC-1",
    (Session(0, 80000),),
)
BOOK = Book(CONTRACT, "session-v1", Decimal(100000), Decimal(".01"), Decimal(25), 10)
POLICY = Policy(BOOK, 10, 10, 400, 1000, 10)
ORDER = Request(
    "scripted-1",
    "OFFLINE",
    CONTRACT.account,
    GRID.identity.contract_id,
    "BUY",
    2,
    10100,
    10000,
    1030,
)
START = 10000000


def _check(condition, reason):
    if not condition:
        raise ValueError(reason)


@contextmanager
def lease(path: Path):
    """Single writer for this offline run. No reuse of an existing run for new orders."""
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def _ticks(scenario):
    _check(scenario in SCENARIOS, "unknown fixture")
    yield 997, 10099, 10100, 2
    yield 1002, 10099, 10100, 1
    yield 1003, 10099, 10100, 1
    if scenario == "trail":
        yield 1004, 10500, 10501, 2
        yield 1007, 10400, 10401, 2
    else:
        yield 1007, 9000, 9001, 2


def _frames(scenario):
    for n, (at, bid, ask, size) in enumerate(_ticks(scenario), 1):
        raw = canonical_json([n, at, bid, ask, size]).encode()
        stamp = EventStamp(STREAM, str(n), at, at, n, sha256(raw).hexdigest(), n, at)
        q = QuoteEvent(stamp, GRID, bid, ask, size, size)
        record = q.canonical_record()
        frame = (canonical_json([record, raw.hex(), q.payload_hash]) + "\n").encode()
        pin = Manifest(STREAM, CONTRACT, "session-v1", 10, sha256(frame).hexdigest())
        yield pin, decode_quote(record, raw, q.payload_hash), frame


def release_identity():
    """Local source and runtime identity, not an external attestation."""
    directory = Path(__file__).resolve().parent
    source = {f.name: sha256(f.read_bytes()).hexdigest() for f in sorted(directory.glob("*.py"))}
    source["domain/ids.py"] = sha256((directory.parent / "domain/ids.py").read_bytes()).hexdigest()
    lock = directory.parents[2] / "uv.lock"
    return dict(source=source, python=sys.version.split()[0], sqlite=sqlite3.sqlite_version,
                lock=sha256(lock.read_bytes()).hexdigest())


def _release(scenario):
    return (
        canonical_json(
            dict(
                schema=1,
                mode="OFFLINE",
                scenario=scenario,
                policy=POLICY.key,
                **release_identity(),
                inputs=[p.fingerprint for p, _, _ in _frames(scenario)],
            )
        )
        + "\n"
    )


def _check_release(path, scenario):
    manifest = path / "manifest.json"
    _check(
        not manifest.is_symlink() and manifest.read_text() == _release(scenario), "release drift"
    )


def _evidence(path, pin, q, *, preflight=True):
    if preflight:
        market = verify(path / "market.grog2", iter([pin]))
        _check(not market["blocked"] and market["cursor"] == 1, "trigger history")
    snapshot = Snapshot(
        BOOK.scope,
        1,
        995,
        q.stamp.event_time_ms,
        True,
        True,
        True,
        True,
        False,
        False,
        START,
        START,
        START,
        START,
        0,
        0,
        START,
        q.ask_size_steps,
        q.bid_ticks,
        q.ask_ticks,
    )
    return reconcile(
        POLICY, ORDER, snapshot, pin, q, path / "opening.grogledger", BOOK.scope, 1000, opening=True
    )


def _independent(token, scenario):
    """Expected wire history and signed cash-flow oracle, independent of OMS projection."""
    quotes = [q for _, q, _ in _frames(scenario)]
    rows = []
    tip = token
    seq = 0

    def observe(at, kind, deal=None, stop=None, protected=0):
        nonlocal seq, tip
        seq += 1
        body = canonical_json([token, seq, at, kind, deal, stop, protected])
        tip = _digest([tip, body])

    observe(1001, "ACK")
    gross = fees = position = 0
    for i, steps in enumerate((1, 1, -2), 1):
        if i == 3 and scenario == "trail":
            observe(1005, "REPLACE_REQUEST", stop=10400)
            observe(1006, "REPLACED", stop=10400, protected=2)
        quote = quotes[i if i < 3 else -1]
        at = quote.stamp.received_time_ms
        ticks = quote.ask_ticks if steps > 0 else quote.bid_ticks
        fee = abs(steps) * 200
        fees += fee
        position += steps
        if steps < 0:
            gross += (ticks - 10100) * 10 * (-steps)
        deal = dict(
            scope=BOOK.scope,
            identity="sim-" + _digest(quote.canonical_record()),
            at=at,
            kind="FILL",
            steps=steps,
            ticks=ticks,
            fee=str(fee // 100),
            fx=None,
            link=None,
        )
        observe(at, "ENTRY" if steps > 0 else "STOP", deal, 10000 if position else None, position)
        rows.append(
            dict(
                at=at,
                steps=steps,
                ticks=ticks,
                position=position,
                cash_cents=START + gross - fees,
                protected=position,
                tip=tip,
            )
        )
    return (
        Proof(token, seq, tip, "FILLED", 2, 0, None, 0, (START + gross - fees) // 100),
        rows,
        gross,
        fees,
    )


def _match(view, row):
    _check(
        (view.tip, view.position, view.protected, view.cash * 100)
        == (row["tip"], row["position"], row["protected"], row["cash_cents"]),
        "statement divergence",
    )


def _gate(path):
    _check(not path.is_symlink(), "unsafe directory")
    gate = Gate(path / "orders.grogrisk", POLICY)
    _check(gate.path.is_file() and not gate.path.is_symlink(), "missing order store")
    return gate


def status(path: Path):
    """Read only. Do not use an observed status to rearm or authorize a send."""
    gate = _gate(path)
    with closing(sqlite3.connect(gate.path.resolve().as_uri() + "?mode=ro", uri=True)) as db, db:
        db.execute("BEGIN")
        _check(
            db.execute("PRAGMA application_id").fetchone() == (1196577585,)
            and db.execute("PRAGMA user_version").fetchone() == (1,),
            "schema",
        )
        control = db.execute("SELECT policy,halted FROM control WHERE id=1").fetchone()
        _check(control is not None, "missing control")
        key, halted = control
        _check(key == POLICY.key, "policy")
        state, reserved = db.execute("SELECT state,reserved FROM outbox").fetchone() or ("EMPTY", 0)
        if state == "SEND_PENDING":
            state, halted = "UNKNOWN", 1
        projection = dict(position=None, protected=None, tip=None, cash_cents=None)
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='reports'").fetchone():
            item = db.execute("SELECT token FROM outbox").fetchone()
            _check(item is not None, "missing outbox")
            token = item[0]
            life = Lifecycle(gate, token)
            try:
                v = life.inspect(db)
                _check((v.cash * 100).denominator == 1, "fractional cents")
                projection = dict(
                    position=v.position,
                    protected=v.protected,
                    tip=v.tip,
                    cash_cents=int(v.cash * 100),
                )
            except (ValueError, sqlite3.Error):
                state = "UNKNOWN"
                projection["integrity_error"] = True
        return dict(
            **projection,
            mode="OFFLINE",
            state=state,
            halted=bool(halted),
            reserved_cents=reserved,
            attempts=db.execute("SELECT count(*) FROM attempts").fetchone()[0],
            audit=[list(r) for r in db.execute("SELECT at,reason FROM audit ORDER BY seq")],
        )


def halt(path: Path):
    # Deliberately independent of the controller lease. SQLite serializes the veto.
    _gate(path).halt("operator halt", 1010)
    return status(path)


def _validate_market(path, scenario):
    pins = [pin for pin, _, _ in _frames(scenario)]
    checkpoint = verify(path / "market.grog2", iter(pins))
    _check(not checkpoint["blocked"] and checkpoint["cursor"] == len(pins), "market divergence")
    return checkpoint["chain"]


def recover(path: Path):
    """Never restart the script or resend. Only a complete pinned fixture can reconcile."""
    with lease(path):
        gate = _gate(path)
        gate.recover(1010)
        for name in ("scenario", "market.grog2", "opening.grogledger"):
            _check(not (path / name).is_symlink(), "unsafe recovery input")
        scenario = (path / "scenario").read_text()
        _check_release(path, scenario)
        _validate_market(path, scenario)
        pin, q, _ = next(_frames(scenario))
        s = _evidence(path, pin, q, preflight=False)
        token = _digest(
            [POLICY.key, canonical_json(asdict(ORDER)), canonical_json(asdict(s)), 1000]
        )
        expected, _, _, _ = _independent(token, scenario)
        life = Lifecycle(gate, token)
        life.reconcile(expected)
        return status(path)


def preflight(path: Path, scenario: str):
    """Inspect a proposed new synthetic run; never reserve space or create a store."""
    _check(scenario in SCENARIOS, "unknown fixture")
    if path.exists() or path.is_symlink():
        raise FileExistsError(path)
    parent = path.parent
    _check(parent.is_dir() and not parent.is_symlink(), "unsafe run parent")
    _check(os.access(parent, os.W_OK | os.X_OK), "run parent not writable")
    space = os.statvfs(parent)
    available = space.f_bavail * space.f_frsize
    _check(available > 0 and space.f_favail > 0, "storage exhausted")
    manifest = _release(scenario)
    return dict(
        schema="offline-preflight-v1",
        mode="OFFLINE",
        scenario=scenario,
        account=CONTRACT.account,
        instrument=GRID.identity.contract_id,
        policy=POLICY.key,
        manifest_sha256=sha256(manifest.encode()).hexdigest(),
        available_bytes=available,
        available_inodes=space.f_favail,
        quota_verified=False,
        entry_enabled=False,
    )


def _checked_store(path, token, snapshot, proof):
    """Reconstruct a closed fixture from a read-only risk-store transaction."""
    _check(path.is_file() and not path.is_symlink(), "missing or unsafe risk store")
    gate = Gate(path, POLICY)
    marker = gate._quarantine_path()
    _check(not marker.exists() and not marker.is_symlink(), "session quarantine")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db, db:
        db.execute("BEGIN")
        _check(
            db.execute("PRAGMA application_id").fetchone() == (1196577585,)
            and db.execute("PRAGMA user_version").fetchone() == (1,)
            and db.execute("PRAGMA journal_mode").fetchone() == ("delete",),
            "schema or journal",
        )
        _check(
            db.execute("SELECT policy,halted FROM control WHERE id=1").fetchone()
            == (POLICY.key, 1)
            and db.execute("SELECT count(*) FROM attempts").fetchone() == (1,),
            "closed session controls",
        )
        closed = Lifecycle(gate, token)._closed_cycle(db, proof)
        _check(
            closed.halted and closed.request == ORDER and closed.snapshot == snapshot
            and closed.attempted_at == 1000,
            "closed session binding",
        )


def export_statement(path: Path):
    """Export checked synthetic cash from original stores, never from report.json."""
    _check(path.is_dir() and not path.is_symlink(), "unsafe directory")
    with lease(path):
        for name in ("scenario", "market.grog2", "opening.grogledger"):
            _check(not (path / name).is_symlink(), "unsafe export input")
        scenario = (path / "scenario").read_text()
        _check_release(path, scenario)
        chain = _validate_market(path, scenario)
        pin, quote, _ = next(_frames(scenario))
        snapshot = _evidence(path, pin, quote, preflight=False)
        token = _digest(
            [POLICY.key, canonical_json(asdict(ORDER)), canonical_json(asdict(snapshot)), 1000]
        )
        proof, rows, gross, fees = _independent(token, scenario)
        for name in ("orders.grogrisk", "restore.grogrisk"):
            _checked_store(path / name, token, snapshot, proof)
        return dict(
            schema="checked-offline-statement-v1",
            mode="OFFLINE",
            scenario=scenario,
            account=CONTRACT.account,
            instrument=GRID.identity.contract_id,
            manifest_sha256=sha256(_release(scenario).encode()).hexdigest(),
            policy=POLICY.key,
            token=token,
            market_chain=chain,
            tip=proof.tip,
            gross_cents=gross,
            fees_cents=fees,
            net_cents=gross - fees,
            cash_cents=rows[-1]["cash_cents"],
            position=0,
            attempts=1,
            reserved_cents=0,
            halted=True,
            restored=True,
            statement=rows,
            qualified=False,
            entry_enabled=False,
        )


def run(path: Path, scenario: str):
    preflight(path, scenario)
    path.mkdir(mode=0o700)
    with lease(path):
        (path / "scenario").write_text(scenario)
        (path / "manifest.json").write_text(_release(scenario))
        gate = Gate.create(path / "orders.grogrisk", POLICY)
        try:
            result = _execute(path, gate, scenario)
            with (path / "report.json").open("x") as out:
                out.write(canonical_json(result) + "\n")
                out.flush()
                os.fsync(out.fileno())
            return result
        except BaseException:
            gate.halt("interrupted session", 1010)
            raise


def _execute(path, gate, scenario):
    create_empty(path / "opening.grogledger", BOOK)
    market = path / "market.grog2"
    frames = _frames(scenario)
    pin, trigger, frame = next(frames)
    _check(not ingest(market, pin, BytesIO(frame))["blocked"], "trigger blocked")
    token = gate.reserve(ORDER, _evidence(path, pin, trigger), 1000)
    _check(gate.status().reserved == 3000, "unexpected reservation")
    _check_release(path, scenario)
    gate.dispatch(token, ORDER, _evidence(path, pin, trigger), 1000)
    life = Lifecycle(gate, token)
    life.apply(Report(token, 1, 1001, Action.ACK))
    fills = []
    for pin, q, frame in frames:
        checkpoint = ingest(market, pin, BytesIO(frame))
        _check(not checkpoint["blocked"], "market blocked")
        v = life.quote(pin, q)
        if q.stamp.event_time_ms == 1004:
            _check(v.position == 2 and v.protected == 2, "missing protection")
            life.apply(Report(token, 4, 1005, Action.REPLACE_REQUEST, stop=10400))
            life.apply(Report(token, 5, 1006, Action.REPLACED, stop=10400, protected=2))
        else:
            fills.append(v)
            if len(fills) == 2 and scenario == "gap":
                gate.halt("fixture operator halt", 1004)
    gate.halt("session closed", 1008)
    _check_release(path, scenario)
    chain = _validate_market(path, scenario)
    proof, rows, gross, fees = _independent(token, scenario)
    for view, row in zip(fills, rows, strict=True):
        _match(view, row)
    final = life.reconcile(proof)
    _check(not final.unknown and not final.pending and not final.breach, "unresolved session")
    restored = life.backup(path / "restore.grogrisk", proof.tip, 1009)
    _check(restored.view().unknown and restored.gate.status().halted, "restore not disarmed")
    _check(restored.reconcile(proof) == final, "restore divergence")
    for g in (gate, restored.gate):
        st = g.status()
        _check(st.halted and st.attempts == 1 and st.reserved == 0, "unsafe final state")
    return dict(
        mode="OFFLINE",
        scenario=scenario,
        token=token,
        market_chain=chain,
        policy=POLICY.key,
        entry_tip=fills[1].tip,
        tip=proof.tip,
        gross_cents=gross,
        fees_cents=fees,
        net_cents=gross - fees,
        cash_cents=rows[-1]["cash_cents"],
        position=final.position,
        attempts=st.attempts,
        halted=st.halted,
        reserved_cents=st.reserved,
        restored=True,
        statement=rows,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for action in ("run", "status", "halt", "recover", "preflight", "export"):
        sub = commands.add_parser(action, allow_abbrev=False)
        sub.add_argument("path", type=Path)
        if action in ("run", "preflight"):
            sub.add_argument("--scenario", required=True, choices=SCENARIOS)
    args = parser.parse_args()
    try:
        if args.command in ("run", "preflight"):
            result = {"run": run, "preflight": preflight}[args.command](args.path, args.scenario)
        else:
            actions = {"status": status, "halt": halt, "recover": recover,
                       "export": export_statement}
            result = actions[args.command](args.path)
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(f"Offline operation blocked: {exc}", file=sys.stderr)
        return 1
    print(canonical_json(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
