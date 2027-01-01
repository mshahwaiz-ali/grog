"""Exact signed diagnostic allocation, with no invented executable fills."""

from dataclasses import dataclass
from fractions import Fraction as F
from types import SimpleNamespace

import pytest

from grog.v2.accounting import Kind
from grog.v2.missed_opportunity import _multi_value, _value, reference_allocation


@pytest.mark.parametrize(("missed", "gross", "fees", "expected"), [
    (2, F(89, 5), F(8), ("89/5", "8", "49/5")),
    (1, F(89, 5), F(8), ("89/10", "4", "49/10")),
    (2, F(1, 5), F(8), ("1/5", "8", "-39/5")),
    (1, F(1, 5), F(8), ("1/10", "4", "-39/10")),
    (1, F(-2), F(8), ("-1", "4", "-5")),
    (0, F(-2), F(8), ("0", "0", "0")),
])
def test_reference_allocation_keeps_missed_gains_and_avoided_losses(missed, gross, fees, expected):
    result = reference_allocation(2, missed, gross, fees)
    assert tuple(result.values()) == expected
    assert F(result["opportunity_gross"]) - F(result["opportunity_fees"]) == F(
        result["opportunity_net"])


@pytest.mark.parametrize(("quantity", "missed"), [(0, 0), (2, 3), (2, -1), (2, True), (True, 1)])
def test_invalid_quantity(quantity, missed):
    with pytest.raises(ValueError, match="opportunity quantity"):
        reference_allocation(quantity, missed, F(1), F(0))


@pytest.mark.parametrize(("gross", "fees"), [(1.0, F(0)), (F(1), F(-1)), (F(1), 0)])
def test_invalid_money(gross, fees):
    with pytest.raises(ValueError, match="opportunity money"):
        reference_allocation(2, 1, gross, fees)


@dataclass(frozen=True)
class _Opening:
    equity: int
    evidence: str


def _cycle(role, number, *, requested=2, filled=2, opening=100, gross="0", fees="0"):
    at = number * 100
    order = SimpleNamespace(intent=f"decision-{number}", mode="OFFLINE", account="A",
                            instrument="C1", side="BUY", expiry=at + 50, quantity=requested)
    cycle = SimpleNamespace(request=order, proof=SimpleNamespace(
        token=f"{role}-{number}", filled=filled), attempted_at=at,
        snapshot=_Opening(opening, role), facts=())
    trip = None if not filled else dict(gross=gross, costs=fees)
    return SimpleNamespace(closed=cycle, created_at=at), trip


def _path(entries):
    cycles = tuple(c for c, _ in entries)
    trips = [t for _, t in entries if t is not None]
    requested = sum(c.closed.request.quantity for c in cycles)
    filled = sum(c.closed.proof.filled for c in cycles)
    gross = sum(F(t["gross"]) for t in trips)
    fees = sum(F(t["costs"]) for t in trips)
    return (dict(outcome="COMPLETE", net=str(gross - fees), gross=str(gross), fees=str(fees),
                 submitted=len(cycles), filled_steps=filled, requested_steps=requested,
                 missed_steps=requested - filled),
            dict(history=SimpleNamespace(cycles=cycles), body=dict(trips=trips)))


def _matched_entries():
    # Both first cycles earn 2, so the second opening cash is still matched.
    reference = (_cycle("ref", 1, gross="10", fees="8"),
                 _cycle("ref", 2, opening=102, gross="-2", fees="8"))
    stressed = (_cycle("stress", 1, filled=1, gross="6", fees="4"),
                _cycle("stress", 2, opening=102, filled=0))
    return reference, stressed


def _compare(reference, stressed):
    left, a = _path(reference)
    right, b = _path(stressed)
    return _multi_value(left, right, a, b, F(4))


