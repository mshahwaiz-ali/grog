import sqlite3
from dataclasses import replace

import pytest
from test_lifecycle import MANIFEST, quote, report
from test_reduction import proof
from test_risk import ORDER, P, S

from grog.v2.evaluation import Friction, Stress
from grog.v2.execution_profile import ExecutionProfile, bind_profile
from grog.v2.lifecycle import Action, Lifecycle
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
