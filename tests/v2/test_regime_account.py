"""One synthetic account follows the regime decisions. A decision row has no cash."""

from decimal import Decimal as D
from fractions import Fraction

import pytest
from test_account_chain import (
    GENESIS,
    PIN,
    _chain,
    _contract,
    _ledger,
    _quote,
    _template,
    _window,
)

from grog.v2.account_chain import ChainLog
from grog.v2.accounting import Fact, Kind, project
from grog.v2.path_exercise import REGIMES, regime_decisions
from grog.v2.risk import through_floor

SCOPE = "ab" * 32
FILLED = {"long", "short", "reversal", "trend"}


def test_regimes_share_one_account_and_decisions_carry_no_cash(tmp_path):
    decisions = regime_decisions(SCOPE)
    assert tuple(row["regime"] for row in decisions) == REGIMES
    assert {row["regime"] for row in decisions if row["fills"]} == FILLED
    for row in decisions:
        assert row["cash"] is None and row["dispatch"] is False and row["qualified"] is False
    by_name = {row["regime"]: row for row in decisions}
    assert by_name["long"]["exit_reason"] == "time-stop" and by_name["long"]["side"] == 1
    assert by_name["short"]["side"] == -1 and by_name["short"]["exit_reason"] == "time-stop"
    assert by_name["reversal"]["exit_reason"] == "opposite-signal"
    assert by_name["trend"]["exit_reason"] == "time-stop"
    assert by_name["equality"]["action"] == "NONE" and by_name["chop"]["action"] == "NONE"
    assert by_name["no_breakout"]["reason"] == "no-signal"
    assert by_name["gap"]["rewarm"] is True and by_name["gap"]["ignored_jump"][0] != (
        by_name["gap"]["ignored_jump"][1])
    assert by_name["holiday"]["rewarm"] is True and by_name["early_close"]["eligible"] is True
    assert by_name["stale"]["reason"] == "expired" and by_name["stale"]["fills"] == ()
    contract = _contract("C1", 0, 1000 + len(REGIMES) * 1000)
    windows = tuple(
        _window(name, 1000 + index * 1000, 2000 + index * 1000, "C1")
        for index, name in enumerate(REGIMES))
    log = ChainLog.create(tmp_path / "regimes.sqlite", _template(
        (_chain(PIN, "BASE", "b" * 64, windows),)))
    skipped = _ledger(contract, GENESIS, "skipped")
    second = windows[1]
    with pytest.raises(ValueError, match="window order"):
        log.bind({"strategy": PIN, "scenario": "BASE", "account": "A", "window": second["id"],
                  "phase": "FORWARD", "start": second["start"], "end": second["end"],
                  "book_scope": skipped.scope, "policy_key": PIN, "predecessor": None},
                 expected_tip=log.tip(), book=skipped, quote=_quote(second["start"]))
    cash = Fraction(GENESIS)
    peak = cash
    tip = log.tip()
    predecessor = None
    for decision, window in zip(decisions, windows, strict=True):
        book = _ledger(contract, cash, decision["regime"])
        spec = {"strategy": PIN, "scenario": "BASE", "account": "A", "window": window["id"],
                "phase": "FORWARD", "start": window["start"], "end": window["end"],
                "book_scope": book.scope, "policy_key": PIN, "predecessor": predecessor}
        tip = log.bind(spec, expected_tip=tip, book=book, quote=_quote(window["start"]))
        facts = tuple(
            Fact(book.scope, f"{decision['regime']}-{index}", window["start"] + 10 + index,
                 Kind.FILL, steps, price, D("0"))
            for index, (steps, price) in enumerate(decision["fills"]))
        closed = project(book, facts)[-1].cash if facts else cash
        assert decision["cash"] is None
        halted = through_floor(closed, 95, peak)
        tip = log.finish(
            {**spec, "halted": halted, "reason": decision["reason"], "external_flow": "0"},
            expected_tip=tip, book=book, facts=facts, marks=((window["end"] - 1, closed),))
        cash = closed
        peak = max(peak, cash)
        predecessor = tip
    curve = log.performance_curve(PIN, "BASE")
    assert curve["qualified"] is False and curve["cash"] == str(cash) and curve["peak"] == str(peak)
    assert len(curve["slots"]) == len(REGIMES)
    assert {slot["status"] for slot in curve["slots"]} == {"finished"}
    slots = {slot["window"]: slot for slot in curve["slots"]}
    assert slots["long"]["cash"] != GENESIS
    assert slots["no_breakout"]["cash"] == slots["short"]["cash"]
    assert slots["equality"]["cash"] == slots["short"]["cash"]
    assert Fraction(slots["reversal"]["cash"]) < Fraction(slots["equality"]["cash"])
    assert slots["gap"]["cash"] == slots["stale"]["cash"]
    assert slots["holiday"]["reason"] == "warmup-or-zero-atr"
    assert slots["early_close"]["reason"] == "no eligible bar"
