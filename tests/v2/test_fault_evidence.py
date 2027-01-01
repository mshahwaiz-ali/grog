"""Independent signed stop deviations and censored report-clock waits."""

import json
import sqlite3
from contextlib import closing
from fractions import Fraction
from types import SimpleNamespace as NS

import pytest

from grog.v2.fault_evidence import _timeouts, cycle_faults


def _event(seq, at, action, steps=None, price=None, stop=None, *, identity=None, protected=0):
    fact = None if steps is None else NS(identity=identity or f"f{seq}", kind="FILL",
                                         steps=steps, ticks=price, at=at)
    return NS(token="t", seq=seq, at=at, action=action, deal=fact,
              stop=stop, protected=protected)


def _run(events, *, side="BUY", qty=2, phase="FILLED", filled=2, pos=0, stop=None,
         through=40):
    return cycle_faults(NS(side=side, quantity=qty), 10, tuple(events), NS(
        token="t", phase=phase, filled=filled, position=pos, stop=stop,
        watermark=len(events)), through, Fraction(1, 2), 3)


@pytest.mark.parametrize("side,sign", [("BUY", 1), ("SELL", -1)])
def test_trigger_wait_partial_fills_and_signed_gap(side, sign):
    # Two steps entered; stop level 100. A requested change to 101/99 never
    # becomes effective. Trigger without fill, adverse partial, favorable final.
    events = [_event(1, 12, "ACK"), _event(2, 13, "ENTRY", 2 * sign, 110, 100, protected=2),
              _event(3, 14, "REPLACE_REQUEST", stop=100 + sign),
              _event(4, 15, "TRIGGER"),
              _event(5, 16, "REPLACE_SUPERSEDED"),
              _event(6, 18, "STOP", -sign, 100 - 10 * sign, 100, protected=1),
              _event(7, 22, "STOP", -sign, 100 + 4 * sign)]
    found = _run(events, side=side)
    episode, = found["stop_episodes"]
    assert episode == dict(request_at=15, resolved_at=22, wait_ms=7, observed_wait_ms=7,
                           censored=False, first_fill_at=18, first_fill_wait_ms=3,
                           trigger_without_fill=True, resolution="STOP")
    assert [r["confirmed_stop_ticks"] for r in found["stop_fills"]] == [100, 100]
    assert [r["deviation_ticks"] for r in found["stop_fills"]] == [10, -4]
    assert found["signed_stop_deviation"] == "3" and found["adverse_stop_deviation"] == "5"
    assert found["beyond_configured_gap"] == "7/2" and not found["additional_cash_adjustment"]


def test_confirmed_replacement_and_immediate_stop():
    events = [_event(1, 12, "ACK"), _event(2, 13, "ENTRY", 2, 110, 100, protected=2),
              _event(3, 14, "REPLACE_REQUEST", stop=105),
              _event(4, 16, "REPLACED", stop=105, protected=2),
              _event(5, 18, "STOP", -2, 102)]
    found = _run(events)
    assert found["stop_fills"][0]["confirmed_stop_ticks"] == 105
    assert found["signed_stop_deviation"] == found["adverse_stop_deviation"] == "3"
    assert found["beyond_configured_gap"] == "0"
    assert found["stop_episodes"][0]["wait_ms"] == 0
    assert not found["stop_episodes"][0]["trigger_without_fill"]


