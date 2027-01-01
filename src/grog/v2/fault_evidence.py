"""Read-only fault diagnostics from an original, pinned synthetic replay store."""

import json
import sqlite3
from contextlib import closing
from fractions import Fraction


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _uint(value):
    _require(type(value) is int and 0 <= value <= (1 << 63) - 1, "fault integer")


def _wait(start, end, through):
    return dict(request_at=start, resolved_at=end, wait_ms=None if end is None else end - start,
                observed_wait_ms=(through if end is None else end) - start,
                censored=end is None)


def cycle_faults(order, attempted, reports, proof, through, tick, gap_ticks):
    """Consume verified report objects, retaining receipt-time, not venue-time, semantics.

    Stop-price deviation is a diagnostic against the last confirmed stop, not a
    fee or an additional cash loss. A request without resolution stays censored.
    """
    _uint(attempted)
    _uint(through)
    _uint(gap_ticks)
    _require(through >= attempted and type(tick) is Fraction and tick > 0, "fault scope")
    _require(order.side in ("BUY", "SELL") and type(order.quantity) is int
             and order.quantity > 0, "fault order")
    sign = 1 if order.side == "BUY" else -1
    token = proof.token
    filled = position = 0
    phase = "SUBMITTED"
    stop = None
    last = attempted
    cancel = reduction = episode = None
    episodes = []
    stop_fills = []
    seen = {}
    signed = adverse = beyond_gap = Fraction(0)
    for seq, report in enumerate(reports, 1):
        _uint(report.at)
        _require(report.token == token and report.seq == seq
                 and last <= report.at <= through, "fault report ordering")
        at = last = report.at
        action, fact = report.action, report.deal
        if fact is not None:
            signature = (fact, action, report.stop, report.protected)
            if fact.identity in seen:
                _require(seen[fact.identity] == signature, "fault duplicate deal")
                continue
            seen[fact.identity] = signature
        if action == "ACK":
            phase = "WORKING"
        elif action == "CANCEL_REQUEST":
            _require(cancel is None and phase in ("WORKING", "PARTIAL"), "fault cancel")
            cancel = dict(start=at, end=None, resolution=None,
                          requested_steps=order.quantity - filled, entry_steps=0)
            phase = "CANCEL_PENDING"
        elif action in ("CANCELLED", "EXPIRED", "REJECTED"):
            phase = str(action)
            if cancel is not None and cancel["end"] is None:
                cancel.update(end=at, resolution=phase)
        elif action == "REDUCE":
            _require(position and reduction is None, "fault reduction")
            reduction = dict(start=at, end=None, resolution=None)
        elif action == "TRIGGER":
            _require(position and stop and episode is None, "fault trigger")
            episode = dict(start=at, first_fill=None, end=None, resolution=None,
                           trigger_without_fill=True)
        elif action == "REPLACED":
            _require(position and report.stop, "fault confirmed stop")
            stop = report.stop
        elif action in ("ENTRY", "EXIT", "STOP"):
            _require(fact is not None and fact.kind == "FILL" and type(fact.steps) is int
                     and fact.steps and type(fact.ticks) is int and fact.ticks > 0,
                     "fault fill")
            qty = abs(fact.steps)
            if action == "ENTRY":
                _require(fact.steps * sign > 0 and filled + qty <= order.quantity,
                         "fault entry")
                if cancel is not None and cancel["end"] is None:
                    cancel["entry_steps"] += qty
                filled += qty
                position += fact.steps
                if filled == order.quantity:
                    phase = "FILLED"
                    if cancel is not None and cancel["end"] is None:
                        cancel.update(end=at, resolution=phase)
                elif phase == "WORKING":
                    phase = "PARTIAL"
            else:
                _require(fact.steps * sign < 0 and abs(position) >= qty and stop,
                         "fault exit")
                if action == "STOP":
                    if episode is None:
                        episode = dict(start=at, first_fill=None, end=None, resolution=None,
                                       trigger_without_fill=False)
                    if episode["first_fill"] is None:
                        episode["first_fill"] = at
                    deviation = sign * (stop - fact.ticks)
                    amount = deviation * qty * tick
                    excess = max(0, deviation - gap_ticks) * qty * tick
                    signed += amount
                    adverse += max(Fraction(0), amount)
                    beyond_gap += excess
                    stop_fills.append(dict(identity=fact.identity, report_seq=seq, receipt_at=at,
                                           quantity=qty, confirmed_stop_ticks=stop,
                                           fill_ticks=fact.ticks, deviation_ticks=deviation,
                                           signed_deviation=str(amount), beyond_gap=str(excess)))
                position += fact.steps
                if not position:
                    if episode is not None:
                        episode.update(end=at, resolution=str(action))
                        episodes.append(episode)
                        episode = None
                    if reduction is not None and reduction["end"] is None:
                        reduction.update(end=at, resolution=str(action))
            stop = report.stop
    _require((phase, filled, position, stop, len(reports)) == (
        proof.phase, proof.filled, proof.position, proof.stop, proof.watermark),
        "fault proof mismatch")
    if episode is not None:
        episodes.append(episode)
    cancel_result = None if cancel is None else dict(
        **_wait(cancel["start"], cancel["end"], through), resolution=cancel["resolution"],
        requested_steps=cancel["requested_steps"],
        entry_steps_reported_while_pending=cancel["entry_steps"],
        cancellation_confirmed=cancel["resolution"] == "CANCELLED")
    reduce_result = None if reduction is None else dict(
        **_wait(reduction["start"], reduction["end"], through), resolution=reduction["resolution"])
    stops = [dict(**_wait(e["start"], e["end"], through), first_fill_at=e["first_fill"],
                  first_fill_wait_ms=(None if e["first_fill"] is None
                                      else e["first_fill"] - e["start"]),
                  trigger_without_fill=e["trigger_without_fill"], resolution=e["resolution"])
             for e in episodes]
    return dict(token=token, phase=phase, filled_steps=filled, position_steps=position,
                observed_through=through, cancellation=cancel_result, reduction=reduce_result,
                stop_episodes=stops, stop_fills=stop_fills, signed_stop_deviation=str(signed),
                adverse_stop_deviation=str(adverse), beyond_configured_gap=str(beyond_gap),
                additional_cash_adjustment=False)


