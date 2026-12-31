"""Worksheet and size oracle. Neither one is allowed to open an order."""

from dataclasses import replace
from fractions import Fraction

import pytest
from test_accounting import book

from grog.v2.feasibility import (
    ENTRY_ENABLED,
    cash_flow_worksheet,
    feasible_size,
    partial_cash,
    statement_cases,
)
from grog.v2.risk import Policy

RULE = "single-settlement-aggregate-half-up-v1"


def test_unknown_fx_rule_stays_unsupported_and_rounding_is_not_chosen_for_benefit():
    args = dict(unit_pnl=Fraction(1, 10000), units=10, fx=Fraction(280), quantum=Fraction(1, 100))
    unknown = cash_flow_worksheet(**args, rule=None)
    assert unknown["status"] == "unsupported" and unknown["entry_enabled"] is False
    assert unknown["conversions"] == 0
    found = cash_flow_worksheet(**args, rule=RULE)
    assert found["conversions"] == 1 and found["applied"] == "aggregate"
    assert found["direct"] == "7/25"
    assert found["per_unit_rounded"] == "3/10" and found["aggregate_rounded"] == "7/25"
    assert found["difference"] == "1/50"
    assert found["entry_enabled"] is ENTRY_ENABLED is False
    short = cash_flow_worksheet(unit_pnl=Fraction(-1, 10000), units=10, fx=Fraction(280),
                                quantum=Fraction(1, 100), rule=RULE)
    assert short["aggregate_rounded"] == "-7/25" and short["conversions"] == 1
    part = partial_cash(unit_pnl=Fraction(1, 10000), filled=4, unfilled=6, fx=Fraction(280),
                        quantum=Fraction(1, 100), rule=RULE)
    assert part["unfilled_cash"] == "0" and part["direct"] == "14/125"
    assert set(statement_cases()) == {
        "one-unit", "ten-units", "short", "partial", "correction", "settlement-then-exit"}
    ledger = book()
    mixed = replace(ledger, contract=replace(ledger.contract, account_currency="PKR"))
    with pytest.raises(ValueError, match="single currency"):
        Policy(mixed, 10, 1, 1, 0, 10)


def test_size_is_exhaustive_and_zero_is_a_valid_answer():
    domain = tuple(range(6))

    def fits(limit):
        return lambda qty: qty <= limit

    found = feasible_size(domain, (("notional", fits(2)), ("risk", fits(4))))
    assert found["quantity"] == 2 and found["binding"] == ("notional",)
    assert found["entry_enabled"] is False and found["method"] == "exhaustive"
    none = feasible_size(domain, (("minimum", lambda qty: False),))
    assert none["quantity"] == 0 and "minimum" in none["binding"]
    with pytest.raises(ValueError, match="nonmonotonic constraint"):
        feasible_size(domain, (("hole", lambda qty: qty != 2),))
