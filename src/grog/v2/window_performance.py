"""Exact synthetic window diagnostics; never a continuous-account or release claim."""

import json
import sqlite3
from collections import Counter
from contextlib import closing
from dataclasses import asdict, dataclass
from fractions import Fraction
from itertools import chain


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _uint(value):
    _require(type(value) is int and 0 <= value <= (1 << 63) - 1, "performance clock")


@dataclass(frozen=True, slots=True)
class Session:
    start: int
    end: int
    day: int | None
    week: int | None
    full: bool


@dataclass(frozen=True, slots=True)
class Cycle:
    start: int
    end: int
    cash: Fraction
    fills: tuple  # (receipt time, signed steps, ticks), unique archived fills


def _cycle(cycle, opening, tick):
    gross = turnover = Fraction(0)
    position = exposed = step_ms = largest = sign = 0
    last = cycle.start
    for at, steps, price in cycle.fills:
        _uint(at)
        _uint(price)
        _require(last <= at <= cycle.end and type(steps) is int and steps and price > 0,
                 "performance fill")
        if position:
            exposed += at - last
            step_ms += abs(position) * (at - last)
        if not sign:
            sign = 1 if steps > 0 else -1
        _require(position * sign >= 0 and (position + steps) * sign >= 0,
                 "performance inventory")
        _require(position or not largest, "performance reentry")
        position += steps
        largest = max(largest, abs(position))
        flow = steps * price * tick
        gross -= flow
        turnover += abs(flow)
        last = at
    _require(not position, "performance open cycle")
    net = cycle.cash - opening
    fees = gross - net
    _require(fees >= 0 and (cycle.fills or net == 0), "performance cash reconciliation")
    return dict(gross=gross, fees=fees, net=net, turnover=turnover, exposure_ms=exposed,
                step_ms=step_ms, largest_position=largest, submitted=1, trips=int(bool(sign)),
                unfilled=int(not sign), long_net=net if sign == 1 else Fraction(0),
                short_net=net if sign == -1 else Fraction(0))


_SUMS = ("gross", "fees", "net", "turnover", "exposure_ms", "step_ms", "submitted", "trips",
         "unfilled", "long_net", "short_net")
_MONEY = frozenset(("gross", "fees", "net", "turnover", "long_net", "short_net"))


def _total(rows):
    return {**{k: sum(row[k] for row in rows) for k in _SUMS},
            "largest_position": max((row["largest_position"] for row in rows), default=0)}


def _wire(row):
    return {k: str(v) if isinstance(v, Fraction) or k in _MONEY else v for k, v in row.items()}


def _drawdown(start, end, opening, cash, marks):
    """Observed high-water to observed recovery; no intrainterval price interpolation."""
    peak, peak_at = opening, start
    loss = fraction = Fraction(0)
    longest = recovered = longest_recovery = 0
    underwater = False
    for at, equity in chain(marks, ((end - 1, cash),)):
        if equity < peak:
            underwater = True
            loss = max(loss, peak - equity)
            fraction = max(fraction, (peak - equity) / peak)
            longest = max(longest, at - peak_at)
        else:
            if underwater:
                recovered += 1
                longest_recovery = max(longest_recovery, at - peak_at)
                longest = max(longest, at - peak_at)
            peak, peak_at, underwater = equity, at, False
    return dict(scope="window-local", peak=str(peak), loss=str(loss), fraction=str(fraction),
                longest_underwater_ms=longest, recovered_episodes=recovered,
                longest_recovery_ms=longest_recovery,
                open_peak_at=peak_at if underwater else None,
                open_underwater_ms=end - 1 - peak_at if underwater else 0,
                observed_through=end - 1, interpolated=False)


def _period(start, end, opening, cash, rows, marks):
    total = _total(rows)
    _require(opening + total["net"] == cash, "performance period reconciliation")
    equities = [opening, cash, *marks]
    return dict(start=start, end=end, opening=opening, closing=cash, minimum=min(equities),
                maximum=max(equities), return_fraction=(total["net"] / opening
                    if opening > 0 else None), mark_count=len(marks), **total)


def _groups(rows, key, expected):
    if expected is None:
        return None
    groups = {}
    for row in rows:
        label = row[key]
        groups.setdefault(label, []).append(row)
    result = []
    for label, items in groups.items():
        total = _total(items)
        opening, cash = items[0]["opening"], items[-1]["closing"]
        _require(cash - opening == total["net"], "performance group reconciliation")
        result.append(dict(period=label, start=items[0]["start"], end=items[-1]["end"],
                           opening=opening, closing=cash, minimum=min(r["minimum"] for r in items),
                           maximum=max(r["maximum"] for r in items),
                           return_fraction=total["net"] / opening if opening > 0 else None,
                           sessions=len(items), complete_scheduled_period=(
                               len(items) == expected[label] and all(r["full"] for r in items)),
                           **total))
    return result


