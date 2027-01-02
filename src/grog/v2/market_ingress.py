"""M1: bounded observation custody, separate from synthetic research and execution."""

import json
import os
import re
import sqlite3
from collections.abc import Callable
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path

from grog.domain.clock import Clock
from grog.domain.ids import canonical_json
from grog.v2.boundary import decode_quote
from grog.v2.domain import (
    ArrivalCursor,
    InstrumentGrid,
    QuoteEvent,
    SourceStream,
    StreamRole,
    _digest,
    _uint,
)

APP_ID = 0x47524D31
GENESIS = "0" * 64
MAX_RAW = 16384
MAX_DELIVERIES = 4096
MAX_READ = 128
MODEL_SOURCE_ID = "indicative-model"
MODEL_GRID_VERSION = "indicative-model-v1"


class EvidenceClass(StrEnum):
    LOCAL_TEST = "LOCAL_TEST"
    INDICATIVE_MODEL = "INDICATIVE_MODEL"
    AUTHORIZED_MARKET_DATA = "AUTHORIZED_MARKET_DATA"


class DeliveryMode(StrEnum):
    CURRENT = "CURRENT"
    CATCHUP = "CATCHUP"


def _sha(value: str) -> None:
    if type(value) is not str or not re.fullmatch("[0-9a-f]{64}", value):
        raise ValueError("invalid evidence digest")


@dataclass(frozen=True, slots=True)
class Evidence:
    """Evidence references, not proof of rights or a source connection capability."""

    kind: EvidenceClass
    provenance_sha256: str
    permission_sha256: str

    def __post_init__(self) -> None:
        if not isinstance(self.kind, EvidenceClass):
            raise ValueError("invalid evidence class")
        _sha(self.provenance_sha256)
        _sha(self.permission_sha256)


@dataclass(frozen=True, slots=True)
class MarketPolicy:
    stream: SourceStream
    grid: InstrumentGrid
    evidence: Evidence
    first_source_sequence: int
    max_age_ms: int
    max_silence_ms: int
    max_deliveries: int

    def __post_init__(self) -> None:
        if not isinstance(self.stream, SourceStream) or not isinstance(self.grid, InstrumentGrid):
            raise ValueError("invalid source identity")
        if not isinstance(self.evidence, Evidence):
            raise ValueError("invalid evidence envelope")
        # M4 qualified external admission remains disabled. Modeled replay
        # has a separate role/namespace and requires the original model on open.
        if self.evidence.kind is EvidenceClass.AUTHORIZED_MARKET_DATA:
            raise ValueError("external observation admission is not enabled")
        model_namespace = (
            self.stream.role is StreamRole.MODELED
            or self.stream.source_id == MODEL_SOURCE_ID
            or self.grid.version == MODEL_GRID_VERSION
        )
        if self.evidence.kind is EvidenceClass.INDICATIVE_MODEL:
            identity = self.grid.identity
            if not (
                self.stream.role is StreamRole.MODELED
                and self.stream.source_id == MODEL_SOURCE_ID
                and self.grid.version == MODEL_GRID_VERSION
                and (identity.venue, identity.symbol, identity.broker, identity.server)
                == ("SIM", "XAUUSD", "local-model", "replay")
                and identity.contract_id == self.stream.stream_id
                == self.evidence.provenance_sha256
                and self.evidence.permission_sha256 != GENESIS
                and self.grid.quantity_step is not None and self.grid.expiry_ms is not None
                and self.first_source_sequence == 1
            ):
                raise ValueError("invalid indicative model namespace")
        elif model_namespace:
            raise ValueError("indicative model namespace requires modeled evidence")
        _uint("first source sequence", self.first_source_sequence)
        _uint("maximum age", self.max_age_ms, 1)
        _uint("maximum silence", self.max_silence_ms, 1)
        _uint("maximum deliveries", self.max_deliveries, 1)
        if self.max_deliveries > MAX_DELIVERIES:
            raise ValueError("observation capacity exceeds bound")

    def record(self) -> str:
        return canonical_json({
            "version": 1,
            "stream": self.stream.record(),
            "grid": self.grid.record(),
            "evidence": asdict(self.evidence),
            "first_source_sequence": self.first_source_sequence,
            "max_age_ms": self.max_age_ms,
            "max_silence_ms": self.max_silence_ms,
            "max_deliveries": self.max_deliveries,
        })


@dataclass(frozen=True, slots=True)
class MarketCursor:
    sequence: int = 0
    source_sequence: int | None = None
    event_ms: int | None = None
    receipt_ms: int | None = None
    fault: str | None = None
    chain: str = GENESIS


