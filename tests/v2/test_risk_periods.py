from dataclasses import replace

import pytest
from test_accounting import fact
from test_cycle_rotation import next_input
from test_lifecycle import MANIFEST
from test_reduction import proof
from test_risk import BOOK, ORDER, P, S

from grog.v2.boundary import Session
from grog.v2.cycle_history import archive_cycle, genesis, read_history
from grog.v2.cycle_rotation import rotate_cycle
from grog.v2.lifecycle import Action, Lifecycle, Report
from grog.v2.risk import Gate

C = replace(BOOK.contract, sessions=(Session(0, 1040), Session(1050, 1200)))
B = replace(BOOK, contract=C)


def first(path, periods):
    policy = replace(P, book=B, risk_periods=periods)
    gate = Gate.create(path / "periods.grogrisk", policy)
    s = replace(S, scope=B.scope)
    token = gate.reserve(ORDER, s, 1000)
    gate.dispatch(token, ORDER, s, 1000)
    life = Lifecycle(gate, token)
    for e in filled_events(life):
        life.apply(e)
    return life


def filled_events(life):
    opening = fact(1002, 2, 10100, "4", b=B)
    closing = fact(1003, -2, 10100, "4", b=B)
    return (Report(life.token, 1, 1001, Action.ACK),
            Report(life.token, 2, 1002, Action.ENTRY, opening, 10000, 2),
            Report(life.token, 3, 1003, Action.EXIT, closing))


def rotate(life, daily, weekly, peak=S.peak):
    order, s, q, now = next_input(99992, now=1060, peak=peak)
    s = replace(s, scope=B.scope, daily_base=daily, weekly_base=weekly)
    result = rotate_cycle(life, proof(life.view()), order, s, replace(MANIFEST, contract=C),
                          q, now, expected_tip=genesis(life.gate.policy))
    life.gate.dispatch(result.token, order, result.snapshot, now)
    return Lifecycle(life.gate, result.token), result.history.tip


@pytest.mark.parametrize(("period", "daily", "weekly"), [
    ((0, 0), S.equity, S.equity),
    ((1, 0), 9999200, S.equity),
    ((1, 1), 9999200, 9999200),
])
def test_flat_reset_and_archive_replay(tmp_path, period, daily, weekly):
    life = first(tmp_path, ((0, 0), period))
    current, tip = rotate(life, daily, weekly)
    current.apply(Report(current.token, 1, 1061, Action.ACK))
    v = current.expire_entry(1090)
    h = archive_cycle(current, proof(v), expected_tip=tip)
    assert read_history(current.gate, expected_tip=h.tip) == h
    assert h.cash == 99992 and h.cycles[-1].control_peak == S.peak


@pytest.mark.parametrize("periods", [(), ((0, 0), (0, 0)), ((0, 0), (1, 0))])
def test_unauthorized_week_reset(tmp_path, periods):
    life = first(tmp_path, periods)
    with pytest.raises(ValueError, match="continuity"):
        rotate(life, 9999200, 9999200)
    assert life.gate.status().halted and life.gate.status().attempts == 1


@pytest.mark.parametrize("bad", [((0, 0),), ((0, 0), (0, 1)), ((0, 0), (2, 1)),
                                 ((0, 0), (True, 0)), ((1, 0), (1, 0))])
def test_incomplete_or_inconsistent_calendar(bad):
    with pytest.raises(ValueError):
        replace(P, book=B, risk_periods=bad)


def test_week_change_cannot_erase_peak_or_halt(tmp_path):
    life = first(tmp_path, ((0, 0), (1, 1)))
    with pytest.raises(ValueError, match="peak"):
        rotate(life, 9999200, 9999200, peak=9999200)
    with pytest.raises(ValueError, match="halted"):
        rotate(life, 9999200, 9999200)
    assert life.gate.status().attempts == 1


def test_different_calendar_reopen_rejected(tmp_path):
    life = first(tmp_path, ((0, 0), (1, 1)))
    changed = replace(life.gate.policy, risk_periods=((0, 0), (1, 0)))
    with pytest.raises(ValueError, match="policy"):
        Gate(life.gate.path, changed).status()
