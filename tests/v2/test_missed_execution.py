"""Definitive missed quantities are not counterfactual returns."""

from copy import deepcopy
from types import SimpleNamespace as NS

import pytest

from grog.v2.missed_execution import archived_missed_entries, missed_entries, verify_missed_entries


def _row(token, side, requested, filled, phase):
    return dict(token=token, side=side, requested=requested, filled=filled, phase=phase)


def _fixtures():
    rows = [_row("a", 1, 4, 4, "FILLED"), _row("b", -1, 5, 2, "CANCELLED"),
            _row("c", 1, 3, 0, "EXPIRED"), _row("d", -1, 1, 0, "REJECTED")]
    counts = dict(submitted=4, full=1, partial=1, unfilled=2)
    fills = [dict(action="ENTRY", token="a", side=1, quantity=1),
             dict(action="ENTRY", token="a", side=1, quantity=3),
             dict(action="ENTRY", token="b", side=-1, quantity=2),
             dict(action="EXIT", token="a", side=-1, quantity=4)]
    return rows, counts, fills


def test_exact_archive_coverage_and_missing_cost():
    rows, counts, fills = _fixtures()
    history = NS(cycles=tuple(NS(closed=NS(
        proof=NS(token=r["token"], filled=r["filled"], phase=r["phase"]),
        request=NS(side="BUY" if r["side"] == 1 else "SELL", quantity=r["requested"])))
        for r in rows))
    result = archived_missed_entries(history)
    assert result == missed_entries(rows) == verify_missed_entries(result, counts, fills)
    assert result["requested_steps"] == 13 and result["filled_steps"] == 6
    assert result["missed_steps"] == 7 and result["opportunity_net"] is None
    assert result["opportunity_basis"] == "unpriced-counterfactual"
    assert not result["qualified"] and not result["opportunity_in_cash"]


def test_no_submitted_orders_and_full_orders_are_not_misses():
    empty = missed_entries(())
    assert empty["submitted"] == 0 and empty["opportunity_net"] == "0"
    assert empty["scope"] == "submitted-entry-quantity"
    full = missed_entries((_row("a", 1, 3, 3, "FILLED"),))
    assert full["missed_steps"] == 0 and full["opportunity_net"] == "0"
    assert full["opportunity_basis"] == "no-unfilled-quantity"


@pytest.mark.parametrize("patch", [dict(side=True), dict(requested=0), dict(filled=5),
                                  dict(filled=True), dict(phase="WORKING"),
                                  dict(phase="FILLED"), dict(phase="REJECTED")])
def test_reject_nonterminal_or_inconsistent_quantity(patch):
    row = _row("a", 1, 4, 2, "CANCELLED") | patch
    with pytest.raises(ValueError):
        missed_entries((row,))


def test_reject_duplicate_identity_and_invented_opportunity():
    rows, counts, fills = _fixtures()
    with pytest.raises(ValueError, match="identity"):
        missed_entries((*rows, rows[0]))
    result = missed_entries(rows)
    for value in ("100", "-100", "0"):
        tampered = result | {"opportunity_net": value}
        with pytest.raises(ValueError, match="summary"):
            verify_missed_entries(tampered, counts, fills)


def test_reject_tampered_counts_and_fill_side():
    rows, counts, fills = _fixtures()
    result = missed_entries(rows)
    with pytest.raises(ValueError, match="counts"):
        verify_missed_entries(result, counts | {"partial": 0}, fills)
    bad = deepcopy(fills)
    bad[2]["side"] = 1
    with pytest.raises(ValueError, match="fills"):
        verify_missed_entries(result, counts, bad)
