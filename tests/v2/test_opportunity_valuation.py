"""Exact signed diagnostic allocation, with no invented executable fills."""

from fractions import Fraction as F

import pytest

from grog.v2.missed_opportunity import reference_allocation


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
