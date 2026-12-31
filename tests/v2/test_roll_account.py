"""Post-roll fills, calendar bases and adverse marks. Refusals stay refusals."""

import json
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

from test_account_chain import _chain, _quote, _template, _window
from test_trial_entry import H, _management_exits
from test_trial_run import args_for

from grog.v2.account_chain import ChainLog, require_transition
from grog.v2.cost_explain import account_report
from grog.v2.domain import exact_units
from grog.v2.evaluation import EquityMark, SessionNet, Stress, drawdown
from grog.v2.research import Outcome
from grog.v2.strategy import SessionWindow
from grog.v2.trial_run import authenticate_opening, run_contracts, run_trial

SPAN = 116
GENESIS = Fraction(100000)


def _money(cash):
    return Decimal(cash.numerator) / Decimal(cash.denominator)


def _body(args, receipt):
    return json.loads((args["artifacts"] / receipt.artifact).read_bytes())


def _prepare(path, origin, contract, start, until, sessions, periods, *, cash=None,
             previous=None, stress=Stress.BASE):
    changes = dict(
        time_stop=True, origin=origin, contract_id=contract, contract_from=start,
        contract_until=until, calendar=sessions, periods=periods, stress=stress)
    if cash is not None:
        changes["initial"] = _money(cash)
    if previous is not None:
        changes["carried_from"] = dict(previous, now=origin)
    return args_for(path, **changes)


def _sessions(start, count, day):
    return tuple(
        SessionWindow(start + i * day, start + (i + 1) * day, start + (i + 1) * day - 100)
        for i in range(count))


def _marks(gate):
    with gate._transaction() as db:
        return [json.loads(row) for row, in db.execute(
            """SELECT reason FROM audit WHERE reason LIKE '["mark-v1",%' ORDER BY seq""")]


