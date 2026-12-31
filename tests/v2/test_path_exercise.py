"""Causal path, calendar and capacity checks. Inserted quotes are not market evidence."""

from datetime import datetime

import pytest

from grog.v2.path_exercise import (
    ARTIFACT_BYTES,
    CLAIM_BYTES,
    entry_allowed,
    exit_certificate,
    exposure_at,
    forecast,
    hold_until_time_stop,
    path_digest,
    prefix_unchanged,
    record_measurement,
    recovery_requirement,
    regime_clocks,
    utc_ms,
    visible_revision,
)
from grog.v2.strategy import (
    HOUR,
    MAX_BARS,
    Bar,
    DecisionFeatures,
    Position,
    Rule,
    SessionWindow,
    Strategy,
)

SCOPE = "ab" * 32


def _bar(index, close):
    start = index * HOUR
    return Bar(SCOPE, start, start + HOUR, start + HOUR, index + 1,
               close, close + 1, close, close, 1)


def _bars(count, close=100):
    return tuple(_bar(index, close + (index % 3)) for index in range(count))


def test_prefix_decisions_ignore_future_prices_volume_and_revisions():
    session = SessionWindow(0, 140 * HOUR, 140 * HOUR)
    bars = _bars(120)
    features = DecisionFeatures(SCOPE, (session,))
    frames = tuple(features.push(bar) for bar in bars)
    assert frames[98].ready is False and frames[99].count == 100 and frames[99].ready
    changed = _bars(120)
    changed = changed[:110] + (_bar(110, 999),) + changed[111:]
    later = DecisionFeatures(SCOPE, (session,))
    later_tips = tuple(later.push(bar).tip for bar in changed)
    original = tuple(frame.tip for frame in frames)
    found = prefix_unchanged(original, later_tips)
    assert found["first_change"] == 110 and found["changed"] == 10
    restarted = DecisionFeatures(SCOPE, (session,), start_at=10 * HOUR)
    short = tuple(restarted.push(bar).tip for bar in bars[10:])
    assert prefix_unchanged(original[10:], short)["changed"] == len(short)
    volume = {"later": 5}
    assert path_digest(bars, volume, ({"revision": 1},))["decisions"] == path_digest(
        bars, {"later": 9}, ({"revision": 2},))["decisions"]
    strategy = Strategy(Rule.S2)
    position = Position(SCOPE, "cd" * 32, strategy.key, 1, frames[100].bar.end,
                        session.flatten_at, 50, 50)
    _held, reasons = hold_until_time_stop(strategy, frames[101:113], position)
    assert reasons[-1] == "time-stop" and len(reasons) == 12
    assert entry_allowed(decision_ms=999, cutoff_ms=1000, calendar_known=True)
    assert entry_allowed(decision_ms=1000, cutoff_ms=1000, calendar_known=True) is False
    assert entry_allowed(decision_ms=999, cutoff_ms=1000, calendar_known=False) is False
    assert exit_certificate(quote_after=None) == "unknown"


def test_calendar_ties_daylight_saving_and_reschedule():
    before = utc_ms(datetime(2026, 3, 8, 1, 30))
    after = utc_ms(datetime(2026, 3, 8, 3, 30))
    assert after - before == 60 * 60 * 1000
    first = utc_ms(datetime(2026, 11, 1, 1, 30), fold=0)
    second = utc_ms(datetime(2026, 11, 1, 1, 30), fold=1)
    assert first != second
    revisions = (
        {"revision": 1, "available_ms": 100, "release_ms": 500},
        {"revision": 2, "available_ms": 300, "release_ms": 900},
    )
    assert visible_revision(revisions, 200)["revision"] == 1
    assert visible_revision(revisions, 300)["revision"] == 2
    assert visible_revision(revisions, 50) is None
    event = {"blackout_start": 1000}
    assert (exposure_at(event, 999), exposure_at(event, 1000), exposure_at(event, 1001)) == (
        "before", "tie", "inside")
    assert exposure_at(None, 1000) is False
    holiday = regime_clocks("holiday", 0)
    assert holiday[1][0] - holiday[0][1] == 2 * HOUR
    early = regime_clocks("early_close", 0)
    assert early[0][1] - early[0][0] == HOUR // 2


def test_recovery_never_resends_and_capacity_stops_explicitly():
    for stage in ("submit", "partial", "cancel", "stop_replacement", "timeout", "final_fill",
                  "archive", "prepared_result"):
        found = recovery_requirement(stage, lost_reply=True)
        assert found["resend"] is False and found["qualified"] is False
    assert recovery_requirement("prepared_result", lost_reply=False)["action"] == "no-order-yet"
    assert recovery_requirement("submit", lost_reply=True)["action"] == "halt-unknown"
    forecast(attempts=1, cycles=1, bars=1, archive_bytes=1, terminal_bytes=1, claim_bytes=1)
    forecast(attempts=4096, cycles=128, bars=MAX_BARS, archive_bytes=ARTIFACT_BYTES,
             terminal_bytes=ARTIFACT_BYTES, claim_bytes=CLAIM_BYTES)
    with pytest.raises(ValueError, match="explicit capacity stop"):
        forecast(attempts=4097, cycles=1, bars=1, archive_bytes=1, terminal_bytes=1, claim_bytes=1)
    measured = record_measurement((
        {"validated": True, "count": 2, "read_s": 0, "decode_s": 0, "feature_s": 0,
         "registry_s": 0, "simulation_s": 0, "report_s": 0},))
    assert measured["optimizes"] is False and measured["qualified"] is False
