import json
from dataclasses import replace
from decimal import Decimal

import pytest
from test_research_input import Case, H, source_for, tick, wire
from test_risk import P, S

from grog.v2 import research as r
from grog.v2.accounting import Book
from grog.v2.cycle_history import archive_cycle, genesis
from grog.v2.cycle_statement import reconcile_archive
from grog.v2.domain import exact_units
from grog.v2.evaluation import Friction, Stress
from grog.v2.ledger import create_empty
from grog.v2.lifecycle import Action, Report
from grog.v2.risk import Gate
from grog.v2.strategy import Rule, SessionWindow, Strategy
from grog.v2.trial_entry import open_first, simulator_pin

F = Friction(Stress.BASE, 2, 10, 0, 1, 1)


def _sized(n, at, price):
    return replace(tick(n, at, price), bid_size_steps=2, ask_size_steps=2)


def _quiet_stream(name, origin):
    """Checked inputs for regimes that must not become fills."""
    if name == "equality":
        events = []
        for i in range(101):
            at = origin + i * H
            events.append(_sized(len(events) + 1, at, 90))
            events.append(_sized(len(events) + 1, at + 1, 100))
        end = origin + 101 * H
        return events, (SessionWindow(origin, end, end - 100),), end
    if name == "chop":
        events = []
        for i in range(101):
            price = 130 if i == 90 else 110 if i >= 91 else 100
            events.append(_sized(len(events) + 1, origin + i * H, price))
        end = origin + 101 * H
        return events, (SessionWindow(origin, end, end - 100),), end
    if name == "holiday":
        events = []
        for i in range(100):
            at = origin + i * H
            events.append(_sized(len(events) + 1, at, 90))
            events.append(_sized(len(events) + 1, at + 1, 100))
        events.append(_sized(len(events) + 1, origin + 102 * H, 100))
        events.append(_sized(len(events) + 1, origin + 103 * H, 100))
        sessions = (
            SessionWindow(origin, origin + 100 * H, origin + 100 * H),
            SessionWindow(origin + 102 * H, origin + 104 * H, origin + 104 * H),
        )
        return events, sessions, origin + 104 * H
    if name == "stale":
        events = [_sized(i + 1, origin + i * H, 200 if i == 99 else 100) for i in range(100)]
        events.append(_sized(101, origin + 102 * H, 100))
        sessions = (
            SessionWindow(origin, origin + 100 * H, origin + 100 * H),
            SessionWindow(origin + 102 * H, origin + 103 * H, origin + 103 * H),
        )
        return events, sessions, origin + 103 * H
    if name == "gap":
        events = [_sized(1, origin, 100), _sized(2, origin + 2 * H, 180)]
        end = origin + 3 * H
        return events, (SessionWindow(origin, end, end),), end
    if name == "early_close":
        end = origin + H // 2
        return [_sized(1, origin, 100)], (SessionWindow(origin, end, end),), end
    raise ValueError(name)


def _open_position_fault(events, fault, origin):
    """Disturb the book during the hold, after the breakout has been filled.

    A source-sequence hole blocks the file before any order, so the gap is a
    price jump with the sequence left intact. A stale receipt stays the only
    quote older than the policy age, and later receipts stay monotonic.
    """
    entered = origin + 105 * H
    if fault in ("liquidity", "gap-liquidity"):
        events = [replace(event, bid_size_steps=0) if event.stamp.event_time_ms > entered else event
                  for event in events]
        if fault == "liquidity":
            return events
        fault = "gap"
    start = next((i for i, event in enumerate(events)
                  if event.stamp.event_time_ms > entered), None)
    if start is None:
        raise AssertionError("no open quote")
    event = events[start]
    if fault == "gap":
        events[start] = replace(event, bid_ticks=50, ask_ticks=51)
        return events
    if fault != "stale":
        raise ValueError(fault)
    stamp = replace(event.stamp, received_time_ms=event.stamp.event_time_ms + H + 3)
    events[start] = replace(event, stamp=stamp)
    floor = stamp.received_time_ms
    for index in range(start + 1, len(events)):
        current = events[index]
        receipt = max(current.stamp.received_time_ms, floor)
        if receipt != current.stamp.received_time_ms:
            events[index] = replace(
                current, stamp=replace(current.stamp, received_time_ms=receipt))
        floor = events[index].stamp.received_time_ms
    return events


