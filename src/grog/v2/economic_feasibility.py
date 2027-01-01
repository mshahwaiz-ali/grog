"""Exhaustive synthetic economic oracle, independent of risk.assess/capacity."""

from dataclasses import dataclass
from fractions import Fraction

from grog.v2.economic_statement import (
    FeeRule,
    Fixing,
    Terms,
    Unsupported,
    ceil_money,
    converted,
    integer,
    money,
    require,
)


@dataclass(frozen=True, slots=True)
class Ticket:
    side: str
    bid: int
    ask: int
    adverse_ticks: int
    stop: int
    gap_ticks: int
    min_stop_ticks: int
    min_steps: int
    max_steps: int
    liquidity: int
    lower_tick: int
    upper_tick: int

    def __post_init__(self):
        require(self.side in ("BUY", "SELL"), "ticket side")
        for name in ("bid", "ask", "stop", "min_stop_ticks", "min_steps", "max_steps",
                     "lower_tick", "upper_tick"):
            integer(getattr(self, name), 1)
        for name in ("adverse_ticks", "gap_ticks", "liquidity"):
            integer(getattr(self, name))
        require(self.lower_tick <= self.bid < self.ask <= self.upper_tick, "quote grid")
        require(self.min_steps <= self.max_steps <= 256, "oracle size bound")

    @property
    def entry(self):
        return self.ask + self.adverse_ticks if self.side == "BUY" else (
            self.bid - self.adverse_ticks)

    @property
    def gap_price(self):
        return self.stop - self.gap_ticks if self.side == "BUY" else self.stop + self.gap_ticks

    @property
    def legal(self):
        distance = self.bid - self.stop if self.side == "BUY" else self.stop - self.ask
        return (distance >= self.min_stop_ticks and self.lower_tick <= self.stop <= self.upper_tick
                and self.lower_tick <= self.entry <= self.upper_tick)


@dataclass(frozen=True, slots=True)
class MarginTier:
    through: int
    initial_rate: Fraction
    maintenance_rate: Fraction
    fixed_per_step: Fraction

    def __post_init__(self):
        integer(self.through, 1)
        for name in ("initial_rate", "maintenance_rate", "fixed_per_step"):
            object.__setattr__(self, name, money(getattr(self, name)))
        require(0 <= self.maintenance_rate <= self.initial_rate and self.fixed_per_step >= 0,
                "margin tier")


@dataclass(frozen=True, slots=True)
class Capital:
    equity: Fraction
    daily_base: Fraction
    weekly_base: Fraction
    peak: Fraction
    other_risk: Fraction
    margin_used: Fraction
    available_margin: Fraction
    buffer: Fraction
    occupied: bool

    def __post_init__(self):
        for name in ("equity", "daily_base", "weekly_base", "peak", "other_risk", "margin_used",
                     "available_margin", "buffer"):
            object.__setattr__(self, name, money(getattr(self, name)))
        require(self.equity > 0 and self.daily_base > 0 and self.weekly_base > 0
                and self.peak >= self.equity, "capital baselines")
        require(min(self.other_risk, self.margin_used, self.available_margin, self.buffer) >= 0
                and self.available_margin <= self.equity and type(self.occupied) is bool,
                "capital state")


def _debit(amount, source, target, rates, at):
    """Value a positive liability or collateral requirement at the adverse FX side."""
    require(amount >= 0, "debit amount")
    fixing = rates.get((source, target))
    direct, _ = converted(-amount, source, target, fixing, at, at)
    # Zero still needs a known route. There is no favorable rate selection.
    return -direct


def _constraints(qty, ticket, capital, risk, notional, margin, maintenance):
    e = capital.equity
    total = capital.other_risk + risk
    stressed = e - total
    liquidation_floor = capital.margin_used + maintenance
    return {
        "occupied": not capital.occupied,
        "liquidity": qty <= ticket.liquidity,
        "per_entry_risk": risk * 400 <= e,
        "aggregate_risk": total * 200 <= e,
        "notional": notional <= e,
        "margin_cap": (capital.margin_used + margin) * 5 <= e,
        "margin_available": margin + capital.buffer <= capital.available_margin,
        "daily_floor": stressed * 100 > capital.daily_base * 99,
        "weekly_floor": stressed * 100 > capital.weekly_base * 98,
        "drawdown_floor": stressed * 100 > capital.peak * 95,
        "liquidation": stressed > liquidation_floor,
        "stress_buffer": stressed > liquidation_floor + capital.buffer,
    }


