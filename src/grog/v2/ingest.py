"""Single-writer synthetic quote segments. No network, strategy or execution path."""

import json
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from itertools import zip_longest
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
from typing import BinaryIO

from grog.domain.ids import canonical_json
from grog.v2.boundary import Manifest, decode_quote
from grog.v2.domain import ArrivalCursor, QuoteEvent, _digest

HOUR = 3600000
MAX_LINE = 262144
APP_ID = 0x47524732


@dataclass
class _State:
    cursor: int = 0
    receipt: int = -1
    source: int | None = None
    time: int = -1
    blocked: bool = False
    bar: list[int] | None = None
    chain: str = "0" * 64


def _load(db):
    if db.execute("PRAGMA application_id").fetchone() != (APP_ID,) or db.execute(
        "PRAGMA user_version"
    ).fetchone() != (1,):
        raise ValueError("unrecognized store")
    row = db.execute("SELECT policy,state,digest FROM checkpoint WHERE id=1").fetchone()
    if not row:
        raise ValueError("missing checkpoint")
    policy, data, digest = row
    state = _State(**json.loads(data))
    tail = db.execute("SELECT seq,chain FROM deliveries ORDER BY seq DESC LIMIT 1").fetchone()
    if digest != _digest([policy, data]) or tail != (state.cursor, state.chain):
        raise ValueError("checkpoint mismatch")
    return policy, state


def snapshot(path: Path) -> dict:
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db, db:
        db.execute("BEGIN")
        return asdict(_load(db)[1])


def _open(db, policy):
    if (
        db.execute("PRAGMA application_id").fetchone() == (0,)
        and not db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
    ):
        db.execute(f"PRAGMA application_id={APP_ID}")
        db.execute("PRAGMA user_version=1")
        db.execute("CREATE TABLE checkpoint(id INTEGER PRIMARY KEY,policy,state,digest)")
        db.execute("CREATE TABLE segments(hash TEXT PRIMARY KEY,first_seq,last_seq)")
        db.execute(
            "CREATE TABLE deliveries(seq INTEGER PRIMARY KEY,"
            "event_id,payload,record,raw,status,chain)"
        )
        db.execute("CREATE INDEX by_identity ON deliveries(event_id,seq)")
        db.execute(
            "CREATE TABLE bars(start INTEGER PRIMARY KEY,end,available,seq,open,high,low,close,n)"
        )
        return _State()
    pinned, state = _load(db)
    if policy != pinned:
        raise ValueError("changed stream policy")
    return state


def _project(db, state, m, q):
    """A later contiguous event is the synthetic watermark. Never flush at EOF."""
    s = q.stamp
    session = m.contract.sessions[m.contract.session_index(s.event_time_ms)]
    start = session.start + (s.event_time_ms - session.start) // HOUR * HOUR
    bar = state.bar
    if bar and start != bar[0]:
        db.execute(
            "INSERT INTO bars VALUES(?,?,?,?,?,?,?,?,?)",
            (bar[0], bar[0] + HOUR, s.received_time_ms, s.arrival_sequence, *bar[1:]),
        )
        state.bar = None
    if state.source is None and s.event_time_ms != start:
        return
    if state.time >= 0 and state.time < session.start and s.event_time_ms != start:
        return
    if state.bar is None and session.start <= state.time and start <= state.time:
        return
    if start + HOUR > session.end:
        return
    price = q.bid_ticks
    if state.bar is None:
        state.bar = [start, price, price, price, price, 1]
    else:
        bar = state.bar
        bar[2] = max(price, bar[2])
        bar[3] = min(price, bar[3])
        bar[4] = price
        bar[5] += 1