@pytest.mark.parametrize("resolution", ["CANCELLED", "EXPIRED", None])
def test_cancel_resolution_is_not_assumed(resolution):
    events = [_event(1, 12, "ACK"), _event(2, 13, "ENTRY", 1, 110, 100, protected=1),
              _event(3, 15, "CANCEL_REQUEST"), _event(4, 15, "REDUCE")]
    if resolution:
        events.extend([_event(5, 19, resolution), _event(6, 25, "EXIT", -1, 108)])
    found = _run(events, phase=resolution or "CANCEL_PENDING", filled=1,
                 pos=0 if resolution else 1, stop=None if resolution else 100)
    cancel = found["cancellation"]
    assert cancel["resolution"] == resolution and cancel["requested_steps"] == 1
    assert cancel["cancellation_confirmed"] == (resolution == "CANCELLED")
    assert cancel["wait_ms"] == (4 if resolution else None)
    assert cancel["observed_wait_ms"] == (4 if resolution else 25)
    assert cancel["censored"] == (resolution is None)
    assert found["reduction"]["wait_ms"] == (10 if resolution else None)
    assert found["reduction"]["observed_wait_ms"] == (10 if resolution else 25)


def test_fill_during_cancel_pending_is_not_cancel_confirmation():
    events = [_event(1, 12, "ACK"), _event(2, 13, "CANCEL_REQUEST"),
              _event(3, 14, "ENTRY", 1, 110, 100, protected=1),
              _event(4, 15, "ENTRY", 1, 111, 100, protected=2),
              _event(5, 20, "EXIT", -2, 112)]
    found = _run(events)
    cancel = found["cancellation"]
    assert cancel["resolution"] == "FILLED" and cancel["wait_ms"] == 2
    assert cancel["entry_steps_reported_while_pending"] == 2
    assert not cancel["cancellation_confirmed"]


def test_open_trigger_does_not_invent_fill_or_gap():
    events = [_event(1, 12, "ACK"), _event(2, 13, "ENTRY", 2, 110, 100, protected=2),
              _event(3, 15, "TRIGGER")]
    found = _run(events, pos=2, stop=100)
    episode, = found["stop_episodes"]
    assert episode["first_fill_at"] is None and episode["first_fill_wait_ms"] is None
    assert episode["wait_ms"] is None and episode["observed_wait_ms"] == 25
    assert episode["censored"] and found["position_steps"] == 2
    assert found["stop_fills"] == [] and found["signed_stop_deviation"] == "0"


def test_identical_fill_reports_are_not_counted_twice():
    first = _event(2, 13, "ENTRY", 2, 110, 100, protected=2)
    repeat = NS(**(vars(first) | {"seq": 3, "at": 14}))
    events = [_event(1, 12, "ACK"), first, repeat, _event(4, 15, "STOP", -2, 90)]
    assert _run(events)["signed_stop_deviation"] == "10"
    repeat.stop = 99
    with pytest.raises(ValueError, match="duplicate"):
        _run(events)


@pytest.mark.parametrize("field,value", [("at", 11), ("at", 41), ("seq", 5), ("token", "x")])
def test_reject_noncausal_report(field, value):
    entry = _event(2, 13, "ENTRY", 2, 110, 100, protected=2)
    setattr(entry, field, value)
    with pytest.raises(ValueError, match="ordering"):
        _run([_event(1, 12, "ACK"), entry], pos=2, stop=100)


def test_reject_disagreeing_terminal_proof():
    events = [_event(1, 12, "ACK"), _event(2, 13, "ENTRY", 2, 110, 100, protected=2)]
    with pytest.raises(ValueError, match="proof mismatch"):
        _run(events)


def test_watchdog_events_have_observed_ages_not_outage_count():
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE audit(seq, at, reason)")
        for seq, at, event in ((1, 25, 10), (2, 30, 10), (3, 40, 35)):
            raw = json.dumps(["observation timeout", "t", event], separators=(",", ":"))
            db.execute("INSERT INTO audit VALUES(?,?,?)", (seq, at, raw))
        assert _timeouts(db, {"t", "other"}) == {
            "t": dict(events=3, first_at=25, max_observed_age_ms=20),
            "other": dict(events=0, first_at=None, max_observed_age_ms=None),
        }
        with pytest.raises(ValueError, match="timeout"):
            _timeouts(db, {"other"})
        db.execute("UPDATE audit SET at=9 WHERE seq=1")
        with pytest.raises(ValueError, match="timeout clock"):
            _timeouts(db, {"t"})
