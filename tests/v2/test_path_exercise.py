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
    for lost in (True, False):
        prepared = recovery_requirement("prepared_result", lost_reply=lost)
        assert prepared["action"] == "verify-prepared-receipt" and not prepared["resend"]
    assert recovery_requirement("submit", lost_reply=True)["action"] == "halt-unknown"
    forecast(attempts=1, cycles=1, bars=1, archive_bytes=1, terminal_bytes=1, claim_bytes=1)
    forecast(attempts=4096, cycles=128, bars=MAX_BARS, archive_bytes=ARTIFACT_BYTES,
             terminal_bytes=ARTIFACT_BYTES - 1, claim_bytes=CLAIM_BYTES - 1)
    with pytest.raises(ValueError, match="explicit capacity stop"):
        forecast(attempts=4097, cycles=1, bars=1, archive_bytes=1, terminal_bytes=1, claim_bytes=1)
    measured = record_measurement((
        {"validated": True, "count": 2, "read_s": 0, "decode_s": 0, "feature_s": 0,
         "registry_s": 0, "simulation_s": 0, "report_s": 0},))
    assert measured["optimizes"] is False and measured["qualified"] is False


@pytest.mark.parametrize(("field", "maximum"), [
    ("attempts", 4096), ("cycles", 128), ("bars", MAX_BARS),
    ("archive_bytes", 2**20), ("terminal_bytes", 2**20 - 1), ("claim_bytes", 4095),
])
def test_forecast_byte_and_count_edges(field, maximum):
    values = dict(attempts=1, cycles=1, bars=1, archive_bytes=1, terminal_bytes=1, claim_bytes=1)
    for value in (maximum - 1, maximum):
        result = forecast(**(values | {field: value}))
        assert result["limits"][field] == maximum and not result["chunking"]
    with pytest.raises(ValueError, match="explicit capacity stop"):
        forecast(**(values | {field: maximum + 1}))


@pytest.mark.parametrize(("name", "exclusive"), [
    (None, 2**20), (".attempt.claim", 4096), (".attempt.prepared", 128),
])
def test_publication_never_creates_unreadable_evidence(tmp_path, name, exclusive):
    from grog.v2.trial_run import _publish, _read_local

    # JSON quotes and the final newline consume three bytes.
    tmp_path = tmp_path / "evidence"
    tmp_path.mkdir()
    with pytest.raises(ValueError, match="explicit capacity stop"):
        _publish(tmp_path, "x" * (exclusive - 3), name=name)
    assert not list(tmp_path.iterdir())
    digest = _publish(tmp_path, "x" * (exclusive - 4), name=name)
    assert len(_read_local(tmp_path / (name or digest), exclusive, "size")) == exclusive - 1


@pytest.mark.parametrize("change", [
    {"count": -1}, {"count": 0}, {"decode_s": float("inf")}, {"report_s": float("nan")},
    {"read_s": True}, {"feature_s": -1},
])
def test_invalid_capacity_sample_is_rejected(change):
    sample = dict(validated=True, count=1, read_s=0, decode_s=0, feature_s=0, registry_s=0,
                  simulation_s=0, report_s=0)
    with pytest.raises(ValueError):
        record_measurement((sample | change,))


@pytest.mark.parametrize(("local", "options"), [
    (datetime(2026, 3, 8, 2, 30), {}),
    (datetime(2026, 11, 1, 1, 30), {}),
    (datetime(2026, 11, 1, 1, 30), {"fold": True}),
    (datetime(2026, 11, 2, 12), {"fold": 1}),
    (datetime(2026, 11, 2, 12, microsecond=1), {}),
])
def test_calendar_rejects_invalid_local_time(local, options):
    with pytest.raises(ValueError):
        utc_ms(local, **options)


def test_calendar_rejects_conflicting_revisions():
    one = dict(revision=1, available_ms=10, release_ms=100)
    with pytest.raises(ValueError, match="revision"):
        visible_revision((one, dict(one, release_ms=200)), 20)


