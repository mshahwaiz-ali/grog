"""Diagnostic execution-cost explanation. A midpoint is not a fill."""

from dataclasses import replace
from fractions import Fraction
from math import ceil, floor

from grog.v2.evaluation import (
    RoundTrip,
    SessionNet,
    Stress,
    bootstrap,
    drawdown,
    summarize,
)
from grog.v2.risk import _require


def _component(sign, later, earlier, quantity, multiplier, conversion):
    return sign * (later - earlier) * quantity * multiplier * conversion


def signed_shortfall(*, side, quantity, multiplier, midpoint, quote, arrival, fill,
                     conversion=None):
    """Price shortfall and its three parts. Missing quotes stay unknown."""
    _require(side in (-1, 1) and type(quantity) is int and quantity > 0, "shortfall")
    _require(type(multiplier) is Fraction and multiplier > 0, "multiplier")
    prices = {"midpoint": midpoint, "quote": quote, "arrival": arrival, "fill": fill}
    if any(value is None for value in prices.values()) or conversion is None:
        return {"status": "unknown", "cash": None, "qualified": False}
    _require(type(conversion) is Fraction and conversion > 0, "conversion")
    for value in prices.values():
        _require(type(value) is Fraction, "price")
    spread = _component(side, quote, midpoint, quantity, multiplier, conversion)
    delay = _component(side, arrival, quote, quantity, multiplier, conversion)
    execution = _component(side, fill, arrival, quantity, multiplier, conversion)
    total = _component(side, fill, midpoint, quantity, multiplier, conversion)
    _require(total == spread + delay + execution, "shortfall identity")
    return {"status": "explained", "shortfall": total, "spread": spread, "delay": delay,
            "execution": execution, "filled_at_midpoint": False, "qualified": False}


def attribute_fills(rows):
    """Recompute signed shortfall from stored quotes. A missing quote stays unknown."""
    _require(type(rows) in (tuple, list), "attribution")
    explained = []
    total = Fraction(0)
    complete = True
    names = ("side", "quantity", "decision_bid", "decision_ask", "arrival_bid",
             "arrival_ask", "fill", "multiplier", "conversion")
    for row in rows:
        _require(type(row) is dict and set(names) <= set(row), "attribution")
        row = {name: row[name] for name in names}
        side, quantity = row["side"], row["quantity"]
        _require(side in (-1, 1) and type(quantity) is int and quantity > 0, "attribution")
        prices = {name: row[name] for name in names[2:7]}
        if any(value is None for value in prices.values()):
            complete = False
            explained.append({**row, "status": "unknown"})
            continue
        for value in prices.values():
            _require(type(value) is int, "attribution")
        midpoint = Fraction(prices["decision_bid"] + prices["decision_ask"], 2)
        quote = Fraction(prices["decision_ask"] if side == 1 else prices["decision_bid"])
        arrival = Fraction(prices["arrival_ask"] if side == 1 else prices["arrival_bid"])
        found = signed_shortfall(
            side=side, quantity=quantity, multiplier=Fraction(row["multiplier"]),
            midpoint=midpoint, quote=quote, arrival=arrival, fill=Fraction(prices["fill"]),
            conversion=Fraction(row["conversion"]))
        total += found["shortfall"]
        explained.append({**row, "status": "explained", "spread": str(found["spread"]),
                          "delay": str(found["delay"]), "execution": str(found["execution"]),
                          "shortfall": str(found["shortfall"])})
    return {"shortfall": str(total) if complete and explained else "unknown",
            "rows": explained, "qualified": False}


def extra_cost_headroom(executable_gross, explicit_charges):
    """Headroom cannot become positive when executable gross is nonpositive."""
    _require(type(executable_gross) is Fraction and type(explicit_charges) is Fraction,
             "headroom")
    _require(explicit_charges >= 0, "charges")
    if executable_gross <= 0:
        return {"headroom": None, "reason": "nonpositive executable gross", "qualified": False}
    return {"headroom": executable_gross - explicit_charges, "reason": None, "qualified": False}


def widened_spread(bid, ask, multiplier):
    """Outward rounding, the same arithmetic as the stress friction model."""
    _require(type(bid) is int and type(ask) is int and ask > bid >= 1, "spread")
    _require(type(multiplier) is Fraction and multiplier > 0, "spread multiplier")
    width = (ask - bid) * multiplier
    low = floor((bid + ask - width) / 2)
    high = ceil((bid + ask + width) / 2)
    _require(high > low >= 1, "spread")
    return low, high


def spread_ladder(bid, ask):
    """Base, 1.5x and 2x. Equal rounded results are labelled, not treated as distinct."""
    multipliers = (("BASE", Fraction(1)), ("ADVERSE", Fraction(3, 2)), ("SEVERE", Fraction(2)))
    rows = tuple((name, multiplier, widened_spread(bid, ask, multiplier))
                 for name, multiplier in multipliers)
    coincident = [left[0] + "=" + right[0] for left, right in zip(rows, rows[1:], strict=False)
                  if left[2] == right[2]]
    return {"rows": rows, "coincident": tuple(coincident), "synthetic": True}