def _classify(db, state, m, q):
    s = q.stamp
    prior = db.execute(
        "SELECT payload FROM deliveries WHERE event_id=? ORDER BY seq LIMIT 1", (q.event_id,)
    ).fetchone()
    if prior and prior[0] != q.payload_hash:
        return "conflict"
    if state.blocked:
        return "blocked"
    if s.received_time_ms < state.receipt:
        return "receipt regression"
    try:
        m.check(q)
    except ValueError as exc:
        return str(exc)
    if prior:
        return "duplicate"
    if state.source is not None and s.source_sequence != state.source + 1:
        return "sequence gap" if s.source_sequence > state.source else "sequence regression"
    if s.event_time_ms < state.time:
        return "event regression"
    if state.time >= 0:
        first = m.contract.session_index(state.time)
        last = m.contract.session_index(s.event_time_ms)
        if first < 0 or last < first:
            raise ValueError("unmapped checkpoint")
        for index in range(first, last + 1):
            session = m.contract.sessions[index]
            # No heartbeat evidence exists for an entire silent scheduled bucket.
            if session.end <= state.time or session.start >= s.event_time_ms:
                continue
            first_unseen = max(0, (state.time - session.start) // HOUR + 1)
            if session.start + (first_unseen + 1) * HOUR <= min(session.end, s.event_time_ms):
                return "missing scheduled hour"
    _project(db, state, m, q)
    state.source = s.source_sequence
    state.time = s.event_time_ms
    return "accepted"


def _append(
    db: sqlite3.Connection, state: _State, m: Manifest, q: QuoteEvent, record: str, raw: bytes
):
    state.cursor = ArrivalCursor(state.cursor).advance(q.stamp).last_sequence
    status = _classify(db, state, m, q)
    if status not in ("accepted", "duplicate"):
        state.blocked = True
        state.bar = None
    state.receipt = q.stamp.received_time_ms
    state.chain = _digest([state.chain, record, status])
    db.execute(
        "INSERT INTO deliveries VALUES(?,?,?,?,?,?,?)",
        (state.cursor, q.event_id, q.payload_hash, record, raw, status, state.chain),
    )


def _decode(line):
    try:
        record, hex_raw, payload = json.loads(line)
        if canonical_json([record, hex_raw, payload]).encode() + b"\n" != line:
            raise ValueError("noncanonical frame")
        raw = bytes.fromhex(hex_raw)
        if raw.hex() != hex_raw:
            raise ValueError("noncanonical raw bytes")
        return decode_quote(record, raw, payload), record, raw
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError("invalid segment frame") from exc


def ingest(path: Path, manifest: Manifest, source: BinaryIO) -> dict:
    """Commit one digest-pinned JSONL segment atomically, including all quarantines."""
    if path.suffix != ".grog2" or path.is_symlink() or type(manifest) is not Manifest:
        raise ValueError("dedicated synthetic store required")
    policy = replace(manifest, input_sha256="0" * 64).fingerprint
    with closing(sqlite3.connect(path, isolation_level=None, timeout=0)) as db, db:
        if db.execute("PRAGMA journal_mode").fetchone() != ("delete",):
            raise ValueError("unexpected journal mode")
        db.execute("PRAGMA synchronous=FULL")
        if db.execute("PRAGMA synchronous").fetchone() != (2,):
            raise ValueError("durability unavailable")
        db.execute("BEGIN IMMEDIATE")
        state = _open(db, policy)
        seen = db.execute(
            "SELECT 1 FROM segments WHERE hash=?", (manifest.input_sha256,)
        ).fetchone()
        digest = sha256()
        first = state.cursor + 1
        for line in iter(lambda: source.readline(MAX_LINE + 1), b""):
            if type(line) is not bytes or len(line) > MAX_LINE:
                raise ValueError("invalid frame size")
            digest.update(line)
            if not seen:
                _append(db, state, manifest, *_decode(line))
        if digest.hexdigest() != manifest.input_sha256:
            raise ValueError("segment digest mismatch")
        if not seen:
            if state.cursor < first:
                raise ValueError("empty segment")
            db.execute(
                "INSERT INTO segments VALUES(?,?,?)", (manifest.input_sha256, first, state.cursor)
            )
            data = canonical_json(asdict(state))
            db.execute(
                "INSERT OR REPLACE INTO checkpoint VALUES(1,?,?,?)",
                (policy, data, _digest([policy, data])),
            )
        return asdict(state)


def verify(path: Path, manifests: Iterable[Manifest]) -> dict:
    """Rebuild on disposable disk from stored frames and independently supplied segment pins."""
    return _verify(path, manifests, max_bars=None)[0]


def verify_bars(path: Path, manifests: Iterable[Manifest], *, max_bars: int) -> tuple[dict, tuple]:
    """Return checkpoint and bounded bar rows from the same verified read transaction.

    Nothing is returned until all deliveries, segment seals, state and bars match
    the independent replay. The caller never reads an unchecked later projection.
    """
    if type(max_bars) is not int or max_bars < 1:
        raise ValueError("positive projection bound required")
    return _verify(path, manifests, max_bars=max_bars)


@contextmanager
def open_verified_replay(
    path: Path, manifests: Iterable[Manifest], *, max_bars: int, max_bytes: int,
    on_duplicate=None,
) -> Iterator[tuple[dict, tuple, Iterator[QuoteEvent]]]:
    """Yield the verified checkpoint, bars and a single-pass accepted quote stream.

    Private disk spool is bounded and unavailable until the entire read snapshot
    passes reconstruction. Duplicates never become new market observations. No
    subsequent SELECT from the original store or partially verified prefix.
    Consume the stream inside this context; it is closed on exit.
    """
    if type(max_bars) is not int or max_bars < 1:
        raise ValueError("positive projection bound required")
    if type(max_bytes) is not int or max_bytes < 1:
        raise ValueError("positive replay byte bound required")
    with TemporaryFile(mode="w+b") as spool:
        state, rows = _verify(path, manifests, max_bars=max_bars,
                              replay_spool=spool, max_bytes=max_bytes,
                              include_duplicates=on_duplicate is not None)
        if state["blocked"]:
            raise ValueError("blocked B1 replay")
        spool.seek(0)

        def observations():
            while line := spool.readline(MAX_LINE + 1):
                if line.startswith(b"D"):
                    on_duplicate(_decode(b"[" + line[1:])[0])
                else:
                    yield _decode(line)[0]

        quotes = observations()
        try:
            yield state, rows, quotes
        finally:
            quotes.close()


def _verify(path, manifests, *, max_bars, replay_spool=None, max_bytes=None,
            include_duplicates=False):
    bars = []
    replay_bytes = 0
    with (
        closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db,
        db,
        TemporaryDirectory() as directory,
    ):
        db.execute("BEGIN")
        policy, final = _load(db)
        target = Path(directory) / "rebuild.grog2"
        segments = db.execute("SELECT hash,first_seq,last_seq FROM segments ORDER BY first_seq")
        cursor = 0
        for segment, pin in zip_longest(segments, manifests):
            if (
                not segment
                or type(pin) is not Manifest
                or pin.input_sha256 != segment[0]
                or segment[1] != cursor + 1
                or segment[2] < segment[1]
            ):
                raise ValueError("segment history mismatch")
            with (Path(directory) / "segment").open("w+b") as frames:
                for record, raw, payload in db.execute(
                    "SELECT record,raw,payload FROM deliveries "
                    "WHERE seq BETWEEN ? AND ? ORDER BY seq",
                    segment[1:],
                ):
                    if type(raw) is not bytes:
                        raise ValueError("invalid stored bytes")
                    frames.write(canonical_json([record, raw.hex(), payload]).encode() + b"\n")
                frames.seek(0)
                cursor = ingest(target, pin, frames)["cursor"]
                if cursor != segment[2]:
                    raise ValueError("segment range mismatch")
        if not cursor or cursor != final.cursor:
            raise ValueError("incomplete segment history")
        with closing(sqlite3.connect(target)) as replay:
            if _load(replay) != (policy, final):
                raise ValueError("checkpoint divergence")
            for table in ("deliveries", "bars"):
                query = f"SELECT * FROM {table} ORDER BY 1"
                for actual, expected in zip_longest(db.execute(query), replay.execute(query)):
                    if actual != expected:
                        raise ValueError(f"{table} divergence")
                    if (table == "deliveries" and replay_spool is not None
                            and (actual[5] == "accepted" or
                                 (include_duplicates and actual[5] == "duplicate"))):
                        _, _, payload, record, raw, _, _ = actual
                        line = canonical_json([record, raw.hex(), payload]).encode() + b"\n"
                        replay_bytes += len(line)
                        if replay_bytes > max_bytes:
                            raise ValueError("verified replay exceeds byte bound")
                        # Replace the opening array byte to keep the spool byte cap exact.
                        replay_spool.write(line if actual[5] == "accepted" else b"D" + line[1:])
                    if table == "bars" and max_bars is not None:
                        if len(bars) >= max_bars:
                            raise ValueError("verified bar projection exceeds bound")
                        bars.append(actual)
        return asdict(final), tuple(bars)