def test_scheduled_release_ties_and_causal_intents():
    from dataclasses import replace

    from grog.v2.path_exercise import ScheduledRelease, _frames, event_window
    from grog.v2.strategy import Action, decide, manage

    local = datetime(2026, 3, 9, 8, 30)
    release = utc_ms(local)
    first = ScheduledRelease("fixture", 1, release - 4 * HOUR, local, 600000, 300000, 120000)
    record = first.record()
    assert record["timezone"] == "America/New_York" and record["release_ms"] == release
    cutoff, end = record["flatten_at"], record["blackout_end"]
    assert cutoff == release - 720000
    for boundary, expected in (
        (first.available_ms, (False, True, True)),
        (cutoff, (True, False, False)),
        (record["blackout_start"], (False, False, False)),
        (release, (False, False, False)),
        (end, (False, True, True)),
    ):
        assert tuple(event_window((first,), boundary + i)["entries_allowed"]
                     for i in (-1, 0, 1)) == expected
    revised = replace(first, revision=2, available_ms=cutoff + 1, local=local.replace(hour=10))
    series = (first, revised)
    assert event_window(series, cutoff) == event_window((first,), cutoff)
    assert event_window(series, cutoff + 1)["entries_allowed"]
    old_tip = event_window(series, cutoff)["visible_tip"]
    assert event_window(series, cutoff + 1)["visible_tip"] != old_tip
    frames = _frames(SCOPE, cutoff - 100 * HOUR, (100,) * 99 + (130,))
    frame = frames[-1]
    strategy = Strategy(Rule.S2)

    def proposal(events):
        window = event_window(events, frame.bar.available)
        return decide(strategy, frame, occupied=False, short_allowed=True,
                      entries_allowed=window["entries_allowed"])

    assert proposal(()).reason == "entry-veto"
    assert proposal(series) == proposal((first,)) and proposal(series).action == Action.NONE
    assert proposal((replace(revised, available_ms=cutoff),)).action == Action.ENTER
    position = Position(SCOPE, "cd" * 32, strategy.key, 1, frame.bar.start,
                        event_window(series, cutoff)["flatten_at"], 90, 90)
    held, intent = manage(strategy, frame, position, adjustment_pending=False, exit_pending=False)
    assert intent.action == Action.EXIT and intent.reason == "scheduled-closeout"
    assert held.confirmed_stop == 90 and exit_certificate(quote_after=None) == "unknown"


def test_observed_serial_profile_uses_peak_rss_and_accumulating_retained_disk():
    from grog.v2.domain import _digest
    from grog.v2.path_exercise import profile_envelope

    runtime = dict(python="3.11", sqlite="fixture", system="Linux", machine="fixture",
                   source="a" * 64)
    one = dict(
        validated=True, isolated=True, count=100, input_bytes=1000, retained_bytes=3000,
        elapsed_ns=20, max_rss_kib=40, disk_samples=5, sampled_peak_allocated=5000,
        retained_allocated=3000, bars=100, cycles=1, reports=4, marks=8,
        archive_bytes=500, terminal_bytes=600, claim_bytes=300, calendar_rows=2,
        runtime=runtime, runtime_pin=_digest(runtime), input_digest="b" * 64,
        manifest="c" * 64, semantic="d" * 64, model="checked-h1-event-v1", scenario="BASE",
        disk_method="allocated-path-and-open-fd-v1",
        calls=dict(read=1, decode=100, feature=100, registry=1, simulation=1, report=1),
        read_s=0, decode_s=0, feature_s=0, registry_s=0, simulation_s=0, report_s=0,
        calendar_state_s=0, calendar_timer_s=0, calendar_state_calls=100, calendar_timer_calls=1,
    )
    two = dict(one, elapsed_ns=30, max_rss_kib=50, sampled_peak_allocated=6000,
               retained_allocated=4000, semantic="e" * 64)
    budget = dict(rss_bytes=51200, allocated_bytes=9000, elapsed_ns=50)
    found = profile_envelope((one, two), budget=budget)
    assert found["observed"] == budget and found["retained_allocated"] == 7000
    assert found["status"] == "observed_within_budget" and not found["exceeded"]
    assert len(found["samples"]) == 2 and len(set(found["samples"])) == 2
    assert found["observed_only"] and not found["roster_admitted"]
    assert not found["qualified"] and not found["chunking"]
    for key, value in budget.items():
        over = profile_envelope((one, two), budget=budget | {key: value - 1})
        assert over["status"] == "observed_over_budget" and over["exceeded"] == (key,)
        assert not over["roster_admitted"]
    for changed in ({"runtime_pin": "f" * 64}, {"elapsed_ns": True},
                    {"sampled_peak_allocated": 1}, {"semantic": "bad"},
                    {"claim_bytes": 4096}, {"isolated": False}, {"bars": 99},
                    {"reports": 4097}, {"calendar_rows": 8193}, {"calendar_state_calls": True},
                    {"calendar_timer_s": float("nan")}, {"runtime": runtime | {"python": "bad"}},
                    {"scenario": "unknown"}):
        with pytest.raises(ValueError):
            profile_envelope((one, two | changed), budget=budget)


def test_unqualified_controller_scale_has_an_explicit_boundary():
    from grog.v2.research import MAX_UNQUALIFIED_STUDY_CELLS, require_study_capacity

    assert MAX_UNQUALIFIED_STUDY_CELLS == 72
    for size in (1, 71, 72):
        require_study_capacity(size)
    for size in (73, 576, 624, 4096):
        with pytest.raises(ValueError, match="explicit capacity stop"):
            require_study_capacity(size)
    for size in (0, -1, True):
        with pytest.raises(ValueError):
            require_study_capacity(size)