def _genesis_capital(quantum, risk, notional, margin, maintenance, buffer):
    """Minimum fresh flat equity, not additional funding for a stressed account."""
    weak = max(risk * 400, risk * 200, notional, margin * 5, margin + buffer)
    strict = max(risk * 100, risk * 50, risk * 20, risk + maintenance + buffer)
    return max(quantum, ceil_money(weak, quantum), (strict // quantum + 1) * quantum)


def _row(terms, ticket, capital, tier, entry_fee, exit_fee, collateral_quantum, rates, at, qty):
    quantum = terms.quantum
    tick = terms.tick_value

    def account(amount, source):
        return ceil_money(_debit(amount, source, terms.account, rates, at), quantum)

    def collateral(amount):
        return _debit(amount, terms.quote, terms.collateral, rates, at)

    notional_quote = max(ticket.entry, ticket.ask) * qty * tick
    stop_loss = account(abs(ticket.entry - ticket.stop) * qty * tick, terms.pnl)
    gap_loss = account(abs(ticket.entry - ticket.gap_price) * qty * tick, terms.pnl)
    fee_in, fee_out = entry_fee.charge(qty), exit_fee.charge(qty)
    fees = account(fee_in, terms.fee) + account(fee_out, terms.fee)
    risk = gap_loss + fees
    initial_native = ceil_money(max(tier.fixed_per_step * qty,
                                    collateral(notional_quote) * tier.initial_rate),
                                collateral_quantum)
    maintenance_native = ceil_money(collateral(ticket.gap_price * qty * tick)
                                    * tier.maintenance_rate, collateral_quantum)
    margin = account(initial_native, terms.collateral)
    maintenance = account(maintenance_native, terms.collateral)
    notional = account(notional_quote, terms.quote)
    checks = _constraints(qty, ticket, capital, risk, notional, margin, maintenance)
    minimum = (_genesis_capital(quantum, risk, notional, margin, maintenance, capital.buffer)
               if checks["liquidity"] else None)
    stressed = capital.equity - capital.other_risk - risk
    return dict(quantity=qty, tier_through=tier.through, fits=all(checks.values()),
                failed=tuple(name for name, ok in checks.items() if not ok),
                notional_quote=str(notional_quote), notional=str(notional),
                stop_loss=str(stop_loss), gap_loss=str(gap_loss),
                fee_in_native=str(fee_in), fee_out_native=str(fee_out), fees=str(fees),
                risk=str(risk), collateral_initial=str(initial_native),
                collateral_maintenance=str(maintenance_native), margin=str(margin),
                maintenance=str(maintenance),
                free_buffer=str(capital.available_margin - margin - capital.buffer),
                stressed_equity=str(stressed),
                liquidation_floor=str(capital.margin_used + maintenance),
                liquidates=not checks["liquidation"],
                minimum_genesis_capital=None if minimum is None else str(minimum))


def size_report(terms, *, ticket, capital, tiers, entry_fee, exit_fee, collateral_quantum,
                fx, at):
    """One hypothetical ticket, all allowed sizes, explicit no-dispatch result.

    Margin tiers apply to the whole ticket, not marginal bands. Maintenance is
    a percentage of the stressed notional. Existing used margin is conservatively
    retained at the stress horizon. These are invented rules, not venue terms.
    """
    require(type(terms) is Terms and type(ticket) is Ticket and type(capital) is Capital,
            "sizing inputs")
    integer(at)
    base = dict(schema="synthetic-economic-feasibility-v1", qualified=False, entry_enabled=False,
                currency_enabled=False, method="exhaustive", account=terms.account,
                currencies={name: getattr(terms, name) for name in
                            ("quote", "pnl", "settlement", "collateral", "fee", "account")},
                adverse_entry=ticket.entry, stop=ticket.stop, gap_price=ticket.gap_price)
    try:
        terms.supported()
        if tiers is None or entry_fee is None or exit_fee is None or collateral_quantum is None:
            raise Unsupported("missing margin or fee rule")
        require(type(entry_fee) is FeeRule and type(exit_fee) is FeeRule, "fee rule")
        require(type(tiers) is tuple and tiers and all(type(t) is MarginTier for t in tiers),
                "margin tiers")
        ends = tuple(t.through for t in tiers)
        require(ends == tuple(sorted(set(ends))) and ends[-1] >= ticket.max_steps,
                "margin tier coverage")
        collateral_quantum = money(collateral_quantum)
        require(collateral_quantum > 0, "collateral quantum")
        require(all(getattr(capital, name) % terms.quantum == 0 for name in
                    ("equity", "daily_base", "weekly_base", "peak", "other_risk", "margin_used",
                     "available_margin", "buffer")), "capital quantum")
        require(type(fx) is tuple and len(fx) <= 16 and all(type(f) is Fixing for f in fx),
                "FX book")
        rates = {(f.source, f.target): f for f in fx}
        require(len(rates) == len(fx), "duplicate FX route")
        if not ticket.legal:
            return base | dict(status="illustrated", quantity=0, binding=("illegal_stop_or_entry",),
                               rows=(), minimum_viable_capital=None, minimum_ticket_capital=None)
        if not ticket.lower_tick <= ticket.gap_price <= ticket.upper_tick:
            raise Unsupported("gap outside declared price grid")
        rows = tuple(_row(terms, ticket, capital, next(t for t in tiers if qty <= t.through),
                          entry_fee, exit_fee, collateral_quantum, rates, at, qty)
                     for qty in range(ticket.min_steps, ticket.max_steps + 1))
        feasible = tuple(r["quantity"] for r in rows if r["fits"])
        best = max(feasible, default=0)
        next_failed = next((r for r in rows if r["quantity"] > best), None)
        minima = [(Fraction(r["minimum_genesis_capital"]), r["quantity"]) for r in rows
                  if r["minimum_genesis_capital"] is not None]
        minimum, minimum_size = min(minima) if minima else (None, None)
        nonmonotonic = any(not r["fits"] and any(s["fits"] for s in rows[i + 1:])
                           for i, r in enumerate(rows))
        return base | dict(status="illustrated", quantity=best, feasible=feasible, rows=rows,
                           binding=next_failed["failed"] if next_failed else ("maximum_steps",),
                           nonmonotonic=nonmonotonic, minimum_capital_size=minimum_size,
                           minimum_viable_capital=None if minimum is None else str(minimum),
                           minimum_ticket_capital=rows[0]["minimum_genesis_capital"])
    except Unsupported as exc:
        return base | dict(status="unsupported", reason=str(exc), quantity=None,
                           minimum_viable_capital=None, minimum_ticket_capital=None, rows=())