def _timeouts(db, tokens):
    """Count recorded watchdog events, not inferred independent feed outages."""
    result = {token: [] for token in tokens}
    for at, raw in db.execute(
        """SELECT at,reason FROM audit WHERE reason LIKE '["observation timeout",%' ORDER BY seq"""
    ):
        row = json.loads(raw)
        _require(type(row) is list and len(row) == 3 and row[1] in result, "fault timeout")
        event = row[2]
        _uint(event)
        _uint(at)
        _require(event <= at, "fault timeout clock")
        result[row[1]].append((at, at - event))
    return {token: dict(events=len(rows), first_at=rows[0][0] if rows else None,
                        max_observed_age_ms=max((age for _, age in rows), default=None))
            for token, rows in result.items()}


def fault_report(registry, attempt, *, expected_tip, artifacts, gate):
    """Resolve the original store at a registered synthetic terminal without writing.

    Missing store evidence is unavailable. A failed or open path can still have
    observed reports, but they never authorize flatness or a hypothetical net.
    """
    from grog.v2.comparisons import classify_stored
    from grog.v2.cycle_history import _load, genesis
    from grog.v2.lifecycle import Lifecycle, Report
    from grog.v2.recovery_pin import _checkpoint, idle_pin
    from grog.v2.risk import Gate
    from grog.v2.trial_run import _identity, _verify_artifact, _verify_claim, read_receipt

    receipt = read_receipt(registry, attempt, expected_tip=expected_tip, artifacts=artifacts)
    body = _verify_artifact(artifacts, attempt, receipt, registry.plan)
    claim = _verify_claim(registry, attempt, body)
    terminal_class = ("interrupted_trial" if body["reason"] == "interrupted trial"
                      else classify_stored(body))
    result = dict(schema="synthetic-fault-report-v1", attempt=attempt, artifact=receipt.artifact,
                  registry=expected_tip, terminal_class=terminal_class,
                  outcome=receipt.outcome, reason=body["reason"],
                  qualified=False, net=None, loss_over_initial_risk=None, cycles=None,
                  coverage="unavailable",
                  raw_depth_available=False)
    if body.get("store") is None or claim.get("schema") != "trial-claim-v2":
        return result
    _require(type(gate) is Gate and not gate.path.is_symlink()
             and claim["gate"] == _identity(gate.path) and claim["policy"] == gate.policy.key,
             "fault original store identity")
    uri = gate.path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db, db:
        db.execute("BEGIN")
        _require(claim["gate"] == _identity(gate.path)
                 and db.execute("PRAGMA application_id").fetchone() == (1196577585,)
                 and db.execute("PRAGMA user_version").fetchone() == (1,)
                 and db.execute("SELECT policy FROM control").fetchall() == [(gate.policy.key,)],
                 "fault original store identity")
        if result["terminal_class"] == "no_signal":
            _require(body["store"] == idle_pin(db, gate.policy.key), "fault store mismatch")
            return result | dict(coverage="verified idle", net="0", cycles=[],
                                 loss_over_initial_risk=[])
        rows = db.execute("SELECT token FROM outbox").fetchall()
        _require(len(rows) == 1, "fault active cycle")
        life = Lifecycle(gate, rows[0][0])
        _require(body["store"] == _checkpoint(life, db), "fault store mismatch")
        view = life.inspect(db)
        head = genesis(gate.policy)
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='cycle_head'").fetchone():
            head, = db.execute("SELECT tip FROM cycle_head").fetchone()
        _require(body.get("archive", head) == head, "fault archive mismatch")
        history = _load(db, gate, head)
        tick, gap = gate.policy.book.tick_value, gate.policy.gap_ticks
        reports = []
        for row in history.cycles:
            c = row.closed
            if c.proof.token == life.token:
                continue
            through = max(row.control_clock, c.report_at, (c.last_quote or (0, 0))[1])
            reports.append(cycle_faults(c.request, c.attempted_at,
                                        tuple(Report.decode(raw) for _, raw in row.reports),
                                        c.proof, through, tick, gap))
        (order, _, attempted), _ = life._context(db)
        through, = db.execute("SELECT clock FROM control").fetchone()
        through = max(through, view.at, db.execute("SELECT max(at) FROM audit").fetchone()[0] or 0,
                      db.execute("SELECT max(at) FROM quotes").fetchone()[0] or 0)
        events = tuple(Report.decode(raw) for raw, in db.execute(
            "SELECT body FROM reports ORDER BY seq"))
        reports.append(cycle_faults(order, attempted, events, view, through, tick, gap))
        timeout = _timeouts(db, {row["token"] for row in reports})
        for row in reports:
            row["watchdog"] = timeout[row["token"]]
        result.update(cycles=reports, coverage="observed reports", current_unknown=view.unknown,
                      current_pending=view.pending, current_position=view.position)
        if "economics" in body and not (view.position or view.pending or view.unknown
                                        or view.breach or body.get("unresolved")):
            result.update(coverage="reconciled", net=body["economics"]["net"],
                          loss_over_initial_risk=body["loss_over_initial_risk"])
    return result