def _risk_day_stream(events, origin):
    """Preserve 101 hourly bars; spread them over 20 pinned synthetic risk days."""
    day = 24 * H
    assert origin % day == 0
    sessions = [SessionWindow(origin, origin + 2 * H, origin + 2 * H - 100),
                SessionWindow(origin + 2 * H, origin + 5 * H, origin + 5 * H - 100)]
    for i in range(1, 19):
        start = origin + i * day
        sessions.append(SessionWindow(start, start + 5 * H, start + 5 * H - 100))
    last = origin + 20 * day - 6 * H
    sessions.append(SessionWindow(last, last + 6 * H, last + 5 * H + 10))
    periods = ((0, 0),) + tuple((i, i // 7) for i in range(20))
    shifted = []
    for event in events:
        stamp = event.stamp
        elapsed = stamp.event_time_ms - origin
        if elapsed < 95 * H:
            d, within = divmod(elapsed, 5 * H)
            at = origin + d * day + within
        else:
            at = last + elapsed - 95 * H
        delta = at - stamp.event_time_ms
        shifted.append(replace(event, stamp=replace(
            stamp, event_time_ms=at, received_time_ms=stamp.received_time_ms + delta,
            source_available_ms=stamp.source_available_ms + delta)))
    return shifted, tuple(sessions), periods, sessions[-1].end


def setup(tmp_path, *, breakout=True, duplicate=False, repeated=False, silence=False,
          checked=False, early=False, closeout=False, partial=False, tie=False,
          trailing=False, trailing_peak=121, race_depth=None, initial=None, origin=0,
          phase=r.Phase.TRAIN,
          carried_from=None, contract_id=None, calendar=None, second_flat=False,
          stress=Stress.BASE, contract_from=None, contract_until=None, time_stop=False,
          short=False, stop_out=False, quiet=None, periods=(), open_fault=None,
          event_calendar=None, event_ticks=(), closeout_bid=112, risk_days=False,
          second_tick_ms=4, round_trip_fee=None):
    held = time_stop or short
    if quiet is None:
        span = 116 if held else 104 if stop_out else 102 if repeated or trailing else 101
        end = origin + span * H
        cutoff = origin + 100 * H + (17 if tie else 10) if closeout else end - 100
        sessions = calendar or (SessionWindow(origin, end, cutoff),)
        hours = 116 if held else 104 if stop_out else 101
    else:
        events, sessions, end = _quiet_stream(quiet, origin)
        hours = 0
    events = [] if quiet is None else events
    for i in range(hours):
        if short and breakout and i >= 99:
            price = 70
        elif breakout and i >= 99:
            price = 110
        else:
            price = 100 + i % 2
        events.append(replace(tick(len(events) + 1, origin + i * H, price),
                              bid_size_steps=2, ask_size_steps=2))
        if (held or stop_out) and i == 100:
            # Fill before the entry deadline. The next hour would expire a working order.
            events.append(replace(tick(len(events) + 1, origin + i * H + 10, price),
                                  bid_size_steps=2, ask_size_steps=2))
        if stop_out and i == 102:
            events.append(replace(tick(len(events) + 1, origin + i * H + 10, 90),
                                  bid_size_steps=2, ask_size_steps=2))
    if quiet is None and not held and not stop_out:
        events.extend(replace(tick(100 + i, origin + 100 * H + 1 + i, 110 if breakout else 100),
                              bid_size_steps=2, ask_size_steps=2) for i in (2, 3))
    if quiet is None and early:
        events[101] = replace(tick(102, origin + 100 * H + 1, 110),
                              bid_size_steps=2, ask_size_steps=2)
    if quiet is None and partial:
        events[-1] = replace(events[-1], ask_size_steps=1)
    if quiet is None and closeout:
        for offset in ((17, 18, 19) if tie else (10, 12, 13)):
            events.append(replace(
                tick(len(events) + 1, origin + 100 * H + offset, closeout_bid),
                bid_size_steps=2, ask_size_steps=2))
    if quiet is None and silence:
        events.append(replace(tick(104, origin + 100 * H + 30, 110),
                              bid_size_steps=2, ask_size_steps=2))
    if quiet is None and trailing:
        for at, price in ((origin + 100 * H + 10, 120), (origin + 101 * H, trailing_peak),
                          (origin + 101 * H + 1, 111), (origin + 101 * H + 4, 111)):
            events.append(replace(tick(len(events) + 1, at, price),
                                  bid_size_steps=2, ask_size_steps=2))
    if quiet is None and race_depth is not None:
        events[-2] = replace(events[-2], bid_ticks=90, ask_ticks=91, bid_size_steps=race_depth)
        events[-1] = replace(events[-1], bid_ticks=125, ask_ticks=126)
    if quiet is None and repeated:
        later = [(origin + 100 * H + 5, 100), (origin + 100 * H + 7, 120),
                 (origin + 101 * H, 120), (origin + 101 * H + second_tick_ms, 120)]
        for at, price in later:
            events.append(replace(tick(len(events) + 1, at, price),
                                  bid_size_steps=2, ask_size_steps=2))
        if second_flat:
            # Touch the confirmed stop inside the freshness window. No policy change.
            events.append(replace(tick(len(events) + 1, origin + 101 * H + 8, 114),
                                  bid_size_steps=2, ask_size_steps=2))
    if quiet is None and open_fault is not None:
        events = _open_position_fault(events, open_fault, origin)
    if quiet is None and duplicate:
        prior = events[101]
        events.insert(102, replace(prior, stamp=replace(prior.stamp, arrival_sequence=103)))
        events[-1] = replace(events[-1], stamp=replace(events[-1].stamp, arrival_sequence=104))
    for offset, bid, bid_size, ask_size in event_ticks:
        events.append(replace(tick(len(events) + 1, origin + 100 * H + offset, bid),
                              bid_size_steps=bid_size, ask_size_steps=ask_size))
    if risk_days:
        assert closeout and end - origin == 101 * H and calendar is None and not periods
        assert quiet is None and not duplicate and event_calendar is None
        events, sessions, periods, end = _risk_day_stream(events, origin)
    changes = {}
    if contract_id:
        started = origin if contract_from is None else contract_from
        until = end if contract_until is None else contract_until
        grid = events[0].grid
        grid = replace(grid, identity=replace(grid.identity, contract_id=contract_id),
                       expiry_ms=until)
        events = [replace(event, grid=grid) for event in events]
        changes = dict(grid=grid, valid_from=started, valid_until=until, known_at=started)
    source = source_for(b"".join(map(wire, events)), sessions, fees="aggregate-half-up-v1",
                        tax="zero-v1", settlement="variation-v1", margin="fixed-v1", **changes)
    if open_fault == "stale":
        source = replace(source, max_age_ms=H + 4)
    case = Case(tmp_path, events, sessions=sessions, window=r.Window(origin, end),
                source=source, phase=phase, event_calendar=event_calendar)
    book = Book(source.contract, "trial", Decimal(100000) if initial is None else initial,
                Decimal(".01"), Decimal(25), 10)
    # Hourly bars need the quote gap to remain inside the fixture age. H is one bar.
    # H + 2 covers that bar plus the one-millisecond receipt. The default age stays 10.
    wide = held or stop_out
    policy = replace(P, book=book, risk_periods=periods,
                     max_age=H + 2 if wide else H if trailing else P.max_age)
    if round_trip_fee is not None:
        policy = replace(policy, round_trip_fee=round_trip_fee)
    carried = None
    if carried_from is not None:
        from grog.v2.trial_run import authenticate_opening
        carried = authenticate_opening(
            carried_from["registry"], carried_from["attempt"],
            expected_tip=carried_from["receipt"].tip, artifacts=carried_from["artifacts"],
            book=book, prior_gate=carried_from["gate"], now=carried_from.get("now", 1))
    friction = F if stress is Stress.BASE else replace(F, case=stress)
    friction = replace(friction, max_age_ms=H + 2 if wide else H) if (
        trailing or wide) else friction
    pins = dict(case.manifest.pins)
    pins.update(policy=policy.key, simulator=simulator_pin(
        friction, short, checked=checked, event_bound=event_calendar is not None))
    if round_trip_fee is not None:
        from grog.v2.domain import _digest

        pins["costs"] = _digest(["synthetic-fee-fixture-v1", round_trip_fee])
    m = replace(case.manifest, pins=tuple(pins.items()))
    plan = replace(case.registry.plan, profiles=(m.profile,))
    registry = r.Registry.create(tmp_path / "trial.grogresearch", plan)
    m = replace(m, plan=plan.key)
    tip = registry.begin(m, expected_tip=plan.key)
    ledger = tmp_path / "opening.grogledger"
    create_empty(ledger, book)
    q = events[100] if quiet is None else events[-1]
    units = exact_units(book.initial, book.quantum)
    equity = units if carried is None else carried.cash
    daily = units if carried is None else carried.daily_base
    weekly = units if carried is None else carried.weekly_base
    peak = units if carried is None else carried.peak
    snapshot = replace(S, scope=book.scope, observed=q.stamp.received_time_ms,
                       quote_observed=q.stamp.event_time_ms, liquidity=2,
                       bid=q.bid_ticks, ask=q.ask_ticks, equity=equity, daily_base=daily,
                       weekly_base=weekly, peak=peak, available_margin=equity)
    return q, dict(registry=registry, attempt=m.key, expected_tip=tip, root=case.root,
                   max_bytes=case.max_bytes, source=source, sessions=sessions,
                   strategy=Strategy(Rule.S2), friction=friction, short_allowed=short,
                   gate=Gate.create(tmp_path / "trial.grogrisk", policy, carried=carried),
                   ledger=ledger, snapshot=snapshot, checked=checked,
                   **({"event_calendar": event_calendar} if event_calendar is not None else {}))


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


def test_repeated_registered_decisions(tmp_path):
    _, args = setup(tmp_path, repeated=True, checked=True)
    with open_first(**args) as (life, steps):
        assert life.view().phase == "SUBMITTED"
        for expected in (0, 2, 0, 0):
            next(steps)
            v = steps.match()
            assert v.position == expected
        step = next(steps)
        independent = steps.statement.proof
        assert independent.cash * 100 == 9998980 and step.frame.bar.close == 120
        account = replace(args["snapshot"], revision=2, bid=120, ask=121,
                          observed=101 * H + 1, quote_observed=101 * H,
                          available_margin=9998980, equity=9998980)
        current, history = steps.rotate(independent, account, archive_tip=genesis(life.gate.policy))
        assert history.cash == v.cash and current.gate.status().attempts == 2
        with pytest.raises(ValueError, match="missing rotation frame"):
            steps.rotate(independent, account, archive_tip=history.tip)
        assert current.view().phase == "SUBMITTED"
        assert not current.quote(args["source"], step.observation).position
        next(steps)
        assert steps.match().position == 2
        assert not tuple(steps)


def test_scheduled_timeout_precedes_next_quote(tmp_path):
    q, args = setup(tmp_path, silence=True)
    with open_first(**args) as (life, steps):
        life.apply(Report(life.token, 1, q.stamp.received_time_ms, Action.ACK))
        for _ in range(2):
            life.quote(args["source"], next(steps).observation)
        assert life.view().position == 2
        fresh = next(steps)
        v = life.view()
        assert v.reduce_at == 100 * H + 15 and v.position == 2 and life.gate.status().halted
        assert life.quote(args["source"], fresh.observation).position == 0


def test_eof_does_not_create_timer_or_fill(tmp_path):
    q, args = setup(tmp_path)
    with open_first(**args) as (life, steps):
        life.apply(Report(life.token, 1, q.stamp.received_time_ms, Action.ACK))
        for step in steps:
            v = life.quote(args["source"], step.observation)
        assert life.view() == v and v.position == 2 and v.reduce_at is None


def test_unconsumed_final_event_cannot_look_like_exhaustion(tmp_path):
    q, args = setup(tmp_path)
    with open_first(**args) as (life, steps):
        life.apply(Report(life.token, 1, q.stamp.received_time_ms, Action.ACK))
        life.quote(args["source"], next(steps).observation)
        next(steps)
        with pytest.raises(ValueError, match="unconsumed"):
            next(steps)
        assert life.gate.status().halted and life.view().pending == 2
        with pytest.raises(ValueError, match="failed trial stream"):
            next(steps)
        assert not steps.exhausted


def test_early_close_never_certifies_exhaustion(tmp_path):
    _, args = setup(tmp_path)
    with open_first(**args) as (_, steps):
        assert not steps.exhausted
    with pytest.raises(ValueError, match="failed trial stream"):
        next(steps)
    assert not steps.exhausted


@pytest.mark.parametrize("early", [True, False])
def test_checked_latency_and_duplicate(tmp_path, early):
    _, args = setup(tmp_path, checked=True, early=early, duplicate=True)
    with open_first(**args) as (_, steps):
        next(steps)
        v = steps.match()
        assert v.phase == ("SUBMITTED" if early else "WORKING")
        assert v.position == 0
        next(steps)
        assert steps.match().position == 2
        assert steps.statement.proof.cash == 99996
        assert not tuple(steps) and steps.exhausted


def test_checked_mode_pinned_and_no_bypass(tmp_path):
    _, args = setup(tmp_path, checked=True)
    with pytest.raises(ValueError, match="trial pins"):
        with open_first(**(args | {"checked": False})):
            pytest.fail()
    with open_first(**args) as (life, steps):
        next(steps)
        with pytest.raises(ValueError, match="unchecked"):
            next(steps)
        assert not steps.exhausted and life.gate.status().halted


@pytest.mark.parametrize("partial", [True, False])
def test_checked_scheduled_flatten_and_expiry(tmp_path, partial):
    _, args = setup(tmp_path, checked=True, closeout=True, partial=partial)
    with open_first(**args) as (life, steps):
        positions = [steps.match().position for _ in steps]
        n = 1 if partial else 2
        assert positions == [0, n, n, n, 0]
        assert steps.exhausted
        cycle = life.closed_cycle(steps.statement.proof)
        assert cycle.proof.phase == ("EXPIRED" if partial else "FILLED")
        assert cycle.proof.cash * 100 == 10000000 - 390 * n


@pytest.mark.parametrize("partial", [True, False])
def test_checked_silence_requests_then_reduces(tmp_path, partial):
    _, args = setup(tmp_path, checked=True, silence=True, partial=partial)
    with open_first(**args) as (life, steps):
        assert [steps.match().position for _ in steps] == [0, 1 if partial else 2, 0]
        cycle = life.closed_cycle(steps.statement.proof)
        assert cycle.halted and cycle.proof.phase == ("CANCELLED" if partial else "FILLED")


def test_checked_expiry_wins_equal_cancel_then_archive(tmp_path):
    _, args = setup(tmp_path, checked=True, closeout=True, partial=True, tie=True)
    with open_first(**args) as (life, steps):
        assert [steps.match().position for _ in steps] == [0, 1, 1, 0, 0]
        h = archive_cycle(life, steps.statement.proof, expected_tip=genesis(life.gate.policy))
        actions = [Report.decode(body).action for _, body in h.cycles[0].reports]
        assert actions == [Action.ACK, Action.ENTRY, Action.CANCEL_REQUEST,
                           Action.REDUCE, Action.EXPIRED, Action.EXIT]
        statement = reconcile_archive(life.gate, expected_tip=h.tip)
        assert statement.halted and statement.cash * 100 == 9999610
        assert statement.trips[0].net * 100 == -390


def _assert_management_cost(life, archived):
    from grog.v2.execution_cost import MANAGEMENT_COST_SCHEMA, attribute_execution
    from grog.v2.trial_run import _execution_evidence

    with life.gate._transaction() as db:
        rows = _execution_evidence(db, life.gate, archived, schema=MANAGEMENT_COST_SCHEMA)
    costs = attribute_execution(rows, schema=MANAGEMENT_COST_SCHEMA)
    exits = [row for row in costs["rows"] if row["action"] == "EXIT"]
    assert exits and all(row["decision_kind"] == "management"
                         and row["decision_seq"] < row["arrival_seq"]
                         and row["decision_at"] < row["fill_at"] for row in exits)
    assert costs["coverage"]["complete"] == costs["coverage"]["fills"]


def test_checked_twelve_bar_hold_exits_on_time_stop(tmp_path):
    import json
    import sqlite3

    _, args = setup(tmp_path, checked=True, time_stop=True)
    with open_first(**args) as (life, steps):
        for _step in steps:
            steps.match()
        assert steps.exhausted and life.view().position == 0
        archived = archive_cycle(
            life, steps.statement.proof, expected_tip=genesis(life.gate.policy))
    actions = [Report.decode(body).action for _, body in archived.cycles[0].reports]
    assert actions.count(Action.REDUCE) >= 1 and actions[-1] in (Action.EXIT, Action.STOP)
    with sqlite3.connect(args["gate"].path) as db:
        raw = [row[0] for row in db.execute("SELECT reason FROM audit")]
    exits = [json.loads(row)[4] for row in raw
             if row.startswith('["management-v1"') and len(json.loads(row)) > 4]
    assert "time-stop" in exits
    assert args["gate"].status().attempts == 1
    _assert_management_cost(life, archived)


def _management_exits(gate):
    import json
    import sqlite3

    with sqlite3.connect(gate.path) as db:
        raw = [row[0] for row in db.execute("SELECT reason FROM audit")]
    return [json.loads(row)[4] for row in raw
            if row.startswith('["management-v1"') and len(json.loads(row)) > 4]


def test_checked_short_hold_sells_and_exits_on_time_stop(tmp_path):
    _, args = setup(tmp_path, checked=True, short=True)
    with open_first(**args) as (life, steps):
        for _step in steps:
            steps.match()
        assert steps.exhausted and life.view().position == 0
        archived = archive_cycle(
            life, steps.statement.proof, expected_tip=genesis(life.gate.policy))
    reports = [Report.decode(body) for _, body in archived.cycles[0].reports]
    sold = [item for item in reports if item.action is Action.ENTRY]
    assert sold and sold[0].deal.steps < 0
    assert "time-stop" in _management_exits(args["gate"])
    assert args["gate"].status().attempts == 1
    _assert_management_cost(life, archived)


def test_checked_reversal_stops_out_before_the_time_stop(tmp_path):
    _, args = setup(tmp_path, checked=True, stop_out=True)
    with open_first(**args) as (life, steps):
        for _step in steps:
            steps.match()
        assert steps.exhausted and life.view().position == 0
        archived = archive_cycle(
            life, steps.statement.proof, expected_tip=genesis(life.gate.policy))
    actions = [Report.decode(body).action for _, body in archived.cycles[0].reports]
    assert Action.STOP in actions and Action.ENTRY in actions
    exits = _management_exits(args["gate"])
    assert "time-stop" not in exits and "opposite-signal" not in exits
    assert args["gate"].status().attempts == 1


def test_registered_trailing_effective_only_after_ack(tmp_path):
    _, args = setup(tmp_path, checked=True, trailing=True)
    with open_first(**args) as (life, steps):
        states = [steps.match() for _ in steps]
        proposed, prior, stopped = states[-3:]
        assert proposed.replacement > 111 > proposed.stop
        assert prior.position == 2 and prior.stop == proposed.stop
        assert not stopped.position
        h = archive_cycle(life, steps.statement.proof, expected_tip=genesis(life.gate.policy))
        actions = [Report.decode(body).action for _, body in h.cycles[0].reports]
        assert actions == [Action.ACK, Action.ENTRY, Action.REPLACE_REQUEST,
                           Action.REPLACED, Action.STOP]


@pytest.mark.parametrize("depth", [0, 1, 2])
def test_old_stop_wins_inflight_replace(tmp_path, depth):
    _, args = setup(tmp_path, checked=True, trailing=True, race_depth=depth)
    with open_first(**args) as (life, steps):
        states = [steps.match() for _ in steps]
        prior, triggered, final = states[-3:]
        assert prior.replacement and prior.stop > 90
        assert triggered.position == 2 - depth and not final.position
        if depth < 2:
            assert triggered.triggered and triggered.stop == prior.stop
        h = archive_cycle(life, steps.statement.proof, expected_tip=genesis(life.gate.policy))
        actions = [Report.decode(body).action for _, body in h.cycles[0].reports]
        assert Action.REPLACED not in actions
        assert actions.count(Action.REPLACE_SUPERSEDED) == int(depth < 2)
        assert actions[-1] == Action.STOP
        assert sum(f.steps for f in h.facts) == 0

        from grog.v2.execution_cost import EXIT_COST_SCHEMA, attribute_execution
        from grog.v2.trial_run import _execution_evidence

        with life.gate._transaction() as db:
            rows = _execution_evidence(db, life.gate, h, schema=EXIT_COST_SCHEMA)
        costs = attribute_execution(rows, schema=EXIT_COST_SCHEMA)
        stops = [row for row in costs["rows"] if row["action"] == "STOP"]
        assert len(stops) == (2 if depth == 1 else 1)
        assert all(row["decision_kind"] == "stop" and row["decision_bid"] == 90
                   and row["decision_ask"] == 91 for row in stops)
        assert len({row["decision_seq"] for row in stops}) == 1
        assert costs["coverage"]["complete"] == costs["coverage"]["fills"]
        if depth < 2:
            assert stops[-1]["decision_seq"] < stops[-1]["arrival_seq"]
        else:
            assert stops[-1]["decision_seq"] == stops[-1]["arrival_seq"]


def test_mark_audit_loss_detected_even_when_cash_matches(tmp_path):
    _, args = setup(tmp_path, checked=True, closeout=True)
    with open_first(**args) as (life, steps):
        for _ in steps:
            steps.match()
        assert steps.verified_marks()["count"] == 7
        with life.gate._transaction() as db:
            db.execute("""DELETE FROM audit WHERE reason LIKE '["mark-v1",%'""")
        assert life.closed_cycle(steps.statement.proof).proof.cash == steps.statement.proof.cash
        with pytest.raises(ValueError, match="marked path"):
            steps.verified_marks()


@pytest.mark.parametrize("depth", [0, 1, 2])
def test_drawdown_matches_full_path_during_stop_race(tmp_path, depth):
    import json
    from fractions import Fraction

    from grog.v2.evaluation import EquityMark, drawdown

    q, args = setup(tmp_path, checked=True, trailing=True, race_depth=depth)
    with open_first(**args) as (life, steps):
        for _ in steps:
            steps.match()
        summary = steps.verified_marks()
        path = [EquityMark(q.stamp.received_time_ms, 1, 100000)]
        with life.gate._transaction() as db:
            for at, body in db.execute(
                """SELECT at,reason FROM audit WHERE reason LIKE '["mark-v1",%' ORDER BY seq"""
            ):
                path.append(EquityMark(at, len(path) + 1, Fraction(json.loads(body)[8]) / 100))
        expected = drawdown(tuple(path))
        assert Fraction(summary["loss"]) == expected.amount
        assert Fraction(summary["fraction"]) == expected.fraction
        assert summary["duration_ms"] == expected.duration_ms


def _epoch(args):
    from grog.v2.research_input import read_epoch

    return read_epoch(
        args["registry"], args["attempt"], expected_tip=args["expected_tip"],
        root=args["root"], max_bytes=args["max_bytes"], source=args["source"],
        sessions=args["sessions"])


def _band(frame):
    for length, high, low in frame.channels:
        if length == 20:
            return high, low
    raise AssertionError("missing channel")


def _abstain(tmp_path, quiet):
    seen = []
    _, args = setup(tmp_path, checked=True, quiet=quiet)
    with open_first(**args, _trace=seen.append) as (life, steps):
        assert life is None and not tuple(steps)
    assert args["gate"].status().attempts == 0 and not args["gate"].status().halted
    assert seen and all(item.action.value == "NONE" for item in seen)
    return args, seen


def test_checked_equality_touches_the_channel_and_does_not_enter(tmp_path):
    args, seen = _abstain(tmp_path, "equality")
    ready = [frame for frame in _epoch(args).frames() if frame.ready]
    high, low = _band(ready[-1])
    assert ready[-1].bar.close == high and ready[-1].bar.close > low
    assert ready[-1].breakout(20) == 0
    assert seen[-1].reason == "no-signal" and seen[-1].reference == high


def test_checked_chop_stays_inside_the_channel(tmp_path):
    args, seen = _abstain(tmp_path, "chop")
    ready = [frame for frame in _epoch(args).frames() if frame.ready]
    high, low = _band(ready[-1])
    assert low < ready[-1].bar.close < high and ready[-1].breakout(20) == 0
    assert seen[-1].reason == "no-signal"


def test_checked_holiday_carries_the_channel_and_does_not_fill(tmp_path):
    from grog.v2.research_input import session_rewarm

    args, seen = _abstain(tmp_path, "holiday")
    first, second = args["sessions"]
    assert session_rewarm(first, second) is True
    frames = tuple(_epoch(args).frames())
    stale = [frame for frame in frames if frame.bar.available >= frame.expires]
    fresh = [frame for frame in frames if frame.bar.start >= second.start]
    assert stale and fresh
    assert fresh[-1].count > 1 and fresh[-1].breakout(20) == 0
    assert {item.reason for item in seen} >= {"expired", "no-signal"}
    assert args["gate"].status().attempts == 0


def test_checked_stale_breakout_expires_without_a_fill(tmp_path):
    args, seen = _abstain(tmp_path, "stale")
    ready = [frame for frame in _epoch(args).frames() if frame.ready]
    assert len(ready) == 1
    assert ready[0].bar.available >= ready[0].expires and ready[0].breakout(20) == 1
    assert seen[-1].reason == "expired" and seen[-1].action.value == "NONE"


def test_checked_gap_blocks_the_epoch_without_a_fill(tmp_path):
    _, args = setup(tmp_path, checked=True, quiet="gap")
    with pytest.raises(ValueError, match="blocked B1 replay"):
        with open_first(**args):
            pytest.fail()
    assert args["gate"].status().attempts == 0 and not args["gate"].status().halted


def test_checked_early_close_rejects_a_full_bar(tmp_path):
    from grog.v2.research import Window
    from grog.v2.research_input import _schedule

    _, args = setup(tmp_path, checked=True, quiet="early_close")
    with pytest.raises(ValueError, match="no scheduled full bars"):
        with open_first(**args):
            pytest.fail()
    assert args["gate"].status().attempts == 0
    selected, starts = _schedule(Window(0, 2 * H), (
        SessionWindow(0, H + 10, H + 10),
        SessionWindow(H + 10, H + 10 + H // 2, H + 10 + H // 2),
    ))
    assert len(selected) == 1 and starts and all(start < H + 10 for start in starts)


def _open_marks(gate):
    with gate._transaction() as db:
        return [json.loads(row) for row, in db.execute(
            """SELECT reason FROM audit WHERE reason LIKE '["mark-v1",%' ORDER BY seq""")]


@pytest.mark.parametrize("fault", ["gap", "stale", "liquidity"])
def test_open_gap_stale_feed_and_vanished_liquidity(tmp_path, fault):
    from fractions import Fraction

    from test_trial_run import args_for

    from grog.v2.research import Outcome
    from grog.v2.trial_run import run_trial

    args = args_for(tmp_path, time_stop=True, open_fault=fault)
    receipt = run_trial(**args)
    body = json.loads((args["artifacts"] / receipt.artifact).read_bytes())
    assert body["qualified"] is False and args["gate"].status().attempts == 1
    marks = _open_marks(args["gate"])
    assert any(row[5] for row in marks)
    if fault == "gap":
        trip = body["trips"][0]
        assert receipt.outcome is Outcome.COMPLETE and body["position"] == 0
        assert body["execution"]["closed"] == 1
        assert trip["exit_ms"] == 106 * H + 1 and Fraction(trip["gross"]) < -10
        assert "time-stop" not in _management_exits(args["gate"])
    elif fault == "stale":
        assert receipt.outcome is Outcome.FAILED
        assert receipt.reason == "replay validation failed"
        assert body["halted"] is True and "cash" not in body
        with args["gate"]._transaction() as db:
            reasons = [row for row, in db.execute("SELECT reason FROM audit")]
        assert any(row.startswith('["observation timeout",') for row in reasons)
        assert "REDUCE" in reasons
    else:
        assert receipt.outcome is Outcome.FAILED
        assert receipt.reason == "unresolved exposure" and body["position"] != 0
        assert body["unresolved"] is True and body["halted"] is True and "cash" not in body


def test_combined_gap_and_vanished_liquidity_retains_unresolved_position(tmp_path):
    from test_trial_run import args_for

    from grog.v2.recovery_pin import recovery_pin
    from grog.v2.research import Outcome
    from grog.v2.trial_run import read_receipt, run_trial

    # Both faults are fixed in the input before registration, not injected after a result.
    args = args_for(tmp_path, time_stop=True, open_fault="gap-liquidity")
    receipt = run_trial(**args)
    body = json.loads((args["artifacts"] / receipt.artifact).read_bytes())
    gate = args["gate"]
    assert receipt.outcome is Outcome.FAILED and receipt.reason == "unresolved exposure"
    assert body["halted"] and body["unresolved"] and not body["qualified"]
    assert body["position"] == 2 and body["trips"] == [] and "cash" not in body
    assert gate.status().halted and gate.status().attempts == 1
    # Observe the actual gap while exposure remains, not a hypothetical stop fill.
    assert any(row[5] == 2 and row[6:8] == [50, 51] for row in _open_marks(gate))
    with gate._transaction() as db:
        token, = db.execute("SELECT token FROM outbox").fetchone()
    from grog.v2.lifecycle import Lifecycle

    life = Lifecycle(gate, token)
    view = life.view()
    assert view.triggered and view.position == view.protected == 2
    assert body["store"] == recovery_pin(life)
    assert read_receipt(args["registry"], args["attempt"], expected_tip=receipt.tip,
                        artifacts=args["artifacts"]) == receipt
    with pytest.raises(ValueError, match="terminal"):
        run_trial(**(args | {"expected_tip": receipt.tip}))
    assert body["store"] == recovery_pin(life)
    assert gate.status().attempts == 1
