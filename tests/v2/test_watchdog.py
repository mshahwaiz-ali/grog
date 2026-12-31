import pytest
from test_execution_profile import PROFILE, setup_life
from test_lifecycle import MANIFEST, quote
from test_risk import ORDER, P, S

from grog.v2.execution_profile import bind_profile
from grog.v2.lifecycle import Lifecycle
from grog.v2.risk import Gate


def test_stale_entry_requests_cancel_without_releasing_reservation(tmp_path):
    life = setup_life(tmp_path)
    prior = life.gate.status()
    assert life.supervise_clock(1003).phase == "WORKING"
    assert not life.gate.status().halted
    v = life.supervise_clock(1004)
    assert v.phase == "CANCEL_PENDING" and v.pending == 2
    assert life.gate.status().halted and life.gate.status().reserved == prior.reserved
    assert life.supervise_clock(1005) == v
    assert life.supervise_clock(1030).pending == 0


def test_silence_while_protected_retains_stop_and_waits_for_fresh_depth(tmp_path):
    life = setup_life(tmp_path)
    v = life.quote(MANIFEST, quote(2, 1004, 10095, 10097, 4))
    assert life.supervise_clock(1010) == v
    due = life.supervise_clock(1011)
    assert due.reduce_at == 1011 and due.position == due.protected == 2
    assert due.stop == v.stop and due.cash == v.cash
    assert life.quote(MANIFEST, quote(3, 1014, qty=4)).position == 2
    assert life.quote(MANIFEST, quote(4, 1015, qty=4)).position == 0
    assert life.gate.status().halted


def test_unacknowledged_timeout_unknown(tmp_path):
    gate = Gate.create(tmp_path / "orders.grogrisk", P)
    bind_profile(gate, PROFILE)
    token = gate.reserve(ORDER, S, 1000)
    gate.dispatch(token, ORDER, S, 1000)
    life = Lifecycle(gate, token)
    assert life.supervise_clock(1004).unknown
    assert life.supervise_clock(1030).pending == 2
    assert gate.status().halted


def test_clock_regression_across_restart(tmp_path):
    life = setup_life(tmp_path)
    life.supervise_clock(1003)
    reopened = Lifecycle(Gate(life.gate.path, P), life.token)
    with pytest.raises(ValueError, match="regression"):
        reopened.supervise_clock(1002)
    assert reopened.gate.status().halted