def _tail(rows):
    """Descriptive worst 5% nonnegative session losses, not a calibrated tail forecast."""
    losses = sorted((max(Fraction(0), -r["net"]) for r in rows if r["full"]), reverse=True)
    n = len(losses)
    count = (n + 19) // 20
    enough = n >= 100  # five observations in the 5% tail at minimum
    return dict(definition="mean of largest ceil(5% * n) nonnegative full-session losses",
                sessions=n, excluded_partial_sessions=len(rows) - n, tail_count=count,
                worst_loss=str(losses[0]) if n else None,
                mean_loss=str(sum(losses[:count], Fraction(0)) / count) if enough else None,
                reason=None if enough else "fewer than 100 full sessions", qualified=False)


def summarize_window(start, end, opening, cash, tick, sessions, cycles, marks, *,
                     day_counts=None, week_counts=None):
    """All periods are window slices. Boundary equity is known only while flat."""
    _uint(start)
    _uint(end)
    _require(start < end and all(type(v) is Fraction for v in (opening, cash, tick))
             and opening > 0 and tick > 0, "performance window")
    _require(type(sessions) is tuple and sessions and type(cycles) is tuple
             and type(marks) is tuple, "performance observations")
    _require((day_counts is None) == (week_counts is None), "performance period calendar")
    last = start
    previous_day = previous_week = -1
    for session in sessions:
        _require(type(session) is Session and type(session.full) is bool,
                 "performance session")
        _uint(session.start)
        _uint(session.end)
        _require(last <= session.start < session.end <= end, "performance session order")
        last = session.end
        if day_counts is None:
            _require(session.day is None and session.week is None, "performance period calendar")
        else:
            _uint(session.day)
            _uint(session.week)
            _require(previous_day <= session.day and previous_week <= session.week
                     and session.day in day_counts and session.week in week_counts,
                     "performance period calendar")
            previous_day, previous_week = session.day, session.week
    last = start
    for at, equity in marks:
        _uint(at)
        _require(last <= at < end and type(equity) is Fraction, "performance mark order")
        last = at
    _require((marks[-1][1] if marks else opening) == cash, "performance closing mark")
    last, prior, values = start, opening, []
    for cycle in cycles:
        _require(type(cycle) is Cycle and type(cycle.cash) is Fraction
                 and type(cycle.fills) is tuple, "performance cycle")
        _uint(cycle.start)
        _uint(cycle.end)
        _require(last <= cycle.start <= cycle.end < end, "performance cycle order")
        values.append(_cycle(cycle, prior, tick))
        last, prior = cycle.end, cycle.cash
    _require(prior == cash, "performance closing cash")
    result = dict(totals=_wire(_total(values)),
                  drawdown=_drawdown(start, end, opening, cash, marks),
                  sessions=None, days=None, weeks=None, tail=None, period_coverage="unavailable",
                  qualified=False, continuity_verified=False, external_flow="0")
    # Do not impute a session-end mark or transfer all P&L to the exit session.
    ci = mi = 0
    prior = opening
    rows = []
    for session in sessions:
        assigned, observations = [], []
        closing_cash = prior
        while ci < len(cycles) and cycles[ci].start < session.end:
            cycle = cycles[ci]
            if cycle.start < session.start or cycle.end >= session.end:
                return result | {"period_coverage": "cycle crosses a session boundary"}
            assigned.append(values[ci])
            closing_cash = cycle.cash
            ci += 1
        while mi < len(marks) and marks[mi][0] < session.end:
            _require(marks[mi][0] >= session.start, "performance mark outside session")
            observations.append(marks[mi][1])
            mi += 1
        row = _period(session.start, session.end, prior, closing_cash, assigned, observations)
        rows.append(row | dict(day=session.day, week=session.week, full=session.full,
                               idle=not assigned, no_exposure=row["trips"] == 0))
        prior = closing_cash
    if ci != len(cycles):
        return result | {"period_coverage": "cycle outside scheduled sessions"}
    _require(mi == len(marks) and prior == cash, "performance period coverage")
    days, weeks = _groups(rows, "day", day_counts), _groups(rows, "week", week_counts)

    def worst(items):
        full = [] if items is None else [r["net"] for r in items if r["complete_scheduled_period"]]
        return str(min(full)) if full else None
    scheduled = sum(s.end - s.start for s in sessions)
    exposure = Fraction(result["totals"]["exposure_ms"], scheduled)
    return result | dict(period_coverage="flat boundaries", sessions=[_wire(r) for r in rows],
                         days=None if days is None else [_wire(r) for r in days],
                         weeks=None if weeks is None else [_wire(r) for r in weeks],
                         idle_sessions=sum(r["idle"] for r in rows),
                         no_exposure_sessions=sum(r["no_exposure"] for r in rows),
                         scheduled_ms=scheduled,
                         exposure_fraction=str(exposure),
                         worst_session_net=str(min(r["net"] for r in rows)),
                         worst_day_net=worst(days), worst_week_net=worst(weeks), tail=_tail(rows))