def test_controller_carries_the_session_and_the_roll(tmp_path):
    day = SPAN * H
    week_at = 2 * day
    roll_at = 3 * day
    covered = 6 * day
    periods = ((0, 0), (1, 0), (2, 1))
    same_contract = _sessions(0, 3, day)
    rolled_contract = _sessions(roll_at, 3, day)
    made = []

    def build(previous):
        i = len(made)
        origin = i * day
        if i < 3:
            contract, start, until, sessions = "C1", 0, roll_at, same_contract
        else:
            contract, start, until, sessions = "C2", roll_at, covered, rolled_contract
        cash = None
        if previous is not None:
            cash = Fraction(_body(previous, previous["receipt"])["cash"])
        args = _prepare(
            tmp_path / str(i), origin, contract, start, until, sessions, periods,
            cash=cash, previous=previous)
        made.append(args)
        return args

    receipts = run_contracts([build, build, build, build])
    assert len(made) == len(receipts) == 4
    bodies = [_body(args, receipt) for args, receipt in zip(made, receipts, strict=True)]
    book = made[0]["gate"].policy.book
    units = exact_units(book.initial, book.quantum)
    closes = []
    prior_cash = GENESIS
    for args, receipt, body in zip(made, receipts, bodies, strict=True):
        assert receipt.outcome is Outcome.COMPLETE
        assert receipt.reason == "reconciled synthetic replay"
        assert body["terminal_class"] == "reconciled" and body["qualified"] is False
        assert len(body["trips"]) == 1 and body["position"] == 0
        assert "time-stop" in _management_exits(args["gate"])
        assert args["gate"].status().attempts == 1
        opening = Fraction(body["economics"]["opening"])
        cash = Fraction(body["cash"])
        assert opening == prior_cash and cash == Fraction(body["economics"]["closing"])
        assert opening + Fraction(body["economics"]["net"]) == cash
        assert cash == Fraction(body["marks"]["last"]) and cash < prior_cash
        assert body["cost_explanation"]["reconciliation_residual"] == "0"
        assert body["cost_explanation"]["qualified"] is False
        closes.append(cash)
        prior_cash = cash
    day0, day1, week, final = closes
    day0_units = exact_units(_money(day0), book.quantum)
    day1_units = exact_units(_money(day1), book.quantum)
    same_day = authenticate_opening(
        made[0]["registry"], made[0]["attempt"], expected_tip=receipts[0].tip,
        artifacts=made[0]["artifacts"], book=replace(book, initial=_money(day0), run="same"),
        prior_gate=made[0]["gate"], now=H)
    assert same_day.daily_base == same_day.weekly_base == same_day.peak == units
    assert same_day.rewarm is False
    next_day, next_week, rolled = (args["gate"].carried() for args in made[1:])
    assert next_day.rewarm is False and next_week.rewarm is False and rolled.rewarm is True
    assert next_day.daily_base == day0_units and next_day.weekly_base == next_day.peak == units
    assert next_week.daily_base == next_week.weekly_base == day1_units
    assert next_week.peak == units
    assert rolled.cash == exact_units(_money(week), book.quantum)
    assert rolled.daily_base == rolled.weekly_base == day1_units and rolled.peak == units
    assert require_transition(made[2]["gate"].policy.book.contract,
                              made[3]["gate"].policy.book.contract)["cash"] == "continuous"

    windows = (
        _window("day0", 0, day, "C1"),
        _window("day1", day, week_at, "C1"),
        _window("week", week_at, roll_at, "C1"),
        _window("roll", roll_at, roll_at + day, "C2"),
    )
    template = _template((_chain(made[0]["strategy"].key, "BASE", "b" * 64, windows),))
    template["genesis_equity"] = "100000"
    log = ChainLog.create(tmp_path / "chain.sqlite", template)
    from grog.v2.cycle_history import read_history

    tip = log.tip()
    predecessor = None
    for args, body, closing, window in zip(made, bodies, closes, windows, strict=True):
        ledger = args["gate"].policy.book
        spec = {"strategy": made[0]["strategy"].key, "scenario": "BASE", "account": "A",
                "window": window["id"], "phase": "FORWARD", "start": window["start"],
                "end": window["end"], "book_scope": ledger.scope,
                "policy_key": args["gate"].policy.key, "predecessor": predecessor}
        previous = None if window["contract"] == "C1" else made[2]["gate"].policy.book.contract
        tip = log.bind(spec, expected_tip=tip, book=ledger, quote=_quote(window["start"]),
                       previous=previous)
        facts = read_history(args["gate"], expected_tip=body["archive"]).facts
        tip = log.finish(
            {**spec, "halted": False, "reason": "time-stop", "external_flow": "0"},
            expected_tip=tip, book=ledger, facts=facts,
            marks=((window["end"] - 1, closing),))
        predecessor = tip
    curve = log.performance_curve(made[0]["strategy"].key, "BASE")
    assert curve["qualified"] is False and Fraction(curve["cash"]) == final
    assert Fraction(curve["peak"]) == GENESIS
    state = log.verify()["chains"][made[0]["strategy"].key, "BASE", "A"]
    marks = (EquityMark(0, 1, GENESIS),) + tuple(
        EquityMark(window["end"] - 1, i, cash)
        for i, (window, cash) in enumerate(zip(windows, closes, strict=True), 2))
    path = drawdown(marks)
    assert state["underwater_ms"] == path.duration_ms == marks[-1].at
    assert state["peak_at"] == 0
    nets = tuple(Fraction(body["economics"]["net"]) for body in bodies)
    sessions = tuple(SessionNet(window["start"], net, 1)
                     for window, net in zip(windows, nets, strict=True))
    report = account_report(sessions, marks)
    assert report["qualified"] is False and report["idle"] == 0
    assert report["underwater_ms"] == path.duration_ms
    assert report["net"] == final - GENESIS == sum(nets, Fraction(0))


def test_adverse_hold_marks_the_open_position(tmp_path):
    args = args_for(tmp_path, time_stop=True, stress=Stress.ADVERSE)
    receipt = run_trial(**args)
    body = _body(args, receipt)
    rows = _marks(args["gate"])
    open_rows = [row for row in rows if row[5]]
    assert open_rows
    assert {(row[6], row[7]) for row in open_rows} == {(109, 112)}
    assert body["qualified"] is False
    if receipt.outcome is Outcome.COMPLETE:
        assert body["terminal_class"] == "reconciled" and body["position"] == 0
        assert Fraction(body["economics"]["opening"]) + Fraction(
            body["economics"]["net"]) == Fraction(body["cash"])
        assert body["cost_explanation"]["reconciliation_residual"] == "0"
        assert Fraction(body["marks"]["last"]) == Fraction(body["cash"])
    else:
        assert receipt.outcome is Outcome.FAILED
        assert body["terminal_class"] in ("protective_halt", "unresolved_exposure")
        assert body["verdict"] == "REJECT"
