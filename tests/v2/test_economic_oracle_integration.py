"""Compare separate oracles only on their explicitly shared synthetic rules."""

from dataclasses import replace
from fractions import Fraction as F

import pytest
from test_accounting import B, fact
from test_risk import ORDER, P, snapshot

from grog.v2.accounting import Kind, project
from grog.v2.economic_feasibility import Capital, MarginTier, Ticket, size_report
from grog.v2.economic_statement import (
    RULE,
    Charge,
    FeeRule,
    Fill,
    Fixing,
    Settlement,
    Terms,
    statement_report,
)
from grog.v2.risk import assess, capacity


def _terms(book):
    return Terms("USD", "USD", "USD", "USD", "USD", "USD", book.tick_value,
                 F(book.quantum), RULE, "half-away")


@pytest.mark.parametrize(("side", "day1", "day2", "exit_price"), [
    (1, 10400, 10200, 10500), (-1, 9800, 10000, 9700),
])
def test_independent_statement_and_native_same_currency_settlement(side, day1, day2, exit_price):
    actual = project(B, [fact(1, 2 * side, 10100, "4"),
                         fact(2, price=day1, kind=Kind.SETTLE),
                         fact(3, price=day2, kind=Kind.SETTLE),
                         fact(4, -2 * side, exit_price, "4")])
    fee = FeeRule(2, 0, F(B.quantum))
    events = (Fill("open", 1, "a", "OPEN", 2, 10100), Charge("fee-a", 1, "a", fee),
              Settlement("day1", 2, day1), Settlement("day2", 3, day2),
              Fill("exit", 4, "b", "CLOSE", 2, exit_price), Charge("fee-b", 4, "b", fee))
    oracle = statement_report(_terms(B), opening_cash=F(B.initial), events=events, as_of=4,
                              side="BUY" if side == 1 else "SELL")
    assert F(oracle["cash"]) == actual[-1].cash == 100072
    assert F(oracle["gross"]) == actual[-1].realized + actual[-1].variation
    assert F(oracle["fees"]) == actual[-1].fees
    assert oracle["position"] == actual[-1].position == 0


@pytest.mark.parametrize("side", ["BUY", "SELL"])
def test_independent_size_and_reservation_arithmetic_agree_on_shared_rules(side):
    order = ORDER if side == "BUY" else replace(ORDER, side=side, stop=10200)
    snap = snapshot(order)
    c, quantum = P.book.contract, F(P.book.quantum)
    cap = Capital(snap.equity * quantum, snap.daily_base * quantum, snap.weekly_base * quantum,
                  snap.peak * quantum, snap.other_risk * quantum, snap.margin_used * quantum,
                  snap.available_margin * quantum, P.buffer * quantum, snap.occupied)
    ticket = Ticket(side, snap.bid, snap.ask, 0, order.stop, P.gap_ticks, 1, c.min_steps,
                    c.max_steps, snap.liquidity, c.min_ticks, c.max_ticks)
    fee = FeeRule(P.round_trip_fee * quantum / 2, 0, quantum)
    oracle = size_report(_terms(P.book), ticket=ticket, capital=cap, entry_fee=fee, exit_fee=fee,
                         tiers=(MarginTier(c.max_steps, F(1, 10), F(1, 20),
                                           F(P.book.margin_per_step)),),
                         collateral_quantum=quantum, fx=(), at=1000)
    assert oracle["quantity"] == capacity(P, order, snap, 1000) == 16
    for row in oracle["rows"]:
        try:
            result = assess(P, replace(order, quantity=row["quantity"]), snap, 1000)
        except ValueError:
            assert not row["fits"]
        else:
            assert row["fits"]
            for name in ("risk", "notional", "margin"):
                assert F(row[name]) == getattr(result, name) * quantum


@pytest.mark.parametrize(("side", "stop", "loss", "minimum"), [
    ("BUY", 90, 39, 23600), ("SELL", 110, 42, 24800),
])
def test_minimum_ticket_reconciles_adverse_fx_and_fee_statement(side, stop, loss, minimum):
    # These deliberately invented economics are not an enabled account or venue.
    terms = Terms("USD", "USD", "PKR", "EUR", "GBP", "PKR", 1, 1, RULE, "signed-floor")
    ticket = Ticket(side, 99, 100, 1, stop, 2, 1, 1, 1, 1, 1, 1000)
    fee = FeeRule(1, 2, 1)
    rates = (
        Fixing("USD", "PKR", 10, 10, 2, 3),
        Fixing("USD", "EUR", 10, 10, 1, 2),
        Fixing("EUR", "PKR", 10, 10, 2, 3),
        Fixing("GBP", "PKR", 10, 10, 4, 5),
    )

    def worksheet(equity):
        return size_report(
            terms, ticket=ticket,
            capital=Capital(equity, equity, equity, equity, 0, 0, equity, 0, False),
            tiers=(MarginTier(1, F(1, 10), F(1, 20), 0),),
            entry_fee=fee, exit_fee=fee, collateral_quantum=1, fx=rates, at=10)

    blocked, allowed = worksheet(minimum - 1), worksheet(minimum)
    assert blocked["quantity"] == 0 and "per_entry_risk" in blocked["binding"]
    assert allowed["quantity"] == 1 and allowed["minimum_ticket_capital"] == str(minimum)
    row = allowed["rows"][0]
    assert row["gap_loss"] == str(loss) and row["fees"] == "20"
    assert row["risk"] == str(loss + 20)
    events = (
        Fill("open", 1, "a", "OPEN", 1, ticket.entry),
        Charge("fee-a", 2, "a", fee, replace(rates[3], effective=2, published=2)),
        Fill("close", 10, "b", "CLOSE", 1, ticket.gap_price, rates[0]),
        Charge("fee-b", 10, "b", fee, rates[3]),
    )
    result = statement_report(terms, opening_cash=minimum, side=side, events=events, as_of=10)
    assert result["gross"] == str(-loss) and result["fees"] == "20"
    assert result["net"] == str(-(loss + 20))
    assert result["cash"] == str(minimum - loss - 20) and result["position"] == 0
    assert result["conversions"] == 3
    assert all(posting["conversions"] == 1 for posting in result["postings"])
    assert allowed["entry_enabled"] is allowed["currency_enabled"] is False
    assert result["qualified"] is result["entry_enabled"] is False
