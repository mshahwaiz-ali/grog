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
from grog.v2.evaluation import EquityMark, SessionNet, Stress
from grog.v2.research import Outcome
from grog.v2.strategy import SessionWindow
from grog.v2.trial_run import authenticate_opening, run_trial

SPAN = 116
PERIODS = ((0, 0), (1, 0))
GENESIS = Fraction(100000)


def _money(cash):
    return Decimal(cash.numerator) / Decimal(cash.denominator)


def _body(args, receipt):
    return json.loads((args["artifacts"] / receipt.artifact).read_bytes())


def _prior(args, receipt, now):
    return dict(registry=args["registry"], attempt=args["attempt"], receipt=receipt,
                artifacts=args["artifacts"], gate=args["gate"], now=now)


def _run(path, origin, contract, start, until, sessions, *, cash=None, previous=None, now=None,
         stress=Stress.BASE):
    changes = dict(
        time_stop=True, origin=origin, contract_id=contract, contract_from=start,
        contract_until=until, calendar=sessions, periods=PERIODS, stress=stress)
    if cash is not None:
        changes["initial"] = _money(cash)
    if previous is not None:
        changes["carried_from"] = _prior(*previous, now)
    args = args_for(path, **changes)
    receipt = run_trial(**args)
    return args, receipt, _body(args, receipt)


def _marks(gate):
    with gate._transaction() as db:
        return [json.loads(row) for row, in db.execute(
            """SELECT reason FROM audit WHERE reason LIKE '["mark-v1",%' ORDER BY seq""")]


