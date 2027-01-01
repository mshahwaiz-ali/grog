"""Independent synthetic statement oracle. No ledger, risk or dispatch imports."""

from dataclasses import dataclass
from fractions import Fraction

RULE = "linear-direct-settlement-v1"


class Unsupported(ValueError):
    """An absent or unsupported economic rule is not zero cash."""


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def money(value):
    require(type(value) in (int, Fraction), "exact amount required")
    return Fraction(value)


def integer(value, minimum=0):
    require(type(value) is int and value >= minimum, "integer grid")


def currency(value):
    require(type(value) is str and len(value) == 3 and value.isascii()
            and value.isalpha() and value.isupper(), "currency")


def identifier(value):
    require(type(value) is str and 0 < len(value) <= 128 and value == value.strip(), "identity")


def ceil_money(value, quantum):
    return -(-value // quantum) * quantum


def rounded(value, quantum, rule):
    if rule == "signed-floor":
        return (value // quantum) * quantum
    if rule == "half-away":
        units = abs(value) / quantum
        return (1 if value >= 0 else -1) * int(units + Fraction(1, 2)) * quantum
    raise Unsupported("unknown rounding rule")


@dataclass(frozen=True, slots=True)
class Terms:
    quote: str
    pnl: str
    settlement: str
    collateral: str
    fee: str
    account: str
    tick_value: Fraction
    quantum: Fraction
    rule: str | None
    rounding: str | None

    def __post_init__(self):
        for name in ("quote", "pnl", "settlement", "collateral", "fee", "account"):
            currency(getattr(self, name))
        for name in ("tick_value", "quantum"):
            value = money(getattr(self, name))
            require(value > 0, name)
            object.__setattr__(self, name, value)

    def supported(self):
        if self.rule != RULE or self.quote != self.pnl or self.settlement != self.account:
            raise Unsupported("unsupported P&L/settlement route")
        if self.rounding not in ("signed-floor", "half-away"):
            raise Unsupported("unknown rounding rule")


@dataclass(frozen=True, slots=True)
class Fixing:
    source: str
    target: str
    effective: int
    published: int
    credit: Fraction
    debit: Fraction

    def __post_init__(self):
        currency(self.source)
        currency(self.target)
        integer(self.effective)
        integer(self.published)
        require(self.source != self.target, "identity FX")
        for name in ("credit", "debit"):
            object.__setattr__(self, name, money(getattr(self, name)))
        require(0 < self.credit <= self.debit, "FX sides")


def converted(amount, source, target, fixing, effective, as_of):
    """Exactly one named direct conversion, with no inferred inverse or cross rate."""
    if source == target:
        require(fixing is None, "unexpected identity FX")
        return amount, 0
    if fixing is None:
        raise Unsupported(f"missing FX {source}/{target}")
    require(type(fixing) is Fixing and (fixing.source, fixing.target) == (source, target),
            "FX route mismatch")
    if fixing.effective != effective or fixing.published > as_of:
        raise Unsupported("FX not available at required fixing")
    return amount * (fixing.credit if amount >= 0 else fixing.debit), 1


@dataclass(frozen=True, slots=True)
class FeeRule:
    per_step: Fraction
    minimum: Fraction
    quantum: Fraction

    def __post_init__(self):
        for name in ("per_step", "minimum", "quantum"):
            object.__setattr__(self, name, money(getattr(self, name)))
        require(self.per_step >= 0 and self.minimum >= 0 and self.quantum > 0, "fee rule")

    def charge(self, quantity):
        integer(quantity, 1)
        return ceil_money(max(quantity * self.per_step, self.minimum), self.quantum)


@dataclass(frozen=True, slots=True)
class Fill:
    id: str
    at: int
    order: str
    kind: str
    quantity: int
    ticks: int
    fixing: Fixing | None = None

    def __post_init__(self):
        identifier(self.id)
        identifier(self.order)
        integer(self.at)
        integer(self.quantity, 1)
        integer(self.ticks, 1)
        require(self.kind in ("OPEN", "CLOSE"), "fill kind")
        require(self.kind == "CLOSE" or self.fixing is None, "opening fill has no P&L FX")


@dataclass(frozen=True, slots=True)
class Settlement:
    id: str
    at: int
    ticks: int
    fixing: Fixing | None = None

    def __post_init__(self):
        identifier(self.id)
        integer(self.at)
        integer(self.ticks, 1)


@dataclass(frozen=True, slots=True)
class Charge:
    id: str
    at: int
    order: str
    rule: FeeRule
    fixing: Fixing | None = None

    def __post_init__(self):
        identifier(self.id)
        identifier(self.order)
        integer(self.at)
        require(type(self.rule) is FeeRule, "fee rule")


@dataclass(frozen=True, slots=True)
class Correction:
    id: str
    at: int
    replacement: Fill | Settlement | Charge

    def __post_init__(self):
        identifier(self.id)
        integer(self.at)
        require(type(self.replacement) in (Fill, Settlement, Charge), "correction type")


def _effective(events, as_of):
    require(type(events) is tuple and len(events) <= 256, "statement event bound")
    found, seen, corrections = {}, set(), []
    previous = -1
    for event in events:
        require(type(event) in (Fill, Settlement, Charge, Correction), "statement fact")
        require(previous <= event.at <= as_of and event.id not in seen, "fact clock or identity")
        previous = event.at
        seen.add(event.id)
        if type(event) is not Correction:
            found[event.id] = event
            continue
        new = event.replacement
        old = found.get(new.id)
        require(type(new) is type(old) and new.at == old.at, "correction target")
        if type(new) is Fill:
            require((new.order, new.kind, new.quantity) == (old.order, old.kind, old.quantity),
                    "correction changes inventory identity")
        if type(new) is Charge:
            require(new.order == old.order, "correction changes fee order")
        if new.fixing is not None:
            require(type(new.fixing) is Fixing and new.fixing.published <= event.at,
                    "correction uses future FX")
        found[new.id] = new
        corrections.append((event.id, new.id))
    return tuple(found.values()), tuple(corrections)


def _posting(terms, amount, source, fixing, at, as_of):
    direct, conversions = converted(amount, source, terms.account, fixing, at, as_of)
    return dict(native=str(amount), currency=source, exact_account=str(direct),
                account=str(rounded(direct, terms.quantum, terms.rounding)),
                conversions=conversions)


def statement_report(terms, *, opening_cash, side, events, as_of, mark=None):
    """Recompute a retrospective synthetic statement from effective facts, not cash summaries.

    Lots are FIFO and settlement resets their basis. Charges are once per filled order.
    A mark is an optional (ticks, Fixing | None) at as_of, never a cash posting.
    """
    require(type(terms) is Terms and side in ("BUY", "SELL"), "statement terms")
    integer(as_of)
    cash = money(opening_cash)
    require(cash >= 0 and cash % terms.quantum == 0, "opening cash")
    facts, corrections = _effective(events, as_of)
    base = dict(schema="synthetic-economic-statement-v1", qualified=False, entry_enabled=False,
                account=terms.account, corrections=corrections, rule=terms.rule,
                rounding=terms.rounding,
                currencies={name: getattr(terms, name) for name in
                            ("quote", "pnl", "settlement", "collateral", "fee", "account")})
    try:
        terms.supported()
        lots, orders, charged, postings = [], {}, set(), []
        gross = fees = Fraction(0)
        sign = 1 if side == "BUY" else -1
        for fact in facts:
            if type(fact) is Fill:
                kind, total = orders.get(fact.order, (fact.kind, 0))
                require(kind == fact.kind and fact.order not in charged, "order fee boundary")
                orders[fact.order] = kind, total + fact.quantity
                if fact.kind == "OPEN":
                    lots.append((fact.quantity, fact.ticks))
                    continue
                remaining, delta = fact.quantity, 0
                require(remaining <= sum(q for q, _ in lots), "close exceeds position")
                while remaining:
                    qty, basis = lots[0]
                    take = min(qty, remaining)
                    delta += take * (fact.ticks - basis)
                    remaining -= take
                    if take == qty:
                        lots.pop(0)
                    else:
                        lots[0] = qty - take, basis
                row = _posting(terms, sign * delta * terms.tick_value, terms.pnl,
                               fact.fixing, fact.at, as_of)
                kind = "exit"
            elif type(fact) is Settlement:
                require(bool(lots), "settlement without position")
                delta = sum(q * (fact.ticks - basis) for q, basis in lots)
                row = _posting(terms, sign * delta * terms.tick_value, terms.pnl,
                               fact.fixing, fact.at, as_of)
                lots = [(q, fact.ticks) for q, _ in lots]
                kind = "settlement"
            else:
                require(fact.order in orders and fact.order not in charged, "fee order identity")
                charged.add(fact.order)
                row = _posting(terms, -fact.rule.charge(orders[fact.order][1]), terms.fee,
                               fact.fixing, fact.at, as_of)
                kind = "fee"
            posted = Fraction(row["account"])
            if kind == "fee":
                fees -= posted
            else:
                gross += posted
            postings.append(dict(id=fact.id, at=fact.at, kind=kind, **row))
        if charged != set(orders):
            raise Unsupported("missing completed-order fee evidence")
        position = sum(q for q, _ in lots)
        unrealized = Fraction(0)
        mark_row = None
        if position:
            if mark is None:
                raise Unsupported("missing closeable mark")
            require(type(mark) is tuple and len(mark) == 2, "mark")
            ticks, fixing = mark
            integer(ticks, 1)
            delta = sum(q * (ticks - basis) for q, basis in lots)
            mark_row = _posting(terms, sign * delta * terms.tick_value, terms.pnl,
                                fixing, as_of, as_of)
            unrealized = Fraction(mark_row["account"])
        else:
            require(mark is None, "flat statement mark")
        net = gross - fees
        closing_cash = cash + net
        return base | dict(status="illustrated", opening=str(cash), gross=str(gross),
                           fees=str(fees), net=str(net), cash=str(closing_cash),
                           unrealized=str(unrealized),
                           equity=str(closing_cash + unrealized), position=sign * position,
                           postings=tuple(postings), mark=mark_row,
                           conversions=sum(r["conversions"] for r in postings))
    except Unsupported as exc:
        return base | dict(status="unsupported", reason=str(exc), cash=None, equity=None)
