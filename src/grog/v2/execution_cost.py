"""Versioned single-currency fill attribution, separate from accounting and dispatch."""

import json
from fractions import Fraction

COST_SCHEMA = "cost-attribution-v2"
EXIT_COST_SCHEMA = "cost-attribution-v3"
MANAGEMENT_COST_SCHEMA = "cost-attribution-v4"
COST_SCHEMAS = (COST_SCHEMA, EXIT_COST_SCHEMA, MANAGEMENT_COST_SCHEMA)
_FIELDS = (
    "token", "identity", "action", "report_seq", "report_at", "fill_at", "side", "quantity",
    "fill", "multiplier", "conversion", "decision_at", "decision_quote_at", "decision_bid",
    "decision_ask", "arrival_seq", "arrival_at", "arrival_bid", "arrival_ask",
)


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _integer(value, minimum=0):
    _check(type(value) is int and minimum <= value <= (1 << 63) - 1, "cost integer")


def _quote(bid, ask):
    _integer(bid, 1)
    _integer(ask, bid + 1)


def _multiplier(value):
    _check(type(value) is str and 0 < len(value) <= 128, "cost multiplier")
    try:
        result = Fraction(value)
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError("cost multiplier") from exc
    _check(result > 0 and str(result) == value, "cost multiplier")
    return result


def attribute_execution(rows, *, schema=COST_SCHEMA):
    """Exact known components; absent decision/arrival evidence is never imputed.

    All values are account-currency amounts for the current single-currency book.
    Gross and turnover are independently reconstructed from actual signed fills.
    Charges and opportunity cost are not part of execution shortfall.
    """
    _check(schema in COST_SCHEMAS, "cost schema")
    new = schema != COST_SCHEMA
    management = schema == MANAGEMENT_COST_SCHEMA
    fields = _FIELDS + (("decision_kind", "decision_seq") if new else ())
    _check(type(rows) in (tuple, list), "cost rows")
    result = []
    seen = set()
    positions = {}
    stop_decisions = {}
    reduction_decisions = {}
    last = {}
    gross = turnover = Fraction(0)
    known = dict(spread=Fraction(0), delay=Fraction(0), execution=Fraction(0))
    coverage = dict(spread=0, delay=0, execution=0)
    complete = 0
    for row in rows:
        _check(type(row) is dict and set(fields) <= set(row), "cost row")
        item = {key: row[key] for key in fields}
        token, identity = item["token"], item["identity"]
        _check(all(type(x) is str and x for x in (token, identity)), "cost identity")
        _check(identity not in seen, "duplicate cost fill")
        seen.add(identity)
        action, sign, qty = item["action"], item["side"], item["quantity"]
        _check(action in ("ENTRY", "EXIT", "STOP") and type(sign) is int
               and sign in (-1, 1), "cost action")
        for field in ("report_seq", "quantity", "fill"):
            _integer(item[field], 1)
        for field in ("report_at", "fill_at"):
            _integer(item[field])
        prior_seq, prior_at = last.get(token, (0, 0))
        _check(item["report_seq"] > prior_seq and prior_at <= item["report_at"]
               and item["fill_at"] <= item["report_at"], "cost chronology")
        last[token] = (item["report_seq"], item["report_at"])
        position = positions.get(token, 0)
        next_position = position + sign * qty
        if action == "ENTRY":
            _check(position * sign >= 0, "cost entry direction")
        else:
            _check(position * sign < 0 and abs(position) >= qty, "cost exit quantity")
        positions[token] = next_position
        _check(item["conversion"] == "1", "unsupported cost FX")
        unit = qty * _multiplier(item["multiplier"])
        signed_flow = sign * item["fill"] * unit
        gross -= signed_flow
        turnover += abs(signed_flow)
        decision = tuple(item[k] for k in ("decision_at", "decision_quote_at", "decision_bid",
                                            "decision_ask"))
        arrival = tuple(item[k] for k in ("arrival_seq", "arrival_at",
                                          "arrival_bid", "arrival_ask"))
        components = dict(spread=None, delay=None, execution=None)
        kind = item.get("decision_kind") if new else None
        decision_seq = item.get("decision_seq")
        if new:
            if action == "ENTRY":
                _check(kind == "entry" and decision_seq is None, "cost decision kind")
            elif kind is not None:
                allowed = (("STOP", "stop"), ("EXIT", "target"))
                if management:
                    allowed += (("EXIT", "management"),)
                _check((action, kind) in allowed, "cost decision kind")
                _integer(decision_seq, 1)
            else:
                _check(decision_seq is None, "unbound exit decision")
        if new and action == "STOP":
            stop_identity = (kind, decision_seq, decision)
            _check(stop_decisions.setdefault(token, stop_identity) == stop_identity,
                   "changed stop benchmark")
        if management and action == "EXIT" and kind != "target":
            reduction_identity = (kind, decision_seq, decision)
            _check(reduction_decisions.setdefault(token, reduction_identity) == reduction_identity,
                   "changed reduction benchmark")
        if not next_position:
            stop_decisions.pop(token, None)
            reduction_decisions.pop(token, None)
        bound = action == "ENTRY" or kind is not None
        if bound:
            at, observed, bid, ask = decision
            _integer(at)
            _integer(observed)
            _quote(bid, ask)
            _check(observed <= at <= item["fill_at"]
                   and (action != "ENTRY" and kind != "management" or at < item["fill_at"]),
                   "cost decision chronology")
            midpoint = Fraction(bid + ask, 2)
            q = ask if sign == 1 else bid
            components["spread"] = sign * (q - midpoint) * unit
        else:
            _check(all(x is None for x in decision), "unbound exit decision")
        if any(x is not None for x in arrival):
            seq, at, bid, ask = arrival
            _integer(seq, 1)
            _integer(at)
            _quote(bid, ask)
            _check(at == item["fill_at"], "cost arrival chronology")
            a = ask if sign == 1 else bid
            components["execution"] = sign * (item["fill"] - a) * unit
            if decision_seq is not None:
                _check(decision_seq <= seq and (kind != "management" or decision_seq < seq),
                       "cost decision sequence")
                if decision_seq == seq:
                    _check(decision[0] == at and decision[2:] == (bid, ask),
                           "cost same-quote decision")
            if bound:
                components["delay"] = sign * (a - q) * unit
        if kind == "target":
            _check(decision_seq == item["arrival_seq"] and decision[0] == item["arrival_at"],
                   "cost target binding")
        for name, value in components.items():
            if value is not None:
                known[name] += value
                coverage[name] += 1
        total = None
        if all(x is not None for x in components.values()):
            total = sum(components.values(), Fraction(0))
            _check(total == sign * (item["fill"] - midpoint) * unit, "cost identity")
            complete += 1
        result.append({**item, **{k: None if v is None else str(v) for k, v in components.items()},
                       "shortfall": None if total is None else str(total)})
    _check(not any(positions.values()), "cost inventory not flat")
    return {"rows": result, "gross": str(gross), "turnover": str(turnover),
            "shortfall": str(sum(known.values(), Fraction(0)))
            if complete == len(result) and result else "unknown",
            "coverage": {**coverage, "complete": complete, "fills": len(result)},
            "known_components": {k: str(v) if coverage[k] else None for k, v in known.items()},
            "fx_basis": "single-currency", "qualified": False}


