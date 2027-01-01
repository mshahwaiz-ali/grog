"""Trusted synthetic management inputs. No entry, fill or acknowledgement authority."""

import json
from dataclasses import asdict, dataclass, replace

from grog.domain.ids import canonical_json
from grog.v2 import strategy as st
from grog.v2.accounting import Kind
from grog.v2.domain import QuoteEvent, _digest, _uint
from grog.v2.execution_profile import read_profile
from grog.v2.lifecycle import Action, Lifecycle, Proof, Report, View
from grog.v2.risk import _require


@dataclass(frozen=True, slots=True)
class Managed:
    position: st.Position
    proposal: st.Intent | None
    view: View


def _position(db, life, ctx, v, facts, strategy, scope, deadline):
    order, _, attempted = ctx
    sign = 1 if order.side == "BUY" else -1
    first = min(f.at for f in facts.values() if f.kind is Kind.FILL and f.steps * sign > 0)
    contract = life.gate.policy.book.contract
    index = contract.session_index(attempted)
    _require(index >= 0 and attempted < deadline <= contract.sessions[index].end,
             "invalid closeout deadline")
    initial = st.Position(scope, life.token, strategy.key, sign, first, deadline,
                          order.stop, v.stop)
    db.execute("CREATE TABLE IF NOT EXISTS management(token TEXT PRIMARY KEY,body,seal)")
    row = db.execute("SELECT body,seal FROM management WHERE token=?", (life.token,)).fetchone()
    latest = db.execute(
        "SELECT reason FROM audit WHERE reason LIKE ? ORDER BY seq DESC LIMIT 1",
        (f'["management-v1","{life.token}",%',),
    ).fetchone()
    if not row:
        _require(latest is None, "missing management state")
        return initial
    _require(latest and json.loads(latest[0])[2] == row[1], "management audit")
    body, seal = row
    _require(_digest([life.token, body]) == seal, "management seal")
    prior = st.Position(**json.loads(body))
    current = replace(prior, confirmed_stop=v.stop)
    _require(current == replace(initial, best_close=prior.best_close, held_bars=prior.held_bars,
                                last_seq=prior.last_seq), "management binding")
    return current


def _tighten(db, life, ctx, v, intent, quote, now):
    p = life.gate.policy
    latest = db.execute("SELECT digest FROM quotes ORDER BY seq DESC LIMIT 1").fetchone()
    _require(type(quote) is QuoteEvent and latest == (_digest(quote.canonical_record()),)
             and quote.stamp.received_time_ms <= now < intent.expires
             and now - quote.stamp.event_time_ms <= p.max_age, "missing current stop quote")
    profile = read_profile(db)
    if profile:
        quote = profile.observed(quote)
    p.book.price(intent.stop)
    close = quote.bid_ticks if v.position > 0 else quote.ask_ticks
    _require((close - intent.stop) * v.position > 0, "stop already crossed")
    return life._insert(db, ctx, Report(life.token, v.watermark + 1, now,
                                       Action.REPLACE_REQUEST, stop=intent.stop))


def _record_exit_benchmark(db, life, v, quote, now):
    """Record a contemporaneous accepted quote, or leave attribution unknown."""
    if type(quote) is not QuoteEvent:
        return
    profile = read_profile(db)
    stamp = quote.stamp
    if (profile is None or stamp.received_time_ms != now or stamp.available_at_ms != now
            or not 0 <= now - stamp.event_time_ms <= min(life.gate.policy.max_age,
                                                         profile.friction.max_age_ms)):
        return
    seq = stamp.arrival_sequence
    latest = db.execute("SELECT seq,digest,at FROM quotes ORDER BY seq DESC LIMIT 1").fetchone()
    if latest != (seq, _digest(quote.canonical_record()), now):
        return
    bid, ask = profile.friction.spread(quote.bid_ticks, quote.ask_ticks)
    marks = db.execute(
        "SELECT reason FROM audit WHERE at=? AND reason LIKE ?",
        (now, f'["mark-v1","{life.token}",{seq},"before",%'),
    ).fetchall()
    if len(marks) != 1 or json.loads(marks[0][0])[6:8] != [bid, ask]:
        return
    life.gate._audit(db, canonical_json([
        "exit-benchmark-v1", life.token, v.watermark, "management", seq,
        stamp.event_time_ms, now, bid, ask,
    ]), now)


def supervise(life: Lifecycle, proof: Proof, strategy: st.Strategy, *, scope: str,
              deadline: int, now: int, frame: st.Frame | st.DecisionFrame | None = None,
              quote: QuoteEvent | None = None, clock_seq=None, clock_tip=None) -> Managed:
    """Apply one verified frame or controller timer in the risk transaction."""
    _uint("management clock", now)
    _uint("deadline", deadline)
    _require(type(strategy) is st.Strategy and strategy.rule is not st.Rule.FLAT, "strategy")
    with life.gate._transaction() as db:
        ctx = life._open(db)
        v, facts = life._rebuild(db, ctx)
        life._check_proof(db, v, proof)
        _require(not v.unknown and v.position and v.stop and v.protected == abs(v.position),
                 "unconfirmed position")
        last = db.execute("SELECT max(at) FROM quotes").fetchone()[0]
        clock = db.execute("SELECT clock FROM control").fetchone()[0]
        _require(now >= max(clock, last or 0, v.at), "management regression")
        position = _position(db, life, ctx, v, facts, strategy, scope, deadline)
        exiting = v.reduce_at is not None or v.triggered
        if frame is None:
            intent = st.closeout(position, now=now, clock_seq=clock_seq, clock_tip=clock_tip,
                                 exit_pending=exiting)
        else:
            _require(type(frame) in (st.Frame, st.DecisionFrame) and now == frame.bar.available,
                     "frame clock")
            st._pin(frame.tip)
            position, intent = st.manage(strategy, frame, position,
                                         adjustment_pending=v.replacement is not None,
                                         exit_pending=exiting)
        if intent and intent.action is st.Action.EXIT:
            v = life._reduce(db, ctx, v, now)
            if frame is not None and not exiting and v.reduce_at == now:
                _record_exit_benchmark(db, life, v, quote, now)
        elif intent and intent.action is st.Action.TIGHTEN:
            v = _tighten(db, life, ctx, v, intent, quote, now)
        body = canonical_json(asdict(position))
        seal = _digest([life.token, body])
        db.execute("INSERT INTO management VALUES(?,?,?) ON CONFLICT(token) DO UPDATE "
                   "SET body=excluded.body,seal=excluded.seal", (life.token, body, seal))
        db.execute("UPDATE control SET clock=?", (now,))
        exit_reason = intent.reason if intent and intent.action is st.Action.EXIT else None
        life.gate._audit(db, canonical_json(["management-v1", life.token, seal,
                                             intent.identity if intent else None,
                                             exit_reason]), now)
        return Managed(position, intent, v)