def loss_tail(losses, threshold):
    """Count the tail. A small count is insufficient and is not a confidence claim."""
    _require(type(losses) is tuple and type(threshold) is Fraction, "tail")
    found = tuple(loss for loss in losses if loss <= threshold)
    _require(all(type(loss) is Fraction for loss in losses), "tail")
    return {"count": len(found), "definition": threshold, "insufficient": len(found) < 20,
            "qualified": False}


def leave_one_out(quarters):
    """Four predeclared quarter nets. This does not choose a replacement sample."""
    _require(type(quarters) is tuple and len(quarters) == 4, "quarters")
    _require(all(type(value) is Fraction for value in quarters), "quarters")
    total = sum(quarters, Fraction(0))
    return tuple(total - value for value in quarters)


def paired_bootstrap(left, right, block=5):
    """Identical session dates, including idle sessions, for both strategies."""
    _require(type(left) is tuple and type(right) is tuple and len(left) == len(right) and left,
             "paired sessions")
    paired = []
    for first, second in zip(left, right, strict=True):
        _require(type(first) is SessionNet and type(second) is SessionNet, "paired sessions")
        _require(first.session_start == second.session_start, "paired coverage")
        trips = max(first.trips, second.trips)
        net = first.net - second.net
        _require(trips or net == 0, "paired idle mismatch")
        paired.append(SessionNet(first.session_start, net, trips))
    return bootstrap((tuple(paired),), block, draws=10_000, seed=4201)


def session_rows(sessions):
    """Every eligible session remains in the denominator, including idle ones."""
    _require(type(sessions) is tuple and sessions, "sessions")
    idle = sum(session.trips == 0 for session in sessions)
    net = sum((session.net for session in sessions), Fraction(0))
    return {"sessions": len(sessions), "idle": idle, "net": net, "qualified": False}


def correct_fee(trip, new_cost):
    """One replacement of an explicit charge. The replaced amount is not added again."""
    _require(type(trip) is RoundTrip and type(new_cost) is Fraction and new_cost >= 0,
             "fee correction")
    return replace(trip, costs=new_cost)


def diagnose(trips, *, opening, closing, unfilled=0, opportunity=None, conversion=Fraction(1)):
    """Recompute a synthetic result. Missing FX or a residual grants no cash claim."""
    _require(type(trips) is tuple and type(opening) is Fraction and type(closing) is Fraction,
             "diagnosis")
    _require(type(unfilled) is int and unfilled >= 0, "diagnosis")
    missing = []
    if conversion is None:
        missing.append("conversion")
    if unfilled and opportunity is None:
        missing.append("opportunity")
    elif opportunity is not None:
        _require(type(opportunity) is Fraction, "opportunity")
    if missing:
        return {"status": "unknown", "missing": tuple(missing), "cash": None,
                "opportunity_in_cash": False, "qualified": False}
    last = -1
    for trip in trips:
        _require(type(trip) is RoundTrip and trip.entry_ms >= last, "diagnosis")
        last = trip.exit_ms
    metrics = summarize(trips, unresolved=unfilled, hard_violations=0)
    residual = closing - (opening + metrics.net)
    headroom = extra_cost_headroom(metrics.gross, metrics.costs)
    excess = tuple(max(Fraction(0), -trip.net - trip.initial_risk) for trip in trips)
    per_turnover = (None if not metrics.turnover or metrics.gross <= 0
                    else metrics.gross / metrics.turnover)
    return {"status": "explained" if residual == 0 else "unreconciled", "missing": (),
            "gross": metrics.gross, "charges": metrics.costs, "net": metrics.net,
            "residual": residual, "headroom": headroom["headroom"],
            "loss_over_initial_risk": excess, "turnover": metrics.turnover,
            "break_even_cost_per_turnover": per_turnover, "unfilled": unfilled,
            "opportunity": opportunity, "opportunity_in_cash": False, "qualified": False}


def fee_stress(charges):
    """1x, 1.5x and 2x explicit charges. None of these replaces the recorded primary."""
    _require(type(charges) is Fraction and charges >= 0, "fee stress")
    names = (("BASE", Fraction(1)), ("ADVERSE", Fraction(3, 2)), ("SEVERE", Fraction(2)))
    return {"rows": tuple((name, charges * factor) for name, factor in names),
            "replaces_primary": False, "qualified": False}


def account_report(sessions, marks, *, weeks=None):
    """Idle sessions stay in the denominator. Week data stays unknown until supplied."""
    found = session_rows(sessions)
    path = drawdown(marks)
    worst = min(sessions, key=lambda item: (item.net, item.session_start))
    if weeks is None:
        worst_week = None
    else:
        _require(type(weeks) is tuple and weeks and all(type(value) is Fraction for value in weeks),
                 "weeks")
        worst_week = min(weeks)
    return {"sessions": found["sessions"], "idle": found["idle"], "net": found["net"],
            "peak_to_trough": path.amount, "underwater_ms": path.duration_ms,
            "worst_session_net": worst.net, "worst_week_net": worst_week, "qualified": False}


def stress_case(name):
    _require(name in {item.value for item in Stress}, "stress")
    return name
