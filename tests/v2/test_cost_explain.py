"""Cost components and paired uncertainty. Midpoint is not an execution price."""

from fractions import Fraction

from grog.v2.cost_explain import (
    account_report,
    correct_fee,
    diagnose,
    extra_cost_headroom,
    fee_stress,
    leave_one_out,
    loss_tail,
    paired_bootstrap,
    session_rows,
    signed_shortfall,
    spread_ladder,
)
from grog.v2.evaluation import EquityMark, RoundTrip, SessionNet


def test_shortfall_splits_without_filling_at_the_midpoint():
    buy = signed_shortfall(side=1, quantity=2, multiplier=Fraction(1), midpoint=Fraction(10),
                           quote=Fraction(11), arrival=Fraction(12), fill=Fraction(13),
                           conversion=Fraction(1))
    assert buy["shortfall"] == 6 and buy["spread"] == buy["delay"] == buy["execution"] == 2
    assert buy["filled_at_midpoint"] is False
    sell = signed_shortfall(side=-1, quantity=1, multiplier=Fraction(1), midpoint=Fraction(10),
                            quote=Fraction(9), arrival=Fraction(9), fill=Fraction(9),
                            conversion=Fraction(1))
    assert sell["shortfall"] == 1
    unknown = signed_shortfall(side=1, quantity=1, multiplier=Fraction(1), midpoint=Fraction(10),
                               quote=Fraction(11), arrival=None, fill=Fraction(12),
                               conversion=Fraction(1))
    assert unknown["status"] == "unknown" and unknown["cash"] is None


def test_headroom_spread_coincidence_and_paired_idle_days():
    assert extra_cost_headroom(Fraction(0), Fraction(1))["headroom"] is None
    assert extra_cost_headroom(Fraction(-2), Fraction(0))["headroom"] is None
    assert extra_cost_headroom(Fraction(5), Fraction(2))["headroom"] == 3
    ladder = spread_ladder(100, 102)
    assert "ADVERSE=SEVERE" in ladder["coincident"]
    assert ladder["synthetic"] is True
    left = tuple(SessionNet(index, Fraction(index % 2), 1 if index % 2 else 0)
                 for index in range(5))
    right = tuple(SessionNet(index, Fraction(0), 0) for index in range(5))
    found = paired_bootstrap(left, right, block=5)
    assert found.draws == 10000 and found.block == 5
    assert session_rows(left)["idle"] == 3
    assert leave_one_out(tuple(Fraction(i) for i in (1, 2, 3, 4))) == (
        Fraction(9), Fraction(8), Fraction(7), Fraction(6))
    assert loss_tail(tuple(Fraction(-i) for i in range(3)), Fraction(-2))["insufficient"] is True
    longer = tuple(SessionNet(index, Fraction(1), 1) for index in range(20))
    assert paired_bootstrap(longer, longer, block=10).block == 10
    assert paired_bootstrap(longer, longer, block=20).block == 20


def _trip(gross, costs, risk, turnover, side, start, end):
    return RoundTrip(Fraction(gross), Fraction(costs), Fraction(risk), Fraction(turnover),
                     side, start, end)


def test_diagnosis_separates_cash_from_missing_and_counterfactual_cost():
    improved = signed_shortfall(
        side=1, quantity=1, multiplier=Fraction(1), midpoint=Fraction(10), quote=Fraction(11),
        arrival=Fraction(11), fill=Fraction(9), conversion=Fraction(1))
    assert improved["shortfall"] < 0 and improved["filled_at_midpoint"] is False
    sold = _trip(-1, 0, 2, 4, -1, 0, 1)
    bought = _trip(4, 6, 2, 8, 1, 2, 3)
    corrected = correct_fee(bought, Fraction(1))
    assert corrected.costs == 1 and corrected.net == 3
    book = diagnose((sold, corrected), opening=Fraction(10), closing=Fraction(12), unfilled=1,
                    opportunity=Fraction(5))
    assert book["status"] == "explained" and book["residual"] == 0
    assert book["gross"] == 3 and book["charges"] == 1 and book["net"] == 2
    assert book["opportunity"] == 5 and book["opportunity_in_cash"] is False
    assert book["headroom"] == 2 and book["loss_over_initial_risk"] == (Fraction(0), Fraction(0))
    assert book["turnover"] == 12 and book["break_even_cost_per_turnover"] == Fraction(1, 4)
    gap = diagnose((_trip(1, 6, 2, 4, 1, 0, 1),), opening=Fraction(10), closing=Fraction(5))
    assert gap["status"] == "explained" and gap["net"] == -5 and gap["headroom"] == -5
    assert gap["loss_over_initial_risk"] == (Fraction(3),)
    consumed = diagnose((_trip(0, 2, 1, 1, 1, 0, 1),), opening=Fraction(10), closing=Fraction(8))
    assert consumed["headroom"] is None and consumed["net"] == -2
    broken = diagnose((_trip(1, 0, 1, 1, 1, 0, 1),), opening=Fraction(10), closing=Fraction(12))
    assert broken["status"] == "unreconciled" and broken["residual"] == 1
    unknown = diagnose((), opening=Fraction(10), closing=Fraction(10), unfilled=1, opportunity=None,
                       conversion=None)
    assert unknown["status"] == "unknown" and unknown["cash"] is None
    assert unknown["missing"] == ("conversion", "opportunity")
    stressed = fee_stress(Fraction(8))
    assert stressed["rows"] == (("BASE", Fraction(8)), ("ADVERSE", Fraction(12)),
                                ("SEVERE", Fraction(16)))
    assert stressed["replaces_primary"] is False
    marks = (EquityMark(0, 1, Fraction(100)), EquityMark(10, 2, Fraction(120)),
             EquityMark(30, 3, Fraction(90)))
    sessions = (SessionNet(0, Fraction(2), 1), SessionNet(1, Fraction(0), 0),
                SessionNet(2, Fraction(-3), 1))
    report = account_report(sessions, marks, weeks=(Fraction(-1), Fraction(4)))
    assert report["idle"] == 1 and report["net"] == -1
    assert report["peak_to_trough"] == 30 and report["underwater_ms"] == 20
    assert report["worst_session_net"] == -3 and report["worst_week_net"] == -1
    assert report["qualified"] is False
