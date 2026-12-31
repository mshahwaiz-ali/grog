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


def setup(tmp_path, *, breakout=True, duplicate=False, repeated=False, silence=False,
          checked=False, early=False, closeout=False, partial=False, tie=False,
          trailing=False, race_depth=None, initial=None, origin=0, phase=r.Phase.TRAIN,
          carried_from=None, contract_id=None, calendar=None, second_flat=False,
          stress=Stress.BASE, contract_from=None, contract_until=None, time_stop=False,
          short=False, stop_out=False):
    held = time_stop or short
    end = origin + (116 if held else 104 if stop_out else 102 if repeated or trailing else 101) * H
    cutoff = origin + 100 * H + (17 if tie else 10) if closeout else end - 100
    sessions = calendar or (SessionWindow(origin, end, cutoff),)
    hours = 116 if held else 104 if stop_out else 101
    events = []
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
    if not held and not stop_out:
        events.extend(replace(tick(100 + i, origin + 100 * H + 1 + i, 110 if breakout else 100),
                              bid_size_steps=2, ask_size_steps=2) for i in (2, 3))
    if early:
        events[101] = replace(tick(102, origin + 100 * H + 1, 110),
                              bid_size_steps=2, ask_size_steps=2)
    if partial:
        events[-1] = replace(events[-1], ask_size_steps=1)
    if closeout:
        for offset in ((17, 18, 19) if tie else (10, 12, 13)):
            events.append(replace(tick(len(events) + 1, origin + 100 * H + offset, 112),
                                  bid_size_steps=2, ask_size_steps=2))
    if silence:
        events.append(replace(tick(104, origin + 100 * H + 30, 110),
                              bid_size_steps=2, ask_size_steps=2))
    if trailing:
        for at, price in ((origin + 100 * H + 10, 120), (origin + 101 * H, 121),
                          (origin + 101 * H + 1, 111), (origin + 101 * H + 4, 111)):
            events.append(replace(tick(len(events) + 1, at, price),
                                  bid_size_steps=2, ask_size_steps=2))
    if race_depth is not None:
        events[-2] = replace(events[-2], bid_ticks=90, ask_ticks=91, bid_size_steps=race_depth)
        events[-1] = replace(events[-1], bid_ticks=125, ask_ticks=126)
    if repeated:
        later = [(origin + 100 * H + 5, 100), (origin + 100 * H + 7, 120),
                 (origin + 101 * H, 120), (origin + 101 * H + 4, 120)]
        for at, price in later:
            events.append(replace(tick(len(events) + 1, at, price),
                                  bid_size_steps=2, ask_size_steps=2))
        if second_flat:
            # Touch the confirmed stop inside the freshness window. No policy change.
            events.append(replace(tick(len(events) + 1, origin + 101 * H + 8, 114),
                                  bid_size_steps=2, ask_size_steps=2))
    if duplicate:
        prior = events[101]
        events.insert(102, replace(prior, stamp=replace(prior.stamp, arrival_sequence=103)))
        events[-1] = replace(events[-1], stamp=replace(events[-1].stamp, arrival_sequence=104))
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
    case = Case(tmp_path, events, sessions=sessions, window=r.Window(origin, end),
                source=source, phase=phase)
    book = Book(source.contract, "trial", Decimal(100000) if initial is None else initial,
                Decimal(".01"), Decimal(25), 10)
    # Hourly bars need the quote gap to remain inside the fixture age. H is one bar.
    # H + 2 covers that bar plus the one-millisecond receipt. The default age stays 10.
    wide = held or stop_out
    policy = replace(P, book=book, max_age=H + 2 if wide else H if trailing else P.max_age)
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
    pins.update(policy=policy.key, simulator=simulator_pin(friction, short, checked=checked))
    m = replace(case.manifest, pins=tuple(pins.items()))
    plan = replace(case.registry.plan, profiles=(m.profile,))
    registry = r.Registry.create(tmp_path / "trial.grogresearch", plan)
    m = replace(m, plan=plan.key)
    tip = registry.begin(m, expected_tip=plan.key)
    ledger = tmp_path / "opening.grogledger"
    create_empty(ledger, book)
    q = events[100]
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
                   ledger=ledger, snapshot=snapshot, checked=checked)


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
