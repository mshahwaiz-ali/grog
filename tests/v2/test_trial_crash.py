"""Interrupt committed synthetic transitions before the caller gets the reply."""

import json
from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from execution_evidence import assert_no_new_dispatch, read_execution
from test_s1_repeat import (
    DELAY,
    FRICTION,
    T10,
    H,
    _bundle,
    _FrozenS1,
    _quotes,
    _renumber,
    _sized,
    freeze_order,
    source_for,
)
from test_trial_run import args_for

from grog.v2 import trial_run
from grog.v2.event_calendar import CalendarCoverage, EventCalendar, ScheduledRelease
from grog.v2.lifecycle import Action, Lifecycle, Report
from grog.v2.research import Outcome, Window
from grog.v2.risk import Gate
from grog.v2.strategy import SessionWindow


class PowerLoss(BaseException):
    """Bypass normal Exception cleanup after a committed database operation."""


def interrupt(patch, target, name, selected):
    original = getattr(target, name)

    def after(*args, **kwargs):
        result = original(*args, **kwargs)
        if selected(result):
            raise PowerLoss
        return result

    patch.setattr(target, name, after)


def recover_once(args, *, attempts=1):
    gate = args["gate"]
    with gate._transaction() as db:
        token, = db.execute("SELECT token FROM outbox").fetchone()
    evidence = read_execution(gate.path)
    # Do not initialize reports before restarting an unacknowledged submit.
    before = Lifecycle(gate, token).view() if evidence["reports"] else None
    status = gate.status()
    assert status.attempts == attempts and (before is None or not before.unknown)
    restarted = Gate(gate.path, gate.policy)
    options = {k: args[k] for k in ("registry", "attempt", "expected_tip", "artifacts")}
    receipt = trial_run.recover_trial(**options, gate=restarted)
    assert receipt.outcome is Outcome.FAILED and receipt.reason == "interrupted trial"
    body = json.loads((args["artifacts"] / receipt.artifact).read_bytes())
    assert body["unresolved"] and body["halted"] and "cash" not in body
    after = Lifecycle(restarted, token).view()
    recovered = read_execution(restarted.path)
    assert_no_new_dispatch(evidence, recovered)
    for name in ("reserved", "notional", "margin"):
        assert recovered[name] >= evidence[name]
    quantity = json.loads(evidence["intents"][0][1])["quantity"]
    if before is not None:
        # Even a cancelled remainder is reserved again until reconciled.
        assert after == replace(before, unknown=True, pending=quantity - before.filled)
    else:
        assert after.unknown and after.pending == quantity and not after.watermark
    current = restarted.status()
    assert current.halted and current.state == "UNKNOWN" and current.attempts == attempts
    assert current.reserved >= status.reserved and current.reserved > 0
    with pytest.raises(ValueError, match="terminal attempt"):
        trial_run.recover_trial(**(options | {"expected_tip": receipt.tip}), gate=restarted)
    assert restarted.status() == current
    assert trial_run.read_receipt(args["registry"], args["attempt"], expected_tip=receipt.tip,
                                  artifacts=args["artifacts"]) == receipt
    return before or after


@pytest.mark.parametrize("ack", [False, True])
def test_stop_change_crash(tmp_path, monkeypatch, ack):
    args = args_for(tmp_path, trailing=True)
    with monkeypatch.context() as patch:
        if ack:
            interrupt(patch, Lifecycle, "apply", lambda v: v.stop and v.stop > 111)
        else:
            interrupt(patch, Lifecycle, "reconcile", lambda v: v.replacement is not None)
        with pytest.raises(PowerLoss):
            trial_run.prepare_trial(**args)
    state = recover_once(args)
    assert state.position == state.protected == 2
    if ack:
        assert state.stop > 111 and state.replacement is None
    else:
        assert state.stop < 111 < state.replacement


