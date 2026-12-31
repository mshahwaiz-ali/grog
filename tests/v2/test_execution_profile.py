import sqlite3
from dataclasses import replace

import pytest
from test_lifecycle import MANIFEST, quote, report
from test_reduction import proof
from test_risk import ORDER, P, S

from grog.v2.evaluation import Friction, Stress
from grog.v2.execution_profile import ExecutionProfile, bind_profile
from grog.v2.lifecycle import Action, Lifecycle, Report
from grog.v2.research import Window
from grog.v2.risk import Gate

PROFILE = ExecutionProfile(Friction(Stress.ADVERSE, 3, 6, 2, 1, 2), Window(900, 1100), 1)


def setup_life(path, profile=PROFILE):
    gate = Gate.create(path / "orders.grogrisk", P)
    bind_profile(gate, profile)
    token = gate.reserve(ORDER, S, 1000)
    gate.dispatch(token, ORDER, S, 1000)
    life = Lifecycle(gate, token)
    life.apply(report(life, 1, Action.ACK))
    return life


def test_positive_latency_spread_depth_residual_restart(tmp_path):
    life = setup_life(tmp_path)
    assert life.quote(MANIFEST, quote(2, 1003, 10095, 10097, 4)).position == 0
    life = Lifecycle(Gate(life.gate.path, P), life.token)
    assert life.quote(MANIFEST, quote(3, 1004, 10095, 10097, 4)).position == 2
    v = life.request_exit(proof(life.view()), 1005, "time-stop")
    assert life.quote(MANIFEST, quote(4, 1008, 10400, 10402, 4)) == v
    flat = life.quote(MANIFEST, quote(5, 1009, 10400, 10402, 4))
    cycle = life.closed_cycle(proof(flat))
    assert [f.ticks for f in cycle.facts] == [10100, 10397]
    assert str(flat.cash) == "500257/5"


def test_stop_uses_spread_then_slippage(tmp_path):
    life = setup_life(tmp_path)
    assert life.quote(MANIFEST, quote(2, 1004, 10095, 10097, 3)).position == 1
    v = life.quote(MANIFEST, quote(3, 1005, 10001, 10003, 2))
    assert v.position == 0 and str(v.cash) == "499929/5"


@pytest.mark.parametrize("case", ["trigger", "partition", "lost"])
def test_profile_rejections(tmp_path, case):
    life = setup_life(tmp_path)
    if case == "lost":
        with sqlite3.connect(life.gate.path) as db:
            db.execute("DELETE FROM execution_profile")
    with pytest.raises(ValueError):
        life.quote(MANIFEST, quote(1 if case == "trigger" else 2,
                                   1100 if case == "partition" else 1004))
    assert life.gate.status().halted and not life.view().position


def test_no_retrospective_profile_or_boundary_label(tmp_path):
    life = setup_life(tmp_path, replace(PROFILE, window=Window(900, 1030)))
    with pytest.raises(ValueError, match="late profile"):
        bind_profile(life.gate, PROFILE)
    v = life.expire_entry(1030)
    with pytest.raises(ValueError, match="label crosses"):
        life.closed_cycle(proof(v))


@pytest.mark.parametrize("changes", [
    {"depth_num": 0}, {"residual_ticks": 11}, {"max_age_ms": 2},
])
def test_unreservable_profile(tmp_path, changes):
    gate = Gate.create(tmp_path / "orders.grogrisk", P)
    bind_profile(gate, replace(PROFILE, friction=replace(PROFILE.friction, **changes)))
    with pytest.raises(ValueError, match="profile|slippage"):
        gate.reserve(ORDER, S, 1000)
    assert gate.status().attempts == 0


def delayed_quote(seq, event, receipt, bid, count=2):
    q = quote(seq, event, bid, bid + 2, count)
    return replace(q, stamp=replace(q.stamp, received_time_ms=receipt))


def test_delayed_expiry_preserves_original_stop(tmp_path):
    life = setup_life(tmp_path)
    assert life.quote(MANIFEST, quote(2, 1004, 10095, 10097, 2)).position == 1
    expired = life.expire_entry(1030)
    assert expired.pending == 0 and expired.position == 1
    q = delayed_quote(3, 1029, 1031, 9999)
    flat = life.quote(MANIFEST, q)
    assert flat.position == 0 and flat.filled == 1 and flat.at == 1031
    assert life.closed_cycle(proof(flat)).facts[-1].ticks == 9996


def test_delayed_quote_cannot_fill_before_ack_or_skip_sequence(tmp_path):
    life = setup_life(tmp_path)
    first = delayed_quote(2, 1000, 1003, 10095, 4)
    assert life.quote(MANIFEST, first).position == 0
    assert life.quote(MANIFEST, quote(3, 1004, 10095, 10097, 4)).position == 2


def test_delayed_quote_crossing_new_protection_fails_closed(tmp_path):
    life = setup_life(tmp_path)
    life.quote(MANIFEST, quote(2, 1004, 10095, 10097, 4))
    life.apply(Report(life.token, 3, 1005, Action.REPLACE_REQUEST, stop=10050))
    life.apply(Report(life.token, 4, 1007, Action.REPLACED, stop=10050, protected=2))
    with pytest.raises(ValueError, match="exposure change"):
        life.quote(MANIFEST, delayed_quote(3, 1006, 1008, 10040, 4))
    assert life.gate.status().halted and life.view().position == 2
