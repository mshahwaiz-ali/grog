"""Synthetic sizing worksheet. It is not on the dispatch path and enables no currency."""

from fractions import Fraction

from grog.v2.risk import _require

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
