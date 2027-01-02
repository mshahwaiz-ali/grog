"""Atomic calendar-bound rotation for trusted offline synthetic fixtures only."""

from dataclasses import asdict, dataclass, replace
from fractions import Fraction
from math import ceil

from grog.domain.ids import canonical_json
from grog.v2.accounting import project
from grog.v2.boundary import Manifest
from grog.v2.cycle_history import (
    MAX_CYCLES,
    MAX_REPORTS,
    History,
    _active_prefix,
    _archive,
    _baselines,
    _binding_evidence,
    _load,
)
from grog.v2.domain import QuoteEvent, _digest
from grog.v2.execution_profile import base_profile
from grog.v2.lifecycle import Lifecycle, Proof
from grog.v2.risk import Request, Snapshot, _require, assess
from grog.v2.s1_order import freeze_order
from grog.v2.s1_replay import S1Step


@dataclass(frozen=True, slots=True)
class Rotation:
    history: History
    token: str
    snapshot: Snapshot


def _next_snapshot(gate, history, order, snapshot, manifest, quote, now):
    """Validate known account facts and bind the next trusted fixture snapshot."""
    _require(type(manifest) is Manifest and manifest.contract == gate.policy.book.contract
             and type(quote) is QuoteEvent, "rotation manifest")
    manifest.check(quote)
    return _checked_rotation_snapshot(
        gate, history, order, snapshot, quote, now,
        source_pin=manifest.fingerprint,
        stream_key=_digest([quote.stamp.stream.record(), manifest.adapter_version]),
    )


def _checked_rotation_snapshot(gate, history, order, snapshot, quote, now, *,
                               source_pin, stream_key):
    """Shared cumulative account checks after a separately authenticated source proof."""
    p = gate.policy
    _require(type(order) is Request and type(snapshot) is Snapshot, "rotation input")
    _require(type(quote) is QuoteEvent, "rotation observation")
    prev = history.cycles[-1]
    ps = prev.closed.snapshot
    boundary = max(prev.control_clock, prev.closed.report_at, (prev.closed.last_quote or (0, 0))[1])
    stamp = quote.stamp
    _require(not prev.closed.halted and now > boundary and stamp.event_time_ms > boundary
             and stamp.available_at_ms == stamp.received_time_ms == now
             and snapshot.revision > ps.revision and snapshot.observed >= boundary,
             "rotation decision continuity")
    baselines = _baselines(p, prev, now)
    _require(all(order.intent != c.closed.request.intent for c in history.cycles),
             "reused cycle identity")
    unit = Fraction(p.book.quantum)
    cash = history.cash / unit
    _require(cash.denominator == 1 and snapshot.equity == cash
             and not snapshot.other_risk and not snapshot.margin_used
             and snapshot.available_margin <= snapshot.equity, "cumulative account mismatch")
    # Known realized cash is a lower bound, not a substitute for continuous
    # mark-to-market evidence. The trusted fixture supplies its actual peak.
    rows = project(p.book, history.facts)
    known_peak = max([Fraction(p.book.initial), *(r.cash for r in rows)])
    _require((snapshot.daily_base, snapshot.weekly_base) == baselines
             and snapshot.peak >= max(prev.control_peak, ceil(known_peak / unit)),
             "risk baseline continuity")
    _require((stamp.event_time_ms, quote.bid_ticks, quote.ask_ticks)
             == (snapshot.quote_observed, snapshot.bid, snapshot.ask), "rotation quote mismatch")
    depth = quote.ask_size_steps if order.side == "BUY" else quote.bid_size_steps
    _require(depth is not None and snapshot.liquidity <= depth, "unverified rotation liquidity")
    qrow = (stamp.arrival_sequence, _digest(quote.canonical_record()), now, stream_key)
    srow = (quote.event_id, quote.payload_hash, stamp.source_sequence, stamp.event_time_ms)
    bound = replace(snapshot, evidence=_binding_evidence(history.tip, source_pin, qrow, srow))
    # The existing independent gate owns all sizing and exposure limits.
    assess(p, order, bound, now)
    return bound, qrow, srow


