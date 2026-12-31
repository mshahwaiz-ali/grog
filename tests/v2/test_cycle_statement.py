from dataclasses import replace
from fractions import Fraction

import pytest
from test_accounting import fact
from test_cycle_history import expired
from test_cycle_rotation import dispatch, first_trade, next_input, rotate
from test_lifecycle import start
from test_reduction import proof
from test_risk import BOOK, P

from grog.v2.accounting import Kind
from grog.v2.cycle_history import archive_cycle, genesis
from grog.v2.cycle_statement import _flows, reconcile_archive
from grog.v2.lifecycle import Action, Report


def test_expired_no_fabricated_trip(tmp_path):
    life = start(tmp_path)
    h = archive_cycle(life, expired(life), expected_tip=genesis(P))
    result = reconcile_archive(life.gate, expected_tip=h.tip)
    assert result.cash == 100000 and result.unfilled == 1 and not result.trips


def test_statement_revisions_and_independent_mismatch(tmp_path):
    life, _, _, (entry, _) = first_trade(tmp_path)
    correction = fact(1004, kind=Kind.REVISE_FEE, fee="1", link=entry.identity, b=BOOK)
    v = life.apply(Report(life.token, 4, 1004, Action.CORRECTION, correction))
    h = archive_cycle(life, proof(v), expected_tip=genesis(P))
    result = reconcile_archive(life.gate, expected_tip=h.tip)
    trip, = result.trips
    assert trip.gross == 60 and trip.costs == 5 and trip.net == 55
    assert trip.turnover == 4100 and trip.initial_risk == 30
    row, = h.cycles
    bad = replace(row.closed, facts=(replace(entry, ticks=10099), *row.closed.facts[1:]))
    with pytest.raises(ValueError, match="statement cash"):
        _flows(P, replace(h, cycles=(replace(row, closed=bad),)))


def test_repeated_cycles_charge_one_cent_total(tmp_path):
    cash = Fraction("99999.99")
    life, first, _, _ = first_trade(tmp_path, fee=".0025", price=10100, cash=cash)
    data = next_input(cash)
    rotation = rotate(life, first, genesis(P), data)
    current, _ = dispatch(life, rotation, data)
    with pytest.raises(ValueError):
        reconcile_archive(current.gate, expected_tip=rotation.history.tip)
    for n, steps in ((2, 2), (3, -2)):
        deal = fact(1040 + n, steps, 10100, ".0025", b=BOOK)
        current.apply(Report(current.token, n, deal.at, Action.ENTRY if n == 2 else Action.EXIT,
                             deal, 10000 if n == 2 else None, max(0, steps)))
    h = archive_cycle(current, proof(current.view()), expected_tip=rotation.history.tip)
    result = reconcile_archive(current.gate, expected_tip=h.tip)
    assert result.cash == cash and [t.costs for t in result.trips] == [Fraction(1, 100), 0]
