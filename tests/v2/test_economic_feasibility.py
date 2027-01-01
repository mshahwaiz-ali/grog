"""Synthetic independent sizing and minimum-capital vectors."""

from dataclasses import replace
from fractions import Fraction as F

import pytest

from grog.v2.economic_feasibility import Capital, MarginTier, Ticket, size_report
from grog.v2.economic_statement import RULE, FeeRule, Fixing, Terms

TERMS = Terms("USD", "USD", "USD", "USD", "USD", "USD", 1, 1, RULE, "signed-floor")
TICKET = Ticket("BUY", 99, 100, 1, 90, 2, 1, 1, 5, 4, 1, 1000)
TIERS = (MarginTier(5, F(1, 10), F(1, 20), 0),)
FEES = FeeRule(1, 2, 1)


def genesis(e, buffer=0):
    return Capital(e, e, e, e, 0, 0, e, buffer, False)


def size(e=6800, **overrides):
    args = dict(ticket=TICKET, capital=genesis(e), tiers=TIERS, entry_fee=FEES,
                exit_fee=FEES, collateral_quantum=1, fx=(), at=10)
    args.update(overrides)
    return size_report(args.pop("terms", TERMS), **args)


def test_exact_minimum_capital_fee_floor_and_gap():
    report = size()
    first = report["rows"][0]
    assert report["quantity"] == 1 and report["minimum_viable_capital"] == "6800"
    assert report["minimum_ticket_capital"] == "6800" and report["minimum_capital_size"] == 1
    assert report["adverse_entry"] == 101 and report["gap_price"] == 88
    assert (first["notional"], first["stop_loss"], first["gap_loss"]) == ("101", "11", "13")
    assert (first["fees"], first["risk"], first["margin"], first["maintenance"]) == (
        "4", "17", "11", "5")
    assert first["free_buffer"] == "6789" and first["stressed_equity"] == "6783"
    assert report["rows"][1]["risk"] == "30"
    assert "per_entry_risk" in report["binding"]
    assert size(6799)["quantity"] == 0 and size(6800)["quantity"] == 1
    assert report["entry_enabled"] is report["qualified"] is report["currency_enabled"] is False


def test_strict_loss_floor_equality_and_liquidation():
    cap = replace(genesis(9917), daily_base=10000)
    first = size(capital=cap)["rows"][0]
    assert first["stressed_equity"] == "9900" and "daily_floor" in first["failed"]
    cap = replace(genesis(9817), weekly_base=10000)
    assert "weekly_floor" in size(capital=cap)["rows"][0]["failed"]
    cap = replace(genesis(9517), peak=10000)
    assert "drawdown_floor" in size(capital=cap)["rows"][0]["failed"]
    first = size(22)["rows"][0]
    assert first["stressed_equity"] == first["liquidation_floor"] == "5"
    assert first["liquidates"] is True and "liquidation" in first["failed"]


def test_short_stop_and_capital_buffer():
    short = replace(TICKET, side="SELL", stop=110)
    first = size(ticket=short, capital=genesis(6800, buffer=10))["rows"][0]
    assert first["stop_loss"] == "12" and first["gap_loss"] == "14"
    assert first["risk"] == "18" and first["notional"] == "100"
    assert first["maintenance"] == "6" and first["free_buffer"] == "6780"
    assert first["minimum_genesis_capital"] == "7200"
    assert size(ticket=replace(short, stop=100))["binding"] == ("illegal_stop_or_entry",)
    assert size(ticket=replace(TICKET, gap_ticks=100))["status"] == "unsupported"


def test_full_collateral_cap_and_tier_discontinuity_are_exhaustive():
    terms = replace(TERMS, tick_value=F(1, 100), quantum=F(1, 100))
    ticket = replace(TICKET, max_steps=3)
    tiers = (MarginTier(1, 1, F(1, 2), 3000), MarginTier(3, F(1, 10), F(1, 20), 0))
    zero = FeeRule(0, 0, F(1, 100))
    found = size(10000, terms=terms, ticket=ticket, tiers=tiers, entry_fee=zero,
                 exit_fee=zero, collateral_quantum=F(1, 100))
    assert found["rows"][0]["margin"] == "3000" and not found["rows"][0]["fits"]
    assert "margin_cap" in found["rows"][0]["failed"]
    assert found["feasible"] == (2, 3) and found["quantity"] == 3 and found["nonmonotonic"]
    assert found["minimum_ticket_capital"] == "15000"
    assert found["minimum_capital_size"] == 2 and found["minimum_viable_capital"] == "104"


def test_distinct_currency_routes_use_debit_sides_and_outward_rounding():
    terms = Terms("USD", "USD", "PKR", "EUR", "GBP", "PKR", F(1, 10000), F(1, 100),
                  RULE, "half-away")
    rates = (Fixing("USD", "PKR", 10, 10, 280, 281), Fixing("USD", "EUR", 10, 10, 1, 2),
             Fixing("EUR", "PKR", 10, 10, 2, 3), Fixing("GBP", "PKR", 10, 10, 3, 4))
    fee = FeeRule(F(1, 100), F(2, 100), F(1, 100))
    args = dict(terms=terms, fx=rates, entry_fee=fee, exit_fee=fee, collateral_quantum=F(1, 100))
    report = size(10000, **args)
    first = report["rows"][0]
    assert first["notional_quote"] == "101/10000" and first["notional"] == "71/25"
    assert first["stop_loss"] == "31/100" and first["gap_loss"] == "37/100"
    assert first["fees"] == "4/25" and first["risk"] == "53/100"
    assert first["collateral_initial"] == "1/100" and first["margin"] == "3/100"
    assert first["maintenance"] == "3/100" and first["minimum_genesis_capital"] == "212"
    assert size(10000, **{**args, "fx": rates[:-1]})["quantity"] is None
    future = replace(rates[0], published=11)
    assert size(10000, **{**args, "fx": (future, *rates[1:])})["status"] == "unsupported"
    stale = replace(rates[0], effective=9)
    assert size(10000, **{**args, "fx": (stale, *rates[1:])})["status"] == "unsupported"


def test_missing_rules_and_capacity_limits_are_not_a_zero_result():
    for overrides in (dict(tiers=None), dict(entry_fee=None), dict(collateral_quantum=None),
                      dict(terms=replace(TERMS, rule=None))):
        report = size(**overrides)
        assert report["status"] == "unsupported" and report["quantity"] is None
    none = size(ticket=replace(TICKET, liquidity=0))
    assert none["quantity"] == 0 and none["minimum_viable_capital"] is None
    assert "liquidity" in none["binding"]
    assert size(capital=replace(genesis(100000), occupied=True))["quantity"] == 0
    with pytest.raises(ValueError, match="oracle size bound"):
        replace(TICKET, max_steps=257)
    with pytest.raises(ValueError, match="margin tier coverage"):
        size(tiers=(MarginTier(4, 1, 1, 0),))


def test_account_aggregate_risk_and_margin_buffer_are_not_ignored():
    cap = replace(genesis(10000, buffer=3), other_risk=34, available_margin=13)
    first = size(capital=cap)["rows"][0]
    assert first["risk"] == "17" and first["free_buffer"] == "-1"
    assert "aggregate_risk" in first["failed"] and "margin_available" in first["failed"]
    assert "per_entry_risk" not in first["failed"]
