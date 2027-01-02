"""Durable, bounded LOCAL_TEST source binding for the existing simulator.

The source journal is not a B1 research manifest, and the source's role is not
rewritten. No external source admission, network or live transport exists here.
"""

import json
import stat
from dataclasses import dataclass
from pathlib import Path

from grog.domain.ids import canonical_json
from grog.v2.domain import _digest
from grog.v2.execution_profile import read_profile
from grog.v2.market_admission import HypotheticalEconomics, _check_contract_quote, checked_current
from grog.v2.market_ingress import MarketJournal, MarketReceipt
from grog.v2.risk import Gate, _require


def file_identity(path: Path) -> list:
    path = Path(path)
    info = path.lstat()
    _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "original local file required")
    return [str(path.resolve()), info.st_dev, info.st_ino]


@dataclass(frozen=True, slots=True)
class LocalMarketSource:
    journal: MarketJournal
    economics: HypotheticalEconomics

    def __post_init__(self):
        _require(type(self.journal) is MarketJournal
                 and type(self.economics) is HypotheticalEconomics, "local market source")

    def identity(self):
        return [file_identity(self.journal.path), self.journal.policy.record(), self.economics.key]

    @property
    def stream_key(self):
        return _digest(["local-paper-stream-v1", self.identity()])

    def current(self, receipt: MarketReceipt):
        q = checked_current(self.journal, receipt, self.economics)
        # Bounded local virtual-clock exercise. No backdating a real-time decision.
        _require(self.journal.fresh(
            max_age_ms=min(self.economics.policy.max_age, self.economics.friction.max_age_ms),
            before_ms=q.stamp.received_time_ms + 1, receipt=receipt,
        ), "local virtual step must remain at receipt time")
        return q

    def check_transformed(self, q):
        _check_contract_quote(self.journal, self.economics, q)


def has_local_binding(db):
    table = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='local_market'"
    ).fetchone()
    # The local create-only protocol pins its source at audit sequence 3.
    # Use the primary-key lookup, not a growing audit scan on each legacy quote.
    pin = db.execute("SELECT reason FROM audit WHERE seq=3").fetchone()
    local_pin = pin is not None and pin[0].startswith("local-paper-source-v1 ")
    _require(bool(table) == local_pin, "missing local source binding")
    return bool(table)


def _cursor_audit(token, receipt):
    return canonical_json([
        "local-paper-delivery-v1", token, receipt.sequence, receipt.chain,
        _digest(receipt.quote.canonical_record()),
    ])


def bind_local_source(db, source, receipt, token, preview, profile, ledger, *, max_cycles=1):
    """Called inside the initial existing risk reservation transaction only."""
    from grog.v2.cycle_history import MAX_CYCLES

    _require(type(max_cycles) is int and 1 <= max_cycles <= MAX_CYCLES, "local cycle bound")
    _require(type(source) is LocalMarketSource and not has_local_binding(db),
             "source already bound")
    _require(db.execute("SELECT seq,reason FROM audit ORDER BY seq").fetchall() == [
        (1, "execution-v1 " + profile.key), (2, "reserved"),
    ], "local opening audit prefix")
    q = source.current(receipt)
    s = q.stamp
    _require(preview.receipt_sequence == receipt.sequence
             and preview.receipt_chain == receipt.chain and preview.event_id == q.event_id
             and preview.economics == source.economics.key and preview.profile == profile.key
             and profile.trigger_seq == receipt.sequence and profile.s1 is None,
             "local admission binding")
    body = canonical_json({
        "version": 1, "token": token, "source": source.identity(),
        "ledger": file_identity(ledger), "preview": preview.evidence,
        "profile": profile.key, "trigger": [receipt.sequence, receipt.chain],
        "max_cycles": max_cycles,
    })
    seal = _digest(body)
    db.execute(
        "CREATE TABLE local_market(id INTEGER PRIMARY KEY CHECK(id=1),"
        "body TEXT NOT NULL,seal TEXT NOT NULL,seq INTEGER NOT NULL,chain TEXT NOT NULL)"
    )
    db.execute("INSERT INTO local_market VALUES(1,?,?,?,?)",
               (body, seal, receipt.sequence, receipt.chain))
    db.execute("CREATE TABLE quotes(seq INTEGER PRIMARY KEY,digest,at,source)")
    db.execute("CREATE TABLE seen(id PRIMARY KEY,payload,number,stamp)")
    db.execute("INSERT INTO quotes VALUES(?,?,?,?)", (
        s.arrival_sequence, _digest(q.canonical_record()), s.received_time_ms, source.stream_key,
    ))
    db.execute("INSERT INTO seen VALUES(?,?,?,?)",
               (q.event_id, q.payload_hash, s.source_sequence, s.event_time_ms))
    Gate._audit(db, "local-paper-source-v1 " + seal, s.received_time_ms)
    Gate._audit(db, _cursor_audit(token, receipt), s.received_time_ms)