@dataclass(frozen=True, slots=True)
class MarketReceipt:
    sequence: int
    quote: QuoteEvent
    mode: DeliveryMode
    status: str
    chain: str


def _decode(record: str, raw: bytes, payload: str) -> QuoteEvent:
    _sha(payload)
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_RAW:
        raise ValueError("invalid observation raw size")
    return decode_quote(record, raw, payload)


def _advance(
    state: MarketCursor,
    policy: MarketPolicy,
    quote: QuoteEvent,
    mode: DeliveryMode,
    prior: str | None,
) -> tuple[MarketCursor, str]:
    stamp = quote.stamp
    seq = ArrivalCursor(state.sequence).advance(stamp).last_sequence
    if state.fault:
        status = "blocked"
    elif stamp.stream != policy.stream or quote.grid != policy.grid:
        status = "identity mismatch"
    elif state.receipt_ms is not None and stamp.received_time_ms < state.receipt_ms:
        status = "receipt regression"
    elif stamp.clock_conflict:
        status = "clock conflict"
    elif prior is not None:
        status = "duplicate" if prior == quote.payload_hash else "conflict"
    elif stamp.source_sequence is None:
        status = "missing source sequence"
    elif stamp.source_sequence != (
        policy.first_source_sequence
        if state.source_sequence is None else state.source_sequence + 1
    ):
        status = "source sequence discontinuity"
    elif state.event_ms is not None and stamp.event_time_ms < state.event_ms:
        status = "event regression"
    else:
        # Unknown source flags are never promoted to current observations.
        current = (
            mode is DeliveryMode.CURRENT
            and not quote.source_flags
            and stamp.received_time_ms - stamp.event_time_ms <= policy.max_age_ms
        )
        status = "current" if current else "historical"
    accepted = status in ("current", "historical")
    fault = state.fault
    if status not in ("current", "historical", "duplicate") and fault is None:
        fault = status
    return MarketCursor(
        sequence=seq,
        source_sequence=stamp.source_sequence if accepted else state.source_sequence,
        event_ms=stamp.event_time_ms if accepted else state.event_ms,
        receipt_ms=max(state.receipt_ms or 0, stamp.received_time_ms),
        fault=fault,
        chain=_digest([state.chain, quote.canonical_record(), mode.value, status]),
    ), status


def _prior(db: sqlite3.Connection, quote: QuoteEvent) -> str | None:
    row = db.execute(
        "SELECT payload FROM deliveries WHERE event_id=? AND seq<? ORDER BY seq LIMIT 1",
        (quote.event_id, quote.stamp.arrival_sequence),
    ).fetchone()
    return None if row is None else row[0]


def _path(path: Path) -> Path:
    path = Path(path)
    if path.suffix != ".grogmarket" or path.is_symlink():
        raise ValueError("dedicated observation store required")
    return path


@contextmanager
def _connect(path: Path, *, write: bool):
    uri = _path(path).resolve().as_uri() + ("?mode=rw" if write else "?mode=ro")
    with closing(sqlite3.connect(uri, uri=True, timeout=0, isolation_level=None)) as db, db:
        if db.execute("PRAGMA journal_mode").fetchone() != ("delete",):
            raise ValueError("unexpected observation journal mode")
        if write:
            db.execute("PRAGMA synchronous=FULL")
            if db.execute("PRAGMA synchronous").fetchone() != (2,):
                raise ValueError("observation durability unavailable")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db


def _save(db: sqlite3.Connection, policy: MarketPolicy, state: MarketCursor) -> None:
    data = canonical_json(asdict(state))
    db.execute(
        "INSERT OR REPLACE INTO checkpoint VALUES(1,?,?,?)",
        (policy.record(), data, _digest([policy.record(), data])),
    )


def _load(db: sqlite3.Connection, policy: MarketPolicy) -> MarketCursor:
    if db.execute("PRAGMA application_id").fetchone() != (APP_ID,) or db.execute(
        "PRAGMA user_version"
    ).fetchone() != (1,):
        raise ValueError("unrecognized observation store")
    row = db.execute("SELECT policy,state,digest FROM checkpoint WHERE id=1").fetchone()
    if row is None or row[0] != policy.record() or row[2] != _digest([row[0], row[1]]):
        raise ValueError("observation checkpoint identity or digest mismatch")
    state = MarketCursor(**json.loads(row[1]))
    _uint("cursor sequence", state.sequence)
    _sha(state.chain)
    if state.sequence > policy.max_deliveries:
        raise ValueError("observation capacity mismatch")
    tail = db.execute("SELECT seq,chain FROM deliveries ORDER BY seq DESC LIMIT 1").fetchone()
    expected = None if state.sequence == 0 else (state.sequence, state.chain)
    if tail != expected or (state.sequence == 0 and state != MarketCursor()):
        raise ValueError("observation cursor mismatch")
    return state