def _remember_trigger(db, qrow, srow):
    """Keep the same global identity ledger; the trigger cannot be spent as a fill."""
    last = db.execute("SELECT seq,at,source FROM quotes ORDER BY seq DESC LIMIT 1").fetchone()
    latest = db.execute("SELECT number,stamp FROM seen ORDER BY number DESC LIMIT 1").fetchone()
    _require(bool(last) == bool(latest), "rotation quote history")
    if last:
        _require(qrow[0] == last[0] + 1 and qrow[2] > last[1] and qrow[3] == last[2]
                 and srow[2] == latest[0] + 1 and srow[3] >= latest[1],
                 "rotation quote ordering")
    _require(not db.execute("SELECT 1 FROM seen WHERE id=?", (srow[0],)).fetchone(),
             "reused rotation quote")
    db.execute("INSERT INTO quotes VALUES(?,?,?,?)", qrow)
    db.execute("INSERT INTO seen VALUES(?,?,?,?)", srow)


def rotate_cycle(life: Lifecycle, proof: Proof, order: Request, snapshot: Snapshot,
                 manifest: Manifest, quote: QuoteEvent, now: int, *, expected_tip: str,
                 comparator: S1Step | None = None, archive_limit=None) -> Rotation:
    """Archive a verified flat cycle and reserve a new one in one risk transaction.

    No send occurs here. The returned bound snapshot is required for the usual
    one-use Gate.dispatch at the same virtual decision clock. Keep the returned
    archive tip independently. No rearm, external venue, risk reset, inferred fill,
    or calendar inference. Cross-session rotation requires pinned risk periods.
    """
    from grog.v2.market_binding import has_local_binding

    gate = life.gate
    with gate._checked(now, snapshot, advance_after=True) as db:
        _require(not has_local_binding(db), "local market rotation not enabled")
        history = _archive(db, life, proof, _load(db, gate, expected_tip),
                           archive_limit=archive_limit)
        _require(history.cycles[-1].closed.proof.token == life.token, "rotation archive tail")
        _require(len(history.cycles) < MAX_CYCLES
                 and sum(len(c.reports) for c in history.cycles) < MAX_REPORTS, "rotation bound")
        bound, qrow, srow = _next_snapshot(gate, history, order, snapshot, manifest, quote, now)
        base = base_profile(db)
        if base and base.s1:
            _require(base.repeat and type(comparator) is S1Step
                     and comparator.observation == quote and len(comparator.ready) == 1,
                     "missing fresh S1 decision")
            ready = comparator.ready[0]
            strategy, scope, short, _ = base.repeat
            _require(ready in comparator.unblocked and ready.observation == quote
                     and ready.tip == comparator.tip and ready.strategy == strategy
                     and ready.scope == scope, "S1 rotation provenance")
            bracket = freeze_order(ready, base.friction, short_allowed=short)
            bound = replace(bound, evidence=canonical_json([
                "s1-cycle-v1", base.key, bound.evidence, ready.signal.signal_id, asdict(bracket)
            ]))
        else:
            _require(comparator is None, "unexpected comparator")
        token = _reserve_next(
            db, life, history, order, bound, now, manifest.fingerprint, qrow, srow,
        )
        _require(_active_prefix(db, gate, token) == history, "rotation prefix mismatch")
        gate._audit(db, canonical_json(["cycle rotated", life.token, token, history.tip]), now)
    return Rotation(history, token, bound)


def _reserve_next(db, life, history, order, bound, now, source_pin, qrow, srow):
    """One atomic active-slot transition for authenticated synthetic/local sources.

    The existing cycle_bindings.manifest field stores a source-proof digest;
    local receipt proofs are explicitly domain-separated and independently checked.
    """
    gate = life.gate
    _remember_trigger(db, qrow, srow)
    # The entire old report sequence and its intent are sealed above. Only
    # recycle their active slots, never attempts, archive, audit or quote IDs.
    db.execute("DELETE FROM reports")
    db.execute("DELETE FROM outbox WHERE token=?", (life.token,))
    db.execute("DELETE FROM intents WHERE token=?", (life.token,))
    db.execute("UPDATE uncertainty SET latched=0,incident=0,seal=?", (_digest([]),))
    token = gate._reserve(db, order, bound, now, rotating=True)
    db.execute("CREATE TABLE IF NOT EXISTS cycle_bindings("
               "token TEXT PRIMARY KEY,prior_tip TEXT NOT NULL,manifest TEXT NOT NULL,"
               "quote_body TEXT NOT NULL,seen_body TEXT NOT NULL)")
    db.execute("INSERT INTO cycle_bindings VALUES(?,?,?,?,?)",
               (token, history.tip, source_pin, canonical_json(qrow),
                canonical_json(srow)))
    return token
