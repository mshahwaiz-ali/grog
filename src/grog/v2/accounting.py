"""B2a synthetic linear futures. Pure statement projection, no order authority."""

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction

from grog.v2.boundary import Contract, FxFix
from grog.v2.domain import _decimal, _digest, _text, _uint, _wire_decimal, exact_units


class Kind(StrEnum):
    FILL = "FILL"
    SETTLE = "SETTLE"
    REVISE_FEE = "REVISE_FEE"


def _wire(obj):
    if isinstance(obj, Decimal):
        return _wire_decimal(obj)
    if isinstance(obj, dict):
        return {k: _wire(v) for k, v in obj.items()}
    if isinstance(obj, tuple):
        return [_wire(v) for v in obj]
    return obj


@dataclass(frozen=True, slots=True)
class Book:
    contract: Contract
    run: str
    initial: Decimal
    quantum: Decimal
    margin_per_step: Decimal
    fx_age_ms: int

    def __post_init__(self):
        c = self.contract
        if (
            type(c) is not Contract
            or c.grid.price_currency != c.settlement_currency
            or (c.settlement, c.fees, c.tax, c.margin)
            != ("variation-v1", "aggregate-half-up-v1", "zero-v1", "fixed-v1")
        ):
            raise ValueError("unsupported economics")
        _text("run", self.run)
        _uint("fx age", self.fx_age_ms)
        for field in ("initial", "quantum", "margin_per_step"):
            object.__setattr__(self, field, _decimal(field, getattr(self, field)))
        exact_units(self.initial, self.quantum)
        exact_units(self.margin_per_step, self.quantum)

    @property
    def scope(self) -> str:
        return _digest({"synthetic_book_v1": _wire(asdict(self))})

    @property
    def tick_value(self) -> Fraction:
        c = self.contract
        return Fraction(c.grid.price_tick) * Fraction(c.grid.quantity_step) * Fraction(c.multiplier)

    def rate(self, at: int, fx: FxFix | None) -> Fraction:
        _uint("valuation", at)
        c = self.contract
        if not max(c.valid_from, c.known_at) <= at < c.valid_until:
            raise ValueError("inactive economics")
        if c.account_currency == c.settlement_currency:
            if fx is not None:
                raise ValueError("unexpected FX")
            return Fraction(1)
        if type(fx) is not FxFix:
            raise ValueError("missing FX")
        return Fraction(*fx.ratio(c, at, self.fx_age_ms))

    def price(self, ticks: int):
        _uint("ticks", ticks, self.contract.min_ticks)
        if ticks > self.contract.max_ticks:
            raise ValueError("outside price bounds")


@dataclass(frozen=True, slots=True)
class Fact:
    scope: str
    identity: str
    at: int
    kind: Kind
    steps: int
    ticks: int
    fee: Decimal
    fx: FxFix | None = None
    link: str | None = None

    def __post_init__(self):
        _text("scope", self.scope)
        _text("identity", self.identity)
        _uint("timestamp", self.at)
        _uint("ticks", self.ticks)
        if (
            type(self.kind) is not Kind
            or type(self.steps) is not int
            or (self.fx is not None and type(self.fx) is not FxFix)
        ):
            raise ValueError("invalid fact")
        _uint("magnitude", abs(self.steps))
        object.__setattr__(self, "fee", _decimal("fee", self.fee, allow_zero=True))
        if self.kind is Kind.REVISE_FEE:
            _text("prior revision", self.link)
            if self.ticks or self.steps or self.fx is not None:
                raise ValueError("correction inherits original FX")
        elif self.link is not None or not self.ticks:
            raise ValueError("invalid event fields")
        elif self.kind is Kind.SETTLE:
            if self.steps or self.fee:
                raise ValueError("invalid settlement")
        elif not self.steps:
            raise ValueError("zero fill")

    def record(self) -> dict:
        return _wire(asdict(self))


@dataclass(frozen=True, slots=True)
class Mark:
    unrealized: Fraction
    equity: Fraction
    free: Fraction


@dataclass(frozen=True, slots=True)
class Statement:
    scope: str
    identity: str
    at: int
    position: int
    basis: Fraction | None
    realized: Fraction
    variation: Fraction
    accrued: Fraction
    fees: Fraction
    cash: Fraction
    margin: Fraction

    def mark(self, book: Book, bid: int, ask: int, at: int, fx: FxFix | None = None) -> Mark:
        if self.scope != book.scope or at < self.at:
            raise ValueError("wrong book or earlier valuation")
        book.price(bid)
        book.price(ask)
        if bid >= ask or book.contract.session_index(at) < 0:
            raise ValueError("unusable quote")
        rate = book.rate(at, fx)
        pnl = Fraction(0)
        if self.position:
            close = bid if self.position > 0 else ask
            pnl = (close - self.basis) * self.position * book.tick_value * rate
        equity = self.cash + pnl
        return Mark(pnl, equity, equity - self.margin)


def _rounded(value: Fraction, unit: Fraction) -> Fraction:
    """Nonnegative aggregate fee, half-up to an explicit account increment."""
    count, remainder = divmod(value, unit)
    return (count + int(2 * remainder >= unit)) * unit


def project(book: Book, facts: Iterable[Fact]) -> tuple[Statement, ...]:
    """One synthetic assessment group. Same identity and identical facts have one effect."""
    scope = book.scope
    c = book.contract
    seen = {}
    active_fees = {}
    rows = []
    position = 0
    last_settlement = None
    basis = None
    realized = variation = accrued = Fraction(0)
    for f in facts:
        if type(f) is not Fact or f.scope != scope:
            raise ValueError("unbound fact")
        if f.identity in seen:
            if seen[f.identity] != f:
                raise ValueError("conflicting fact")
            continue
        if rows and f.at < rows[-1].at:
            raise ValueError("reordered fact requires reconciliation")
        seen[f.identity] = f
        if f.kind is Kind.REVISE_FEE:
            if f.link not in active_fees or f.at >= c.valid_until:
                raise ValueError("orphan or superseded fee")
            old, rate = active_fees.pop(f.link)
            accrued -= old * rate
        else:
            book.price(f.ticks)
            rate = book.rate(f.at, f.fx)
            if f.kind is Kind.SETTLE:
                if f.at == last_settlement:
                    raise ValueError("ambiguous settlement revision")
                last_settlement = f.at
                if not position:
                    raise ValueError("flat settlement")
                variation += (f.ticks - basis) * position * book.tick_value * rate
                basis = Fraction(f.ticks)
            else:
                after = position + f.steps
                if (
                    c.session_index(f.at) < 0
                    or abs(f.steps) > c.max_steps
                    or abs(after) > c.max_steps
                ):
                    raise ValueError("invalid fill size or session")
                if f.steps * position >= 0:
                    basis = ((basis or Fraction(0)) * position + f.ticks * f.steps) / after
                else:
                    if position * after < 0:
                        raise ValueError("reversal requires separate fills")
                    realized += (basis - f.ticks) * f.steps * book.tick_value * rate
                    if not after:
                        basis = None
                position = after
        if f.kind is not Kind.SETTLE:
            active_fees[f.identity] = (Fraction(f.fee), rate)
            accrued += Fraction(f.fee) * rate
        fees = _rounded(accrued, Fraction(book.quantum))
        cash = Fraction(book.initial) + realized + variation - fees
        margin = abs(position) * Fraction(book.margin_per_step)
        rows.append(
            Statement(
                scope,
                f.identity,
                f.at,
                position,
                basis,
                realized,
                variation,
                accrued,
                fees,
                cash,
                margin,
            )
        )
    return tuple(rows)