def _receipt(row, preceding: str) -> MarketReceipt:
    seq, event_id, payload, record, raw, mode, status, chain = row
    quote = _decode(record, raw, payload)
    mode = DeliveryMode(mode)
    if (
        quote.stamp.arrival_sequence != seq
        or quote.event_id != event_id
        or chain != _digest([preceding, record, mode.value, status])
    ):
        raise ValueError("observation receipt mismatch")
    return MarketReceipt(seq, quote, mode, status, chain)


def _validate_model(policy, model):
    if policy.evidence.kind is not EvidenceClass.INDICATIVE_MODEL:
        if model is not None:
            raise ValueError("model binding requires indicative evidence")
        return
    # Lazy import: the replay builder itself uses the existing journal types.
    from grog.v2.indicative_replay import IndicativeReplay

    if type(model) is not IndicativeReplay or model.policy != policy:
        raise ValueError("original indicative model required")
    model.verify_origin()


class MarketJournal:
    """Verified bounded prefix. No provider I/O, trade authority or automatic rearm."""

    def __init__(
        self,
        path: Path,
        policy: MarketPolicy,
        clock: Clock,
        monotonic_ms: Callable[[], int],
        *, model=None,
    ) -> None:
        _validate_model(policy, model)
        self._model = model
        self.path = _path(path)
        self.policy = policy
        self._clock = clock
        self._monotonic_ms = monotonic_ms
        self._last_clock: tuple[int, int] | None = None
        self._fresh: tuple[int, str, int, int, int] | None = None
        self.verify()

    @classmethod
    def create(
        cls, path: Path, policy: MarketPolicy, clock: Clock, monotonic_ms: Callable[[], int],
        *, model=None,
    ) -> "MarketJournal":
        _validate_model(policy, model)
        path = _path(path)
        # Create-only identity; never overwrite or silently recreate a missing original.
        os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        with _connect(path, write=True) as db:
            db.execute(f"PRAGMA application_id={APP_ID}")
            db.execute("PRAGMA user_version=1")
            db.execute("CREATE TABLE checkpoint(id INTEGER PRIMARY KEY,policy,state,digest)")
            db.execute(
                "CREATE TABLE deliveries(seq INTEGER PRIMARY KEY,event_id TEXT NOT NULL,"
                "payload TEXT NOT NULL,record TEXT NOT NULL,raw BLOB NOT NULL,"
                "mode TEXT NOT NULL,status TEXT NOT NULL,chain TEXT NOT NULL)"
            )
            db.execute("CREATE INDEX delivery_identity ON deliveries(event_id,seq)")
            _save(db, policy, MarketCursor())
        return cls(path, policy, clock, monotonic_ms, model=model)

    @property
    def model(self):
        return self._model

    def verify_model_origin(self):
        _validate_model(self.policy, self._model)

    def _check_model(self, quote, raw, mode):
        if self._model is not None:
            self._model.check_frame(quote, raw, mode)

    def snapshot(self) -> MarketCursor:
        with _connect(self.path, write=False) as db:
            return _load(db, self.policy)

    def verify(self) -> MarketCursor:
        """Replay the original bounded journal in order, including quarantined rows."""
        return self.verified_tail()[0]

    def verified_tail(self) -> tuple[MarketCursor, MarketReceipt | None]:
        """Return the actual final receipt and reconstructed tip in one read transaction."""
        with _connect(self.path, write=False) as db:
            expected = _load(db, self.policy)
            state = MarketCursor()
            receipt = None
            for row in db.execute("SELECT * FROM deliveries ORDER BY seq"):
                receipt = _receipt(row, state.chain)
                self._check_model(receipt.quote, row[4], receipt.mode)
                state, status = _advance(
                    state, self.policy, receipt.quote, receipt.mode, _prior(db, receipt.quote)
                )
                if state.sequence > self.policy.max_deliveries or status != receipt.status:
                    raise ValueError("observation replay mismatch")
            if state != expected:
                raise ValueError("observation checkpoint replay mismatch")
            return state, receipt

    def read_after(
        self, sequence: int, chain: str, *, limit: int = MAX_READ,
    ) -> tuple[MarketReceipt, ...]:
        """Bounded, pinned committed deliveries, including faults and duplicates."""
        _uint("read sequence", sequence)
        _sha(chain)
        _uint("read limit", limit, 1)
        if limit > MAX_READ:
            raise ValueError("observation read exceeds bound")
        with _connect(self.path, write=False) as db:
            state = _load(db, self.policy)
            anchor = db.execute("SELECT chain FROM deliveries WHERE seq=?", (sequence,)).fetchone()
            if sequence > state.sequence or (
                (sequence == 0 and chain != GENESIS)
                or (sequence > 0 and anchor != (chain,))
            ):
                raise ValueError("observation read anchor mismatch")
            result = []
            for row in db.execute(
                "SELECT * FROM deliveries WHERE seq>? ORDER BY seq LIMIT ?", (sequence, limit)
            ):
                receipt = _receipt(row, chain)
                self._check_model(receipt.quote, row[4], receipt.mode)
                if receipt.sequence != sequence + 1:
                    raise ValueError("observation read gap")
                result.append(receipt)
                sequence, chain = receipt.sequence, receipt.chain
            if sequence < state.sequence and len(result) < limit:
                raise ValueError("observation read tail missing")
            return tuple(result)

    def _clocks(self) -> tuple[int, int]:
        wall, mono = self._clock.now_ms(), self._monotonic_ms()
        _uint("UTC clock", wall)
        _uint("monotonic clock", mono)
        if self._last_clock and (wall < self._last_clock[0] or mono < self._last_clock[1]):
            raise ValueError("observation clock regression")
        self._last_clock = wall, mono
        return wall, mono

    def append(
        self, record: str, raw: bytes, payload: str, mode: DeliveryMode,
    ) -> MarketReceipt:
        # Every attempted new delivery invalidates ephemeral freshness until committed.
        self._fresh = None
        if not isinstance(mode, DeliveryMode):
            raise ValueError("invalid delivery mode")
        quote = _decode(record, raw, payload)
        self._check_model(quote, raw, mode)
        wall, mono = self._clocks()
        if quote.stamp.received_time_ms > wall:
            raise ValueError("receipt is ahead of local UTC clock")
        with _connect(self.path, write=True) as db:
            state = _load(db, self.policy)
            if state.sequence >= self.policy.max_deliveries:
                raise ValueError("observation capacity exhausted")
            state, status = _advance(state, self.policy, quote, mode, _prior(db, quote))
            db.execute(
                "INSERT INTO deliveries VALUES(?,?,?,?,?,?,?,?)",
                (
                    state.sequence, quote.event_id, payload, record, raw, mode.value,
                    status, state.chain,
                ),
            )
            _save(db, self.policy, state)
        if status == "current" and state.sequence < self.policy.max_deliveries:
            self._fresh = (state.sequence, state.chain, quote.stamp.event_time_ms, wall, mono)
        return MarketReceipt(state.sequence, quote, mode, status, state.chain)

    def fresh(
        self, *, max_age_ms: int | None = None, before_ms: int | None = None,
        receipt: MarketReceipt | None = None,
    ) -> bool:
        """Ephemeral health, optionally narrowed by risk age and an exclusive deadline.

        A tighter caller limit can only reduce eligibility. A failure invalidates
        this process's freshness; restart or replay never restores it.
        """
        if max_age_ms is not None:
            _uint("consumer maximum age", max_age_ms, 1)
        if before_ms is not None:
            _uint("consumer deadline", before_ms)
        if receipt is not None and type(receipt) is not MarketReceipt:
            raise ValueError("invalid consumer receipt")
        if self._fresh is None:
            return False
        seq, chain, event, start_wall, start_mono = self._fresh
        age = self.policy.max_age_ms
        if max_age_ms is not None:
            age = min(age, max_age_ms)
        try:
            state = self.snapshot()
            wall, mono = self._clocks()
            elapsed = mono - start_mono
            effective_utc = max(wall, start_wall + elapsed)
            healthy = (
                (state.sequence, state.chain) == (seq, chain)
                and state.fault is None
                and seq < self.policy.max_deliveries
                and elapsed <= self.policy.max_silence_ms
                and effective_utc - event <= age
                and (before_ms is None or effective_utc < before_ms)
                and (receipt is None or (receipt.sequence, receipt.chain) == (seq, chain))
            )
        except (ValueError, sqlite3.Error, OSError):
            healthy = False
        if not healthy:
            self._fresh = None
        return healthy
