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


@pytest.mark.parametrize(("changes", "stress", "latency", "depth", "net", "excess", "halted"), [
    (dict(trailing=True, race_depth=2), Stress.BASE, 2, 1, "-61/5", ["7/5"], False),
    (dict(trailing=True, race_depth=2), Stress.SEVERE, 2, 2, "-63/10", ["9/10"], False),
    (dict(silence=True), Stress.SEVERE, 2, 2, "-43/10", ["0"], True),
    (dict(closeout=True), Stress.BASE, 4, 1, "0", [], False),
])
def test_realized_loss_excess_and_halted_cash(tmp_path, monkeypatch, changes, stress,
                                              latency, depth, net, excess, halted):
    from grog.v2.research import Window
    from grog.v2.trial_report import _report_cell

    monkeypatch.setattr(fixture, "F", replace(fixture.F, case=stress, latency_ms=latency,
                                              depth_den=depth))
    args = args_for(tmp_path, **changes)
    result = run_trial(**args)
    body = json.loads((args["artifacts"] / result.artifact).read_bytes())
    assert result.outcome is (Outcome.FAILED if halted else Outcome.COMPLETE)
    assert body["loss_over_initial_risk"] == excess
    window = Window(**body["window"])
    row = {}
    sessions = _report_cell(row, body, window, args["sessions"])
    assert row["economics"]["net"] == net and row["loss_over_initial_risk"] == excess
    assert sessions[0].net == Fraction(net)
    if halted:
        assert row["halted"] and body["verdict"] == "REJECT" and body["position"] == 0
    if not excess:
        assert row["execution"]["unfilled"] == 1 and not body["trips"]
    with pytest.raises(ValueError, match="loss excess mismatch"):
        _report_cell({}, body | {"loss_over_initial_risk": ["999"]}, window, args["sessions"])
