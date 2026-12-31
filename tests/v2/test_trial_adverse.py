"""Hand-calculated execution and mark checks, independent of simulator helpers."""

import json
from dataclasses import replace
from fractions import Fraction

import pytest
import test_trial_entry as fixture
from test_trial_run import args_for

from grog.v2.evaluation import Stress
from grog.v2.research import Outcome
from grog.v2.trial_run import run_trial


@pytest.mark.parametrize(("case", "bid", "ask", "exit_bid"), [
    (Stress.BASE, 110, 111, 112),
    (Stress.ADVERSE, 109, 112, 111),
    (Stress.SEVERE, 109, 112, 111),
])
def test_before_and_after_fill_marks(tmp_path, monkeypatch, case, bid, ask, exit_bid):
    # Raw quotes 110/111 and 112/113. Both wider cases round out to three ticks.
    monkeypatch.setattr(fixture, "F", replace(fixture.F, case=case))
    args = args_for(tmp_path, closeout=True)
    result = run_trial(**args)
    assert result.outcome is Outcome.COMPLETE
    body = json.loads((args["artifacts"] / result.artifact).read_bytes())
    assert body["stress"] == case
    # Two units at ten cents per tick per unit, four dollars per execution.
    start = 10_000_000
    held = start - 400 + (bid - ask) * 20
    before_exit = start - 400 + (exit_bid - ask) * 20
    closed = before_exit - 400
    with args["gate"]._transaction() as db:
        rows = [json.loads(row) for row, in db.execute(
            """SELECT reason FROM audit WHERE reason LIKE '["mark-v1",%' ORDER BY seq"""
        )]
    assert [(r[2], r[3], r[5], r[6], r[7], int(r[8])) for r in rows] == [
        (102, "before", 0, bid, ask, start),
        (103, "before", 0, bid, ask, start),
        (103, "after", 2, bid, ask, held),
        (104, "before", 2, exit_bid, ask + 2, before_exit),
        (105, "before", 2, exit_bid, ask + 2, before_exit),
        (106, "before", 2, exit_bid, ask + 2, before_exit),
        (106, "after", 0, exit_bid, ask + 2, closed),
    ]
    assert all(r[9] == start and r[10] == [] for r in rows)
    assert Fraction(body["cash"]) == Fraction(closed, 100)
    assert Fraction(body["marks"]["loss"]) == Fraction(start - closed, 100)
    assert Fraction(body["economics"]["net"]) == Fraction(closed - start, 100)