def test_rolled_fill_keeps_the_peak_and_the_calendar(tmp_path):
    day = SPAN * H
    first_end = day
    second_end = 2 * day
    roll_end = 3 * day
    covered = 4 * day
    first_sessions = (
        SessionWindow(0, first_end, first_end - 100),
        SessionWindow(first_end, second_end, second_end - 100),
    )
    rolled_sessions = (
        SessionWindow(second_end, roll_end, roll_end - 100),
        SessionWindow(roll_end, covered, covered - 100),
    )
    first, first_receipt, first_body = _run(
        tmp_path / "day0", 0, "C1", 0, second_end, first_sessions)
    assert first_receipt.outcome is Outcome.COMPLETE
    assert first_receipt.reason == "reconciled synthetic replay"
    assert first_body["terminal_class"] == "reconciled" and first_body["qualified"] is False
    assert len(first_body["trips"]) == 1 and first_body["position"] == 0
    assert "time-stop" in _management_exits(first["gate"])
    assert first["gate"].status().attempts == 1
    opening = Fraction(first_body["economics"]["opening"])
    first_cash = Fraction(first_body["cash"])
    assert opening == GENESIS and first_cash == Fraction(first_body["economics"]["closing"])
    assert opening + Fraction(first_body["economics"]["net"]) == first_cash
    assert first_body["cost_explanation"]["reconciliation_residual"] == "0"
    assert first_body["cost_explanation"]["qualified"] is False
    book = first["gate"].policy.book
    units = exact_units(book.initial, book.quantum)
    cash_units = exact_units(_money(first_cash), book.quantum)
    same_day = authenticate_opening(
        first["registry"], first["attempt"], expected_tip=first_receipt.tip,
        artifacts=first["artifacts"], book=replace(book, initial=_money(first_cash), run="same"),
        prior_gate=first["gate"], now=H)
    assert same_day.daily_base == same_day.weekly_base == units and same_day.rewarm is False
    next_day = authenticate_opening(
        first["registry"], first["attempt"], expected_tip=first_receipt.tip,
        artifacts=first["artifacts"], book=replace(book, initial=_money(first_cash), run="next"),
        prior_gate=first["gate"], now=first_end)
    assert next_day.daily_base == cash_units and next_day.weekly_base == units
    assert next_day.peak == units and next_day.rewarm is False

    second, second_receipt, second_body = _run(
        tmp_path / "day1", first_end, "C1", 0, second_end, first_sessions,
        cash=first_cash, previous=(first, first_receipt), now=first_end)
    carried = second["gate"].carried()
    assert carried.daily_base == cash_units and carried.weekly_base == carried.peak == units
    assert second_receipt.outcome is Outcome.COMPLETE and len(second_body["trips"]) == 1
    assert second_body["economics"]["opening"] == first_body["cash"]
    assert "time-stop" in _management_exits(second["gate"])
    assert second["gate"].status().attempts == 1
    second_cash = Fraction(second_body["cash"])
    assert second_cash == Fraction(second_body["economics"]["closing"])
    assert second_cash < first_cash
    assert second_body["cost_explanation"]["reconciliation_residual"] == "0"

    rolled, rolled_receipt, rolled_body = _run(
        tmp_path / "roll", second_end, "C2", second_end, covered, rolled_sessions,
        cash=second_cash, previous=(second, second_receipt), now=second_end)
    rolled_carry = rolled["gate"].carried()
    assert rolled_carry.rewarm is True
    assert rolled_carry.cash == exact_units(_money(second_cash), book.quantum)
    assert rolled_carry.peak == units
    assert rolled_carry.daily_base == cash_units and rolled_carry.weekly_base == units
    assert require_transition(second["gate"].policy.book.contract,
                              rolled["gate"].policy.book.contract)["cash"] == "continuous"
    assert rolled_receipt.outcome is Outcome.COMPLETE and len(rolled_body["trips"]) == 1
    assert rolled_body["economics"]["opening"] == second_body["cash"]
    assert "time-stop" in _management_exits(rolled["gate"])
    assert rolled["gate"].status().attempts == 1
    final = Fraction(rolled_body["cash"])
    assert final == Fraction(rolled_body["marks"]["last"])
    assert rolled_body["terminal_class"] == "reconciled"
    assert rolled_body["cost_explanation"]["reconciliation_residual"] == "0"
    assert rolled_body["qualified"] is False

    windows = (
        _window("day0", 0, first_end, "C1"),
        _window("day1", first_end, second_end, "C1"),
        _window("roll", second_end, roll_end, "C2"),
    )
    template = _template((_chain(
        first["strategy"].key, "BASE", "b" * 64, windows),))
    template["genesis_equity"] = "100000"
    log = ChainLog.create(tmp_path / "chain.sqlite", template)
    from grog.v2.cycle_history import read_history

    tip = log.tip()
    predecessor = None
    posted = (
        (first, first_body, first_cash),
        (second, second_body, second_cash),
        (rolled, rolled_body, final),
    )
    for (args, terminal, closing), window in zip(posted, windows, strict=True):
        ledger = args["gate"].policy.book
        spec = {"strategy": first["strategy"].key, "scenario": "BASE", "account": "A",
                "window": window["id"], "phase": "FORWARD", "start": window["start"],
                "end": window["end"], "book_scope": ledger.scope,
                "policy_key": args["gate"].policy.key, "predecessor": predecessor}
        previous = None if window["contract"] == "C1" else second["gate"].policy.book.contract
        tip = log.bind(spec, expected_tip=tip, book=ledger, quote=_quote(window["start"]),
                       previous=previous)
        facts = read_history(args["gate"], expected_tip=terminal["archive"]).facts
        tip = log.finish(
            {**spec, "halted": False, "reason": "time-stop", "external_flow": "0"},
            expected_tip=tip, book=ledger, facts=facts,
            marks=((window["end"] - 1, closing),))
        predecessor = tip
    curve = log.performance_curve(first["strategy"].key, "BASE")
    assert curve["qualified"] is False and Fraction(curve["cash"]) == final
    assert Fraction(curve["peak"]) == GENESIS
    nets = tuple(Fraction(item["economics"]["net"]) for item in (
        first_body, second_body, rolled_body))
    sessions = tuple(SessionNet(window["start"], net, 1)
                     for window, net in zip(windows, nets, strict=True))
    marks = (EquityMark(0, 1, GENESIS),
             EquityMark(first_end - 1, 2, first_cash),
             EquityMark(second_end - 1, 3, second_cash),
             EquityMark(roll_end - 1, 4, final))
    report = account_report(sessions, marks)
    assert report["qualified"] is False and report["idle"] == 0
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
