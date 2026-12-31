"""Actual checked rotation across a scheduled closure; no injected order or fill."""

import json
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest
from test_research_input import Case, H, source_for, tick, wire
from test_risk import P, S
from test_trial_entry import F

from grog.v2.accounting import Book
from grog.v2.cycle_history import _closed_baselines, read_history
from grog.v2.domain import exact_units
from grog.v2.ledger import create_empty
from grog.v2.lifecycle import Action, Report
from grog.v2.research import Outcome, Registry, Window
from grog.v2.risk import Gate
from grog.v2.strategy import Rule, SessionWindow, Strategy
from grog.v2.trial_entry import simulator_pin
from grog.v2.trial_run import run_trial


def _path(gap):
    """Freeze prices independently of signals: range, rise, reopen, lower range."""
    second = 101 * H + gap
    end = second + 2 * H
    sessions = (SessionWindow(0, 101 * H, 100 * H + 10),
                SessionWindow(second, end, second + H + 10))
    points = [(i * H, 100 + i % 2 if i < 99 else 110) for i in range(101)]
    points.extend((100 * H + offset, bid) for offset, bid in
                  ((3, 110), (4, 110), (10, 200), (12, 200), (13, 200)))
    points.extend(((second, 80), (second + H, 80)))
    points.extend((second + H + offset, bid) for offset, bid in
                  ((3, 80), (4, 80), (10, 82), (12, 82), (13, 82)))
    quotes = tuple(replace(tick(n, at, bid), bid_size_steps=2, ask_size_steps=2)
                   for n, (at, bid) in enumerate(points, 1))
    return sessions, quotes


@pytest.mark.parametrize(("gap", "periods"), [
    (0, ((0, 0), (1, 0))),
    (H, ((0, 0), (1, 1))),
])
def test_checked_cross_session_rotation_keeps_cash_and_resets_only_calendar_bases(
        tmp_path, gap, periods):
    sessions, quotes = _path(gap)
    window = Window(0, sessions[-1].end)
    source = source_for(b"".join(map(wire, quotes)), sessions, fees="aggregate-half-up-v1",
                        tax="zero-v1", settlement="variation-v1", margin="fixed-v1")
    case = Case(tmp_path, quotes, sessions=sessions, source=source, window=window)
    book = Book(source.contract, "multi-session", Decimal(100000), Decimal(".01"),
                Decimal(25), 10)
    policy = replace(P, book=book, risk_periods=periods)
    pins = dict(case.manifest.pins)
    pins.update(policy=policy.key, simulator=simulator_pin(F, True, checked=True))
    manifest = replace(case.manifest, pins=tuple(pins.items()))
    plan = replace(case.registry.plan, profiles=(manifest.profile,))
    registry = Registry.create(tmp_path / "path.grogresearch", plan)
    manifest = replace(manifest, plan=plan.key)
    tip = registry.begin(manifest, expected_tip=plan.key)
    ledger = tmp_path / "opening.grogledger"
    create_empty(ledger, book)
    gate = Gate.create(tmp_path / "risk.grogrisk", policy)
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    trigger = quotes[100]
    snapshot = replace(S, scope=book.scope, observed=trigger.stamp.received_time_ms,
                       quote_observed=trigger.stamp.event_time_ms, bid=trigger.bid_ticks,
                       ask=trigger.ask_ticks, liquidity=2)
    frames = tuple(case.read().frames())
    assert frames[98].count == 99 and not frames[98].ready
    assert frames[99].count == 100 and frames[99].ready and frames[99].breakout(20) == 1

    receipt = run_trial(
        registry, manifest.key, expected_tip=tip, artifacts=artifacts, root=case.root,
        max_bytes=case.max_bytes, source=source, sessions=sessions, strategy=Strategy(Rule.S2),
        friction=F, short_allowed=True, gate=gate, ledger=ledger, snapshot=snapshot,
        causal_rotations=True)
    body = json.loads((artifacts / receipt.artifact).read_bytes())
    assert receipt.outcome is Outcome.COMPLETE, (receipt, body)
    assert body["qualified"] is False and body["position"] == 0
    assert body["execution"]["submitted"] == body["execution"]["closed"] == 2
    history = read_history(gate, expected_tip=body["archive"])
    first, second = history.cycles
    one, two = first.closed, second.closed
    assert one.request.side == "BUY" and two.request.side == "SELL"
    assert one.report_at < sessions[0].end <= one.last_quote[1]
    assert one.proof.position == two.proof.position == 0
    assert one.proof.cash > Fraction(book.initial) > Fraction(0)
    assert two.proof.cash < one.proof.cash
    assert two.snapshot.equity == int(one.proof.cash / Fraction(book.quantum))
    assert two.snapshot.daily_base == two.snapshot.equity
    genesis = exact_units(book.initial, book.quantum)
    assert two.snapshot.weekly_base == (two.snapshot.equity if periods[1][1] else genesis)
    assert two.snapshot.peak == first.control_peak >= two.snapshot.equity
    assert Fraction(body["marks"]["peak"]) >= one.proof.cash
    assert Fraction(body["cash"]) == two.proof.cash == history.cash
    assert body["cost_explanation"]["reconciliation_residual"] == "0"
    assert all([Report.decode(raw).action for _, raw in cycle.reports].count(Action.EXIT) == 1
               for cycle in history.cycles)
    assert gate.status().attempts == 2 and not gate.status().halted

    # A report not proving flat before the original session end cannot reset risk.
    with pytest.raises(ValueError, match="session continuity"):
        _closed_baselines(policy, replace(one, report_at=sessions[0].end), two.attempted_at)
