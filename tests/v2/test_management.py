import sqlite3
from dataclasses import replace
from fractions import Fraction

import pytest
from test_equity import opened
from test_lifecycle import MANIFEST, quote
from test_reduction import proof
from test_risk import P
from test_strategy import S2, SCOPE, H, bar

from grog.v2.lifecycle import Action, Lifecycle, Report
from grog.v2.management import supervise
from grog.v2.risk import Gate
from grog.v2.strategy import Frame


def frame(close=10150):
    return Frame(bar(0, close), "a" * 64, 100, H + 50, Fraction(50), None, None,
                 0, 0, ((20, 10200, 10050),))


def step(life, **kwargs):
    return supervise(life, proof(life.view()), S2, scope=SCOPE, deadline=2 * H, **kwargs)


def test_timer_pins_deadline_and_schedules_once(tmp_path):
    life = opened(tmp_path)
    assert step(life, now=1003, clock_seq=1, clock_tip=SCOPE).proposal is None
    life = Lifecycle(Gate(life.gate.path, P), life.token)
    with pytest.raises(ValueError, match="binding"):
        supervise(life, proof(life.view()), S2, scope=SCOPE, deadline=2 * H - 1, now=1004)
    result = step(life, now=2 * H, clock_seq=2, clock_tip=SCOPE)
    assert result.view.reduce_at == 2 * H and result.proposal.reason == "scheduled-closeout"
    assert step(life, now=2 * H, clock_seq=3, clock_tip=SCOPE).proposal is None
    assert life.quote(MANIFEST, quote(2, 2 * H + 1, qty=2)).position == 0


def test_tighten_requires_observed_quote_and_confirmation(tmp_path):
    life = opened(tmp_path)
    q = quote(2, H, 10150, 10151)
    life.quote(MANIFEST, q)
    with pytest.raises(ValueError, match="current stop quote"):
        step(life, now=H, frame=frame(), quote=replace(q, bid_ticks=10149))
    result = step(life, now=H, frame=frame(), quote=q)
    assert result.view.stop == 10000 and result.view.replacement == 10050
    assert result.position.confirmed_stop == 10000 and result.position.held_bars == 0
    with pytest.raises(ValueError, match="repeated"):
        step(life, now=H, frame=frame(), quote=q)
    assert life.quote(MANIFEST, quote(3, H + 1, 10040, 10041)).position == 2
    v = life.apply(Report(life.token, 4, H + 2, Action.REPLACED, stop=10050, protected=2))
    assert v.stop == 10050 and v.replacement is None
    assert life.quote(MANIFEST, quote(4, H + 3, 10040, 10041, 2)).position == 0


def test_opposite_signal_no_same_event_fill(tmp_path):
    life = opened(tmp_path)
    result = step(life, now=H, frame=frame(10040))
    assert result.proposal.reason == "opposite-signal"
    assert life.quote(MANIFEST, quote(2, H, qty=2)).position == 2
    assert life.quote(MANIFEST, quote(3, H + 1, qty=2)).position == 0


def test_missing_management_state_cannot_reset_timer(tmp_path):
    life = opened(tmp_path)
    step(life, now=1003, clock_seq=1, clock_tip=SCOPE)
    with sqlite3.connect(life.gate.path) as db:
        db.execute("DELETE FROM management")
    with pytest.raises(ValueError, match="missing management"):
        step(life, now=1004, clock_seq=2, clock_tip=SCOPE)


def test_no_supersession_without_trigger(tmp_path):
    life = opened(tmp_path)
    life.apply(Report(life.token, 3, 1003, Action.REPLACE_REQUEST, stop=10050))
    with pytest.raises(ValueError, match="not superseded"):
        life.apply(Report(life.token, 4, 1004, Action.REPLACE_SUPERSEDED))
    assert life.gate.status().halted and life.view().stop == 10000


def test_no_late_replacement_after_trigger(tmp_path):
    life = opened(tmp_path)
    life.apply(Report(life.token, 3, 1003, Action.REPLACE_REQUEST, stop=10050))
    assert life.quote(MANIFEST, quote(2, 1004, 9999, 10000, 0)).triggered
    with pytest.raises(ValueError, match="unconfirmed replacement"):
        life.apply(Report(life.token, 5, 1005, Action.REPLACED, stop=10050, protected=2))
    assert life.gate.status().halted and life.view().stop == 10000
