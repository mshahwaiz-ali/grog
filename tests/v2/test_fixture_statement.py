from dataclasses import replace
from fractions import Fraction

import pytest
from test_lifecycle import MANIFEST, quote, start
from test_risk import ORDER, P
from test_trial_entry import F

from grog.v2.fixture_statement import FixtureStatement


def test_two_prices_stop_depth_rebound_and_cash(tmp_path):
    life = start(tmp_path)
    state = FixtureStatement.submitted(P, F, ORDER, life.token, quote(1, 1000))
    with pytest.raises(ValueError, match="ACK not due"):
        state.acknowledge(1001)
    state, ack = state.acknowledge(1002)
    life.apply(ack)
    for q in (quote(2, 1002), quote(3, 1003), quote(4, 1004, 10089, 10090),
              quote(5, 1005, 9999, 10000, 0), quote(6, 1006, 9998, 9999),
              quote(7, 1007, 10010, 10011)):
        state = state.observe(q)
        if q.stamp.arrival_sequence > 2:
            life.quote(MANIFEST, q)
            life.reconcile(state.proof)
    assert state.basis == 10095 and state.realized == Fraction("-18.2")
    assert life.closed_cycle(state.proof).proof.cash == Fraction("99973.8")


def test_changed_price_fails_reconciliation(tmp_path):
    life = start(tmp_path)
    state = FixtureStatement.submitted(P, F, ORDER, life.token, quote(1, 1000))
    state, ack = state.acknowledge(1002)
    life.apply(ack)
    state = state.observe(quote(2, 1003, qty=2))
    life.quote(MANIFEST, quote(2, 1003, 10098, 10099, 2))
    with pytest.raises(ValueError, match="inconsistent"):
        life.reconcile(state.proof)
    assert life.view().unknown and life.gate.status().halted


def test_expire_partial_no_new_entry(tmp_path):
    life = start(tmp_path)
    state = FixtureStatement.submitted(P, F, ORDER, life.token, quote(1, 1000))
    state, ack = state.acknowledge(1002)
    life.apply(ack)
    q = quote(2, 1003)
    state = state.observe(q)
    life.quote(MANIFEST, q)
    with pytest.raises(ValueError, match="observation"):
        state.observe(q)
    state = state.expire(1030).observe(quote(3, 1030))
    life.expire_entry(1030)
    assert life.reconcile(state.proof).position == 1


@pytest.mark.parametrize("short", [True, False])
def test_partial_stop_cannot_refill(tmp_path, short):
    order = replace(ORDER, side="SELL", adverse_entry=10099, stop=10200) if short else ORDER
    life = start(tmp_path, order=order)
    state = FixtureStatement.submitted(P, F, order, life.token, quote(1, 1000))
    state, ack = state.acknowledge(1002)
    life.apply(ack)
    stop = quote(3, 1004, 10499, 10500) if short else quote(3, 1004, 9999, 10000)
    for q in (quote(2, 1003), stop, quote(4, 1005)):
        state = state.observe(q)
        life.quote(MANIFEST, q)
        life.reconcile(state.proof)
    assert state.proof.filled == 1 and state.proof.position == 0
    assert state.proof.cash == (Fraction("99955.9") if short else Fraction("99985.9"))
    assert life.gate.status().halted
