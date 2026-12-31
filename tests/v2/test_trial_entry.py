from dataclasses import replace
from decimal import Decimal

import pytest
from test_research_input import Case, H, source_for, tick, wire
from test_risk import P, S

from grog.v2 import research as r
from grog.v2.accounting import Book
from grog.v2.evaluation import Friction, Stress
from grog.v2.ledger import create_empty
from grog.v2.lifecycle import Action, Report
from grog.v2.risk import Gate
from grog.v2.strategy import Rule, SessionWindow, Strategy
from grog.v2.trial_entry import open_first, simulator_pin

F = Friction(Stress.BASE, 2, 10, 0, 1, 1)


def setup(tmp_path, *, breakout=True, duplicate=False):
    end = 101 * H
    sessions = (SessionWindow(0, end, end - 100),)
    events = [replace(tick(i + 1, i * H, 110 if breakout and i >= 99 else 100 + i % 2),
                      bid_size_steps=2, ask_size_steps=2) for i in range(101)]
    events.extend(replace(tick(100 + i, 100 * H + 1 + i, 110 if breakout else 100),
                          bid_size_steps=2, ask_size_steps=2) for i in (2, 3))
    if duplicate:
        prior = events[101]
        events.insert(102, replace(prior, stamp=replace(prior.stamp, arrival_sequence=103)))
        events[-1] = replace(events[-1], stamp=replace(events[-1].stamp, arrival_sequence=104))
    source = source_for(b"".join(map(wire, events)), sessions, fees="aggregate-half-up-v1",
                        tax="zero-v1", settlement="variation-v1", margin="fixed-v1")
    case = Case(tmp_path, events, sessions=sessions, window=r.Window(0, end), source=source)
    book = Book(source.contract, "trial", Decimal(100000), Decimal(".01"), Decimal(25), 10)
    policy = replace(P, book=book)
    pins = dict(case.manifest.pins)
    pins.update(policy=policy.key, simulator=simulator_pin(F, False))
    m = replace(case.manifest, pins=tuple(pins.items()))
    plan = replace(case.registry.plan, profiles=(m.profile,))
    registry = r.Registry.create(tmp_path / "trial.grogresearch", plan)
    m = replace(m, plan=plan.key)
    tip = registry.begin(m, expected_tip=plan.key)
    ledger = tmp_path / "opening.grogledger"
    create_empty(ledger, book)
    q = events[100]
    snapshot = replace(S, scope=book.scope, observed=q.stamp.received_time_ms,
                       quote_observed=q.stamp.event_time_ms, liquidity=2,
                       bid=q.bid_ticks, ask=q.ask_ticks)
    return q, dict(registry=registry, attempt=m.key, expected_tip=tip, root=case.root,
                   max_bytes=case.max_bytes, source=source, sessions=sessions,
                   strategy=Strategy(Rule.S2), friction=F, short_allowed=False,
                   gate=Gate.create(tmp_path / "trial.grogrisk", policy), ledger=ledger,
                   snapshot=snapshot)


@pytest.mark.parametrize("duplicate", [False, True])
def test_registered_first_dispatch_no_trigger_fill(tmp_path, duplicate):
    q, args = setup(tmp_path, duplicate=duplicate)
    with open_first(**args) as (life, steps):
        assert life.gate.status().attempts == 1
        now = q.stamp.received_time_ms
        life.apply(Report(life.token, 1, now, Action.ACK))
        assert not life.quote(args["source"], q).position
        for step, expected in zip(steps, (0, 2), strict=True):
            v = life.quote(args["source"], step.observation)
            assert v.position == expected
    assert v.protected == 2 and v.stop < 110


def test_flat_signal_stream_no_dispatch(tmp_path):
    _, args = setup(tmp_path, breakout=False)
    with open_first(**args) as (life, steps):
        assert life is None and not tuple(steps)
    assert args["gate"].status().attempts == 0


@pytest.mark.parametrize("change", ["policy", "depth", "short", "latency"])
def test_mismatched_opening_rejected(tmp_path, change):
    _, args = setup(tmp_path)
    if change == "policy":
        args["gate"] = Gate.create(tmp_path / "changed.grogrisk",
                                   replace(args["gate"].policy, gap_ticks=2))
    if change == "depth":
        args["snapshot"] = replace(args["snapshot"], liquidity=3)
    if change == "short":
        args["short_allowed"] = True
    if change == "latency":
        args["friction"] = replace(F, latency_ms=1)
    with pytest.raises(ValueError, match="trial pins|depth"):
        with open_first(**args):
            pytest.fail()
    assert args["gate"].status().attempts == 0