def _initial(db):
    _require(has_local_binding(db), "local source required")
    row = db.execute("SELECT body,seal,seq,chain FROM local_market WHERE id=1").fetchone()
    _require(row is not None, "missing local source cursor")
    body, seal, seq, chain = row
    pin = db.execute("SELECT reason FROM audit WHERE seq=3").fetchone()
    _require(seal == _digest(body) and pin == ("local-paper-source-v1 " + seal,),
             "local source seal")
    data = json.loads(body)
    _require(data["version"] == 1 and canonical_json(data) == body, "local source version")
    return data, seal, seq, chain


def rotation_pin(db, token, prior_tip, source_pin, qrow, intent, profile):
    """Validate a distinct original-receipt proof behind a generic archive binding."""
    data, seal, _, _ = _initial(db)
    _require(data.get("max_cycles", 1) > 1 and token != data["token"]
             and profile is not None and profile.s1 is None
             and profile.key == data["profile"], "local rotation configuration")
    row = db.execute("SELECT body FROM local_market_rotations WHERE token=?", (token,)).fetchone()
    _require(row is not None, "missing local rotation proof")
    body = row[0]
    raw = json.loads(body)
    _require(type(raw) is dict and set(raw) == {
        "version", "source_seal", "previous", "prior_tip", "trigger",
        "frame", "intent", "profile", "stream",
    } and canonical_json(raw) == body and _digest(body) == source_pin,
             "local rotation proof digest")
    previous = db.execute("SELECT token FROM cycle_archive WHERE chain=?", (prior_tip,)).fetchone()
    trigger = raw["trigger"]
    _require(raw["version"] == "local-paper-rotation-v1"
             and raw["source_seal"] == seal and raw["prior_tip"] == prior_tip
             and previous == (raw["previous"],)
             and raw["intent"] == intent and raw["profile"] == profile.key
             and raw["stream"] == qrow[3]
             and type(trigger) is list and len(trigger) == 2 and trigger[0] == qrow[0],
             "local rotation proof mismatch")
    for value in (trigger[1], raw["frame"]):
        _require(type(value) is str and len(value) == 64
                 and not set(value) - set("0123456789abcdef"), "local rotation digest")
    return raw


def _bound(db, source, token):
    _require(type(source) is LocalMarketSource, "local source required")
    data, _, seq, chain = _initial(db)
    profile = read_profile(db)
    _require(data["source"] == source.identity() and profile is not None
             and profile.s1 is None and profile.key == data["profile"]
             and db.execute("SELECT token FROM outbox").fetchall() == [(token,)],
             "local source identity")
    if token != data["token"]:
        row = db.execute(
            "SELECT prior_tip,manifest,quote_body FROM cycle_bindings WHERE token=?", (token,),
        ).fetchone()
        intent = db.execute("SELECT request FROM intents WHERE token=?", (token,)).fetchone()
        _require(row is not None and intent is not None, "missing local rotation binding")
        prior, source_pin, qbody = row
        active = rotation_pin(
            db, token, prior, source_pin, json.loads(qbody),
            json.loads(intent[0])["intent"], profile,
        )
        data = dict(data, trigger=active["trigger"])
    quote = db.execute("SELECT seq,digest,source FROM quotes ORDER BY seq DESC LIMIT 1").fetchone()
    audit = db.execute(
        "SELECT reason FROM audit WHERE reason LIKE ? ORDER BY seq DESC LIMIT 1",
        ('["local-paper-delivery-v1",%',),
    ).fetchone()
    _require(quote is not None and quote[0] == seq and quote[2] == source.stream_key
             and audit == (canonical_json([
                 "local-paper-delivery-v1", token, seq, chain, quote[1],
             ]),), "local source cursor mismatch")
    return data, seq, chain


def next_local_receipt(db, source, receipt, token):
    data, seq, chain = _bound(db, source, token)
    _require(type(receipt) is MarketReceipt and receipt.sequence == seq + 1,
             "local source sequence")
    source.current(receipt)
    _require(source.journal.read_after(seq, chain, limit=1) == (receipt,),
             "local source prefix mismatch")
    _require(receipt.sequence > data["trigger"][0], "trigger reuse")
    return data


def advance_local_cursor(db, receipt, token):
    db.execute("UPDATE local_market SET seq=?,chain=? WHERE id=1",
               (receipt.sequence, receipt.chain))
    Gate._audit(db, _cursor_audit(token, receipt), receipt.quote.stamp.received_time_ms)


def consume_local_source(db, source, receipt, token):
    """Advance the exact original receipt in the same transaction as matching."""
    next_local_receipt(db, source, receipt, token)
    advance_local_cursor(db, receipt, token)
    return source.stream_key


def verify_local_tip(db, source, token, ledger):
    data, seq, chain = _bound(db, source, token)
    state = source.journal.verify()
    _require(data["ledger"] == file_identity(ledger) and state.fault is None
             and (state.sequence, state.chain) == (seq, chain), "local terminal source mismatch")
    return seq, chain