def _scored_entries(db, history):
    """Recover every submitted cycle's original trigger, not just the first fill."""
    from grog.v2.execution_profile import base_profile

    profile = base_profile(db)
    _require(profile is not None and history.cycles, "scored opening proof")
    entries = []
    for index, cycle in enumerate(history.cycles):
        if index == 0:
            seq = profile.trigger_seq
        else:
            bound = db.execute("SELECT quote_body FROM cycle_bindings WHERE token=?",
                               (cycle.closed.proof.token,)).fetchone()
            _require(bound is not None, "scored rotation binding")
            seq, digest, at, _source = json.loads(bound[0])
            _require(at == cycle.created_at and db.execute(
                "SELECT digest,at FROM quotes WHERE seq=?", (seq,)
            ).fetchone() == (digest, at), "scored rotation observation")
        quote = db.execute("SELECT digest,at FROM quotes WHERE seq=?", (seq,)).fetchone()
        _require(quote is not None and quote[1] == cycle.created_at
                 and (not entries or (seq > entries[-1]["sequence"]
                      and quote[1] > entries[-1]["available_ms"])), "scored entry observation")
        entries.append(dict(sequence=seq, available_ms=quote[1], quote_digest=quote[0]))
    return tuple(entries)


def _performance_evidence(registry, attempt, *, expected_tip, artifacts, gate, source, sessions,
                          event_calendar=None, segments=None):
    """Return the report and private proof from the same original-store snapshot."""
    from grog.v2.cycle_history import _load
    from grog.v2.cycle_statement import _flows
    from grog.v2.domain import _digest
    from grog.v2.lifecycle import Lifecycle
    from grog.v2.marked_statement import _bound_marks, mark_payload
    from grog.v2.recovery_pin import _checkpoint, idle_pin
    from grog.v2.research import input_pin
    from grog.v2.research_input import _segment_sources, calendar_pin, contract_pin, scope_pin
    from grog.v2.risk import CarriedRisk, Gate
    from grog.v2.trial_run import (
        _identity,
        _registered,
        _trip,
        _verify_artifact,
        _verify_claim,
        read_receipt,
    )
    from grog.v2.trip_diagnostics import trip_diagnostics

    receipt = read_receipt(registry, attempt, expected_tip=expected_tip, artifacts=artifacts)
    plan = registry.plan
    body = _verify_artifact(artifacts, attempt, receipt, plan)
    claim = _verify_claim(registry, attempt, body)
    registered = _registered(registry, expected_tip, attempt).manifest
    part = plan.partition(registered.phase, registered.fold)
    window = part.window
    manifests, rewarm = _segment_sources(source, segments)
    digests = tuple(m.input_sha256 for m in manifests)
    _require(type(gate) is Gate and source.contract == gate.policy.book.contract
             and rewarm is None and plan.holdout.digest not in digests
             and input_pin(digests) == part.digest and all(scope_pin(m) == plan.scope
                 and contract_pin(m) == dict(registered.pins)["contract"] for m in manifests)
             and calendar_pin(source, sessions, segments=segments, event_calendar=event_calendar)
             == plan.calendar, "performance calendar or input binding")
    result = dict(schema="synthetic-window-performance-v1", attempt=attempt,
                  artifact=receipt.artifact,
                  registry=expected_tip, outcome=receipt.outcome, reason=body["reason"],
                  coverage="unavailable", performance=None, qualified=False)
    proof = dict(body=body, claim=claim, manifest=registered)
    if body.get("store") is None or claim.get("schema") != "trial-claim-v2":
        return result, proof
    _require(not gate.path.is_symlink() and claim["gate"] == _identity(gate.path)
             and claim["policy"] == gate.policy.key, "performance original store identity")
    policy = gate.policy
    opening = Fraction(policy.book.initial)
    periods = policy.risk_periods
    selected = tuple(Session(max(s.start, window.start), min(s.end, window.end),
                             periods[i][0] if periods else None, periods[i][1] if periods else None,
                             window.start <= s.start and s.end <= window.end)
                     for i, s in enumerate(sessions)
                     if s.start < window.end and s.end > window.start)
    day_counts = Counter(pair[0] for pair in periods) if periods else None
    week_counts = Counter(pair[1] for pair in periods) if periods else None
    cycles, marks, trips = (), (), ()
    history = first_entry = None
    scored_entries = ()
    breaches = Counter()
    cash = opening
    uri = gate.path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db, db:
        db.execute("BEGIN")
        _require(claim["gate"] == _identity(gate.path)
                 and db.execute("PRAGMA application_id").fetchone() == (1196577585,)
                 and db.execute("PRAGMA user_version").fetchone() == (1,)
                 and db.execute("SELECT policy FROM control").fetchall() == [(policy.key,)],
                 "performance original store identity")
        raw, clock = db.execute("SELECT carried,clock FROM control WHERE id=1").fetchone()
        carry = CarriedRisk.from_json(raw) if raw is not None else None
        data = asdict(carry) if carry else None
        if data is not None and data["risk_anchor_ms"] is None:
            data.pop("risk_anchor_ms")
        _require(body["opening_carry"] == _digest(["trial-carry-v1", data]),
                 "performance carry binding")
        if carry is not None and carry.prior_end_ms is not None:
            _require(carry.next_scope == policy.book.scope
                     and type(clock) is int and clock >= max(carry.prior_end_ms,
                                                            carry.risk_anchor_ms or 0),
                     "performance carry scope or clock")
        if body["reason"] == "no signal":
            _require(body["store"] == idle_pin(db, policy.key), "performance store mismatch")
            _require(_bound_marks(db, policy.key)["count"] == 0, "performance idle marks")
        else:
            tokens = db.execute("SELECT token FROM outbox").fetchall()
            _require(len(tokens) == 1, "performance active cycle")
            life = Lifecycle(gate, tokens[0][0])
            _require(body["store"] == _checkpoint(life, db), "performance store mismatch")
            view = life.inspect(db)
            if ("economics" not in body or view.position or view.pending or view.unknown
                    or view.breach or body.get("unresolved")
                    or body.get("mark_schema") != "mark-v2"):
                return result, proof
            history = _load(db, gate, body["archive"])
            _require(history.cycles and history.cycles[-1].closed.proof.token == life.token
                     and life._closed_cycle(db, history.cycles[-1].closed.proof)
                     == history.cycles[-1].closed, "performance archive tail")
            if "common_scoring" in body:
                scored_entries = _scored_entries(db, history)
                first_entry = {k: scored_entries[0][k] for k in ("sequence", "available_ms")}
            trips = _flows(policy, history)
            _require([_trip(t) for t in trips] == body["trips"],
                     "performance archived economics")
            cash = history.cash
            _require(cash == Fraction(body["cash"]), "performance archived cash")
            cycles = tuple(Cycle(c.closed.attempted_at, c.closed.report_at, c.closed.proof.cash,
                                 tuple((f.at, f.steps, f.ticks) for f in c.closed.facts
                                       if f.kind == "FILL")) for c in history.cycles)
            _require(_bound_marks(db, policy.key) == body["mark_evidence"],
                     "performance bound marks")
            tip = _digest(["fixture-marks-v1", history.cycles[0].closed.proof.token])
            found = []
            for at, raw in db.execute(
                """SELECT at,reason FROM audit WHERE reason LIKE '["mark-v1",%' ORDER BY seq"""
            ):
                row = json.loads(raw)
                tip = _digest([tip, at, mark_payload(row, bind_reasons=False)])
                breaches.update(row[-1])
                found.append((at, Fraction(row[8]) * Fraction(policy.book.quantum)))
            _require(tip == body["marks"]["tip"] and len(found) == body["marks"]["count"],
                     "performance marked path")
            _require(dict(breaches) == body.get("breached_mark_counts"),
                     "performance mark breach counts")
            marks = tuple(found)
    performance = summarize_window(window.start, window.end, opening, cash, policy.book.tick_value,
                                   selected, cycles, marks, day_counts=day_counts,
                                   week_counts=week_counts)
    if "economics" in body:
        _require(all(performance["totals"][k] == body["economics"][k]
                     for k in ("gross", "fees", "net", "turnover")), "performance total mismatch")
    diagnostics = trip_diagnostics(trips, len(marks), breaches)
    _require(diagnostics["trips"] == performance["totals"]["trips"]
             and Fraction(diagnostics["net_wins"]) - Fraction(diagnostics["net_losses"])
             == Fraction(performance["totals"]["net"]), "performance trip diagnostics")
    performance["trip_diagnostics"] = diagnostics
    report = result | dict(coverage="verified flat terminal", performance=performance,
                           currency=policy.book.contract.account_currency,
                           carried=carry is not None)
    return report, proof | dict(opening=opening, cash=cash, marks=marks, carry=carry,
                                history=history, first_entry=first_entry,
                                scored_entries=scored_entries)


def performance_report(registry, attempt, *, expected_tip, artifacts, gate, source, sessions,
                       event_calendar=None, segments=None):
    """Reconstruct a claimed synthetic terminal from its original read-only store."""
    return _performance_evidence(
        registry, attempt, expected_tip=expected_tip, artifacts=artifacts, gate=gate,
        source=source, sessions=sessions, event_calendar=event_calendar, segments=segments)[0]