@pytest.fixture(scope="module")
def first_signal():
    raw = _quotes(15301)
    end = (raw[-1].stamp.event_time_ms // H + 1) * H
    sessions = (SessionWindow(T10, end, end - 1),)
    adapter = _FrozenS1(source_for(sessions), "a" * 64, Window(T10, end), sessions, DELAY)
    for index, quote in enumerate(raw):
        step = adapter.step(quote)
        if step.ready:
            return raw[:index + 1], step.ready[0]
    pytest.fail("missing frozen READY")


@pytest.mark.parametrize("stage", [
    "submit", "partial", "cancel_request", "cancel_ack", "timeout", "exit", "archive",
])
def test_s1_crash(tmp_path, monkeypatch, first_signal, stage):
    raw, ready = first_signal
    q = ready.observation
    at = q.stamp.received_time_ms
    high = freeze_order(ready, FRICTION, short_allowed=True).target + 100
    tail = [_sized(at + 2, "entry", q.bid_ticks, q.ask_ticks, 1)]
    if stage == "timeout":
        tail.append(_sized(at + 180000, "late", q.bid_ticks, q.ask_ticks, 0))
    else:
        tail.extend([_sized(at + 3, "cancel", high, high + 1, 2),
                     _sized(at + 4, "target", high, high + 1, 2)])
    args = _bundle(tmp_path, _renumber(raw + tail), opening=q)
    del args["policy"]
    hooks = {
        "submit": (Gate, "dispatch", lambda _: True),
        "partial": (Lifecycle, "quote", lambda v: v.phase == "PARTIAL"),
        "cancel_request": (Lifecycle, "quote", lambda v: v.phase == "CANCEL_PENDING"),
        "cancel_ack": (Lifecycle, "apply", lambda v: v.phase == "CANCELLED"),
        "timeout": (Lifecycle, "supervise_clock", lambda v: v.reduce_at is not None),
        "exit": (Lifecycle, "quote", lambda v: v.filled and not v.position),
        "archive": (trial_run, "archive_cycle", lambda _: True),
    }
    with monkeypatch.context() as patch:
        interrupt(patch, *hooks[stage])
        with pytest.raises(PowerLoss):
            trial_run.prepare_s1_trial(**args)
    if stage == "archive":
        with args["gate"]._transaction() as db:
            tip, = db.execute("SELECT tip FROM cycle_head").fetchone()
        history = trial_run.read_history(args["gate"], expected_tip=tip)
    state = recover_once(args)
    if stage == "archive":
        assert trial_run.read_history(args["gate"], expected_tip=tip) == history
        assert history.cash == state.cash
    if stage == "submit":
        assert state.phase == "SUBMITTED" and state.pending == 2 and not state.position
    elif stage in ("exit", "archive"):
        assert state.filled == 1 and not (state.position or state.pending or state.protected)
    else:
        assert state.position == state.protected == state.filled == 1 and state.stop
        assert state.pending == (0 if stage == "cancel_ack" else 1)
        assert (state.reduce_at is not None) == (stage == "timeout")


def _pause_publication(args, prepared, ready, release):
    publish = trial_run._publish

    def pause(root, body, *, name=None):
        digest = publish(root, body, name=name)
        if (prepared and name and name.endswith(".prepared")) or (
                not prepared and root == args["artifacts"]):
            ready.set()
            release.wait(120)
        return digest

    trial_run._publish = pause
    trial_run.prepare_s1_trial(**args)


@pytest.mark.parametrize("prepared", [False, True])
def test_s1_kill_between_artifact_and_finish(tmp_path, first_signal, prepared):
    import multiprocessing
    import signal

    raw, ready = first_signal
    q = ready.observation
    at = q.stamp.received_time_ms
    high = freeze_order(ready, FRICTION, short_allowed=True).target + 100
    events = _renumber(raw + [
        _sized(at + 2, "entry", q.bid_ticks, q.ask_ticks, 1),
        _sized(at + 3, "cancel", high, high + 1, 2),
        _sized(at + 4, "target", high, high + 1, 2),
    ])
    args = _bundle(tmp_path, events, opening=q)
    del args["policy"]
    ctx = multiprocessing.get_context("spawn")
    reached, release = ctx.Event(), ctx.Event()
    child = ctx.Process(target=_pause_publication, args=(args, prepared, reached, release))
    child.start()
    try:
        assert reached.wait(90), "did not reach publication boundary"
    finally:
        if child.is_alive():
            child.kill()
        child.join(timeout=10)
    assert child.exitcode == -signal.SIGKILL
    artifact, = args["artifacts"].iterdir()
    result = json.loads(artifact.read_bytes())
    assert result["simulator"] == "checked-s1-repeat-v1"
    assert result["outcome"] == Outcome.COMPLETE and len(result["trips"]) == 1
    if not prepared:
        state = recover_once(args)
        assert not state.position and state.filled == 1
        return
    before = read_execution(args["gate"].path)
    options = {k: args[k] for k in ("registry", "attempt", "expected_tip", "artifacts", "gate")}
    receipt = trial_run.recover_trial(**options)
    assert receipt.artifact == artifact.name and receipt.outcome == Outcome.COMPLETE
    assert read_execution(args["gate"].path) == before
    assert trial_run.read_receipt(args["registry"], args["attempt"], expected_tip=receipt.tip,
                                  artifacts=args["artifacts"]) == receipt


def test_rotated_s1_crash_matches_uninterrupted_fill(tmp_path, monkeypatch):
    from test_s1_repeat import _filled_cycles, _rotation_accounts

    events, opening = _filled_cycles(_quotes(15586))
    reference, interrupted = tmp_path / "reference", tmp_path / "interrupted"
    reference.mkdir()
    interrupted.mkdir()
    probe = _bundle(reference, events, opening=opening)
    policy = probe.pop("policy")
    quote = Lifecycle.quote
    observed = []

    def record(life, *args, **kwargs):
        view = quote(life, *args, **kwargs)
        if view.phase == "FILLED" and view.position and life.gate.status().attempts == 2:
            with life.gate._transaction() as db:
                tip, = db.execute("SELECT tip FROM cycle_head").fetchone()
            observed.append((view, trial_run.read_history(life.gate, expected_tip=tip),
                             read_execution(life.gate.path)))
        return view

    with monkeypatch.context() as patch:
        patch.setattr(Lifecycle, "quote", record)
        accounts = _rotation_accounts(probe, policy)
    assert len(accounts) == 1 and observed
    expected, history, evidence = observed[0]
    assert len(history.cycles) == 1 and history.cycles[0].closed.proof.filled == 1
    assert expected.protected == abs(expected.position) == 2
    args = _bundle(interrupted, events, opening=opening)
    del args["policy"]
    with monkeypatch.context() as patch:
        interrupt(patch, Lifecycle, "quote", lambda v: v.phase == "FILLED" and v.position)
        with pytest.raises(PowerLoss):
            trial_run.prepare_s1_trial(**args, accounts=tuple(accounts))
    assert recover_once(args, attempts=2) == expected
    gate = args["gate"]
    assert trial_run.read_history(gate, expected_tip=history.tip) == history
    assert_no_new_dispatch(evidence, read_execution(gate.path))


def _event_calendar(start, end, cutoff, *, available=0):
    release = datetime(1970, 1, 1) + timedelta(milliseconds=cutoff + 200)
    row = ScheduledRelease("fixture", 1, available, release, 100, 100, 100, timezone="UTC")
    return EventCalendar((CalendarCoverage(start, end, 0),), (row,))


@pytest.mark.parametrize("repeat", [False, True])
def test_s1_registered_calendar_closeout_preserves_frozen_levels(tmp_path, first_signal, repeat):
    raw, ready = first_signal
    q = ready.observation
    at = q.stamp.received_time_ms
    bracket = freeze_order(ready, FRICTION, short_allowed=True)
    # Known event is closer than M5 expiry. Close on a later executable quote,
    # not on the cutoff timer, without changing the signal's prices.
    cutoff = at + 4
    end = (q.stamp.event_time_ms // H + 1) * H
    assert cutoff + 7 < end and cutoff < bracket.expiry
    cal = _event_calendar(T10, end, cutoff)
    tail = [_sized(at + i, f"event-{i}", q.bid_ticks, q.ask_ticks, 2)
            for i in (2, 3, 4, 5, 6, 7)]
    args = _bundle(tmp_path, _renumber(raw + tail), opening=q, repeat=repeat,
                   event_calendar=cal)
    del args["policy"]
    prepared = trial_run.prepare_s1_trial(**args, repeat=repeat)
    receipt = trial_run.commit_trial(args["registry"], prepared, artifacts=args["artifacts"])
    body = json.loads((args["artifacts"] / receipt.artifact).read_bytes())
    assert receipt.outcome is Outcome.COMPLETE and body["position"] == 0
    assert body["event_calendar"] == cal.key
    assert body["simulator"] == (
        "checked-s1-repeat-event-v1" if repeat else "checked-s1-first-event-v1")
    with args["gate"]._transaction() as db:
        request, = db.execute("SELECT request FROM intents").fetchone()
        reports = tuple(Report.decode(text) for text, in db.execute(
            "SELECT body FROM reports ORDER BY seq"))
    order = json.loads(request)
    assert order["expiry"] == cutoff
    assert order["stop"] == bracket.stop and order["adverse_entry"] == bracket.entry
    assert [(r.action, r.at) for r in reports] == [
        (Action.ACK, at + 1), (Action.ENTRY, at + 2),
        (Action.REDUCE, cutoff), (Action.EXIT, at + 6)]
    assert trial_run.read_receipt(args["registry"], args["attempt"], expected_tip=receipt.tip,
                                  artifacts=args["artifacts"]) == receipt


def test_s1_calendar_vetoes_ready_without_dispatch(tmp_path, first_signal):
    raw, ready = first_signal
    q = ready.observation
    at = q.stamp.received_time_ms
    end = (q.stamp.event_time_ms // H + 1) * H
    cal = _event_calendar(T10, end, at)
    args = _bundle(tmp_path, raw, opening=q, event_calendar=cal)
    del args["policy"]
    prepared = trial_run.prepare_s1_trial(**args)
    receipt = trial_run.commit_trial(args["registry"], prepared, artifacts=args["artifacts"])
    assert receipt.outcome is Outcome.COMPLETE and receipt.reason == "no signal"
    assert args["gate"].status().attempts == 0


@pytest.mark.parametrize("stage", ["pre-ack", "partial", "cancel-ack"])
def test_h1_calendar_interruption_retains_protection_and_never_resends(tmp_path, monkeypatch,
                                                                   stage):
    at = 100 * H
    end = 101 * H
    cutoff = at + (2 if stage == "pre-ack" else 6)
    cal = _event_calendar(0, end, cutoff, available=cutoff)
    ticks = tuple((i, 112, 2, 2) for i in range(5, 13))
    args = args_for(tmp_path, event_calendar=cal, event_ticks=ticks,
                    early=stage == "pre-ack", partial=stage != "pre-ack")
    with monkeypatch.context() as patch:
        if stage == "cancel-ack":
            interrupt(patch, Lifecycle, "apply", lambda v: v.phase == "CANCELLED")
        else:
            interrupt(patch, Lifecycle, "calendar_closeout", lambda _: True)
        with pytest.raises(PowerLoss):
            trial_run.prepare_trial(**args)
    state = recover_once(args)
    if stage == "pre-ack":
        assert state.phase == "SUBMITTED" and state.position == 0 and state.protected == 0
    else:
        assert state.position == state.protected == 1 and state.reduce_at == cutoff
        assert state.stop is not None
        assert state.phase == ("CANCELLED" if stage == "cancel-ack" else "CANCEL_PENDING")
