"""M1 local-only custody, replay, freshness and failure cases."""

import sqlite3
from dataclasses import replace
from decimal import Decimal

import pytest

from grog.domain.ids import sha256_hex
from grog.v2.domain import (
    EventStamp,
    InstrumentGrid,
    InstrumentIdentity,
    QuoteEvent,
    SourceStream,
    StreamRole,
)
from grog.v2.market_ingress import (
    GENESIS,
    MAX_DELIVERIES,
    DeliveryMode,
    Evidence,
    EvidenceClass,
    MarketJournal,
    MarketPolicy,
)


class Clocks:
    wall = 1000
    mono = 50

    def now_ms(self):
        return self.wall

    def elapsed_ms(self):
        return self.mono


def policy(role=StreamRole.REFERENCE, capacity=16):
    return MarketPolicy(
        SourceStream("local-fixture", "epoch-1", role),
        InstrumentGrid(
            InstrumentIdentity("fixture", "GOLD", "local"), "v1", "USD", Decimal("0.01"),
        ),
        Evidence(EvidenceClass.LOCAL_TEST, "a" * 64, "b" * 64),
        1, 100, 30, capacity,
    )


def frame(p, arrival=1, source=1, event=990, receipt=1000, raw=b"fixture-1", **changes):
    q = QuoteEvent(
        EventStamp(p.stream, f"event-{source}", event, receipt, arrival, sha256_hex(raw), source),
        p.grid, 100, 102,
    )
    q = replace(q, **changes)
    return q.canonical_record(), raw, q.payload_hash


def journal(tmp_path, p=None):
    p = p or policy()
    clocks = Clocks()
    return MarketJournal.create(tmp_path / "one.grogmarket", p, clocks, clocks.elapsed_ms), clocks


def test_identity_and_restart(tmp_path):
    j, c = journal(tmp_path)
    p = j.policy
    result = j.append(*frame(p), DeliveryMode.CURRENT)
    assert result.status == "current" and j.fresh()
    assert result.quote.stamp.stream.role is StreamRole.REFERENCE
    assert result.quote.bid_size_steps is None
    assert j.verify().sequence == 1
    assert j.read_after(0, GENESIS) == (result,)
    assert j.read_after(1, result.chain) == ()
    with pytest.raises(ValueError, match="anchor"):
        j.read_after(1, GENESIS)
    with pytest.raises(FileExistsError):
        MarketJournal.create(j.path, p, c, c.elapsed_ms)
    with pytest.raises(ValueError, match="identity"):
        MarketJournal(j.path, replace(p, max_age_ms=101), c, c.elapsed_ms)
    restored = MarketJournal(j.path, p, c, c.elapsed_ms)
    assert restored.verify() == j.snapshot()
    assert not restored.fresh()


def test_duplicate_never_refreshes_and_conflict_latches(tmp_path):
    j, c = journal(tmp_path)
    p = j.policy
    first = j.append(*frame(p), DeliveryMode.CURRENT)
    c.wall += 1
    duplicate = j.append(*frame(p, arrival=2, receipt=1001), DeliveryMode.CURRENT)
    assert duplicate.status == "duplicate" and not j.fresh()
    assert j.snapshot().source_sequence == 1
    conflict = j.append(
        *frame(p, arrival=3, receipt=1001, bid_ticks=101), DeliveryMode.CURRENT,
    )
    assert conflict.status == "conflict"
    blocked = j.append(
        *frame(p, arrival=4, source=2, receipt=1001, raw=b"next"), DeliveryMode.CURRENT,
    )
    assert blocked.status == "blocked"
    assert j.verify().fault == "conflict"
    assert j.read_after(1, first.chain) == (duplicate, conflict, blocked)


@pytest.mark.parametrize("mode,event,flags", [
    (DeliveryMode.CATCHUP, 990, frozenset()),
    (DeliveryMode.CURRENT, 899, frozenset()),
    (DeliveryMode.CURRENT, 990, frozenset({"BACKFILL"})),
])
def test_historical_never_fresh(tmp_path, mode, event, flags):
    j, _ = journal(tmp_path)
    r = j.append(*frame(j.policy, event=event, source_flags=flags), mode)
    assert r.status == "historical"
    assert j.verify().source_sequence == 1
    assert not j.fresh()


@pytest.mark.parametrize("changes,reason", [
    ({"source": 2}, "source sequence discontinuity"),
    ({"source": None}, "missing source sequence"),
    ({"event": 1001}, "clock conflict"),
])
def test_first_fault_is_durable(tmp_path, changes, reason):
    j, c = journal(tmp_path)
    r = j.append(*frame(j.policy, **changes), DeliveryMode.CURRENT)
    assert r.status == reason
    restored = MarketJournal(j.path, j.policy, c, c.elapsed_ms)
    assert restored.snapshot().fault == reason
    assert not restored.fresh()