def _exit_benchmarks(db, marks, quotes, *, management=False):
    """Audit events name the exact trigger report and its observed pre-fill quote."""
    receipts = {seq: at for seq, at in quotes.values()}
    found = {}
    for at, raw in db.execute(
        """SELECT at,reason FROM audit WHERE reason LIKE '["exit-benchmark-v1",%' ORDER BY seq"""
    ):
        row = json.loads(raw)
        _check(type(row) is list and len(row) == 9, "exit benchmark format")
        _, token, report_seq, kind, seq, observed, received, bid, ask = row
        kinds = ("stop", "target", "management") if management else ("stop", "target")
        _check(type(token) is str and token and kind in kinds, "exit benchmark identity")
        for value in (report_seq, seq):
            _integer(value, 1)
        for value in (at, observed, received):
            _integer(value)
        _quote(bid, ask)
        _check(observed <= received == at == receipts.get(seq)
               and marks.get(seq) == (token, at, bid, ask), "exit benchmark quote")
        key = token, report_seq
        _check(key not in found, "duplicate exit benchmark")
        found[key] = (kind, seq, received, observed, bid, ask)
    return found


def collect_execution(db, history, multiplier, spread, decode, *, schema=COST_SCHEMA):
    """Resolve archived unique fills against token-bound stored pre-fill marks.

    The caller supplies the already-verified archive and frozen friction model.
    Never use the previous quote as a substitute for a documented exit decision.
    """
    quotes = {}
    for seq, digest, at in db.execute("SELECT seq,digest,at FROM quotes"):
        _check(digest not in quotes, "duplicate cost quote")
        quotes[digest] = (seq, at)
    marks = {}
    for at, raw in db.execute(
        """SELECT at,reason FROM audit WHERE reason LIKE '["mark-v1",%' ORDER BY seq"""
    ):
        row = json.loads(raw)
        if row[3] == "before":
            _check(row[2] not in marks, "duplicate cost mark")
            marks[row[2]] = (row[1], at, row[6], row[7])
    _check(schema in COST_SCHEMAS, "cost schema")
    new = schema != COST_SCHEMA
    management = schema == MANAGEMENT_COST_SCHEMA
    benchmarks = _exit_benchmarks(db, marks, quotes, management=management) if new else {}
    evidence = []
    for archived in history.cycles:
        cycle = archived.closed
        token = cycle.proof.token
        fills = {fact.identity: fact for fact in cycle.facts if fact.kind == "FILL"}
        used = set()
        position = 0
        triggered = False
        stop_benchmark = None
        reduction_benchmark = None
        reduction_seen = False
        for n, raw in archived.reports:
            report = decode(raw)
            fact = report.deal
            action = report.action
            benchmark = benchmarks.pop((token, n), None)
            if benchmark is not None:
                kind = benchmark[0]
                _check(report.token == token and report.seq == n and report.at == benchmark[2]
                       and position and not triggered
                       and (kind, action) in (("stop", "TRIGGER"), ("stop", "STOP"),
                                              ("target", "EXIT"), ("management", "REDUCE")),
                       "exit benchmark report")
            if new and action == "TRIGGER" and not triggered:
                triggered, stop_benchmark = True, benchmark
            if management and action == "REDUCE":
                _check(not reduction_seen, "duplicate reduction report")
                reduction_seen, reduction_benchmark = True, benchmark
            if fact is None or fact.kind != "FILL":
                _check(benchmark is None or action in ("TRIGGER", "REDUCE"),
                       "exit benchmark fill")
                continue
            _check(report.token == token and report.seq == n and fills.get(fact.identity) == fact
                   and fact.fx is None, "archived cost fill")
            if fact.identity in used:
                _check(benchmark is None, "duplicate exit benchmark fill")
                continue
            used.add(fact.identity)
            arrival = quotes.get(fact.identity[4:]) if fact.identity.startswith("sim-") else None
            seq = at = bid = ask = None
            if arrival is not None and arrival[0] in marks:
                seq, at = arrival
                mark_token, mark_at, bid, ask = marks[seq]
                _check(mark_token == token and mark_at == at == fact.at, "cost arrival binding")
            if benchmark is not None:
                _check(seq == benchmark[1] and at == benchmark[2], "exit benchmark fill")
            if new and action == "STOP":
                if not triggered:
                    triggered, stop_benchmark = True, benchmark
                benchmark = stop_benchmark
            if management and action == "EXIT" and benchmark is None:
                benchmark = reduction_benchmark
            entry = action == "ENTRY"
            snap = cycle.snapshot
            decision_bid, decision_ask = spread(snap.bid, snap.ask) if entry else (None, None)
            decision_at = cycle.attempted_at if entry else None
            decision_quote_at = snap.quote_observed if entry else None
            kind, decision_seq = ("entry" if entry else None), None
            if benchmark is not None:
                kind, decision_seq, decision_at, decision_quote_at, decision_bid, decision_ask = (
                    benchmark)
            row = dict(
                token=token, identity=fact.identity, action=str(report.action), report_seq=n,
                report_at=report.at, fill_at=fact.at, side=1 if fact.steps > 0 else -1,
                quantity=abs(fact.steps), fill=fact.ticks, multiplier=str(multiplier),
                conversion="1", decision_at=decision_at, decision_quote_at=decision_quote_at,
                decision_bid=decision_bid, decision_ask=decision_ask,
                arrival_seq=seq, arrival_at=at, arrival_bid=bid, arrival_ask=ask,
            )
            if new:
                row.update(decision_kind=kind, decision_seq=decision_seq)
            evidence.append(row)
            position += fact.steps
            if not position:
                triggered, stop_benchmark = False, None
                reduction_seen, reduction_benchmark = False, None
        _check(used == fills.keys(), "missing archived cost fill")
    _check(not benchmarks, "orphan exit benchmark")
    return tuple(evidence)
