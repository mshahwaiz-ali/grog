"""Cost components and paired uncertainty. Midpoint is not an execution price."""

from fractions import Fraction

from grog.v2.cost_explain import (
    extra_cost_headroom,
    leave_one_out,
    loss_tail,
    paired_bootstrap,
    session_rows,
    signed_shortfall,
    spread_ladder,
)
from grog.v2.evaluation import SessionNet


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
