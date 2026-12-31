"""Checked fills and abstentions on one account. Refusals do not become cash."""

from decimal import Decimal as D
from fractions import Fraction

import pytest
from test_account_chain import _chain, _quote, _template, _window
from test_trial_entry import _abstain, _management_exits, open_first, setup

from grog.v2.account_chain import ChainLog, require_transition
from grog.v2.accounting import Book, project
from grog.v2.cost_explain import account_report
from grog.v2.evaluation import EquityMark, SessionNet
from grog.v2.research_input import contract_boundary
from grog.v2.risk import through_floor
from grog.v2.strategy import HOUR

GENESIS = Fraction(100000)


def _fill(path, **flags):
    _, args = setup(path, checked=True, **flags)
    with open_first(**args) as (life, steps):
        for _ in steps:
            steps.match()
        cycle = life.closed_cycle(steps.statement.proof)
    book = args["gate"].policy.book
    facts = cycle.facts
    statement = project(book, facts)[-1]
    assert statement.position == 0 and facts
    assert Fraction(cycle.proof.cash) == statement.cash
    assert args["gate"].status().attempts == 1
    return book, facts, statement.cash, args


def _reopen(book, cash, run):
    amount = D(cash.numerator) / D(cash.denominator)
    opened = Book(book.contract, run, amount, book.quantum, book.margin_per_step, book.fx_age_ms)
    assert Fraction(opened.initial) == cash
    return opened


def _refuse(path, quiet, message):
    _, args = setup(path, checked=True, quiet=quiet)
    with pytest.raises(ValueError, match=message):
        with open_first(**args):
            pytest.fail()
    assert args["gate"].status().attempts == 0 and not args["gate"].status().halted
    return args