@pytest.mark.parametrize("role", [StreamRole.SYNTHETIC, StreamRole.EXECUTION])
def test_no_source_retagging(tmp_path, role):
    j, _ = journal(tmp_path)
    r = j.append(*frame(policy(role=role)), DeliveryMode.CURRENT)
    assert r.status == "identity mismatch"
    assert j.verify().fault == "identity mismatch"


def test_capacity_keeps_original_prefix(tmp_path):
    j, _ = journal(tmp_path, policy(capacity=1))
    r = j.append(*frame(j.policy), DeliveryMode.CURRENT)
    assert not j.fresh()
    with pytest.raises(ValueError, match="capacity"):
        j.append(*frame(j.policy, arrival=2, source=2), DeliveryMode.CURRENT)
    assert j.verify().sequence == 1
    assert j.read_after(0, GENESIS) == (r,)


@pytest.mark.parametrize("wall,mono", [(1000, 81), (999, 51), (1001, 49), (1100, 51)])
def test_freshness_utc_and_monotonic(tmp_path, wall, mono):
    j, c = journal(tmp_path)
    j.append(*frame(j.policy), DeliveryMode.CURRENT)
    assert j.fresh()
    c.wall, c.mono = wall, mono
    assert not j.fresh()
    c.wall, c.mono = 1001, 51
    assert not j.fresh()


def test_malformed_envelope_and_arrival_gap_do_not_commit(tmp_path):
    j, _ = journal(tmp_path)
    record, raw, payload = frame(j.policy)
    with pytest.raises(ValueError, match="integrity"):
        j.append(record, b"tampered", payload, DeliveryMode.CURRENT)
    with pytest.raises(ValueError, match="noncontiguous"):
        j.append(*frame(j.policy, arrival=2), DeliveryMode.CURRENT)
    assert j.verify().sequence == 0
    assert j.append(record, raw, payload, DeliveryMode.CURRENT).status == "current"


def test_corrupt_original_receipt_blocks_restart(tmp_path):
    j, c = journal(tmp_path)
    j.append(*frame(j.policy), DeliveryMode.CURRENT)
    with sqlite3.connect(j.path) as db:
        db.execute("UPDATE deliveries SET raw=? WHERE seq=1", (b"tampered",))
    with pytest.raises(ValueError, match="integrity"):
        MarketJournal(j.path, j.policy, c, c.elapsed_ms)


def test_external_evidence_never_self_authorizes():
    with pytest.raises(ValueError, match="external observation"):
        replace(policy(), evidence=Evidence(
            EvidenceClass.AUTHORIZED_MARKET_DATA, "c" * 64, "d" * 64,
        ))
    with pytest.raises(ValueError, match="digest"):
        Evidence(EvidenceClass.LOCAL_TEST, "invalid", "d" * 64)
    with pytest.raises(ValueError, match="capacity"):
        policy(capacity=MAX_DELIVERIES + 1)


@pytest.mark.parametrize("wall,mono", [(1011, 50), (1000, 61)])
def test_consumer_age_may_only_narrow_freshness(tmp_path, wall, mono):
    j, c = journal(tmp_path)
    r = j.append(*frame(j.policy), DeliveryMode.CURRENT)
    c.wall, c.mono = wall, mono
    assert j.fresh()
    assert not j.fresh(max_age_ms=20, receipt=r)
    assert not j.fresh()
    assert j.verify().sequence == 1


def test_consumer_exclusive_deadline_uses_monotonic_elapsed(tmp_path):
    j, c = journal(tmp_path)
    r = j.append(*frame(j.policy), DeliveryMode.CURRENT)
    c.mono = 54
    assert j.fresh(before_ms=1005, receipt=r)
    c.mono = 55
    assert not j.fresh(before_ms=1005, receipt=r)


def test_consumer_cannot_widen_ingress_age(tmp_path):
    j, c = journal(tmp_path)
    j.append(*frame(j.policy), DeliveryMode.CURRENT)
    c.wall = 1091
    assert not j.fresh(max_age_ms=1000)


def test_consumer_receipt_must_match_fresh_tail(tmp_path):
    j, c = journal(tmp_path)
    old = j.append(*frame(j.policy), DeliveryMode.CURRENT)
    c.wall = 1001
    current = j.append(
        *frame(j.policy, arrival=2, source=2, receipt=1001, raw=b"next"),
        DeliveryMode.CURRENT,
    )
    assert j.fresh(receipt=current)
    assert not j.fresh(receipt=old)
