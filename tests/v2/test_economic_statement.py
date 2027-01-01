"""Independent hand-calculated synthetic statement vectors."""

from dataclasses import replace
from fractions import Fraction as F

import pytest

from grog.v2.economic_statement import (
    RULE,
    Charge,
    Correction,
    FeeRule,
    Fill,
    Fixing,
    Settlement,
    Terms,
    statement_report,
)

TERMS = Terms("USD", "USD", "PKR", "EUR", "GBP", "PKR", F(1, 10000), F(1, 100),
              RULE, "half-away")
ZERO = FeeRule(0, 0, F(1, 100))


def fixing(source, at, rate, *, published=None, debit=None):
    return Fixing(source, "PKR", at, at if published is None else published,
                  rate, rate if debit is None else debit)


def simple(qty, ticks=101):
    return (Fill("open", 1, "a", "OPEN", qty, 100),
            Charge("fee-a", 2, "a", ZERO, fixing("GBP", 2, 1)),
            Fill("exit", 3, "b", "CLOSE", qty, ticks, fixing("USD", 3, 280)),
            Charge("fee-b", 4, "b", ZERO, fixing("GBP", 4, 1)))


def statement(events, terms=TERMS, side="BUY", as_of=10, mark=None):
    return statement_report(terms, opening_cash=1000, side=side, events=events,
                            as_of=as_of, mark=mark)


@pytest.mark.parametrize(("qty", "side", "ticks", "exact", "posted"), [
    (1, "BUY", 101, "7/250", "3/100"),
    (10, "BUY", 101, "7/25", "7/25"),
    (1, "SELL", 101, "-7/250", "-3/100"),
    (10, "SELL", 99, "7/25", "7/25"),
    (4, "BUY", 101, "14/125", "11/100"),
])
def test_aggregate_direct_settlement(qty, side, ticks, exact, posted):
    report = statement(simple(qty, ticks), side=side)
    assert report["gross"] == posted and report["position"] == 0
    row = report["postings"][1]
    assert row["exact_account"] == exact and row["conversions"] == 1
    assert F(report["cash"]) == 1000 + F(posted)
    assert report["equity"] == report["cash"] and report["unrealized"] == "0"
    assert report["qualified"] is report["entry_enabled"] is False


def test_conservative_rounding_credits_down_and_debits_up():
    terms = replace(TERMS, rounding="signed-floor")
    assert statement(simple(1), terms)["net"] == "1/50"
    assert statement(simple(1), terms, side="SELL")["net"] == "-3/100"


def multi():
    fee = FeeRule(F(1, 10), 3, F(1, 100))
    return (Fill("open-1", 1, "a", "OPEN", 4, 100),
            Fill("open-2", 2, "a", "OPEN", 6, 102),
            Charge("fee-a", 3, "a", fee, fixing("GBP", 3, 2)),
            Settlement("settle", 4, 103, fixing("USD", 4, 2)),
            Fill("close-1", 5, "b", "CLOSE", 4, 104, fixing("USD", 5, 3)),
            Fill("close-2", 6, "b", "CLOSE", 6, 105, fixing("USD", 6, 4)),
            Charge("fee-b", 7, "b", fee, fixing("GBP", 7, 2)))


def test_partial_fills_minimum_charges_settlement_then_exit_and_correction():
    terms = replace(TERMS, tick_value=F(1))
    events = multi()
    found = statement(events, terms)
    # 4*3 + 6*1 at FX 2 = 36; 4*1 at FX 3 = 12; 6*2 at FX 4 = 48.
    assert [r["account"] for r in found["postings"]] == ["-6", "36", "12", "48", "-6"]
    assert (found["gross"], found["fees"], found["cash"]) == ("96", "12", "1084")
    revision = Correction("revision", 8, replace(events[3], ticks=102))
    corrected = statement((*events, revision), terms)
    assert corrected["corrections"] == (("revision", "settle"),)
    assert [r["account"] for r in corrected["postings"]] == ["-6", "16", "24", "72", "-6"]
    assert corrected["cash"] == "1100" and corrected["conversions"] == found["conversions"]
    assert statement(events, terms) == found