def test_checked_regimes_carry_one_reconciled_account(tmp_path):
    long_book, long_facts, long_cash, long_args = _fill(tmp_path / "long", time_stop=True)
    assert long_facts[0].steps > 0 and long_cash != GENESIS
    assert "time-stop" in _management_exits(long_args["gate"])
    equality, _ = _abstain(tmp_path / "equality", "equality")
    chop, _ = _abstain(tmp_path / "chop", "chop")
    short_book, short_facts, short_cash, short_args = _fill(
        tmp_path / "short", short=True, origin=200 * HOUR, initial=_reopen(
            long_book, long_cash, "short-open").initial, contract_id="C1")
    assert short_facts[0].steps < 0 and "time-stop" in _management_exits(short_args["gate"])
    assert Fraction(short_book.initial) == long_cash
    assert all(fact.ticks != 180 for fact in (*long_facts, *short_facts))
    holiday, holiday_seen = _abstain(tmp_path / "holiday", "holiday")
    stale, stale_seen = _abstain(tmp_path / "stale", "stale")
    _refuse(tmp_path / "gap", "gap", "blocked B1 replay")
    _refuse(tmp_path / "early", "early_close", "no scheduled full bars")
    assert {item.reason for item in holiday_seen} >= {"expired", "no-signal"}
    assert stale_seen[-1].reason == "expired"
    assert equality["gate"].status().attempts == chop["gate"].status().attempts == 0

    long_end = long_args["sessions"][0].end
    short_end = short_args["sessions"][0].end
    cursor = short_end
    idle_names = ("holiday", "stale", "gap", "early_close")
    idle_bounds = []
    for name in idle_names:
        idle_bounds.append((name, cursor, cursor + HOUR))
        cursor += HOUR
    roll_origin = cursor
    _, roll_args = setup(
        tmp_path / "roll", checked=True, quiet="equality", origin=roll_origin, contract_id="C2",
        initial=_reopen(short_book, short_cash, "roll-open").initial)
    seen = []
    with open_first(**roll_args, _trace=seen.append) as (life, steps):
        assert life is None and not tuple(steps)
    roll_book = roll_args["gate"].policy.book
    assert roll_book.contract.grid.identity.contract_id == "C2"
    assert Fraction(roll_book.initial) == short_cash
    assert roll_args["gate"].status().attempts == 0
    assert seen[-1].reason == "no-signal"
    assert contract_boundary(short_book.contract, roll_book.contract)["rewarm"] is True
    assert require_transition(short_book.contract, roll_book.contract)["cash"] == "continuous"
    windows = (
        _window("long", 0, long_end, "C1"),
        _window("equality", long_end, long_end + HOUR, "C1"),
        _window("chop", long_end + HOUR, 200 * HOUR, "C1"),
        _window("short", 200 * HOUR, short_end, "C1"),
        *(_window(name, start, end, "C1") for name, start, end in idle_bounds),
        _window("roll", roll_args["sessions"][0].start, roll_args["sessions"][0].end, "C2"),
    )
    body = _template((_chain(long_args["strategy"].key, "BASE", "b" * 64, windows),))
    body["genesis_equity"] = "100000"
    log = ChainLog.create(tmp_path / "account.sqlite", body)
    skipped = _reopen(long_book, GENESIS, "skipped")
    second = windows[1]
    with pytest.raises(ValueError, match="window order"):
        log.bind({"strategy": long_args["strategy"].key, "scenario": "BASE", "account": "A",
                  "window": second["id"], "phase": "FORWARD", "start": second["start"],
                  "end": second["end"], "book_scope": skipped.scope,
                  "policy_key": long_args["gate"].policy.key, "predecessor": None},
                 expected_tip=log.tip(), book=skipped, quote=_quote(second["start"]))

    slots = (
        ("long", long_book, long_facts, "time-stop", long_args["gate"].policy.key, None),
        ("equality", _reopen(long_book, long_cash, "equality"), (), "no-signal",
         long_args["gate"].policy.key, None),
        ("chop", _reopen(long_book, long_cash, "chop"), (), "no-signal",
         long_args["gate"].policy.key, None),
        ("short", short_book, short_facts, "time-stop", short_args["gate"].policy.key, None),
        ("holiday", _reopen(short_book, short_cash, "holiday"), (), "no-signal",
         short_args["gate"].policy.key, None),
        ("stale", _reopen(short_book, short_cash, "stale"), (), "expired",
         short_args["gate"].policy.key, None),
        ("gap", _reopen(short_book, short_cash, "gap"), (), "blocked B1 replay",
         short_args["gate"].policy.key, None),
        ("early_close", _reopen(short_book, short_cash, "early"), (), "no scheduled full bars",
         short_args["gate"].policy.key, None),
        ("roll", roll_book, (), "no-signal", roll_args["gate"].policy.key, short_book.contract),
    )
    tip = log.tip()
    predecessor = None
    peak = GENESIS
    cash = GENESIS
    sessions = []
    marks = [EquityMark(0, 1, GENESIS)]
    for (name, book, facts, reason, policy_key, previous), window in zip(
            slots, windows, strict=True):
        assert name == window["id"]
        spec = {"strategy": long_args["strategy"].key, "scenario": "BASE", "account": "A",
                "window": window["id"], "phase": "FORWARD", "start": window["start"],
                "end": window["end"], "book_scope": book.scope, "policy_key": policy_key,
                "predecessor": predecessor}
        tip = log.bind(spec, expected_tip=tip, book=book, quote=_quote(window["start"]),
                       previous=previous)
        closed = project(book, facts)[-1].cash if facts else Fraction(book.initial)
        assert closed == (long_cash if name in {"equality", "chop"} else
                          short_cash if name in {"holiday", "stale", "gap", "early_close", "roll"}
                          else closed)
        net = closed - cash
        trips = 1 if facts else 0
        if trips == 0:
            assert net == 0
        halted = through_floor(closed, 95, peak)
        tip = log.finish(
            {**spec, "halted": halted, "reason": reason, "external_flow": "0"},
            expected_tip=tip, book=book, facts=facts, marks=((window["end"] - 1, closed),))
        sessions.append(SessionNet(window["start"], net, trips))
        marks.append(EquityMark(window["end"] - 1, len(marks) + 1, closed))
        cash = closed
        peak = max(peak, cash)
        predecessor = tip
    curve = log.performance_curve(long_args["strategy"].key, "BASE")
    report = account_report(tuple(sessions), tuple(marks))
    assert curve["qualified"] is False and report["qualified"] is False
    assert Fraction(curve["cash"]) == cash == short_cash
    assert Fraction(curve["peak"]) == peak == max(GENESIS, long_cash, short_cash)
    assert report["net"] == cash - GENESIS
    assert report["idle"] == 7
    assert {slot["status"] for slot in curve["slots"]} == {"finished"}
    assert all(slot["daily_base"] == slot["weekly_base"] == "100000" for slot in curve["slots"])
    reasons = {slot["window"]: slot["reason"] for slot in curve["slots"]}
    assert reasons["gap"] == "blocked B1 replay"
    assert reasons["early_close"] == "no scheduled full bars"
    assert reasons["roll"] == "no-signal"
    assert reasons["equality"] == reasons["chop"] == reasons["holiday"] == "no-signal"
    rolled = curve["slots"][-1]
    assert rolled["contract"] == "C2" and Fraction(rolled["cash"]) == Fraction(
        curve["slots"][-2]["cash"])
    assert Fraction(rolled["peak"]) == Fraction(curve["slots"][-2]["peak"])
