"""Synthetic sizing worksheet. It is not on the dispatch path and enables no currency."""

from dataclasses import replace
from fractions import Fraction

from grog.v2.risk import _require, assess, capacity

ENTRY_ENABLED = False


def _half_up(value, unit):
    """Nonnegative half-up. The sign is applied by the caller, not by the benefit."""
    count, remainder = divmod(value, unit)
    return (count + int(2 * remainder >= unit)) * unit


def _half_away(value, unit):
    sign = 1 if value >= 0 else -1
    return sign * _half_up(abs(value), unit)


def cash_flow_worksheet(*, unit_pnl, units, fx, quantum, rule):
    """One conversion at the named cash-flow stage, or an explicit unsupported result.

    The 280 illustration is not an exchange term. Per-unit rounding is reported
    so it cannot be selected merely because it is smaller or larger.
    """
    _require(type(unit_pnl) is Fraction and type(fx) is Fraction and fx > 0, "worksheet")
    _require(type(units) is int and units > 0 and type(quantum) is Fraction and quantum > 0,
             "worksheet")
    direct = unit_pnl * units * fx
    if rule is None or rule != "single-settlement-aggregate-half-up-v1":
        return {"status": "unsupported", "entry_enabled": ENTRY_ENABLED, "applied": None,
                "conversions": 0, "direct": str(direct)}
    per_unit = _half_away(unit_pnl * fx, quantum) * units
    aggregate = _half_away(direct, quantum)
    return {"status": "illustrated", "entry_enabled": ENTRY_ENABLED, "conversions": 1,
            "direct": str(direct), "per_unit_rounded": str(per_unit),
            "aggregate_rounded": str(aggregate), "applied": "aggregate",
            "difference": str(per_unit - aggregate),
            "note": "invented illustration, not an exchange term", "qualified": False}


def statement_cases():
    """The cases a later statement oracle must separate. None enables an order."""
    return (
        "one-unit", "ten-units", "short", "partial", "correction", "settlement-then-exit",
    )


def partial_cash(*, unit_pnl, filled, unfilled, fx, quantum, rule):
    """Convert the filled quantity once. Unfilled size is not cash."""
    _require(type(unfilled) is int and unfilled >= 0, "partial")
    found = cash_flow_worksheet(unit_pnl=unit_pnl, units=filled, fx=fx, quantum=quantum, rule=rule)
    found["unfilled"] = unfilled
    found["unfilled_cash"] = "0"
    return found


def fee_with_floor(quantity, per_unit, floor):
    """A whole-order floor can exceed the per-unit extension. It does not change the gate."""
    _require(type(quantity) is int and quantity > 0, "fee floor")
    _require(type(per_unit) is int and type(floor) is int and per_unit >= 0 and floor >= 0,
             "fee floor")
    extended = per_unit * quantity
    return {"per_unit_extended": extended, "floor": floor, "applied": max(extended, floor),
            "floor_binds": floor > extended, "entry_enabled": ENTRY_ENABLED, "qualified": False}


def corrected_flow(*, prior, corrected, units, fx, quantum, rule):
    """Replace the prior illustrated conversion. Do not convert both amounts."""
    _require(type(prior) is Fraction and type(corrected) is Fraction and prior != corrected,
             "correction")
    if rule != "single-settlement-aggregate-half-up-v1":
        return {"status": "unsupported", "entry_enabled": ENTRY_ENABLED, "conversions": 0,
                "applied": None, "qualified": False}
    old = cash_flow_worksheet(unit_pnl=prior, units=units, fx=fx, quantum=quantum, rule=rule)
    new = cash_flow_worksheet(unit_pnl=corrected, units=units, fx=fx, quantum=quantum, rule=rule)
    return {"status": "illustrated", "entry_enabled": ENTRY_ENABLED, "conversions": 1,
            "applied": new["aggregate_rounded"], "replaced": old["aggregate_rounded"],
            "double_counted": False, "qualified": False,
            "note": "invented illustration, not an exchange term"}


