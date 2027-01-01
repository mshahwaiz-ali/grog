"""Exact additive statistics from authenticated, reconciled trip and mark evidence."""

from fractions import Fraction

from grog.v2.evaluation import loss_excess, summarize

_REASONS = ("daily", "weekly", "hard", "protection", "stressed-floor")


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def trip_diagnostics(trips, mark_count, breaches):
    """Retain sufficient statistics, rather than averaging per-window ratios."""
    _require(type(mark_count) is int and mark_count >= 0 and set(breaches) <= set(_REASONS)
             and all(type(v) is int and 0 <= v <= mark_count for v in breaches.values()),
             "observed mark counts")
    metrics = summarize(trips, unresolved=0, hard_violations=breaches.get("hard", 0))
    excess = tuple(Fraction(value) for value in loss_excess(trips))
    return dict(trips=metrics.trips, winning_trips=sum(t.net > 0 for t in trips),
                net_wins=str(metrics.net_wins), net_losses=str(metrics.net_losses),
                sum_r=str(sum((t.net / t.initial_risk for t in trips), Fraction(0))),
                loss_excess_trips=sum(v > 0 for v in excess),
                loss_excess_total=str(sum(excess, Fraction(0))),
                max_loss_excess=str(max(excess, default=Fraction(0))),
                holding_ms=sum(t.exit_ms - t.entry_ms for t in trips),
                longest_holding_ms=max((t.exit_ms - t.entry_ms for t in trips), default=0),
                observed_marks=mark_count,
                observed_breaches={key: breaches.get(key, 0) for key in _REASONS})


def pool_trip_diagnostics(rows):
    """Aggregate exact numerators and denominators across authenticated windows."""
    _require(type(rows) is tuple and rows, "trip evidence required")
    counts = ("trips", "winning_trips", "loss_excess_trips", "holding_ms", "observed_marks")
    result = {key: sum(row[key] for row in rows) for key in counts}
    for key in ("net_wins", "net_losses", "sum_r", "loss_excess_total"):
        result[key] = str(sum((Fraction(row[key]) for row in rows), Fraction(0)))
    result["max_loss_excess"] = str(max(Fraction(r["max_loss_excess"]) for r in rows))
    result["longest_holding_ms"] = max(r["longest_holding_ms"] for r in rows)
    result["observed_breaches"] = {
        key: sum(row["observed_breaches"][key] for row in rows) for key in _REASONS}
    wins, losses = Fraction(result["net_wins"]), Fraction(result["net_losses"])
    trips = result["trips"]
    net = wins - losses
    return result | dict(net=str(net), expectancy=str(net / trips) if trips else None,
                         mean_r=str(Fraction(result["sum_r"]) / trips) if trips else None,
                         hit_rate=str(Fraction(result["winning_trips"], trips)) if trips else None,
                         profit_factor=str(wins / losses) if losses else None,
                         profit_factor_reason=None if losses else (
                             "no net losing trips" if trips else "no completed trips"))