def test_open_position_mark_is_not_cash_and_fifo_partial_close():
    terms = replace(TERMS, tick_value=F(1))
    events = multi()
    before_settle = (events[0], events[1], events[2],
                     replace(events[4], fixing=fixing("USD", 5, 3)),
                     replace(events[-1], at=6, fixing=fixing("GBP", 6, 2)))
    found = statement(before_settle, terms, mark=(105, fixing("USD", 10, 4)))
    # Four older steps close for 4*4*3 = 48; six remain at basis 102.
    assert found["gross"] == "48" and found["fees"] == "12"
    assert found["position"] == 6 and found["cash"] == "1036"
    assert found["unrealized"] == "72" and found["equity"] == "1108"
    assert found["mark"]["conversions"] == 1 and found["conversions"] == 3
    assert statement(before_settle, terms)["status"] == "unsupported"


def test_fx_availability_is_explicit_and_no_unstated_route():
    events = simple(10)
    delayed = replace(events[2], fixing=fixing("USD", 3, 280, published=9))
    pending = (*events[:2], delayed, events[3])
    assert statement(pending, as_of=8)["cash"] is None
    assert statement(pending)["cash"] == "25007/25"
    assert statement(events, replace(TERMS, rule=None))["status"] == "unsupported"
    assert statement(events, replace(TERMS, settlement="EUR"))["status"] == "unsupported"
    assert statement(events, replace(TERMS, rounding=None))["status"] == "unsupported"
    assert statement(events[:-1])["reason"] == "missing completed-order fee evidence"
    missing = (*events[:2], replace(events[2], fixing=None), events[3])
    assert statement(missing)["reason"] == "missing FX USD/PKR"
    with pytest.raises(ValueError, match="FX route mismatch"):
        statement((*events[:2], replace(events[2], fixing=fixing("EUR", 3, 280)), events[3]))


def test_malformed_facts_and_corrections_do_not_reconcile():
    events = simple(10)
    with pytest.raises(ValueError, match="fact clock or identity"):
        statement((*events, events[-1]))
    with pytest.raises(ValueError, match="close exceeds position"):
        statement((*events[:2], replace(events[2], quantity=11), events[3]))
    with pytest.raises(ValueError, match="correction changes inventory identity"):
        statement((*events, Correction("bad", 8, replace(events[2], quantity=9))))
    with pytest.raises(ValueError, match="correction uses future FX"):
        statement((*events, Correction("bad", 8, replace(
            events[2], fixing=fixing("USD", 3, 280, published=9)))))
    with pytest.raises(ValueError, match="fee order identity"):
        statement((*events, replace(events[-1], id="extra", at=5)))
    with pytest.raises(ValueError, match="exact amount required"):
        replace(TERMS, tick_value=0.0001)


def test_identity_settlement_does_not_convert_and_idle_is_zero():
    terms = Terms("USD", "USD", "USD", "USD", "USD", "USD", 1, F(1, 100), RULE,
                  "signed-floor")
    events = tuple(replace(e, fixing=None) for e in simple(1))
    found = statement(events, terms)
    assert found["cash"] == "1001" and found["conversions"] == 0
    assert statement((), terms)["cash"] == "1000"
    with pytest.raises(ValueError, match="unexpected identity FX"):
        statement(simple(1), terms)


def test_corrected_fee_and_adverse_fx_side_are_posted_once():
    terms = replace(TERMS, tick_value=F(1), rounding="signed-floor")
    events = simple(1, ticks=99)
    loss = replace(events[2], fixing=fixing("USD", 3, 2, debit=3))
    charge = replace(events[3], rule=FeeRule(1, 2, F(1, 100)),
                     fixing=fixing("GBP", 4, 4, debit=5))
    original = (*events[:2], loss, charge)
    found = statement(original, terms)
    assert (found["gross"], found["fees"], found["cash"]) == ("-3", "10", "987")
    revision = Correction("revision", 8, replace(charge, rule=FeeRule(1, 1, F(1, 100))))
    corrected = statement((*original, revision), terms)
    assert (corrected["gross"], corrected["fees"], corrected["cash"]) == ("-3", "5", "992")
    assert corrected["conversions"] == found["conversions"]