def settlement_then_exit(*, settlement_pnl, exit_pnl, units, fx, quantum, rule, same_variation):
    """One conversion at each distinct cash-flow stage. The same variation is not booked twice."""
    _require(type(same_variation) is bool, "variation")
    if rule != "single-settlement-aggregate-half-up-v1" or same_variation:
        reason = "double conversion" if same_variation else "unknown rule"
        return {"status": "unsupported", "entry_enabled": ENTRY_ENABLED, "conversions": 0,
                "reason": reason, "qualified": False}
    left = cash_flow_worksheet(
        unit_pnl=settlement_pnl, units=units, fx=fx, quantum=quantum, rule=rule)
    right = cash_flow_worksheet(unit_pnl=exit_pnl, units=units, fx=fx, quantum=quantum, rule=rule)
    return {"status": "illustrated", "entry_enabled": ENTRY_ENABLED, "conversions": 2,
            "stages": ("settlement", "exit"), "settlement": left["aggregate_rounded"],
            "exit": right["aggregate_rounded"], "qualified": False,
            "note": "invented illustration, not an exchange term"}


def gate_worksheet(policy, order, snapshot, now, domain):
    """Exhaustive sizing through the live gate arithmetic. This does not reserve or send."""
    _require(ENTRY_ENABLED is False, "entry")
    _require(type(domain) is tuple and domain and domain == tuple(range(domain[-1] + 1)),
             "size domain")
    _require(len(domain) <= 64 and domain[0] == 0, "size domain")
    rows = []
    binding = None
    best = 0
    for qty in domain:
        components = {"quantity": qty, "adverse_entry": order.adverse_entry, "stop": order.stop,
                      "gap_ticks": policy.gap_ticks, "fee": policy.round_trip_fee,
                      "buffer": policy.buffer}
        if qty == 0:
            rows.append({**components, "fits": False, "reason": "quantity"})
            continue
        try:
            reservation = assess(policy, replace(order, quantity=qty), snapshot, now)
        except ValueError as exc:
            reason = str(exc)
            rows.append({**components, "fits": False, "reason": reason,
                         "risk": None, "notional": None, "margin": None})
            if binding is None:
                binding = reason
        else:
            rows.append({**components, "fits": True, "reason": None, "risk": reservation.risk,
                         "notional": reservation.notional, "margin": reservation.margin})
            best = qty
    failed = False
    for row in rows:
        if row["quantity"] == 0:
            continue
        if failed and row["fits"]:
            raise ValueError("nonmonotonic constraint")
        failed = failed or not row["fits"]
    found = capacity(policy, order, snapshot, now)
    _require(best == found if found <= domain[-1] else best == domain[-1], "search mismatch")
    return {"quantity": best, "binding": binding, "capacity": found, "rows": tuple(rows),
            "entry_enabled": ENTRY_ENABLED, "qualified": False, "method": "exhaustive",
            "currency_enabled": False}


def feasible_size(domain, constraints):
    """Exhaustive on a small domain. Binary search is accepted only when it matches."""
    _require(type(domain) is tuple and domain and type(constraints) is tuple and constraints,
             "size domain")
    _require(len(domain) <= 256 and tuple(sorted(set(domain))) == domain, "size domain")
    _require(all(type(qty) is int and qty >= 0 for qty in domain), "size domain")
    rows = []
    for qty in domain:
        fits = {}
        for name, check in constraints:
            _require(type(name) is str and name, "constraint")
            fits[name] = check(qty) is True
        rows.append((qty, fits))
    for name, _check in constraints:
        failed = False
        for _qty, fits in rows:
            if failed and fits[name]:
                raise ValueError("nonmonotonic constraint")
            failed = failed or not fits[name]
    allowed = [qty for qty, fits in rows if all(fits.values())]
    best = max(allowed) if allowed else 0
    _require(_binary(domain, constraints) == best, "search mismatch")
    if not allowed:
        failed_at = 0
    elif best == domain[-1]:
        failed_at = None
    else:
        failed_at = domain.index(best) + 1
    binding = [] if failed_at is None else [
        name for name, fits in rows[failed_at][1].items() if not fits]
    return {"quantity": best, "binding": tuple(binding), "entry_enabled": ENTRY_ENABLED,
            "method": "exhaustive", "qualified": False}


def _binary(domain, constraints):
    low, high = 0, len(domain) - 1
    best = 0
    while low <= high:
        mid = (low + high) // 2
        if all(check(domain[mid]) is True for _name, check in constraints):
            best = domain[mid]
            low = mid + 1
        else:
            high = mid - 1
    return best
