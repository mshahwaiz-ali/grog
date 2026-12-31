"""Synthetic close requests, cancellation boundaries and price priority."""

from dataclasses import replace

import pytest
from test_equity import opened
from test_lifecycle import MANIFEST, quote, report
from test_risk import P

from grog.v2.lifecycle import Action, Lifecycle, Proof
from grog.v2.risk import Gate


def proof(v):
    return Proof(**{k: getattr(v, k) for k in Proof.__annotations__})


@pytest.mark.parametrize("reason", ["time-stop", "scheduled-closeout", "opposite-signal"])
def test_durable_partial_exit(tmp_path, reason):
    life = opened(tmp_path)
    v = life.request_exit(proof(life.view()), 1005, reason)
    assert v.reduce_at == 1005 and v.position == 2
    life = Lifecycle(Gate(life.gate.path, P), life.token)
    assert life.request_exit(proof(v), 1005, reason) == v
    assert life.quote(MANIFEST, quote(2, 1005)) == v
    assert life.quote(MANIFEST, quote(3, 1006, qty=None)) == v
    partial = life.quote(MANIFEST, quote(4, 1007, 10400, 10401))
    assert partial.position == partial.protected == 1 and partial.stop == 10000
    flat = life.quote(MANIFEST, quote(5, 1008, 10400, 10401, 9))
    assert flat.position == 0 and flat.reduce_at is None
    assert life.closed_cycle(proof(flat)).proof.cash == 100052


def test_cancel_before_discretionary_close(tmp_path):
    life = opened(tmp_path, qty=1)
    v = life.request_exit(proof(life.view()), 1003, "time-stop")
    assert v.phase == "CANCEL_PENDING" and v.pending == 1
    assert life.quote(MANIFEST, quote(2, 1004)) == v
    life.apply(report(life, v.watermark + 1, Action.CANCELLED, at=1005))
    assert life.quote(MANIFEST, quote(3, 1006)).position == 0


def test_breach_schedules_without_reusing_observation(tmp_path):
    life = opened(tmp_path)
    v = life.quote(MANIFEST, quote(2, 1003, 40100, 40101))
    assert v.reduce_at == 1003 and v.position == 2
    assert life.quote(MANIFEST, quote(3, 1004)).position == 1
    assert life.quote(MANIFEST, quote(4, 1005, qty=2)).position == 0
    assert life.gate.status().halted


def test_wrong_proof_and_regression(tmp_path):
    life = opened(tmp_path)
    v = life.view()
    with pytest.raises(ValueError, match="inconsistent"):
        life.request_exit(replace(proof(v), position=1), 1003, "time-stop")
    with pytest.raises(ValueError, match="regression"):
        life.request_exit(proof(v), 1001, "time-stop")
    assert life.view() == v


def test_trigger_with_working_remainder_requests_cancel(tmp_path):
    life = opened(tmp_path, qty=1)
    triggered = life.quote(MANIFEST, quote(2, 1003, 9999, 10000, 0))
    v = life.request_exit(proof(triggered), 1004, "scheduled-closeout")
    assert v.triggered and v.pending == 1 and v.phase == "CANCEL_PENDING"
    assert life.quote(MANIFEST, quote(3, 1005)).position == 0
    assert life.gate.status().halted