def test_multi_cycle_prices_each_observed_reference_without_pooling_quantities():
    reference, stressed = _matched_entries()
    report = _compare(reference, stressed)
    assert report["status"] == "priced reference allocation"
    assert report["priced_steps"] == 3 and report["unpriced_steps"] == 0
    assert report["reference_steps"] == 4 and report["unmatched_reference"] == []
    assert report["opportunity_gross"] == "3" and report["opportunity_fees"] == "12"
    assert report["opportunity_net"] == "-9"
    assert [r["opportunity_net"] for r in report["cycles"]] == ["1", "-10"]
    assert all(r["same_opening"] and r["matched_decision"] for r in report["cycles"])
    assert not report["opportunity_in_cash"] and not report["qualified"]


def test_diverged_and_unsubmitted_decisions_cannot_contribute_complete_money():
    reference, stressed = _matched_entries()
    reference += (_cycle("ref", 3, opening=92, gross="20", fees="8"),)
    stressed = (stressed[0], _cycle("stress", 2, opening=101, filled=0),
                _cycle("stress", 4, opening=101, filled=0))
    report = _compare(reference, stressed)
    assert report["status"] == "partial reference allocation"
    assert report["priced_steps"] == 1 and report["unpriced_steps"] == 4
    assert report["opportunity_net"] is report["reference_steps"] is None
    assert report["priced_subtotal"]["opportunity_net"] == "1"
    assert [r["reason"] for r in report["cycles"]] == [
        None, "different entry decision or opening account", "no submitted reference decision",
    ]
    unmatched, = report["unmatched_reference"]
    assert unmatched["intent"] == "decision-3"
    assert unmatched["reason"] == "not submitted on stressed path"
    assert unmatched["opportunity_net"] is None


@pytest.mark.parametrize(("reference", "reason"), [
    ((_cycle("ref", 1, filled=1, gross="10", fees="4"),),
     "insufficient fully filled reference quantity"),
    ((_cycle("ref", 1, gross="10", fees="9"),), "nonlinear or revised reference charges"),
])
def test_multi_cycle_refuses_partial_or_nonlinear_reference(reference, reason):
    report = _compare(reference, (_cycle("stress", 1, filled=0),))
    assert report["status"] == "insufficient" and report["unpriced_steps"] == 2
    assert report["opportunity_net"] is report["priced_subtotal"] is None
    assert report["cycles"][0]["reason"] == reason


def test_multi_cycle_retains_no_miss_and_reference_only_as_distinct_evidence():
    reference, _ = _matched_entries()
    stressed = (_cycle("stress", 1, gross="10", fees="8"),)
    report = _compare(reference, stressed)
    assert report["status"] == "no miss" and report["opportunity_net"] == "0"
    assert report["priced_steps"] == report["unpriced_steps"] == 0
    assert report["unmatched_reference"][0]["opportunity_net"] is None
    assert _compare((), ())["cycles"] == []
    with pytest.raises(ValueError, match="duplicate opportunity decision"):
        _compare((reference[0], reference[0]), stressed)


@pytest.mark.parametrize("valuation", [_value, _multi_value], ids=["single", "multi"])
@pytest.mark.parametrize("field", ["mode", "account", "instrument", "revision"])
def test_reference_identity_and_revised_fees_refuse_valuation(valuation, field):
    reference = (_cycle("ref", 1, gross="10", fees="8"),)
    stressed = (_cycle("stress", 1, filled=0),)
    left, a = _path(reference)
    right, b = _path(stressed)
    # Even an unchanged aggregate fee cannot authenticate linear unrevised charges.
    if field == "revision":
        reference[0][0].closed.facts = (SimpleNamespace(kind=Kind.REVISE_FEE),)
        reason = "nonlinear or revised reference charges"
    else:
        setattr(stressed[0][0].closed.request, field, "different")
        reason = "different entry decision or opening account"
    result = valuation(left, right, a, b, F(4))
    assert result["status"] == "insufficient" and result["opportunity_net"] is None
    assert not result["opportunity_in_cash"] and not result["qualified"]
    assert left["net"] == "2" and right["net"] == "0"
    if valuation is _multi_value:
        assert result["unpriced_steps"] == 2
        assert result["cycles"][0]["reason"] == reason
    else:
        assert result["reason"] == reason
