"""Deterministic synthetic paths, calendars and capacity stops. No venue evidence."""

from math import isfinite

from grog.v2.cycle_history import MAX_CYCLES, MAX_REPORTS
from grog.v2.domain import _digest, _uint
from grog.v2.event_calendar import MAX_CALENDAR_ROWS
from grog.v2.event_calendar import (
    ScheduledRelease as ScheduledRelease,
)
from grog.v2.event_calendar import (
    event_window as event_window,
)
from grog.v2.event_calendar import (
    utc_ms as utc_ms,
)
from grog.v2.event_calendar import (
    visible_revision as visible_revision,
)
from grog.v2.research import ARTIFACT_BYTES, CLAIM_BYTES, MAX_ATTEMPTS
from grog.v2.risk import _require
from grog.v2.strategy import (
    HOUR,
    MAX_BARS,
    WARMUP,
    Action,
    Bar,
    DecisionFeatures,
    Position,
    Rule,
    SessionWindow,
    Strategy,
    decide,
    manage,
)

ARCHIVE_BUDGET = 2**20  # Conservative forecast cap, separate from the storage limit.
# A lost reply after a send is not permission to transmit the order again.
RECOVERY = {
    "submit": "halt-unknown",
    "partial": "halt-unknown",
    "cancel": "halt-unknown",
    "stop_replacement": "halt-keep-stop",
    "timeout": "halt-unknown",
    "final_fill": "compare-no-resend",
    "archive": "compare-no-resend",
    "prepared_result": "verify-prepared-receipt",
}


def recovery_requirement(stage, *, lost_reply):
    """Exact continuation is not invented. Unknown transmission never resends."""
    _require(stage in RECOVERY and type(lost_reply) is bool, "recovery boundary")
    action = RECOVERY[stage]
    return {"stage": stage, "action": action, "resend": False, "qualified": False}


def forecast(*, attempts, cycles, bars, archive_bytes, terminal_bytes, claim_bytes):
    """Stop above a limit. Chunking is not enabled and caps are not raised."""
    checks = (
        ("attempts", attempts, MAX_ATTEMPTS),
        ("cycles", cycles, MAX_CYCLES),
        ("bars", bars, MAX_BARS),
        ("archive_bytes", archive_bytes, ARCHIVE_BUDGET),
        ("terminal_bytes", terminal_bytes, ARTIFACT_BYTES - 1),
        ("claim_bytes", claim_bytes, CLAIM_BYTES - 1),
    )
    breached = []
    for name, value, limit in checks:
        _require(type(value) is int and value >= 0, "capacity input")
        if value > limit:
            breached.append(name)
    _require(not breached, "explicit capacity stop")
    return {"schema": "capacity-forecast-v1", "status": "within_limits", "chunking": False,
            "limits": {name: limit for name, _value, limit in checks}}


def window_capacity(values):
    """A replayable forward window needs a full, positive allocation."""
    keys = {"attempts", "cycles", "bars", "archive_bytes", "terminal_bytes", "claim_bytes"}
    _require(type(values) is dict and set(values) == keys, "missing capacity forecast")
    forecast(**values)
    _require(all(v > 0 for v in values.values()), "empty capacity forecast")
    return dict(values)


def record_measurement(samples):
    """Keep an engineering measurement. It does not skip validation or qualify a path."""
    _require(type(samples) is tuple and samples, "measurement")
    for sample in samples:
        _require(type(sample) is dict and sample.get("validated") is True
                 and type(sample.get("count")) is int and sample["count"] > 0, "measurement")
        for name in ("read_s", "decode_s", "feature_s", "registry_s", "simulation_s", "report_s"):
            duration = sample.get(name)
            _require((type(duration) is int or (type(duration) is float and isfinite(duration)))
                     and duration >= 0, name)
    return {"schema": "capacity-measurement-v1", "samples": len(samples), "optimizes": False,
            "qualified": False}


def profile_envelope(samples, *, budget):
    """Observed serial costs only; never extrapolate or authorize a larger roster.

    RSS is a per-process high water. Disk is sampled allocated blocks including
    retained evidence, not a proved upper bound. Stage timings overlap.
    """
    record_measurement(samples)
    keys = ("rss_bytes", "allocated_bytes", "elapsed_ns")
    _require(type(budget) is dict and set(budget) == set(keys), "resource budget")
    for key in keys:
        _uint(key, budget[key])
    runtime = samples[0].get("runtime_pin")
    rss = peak = retained = elapsed = 0
    pins = []
    for sample in samples:
        for key in ("runtime_pin", "input_digest", "manifest", "semantic"):
            pin = sample.get(key)
            _require(type(pin) is str and len(pin) == 64
                     and set(pin) <= set("0123456789abcdef"), "profile identity")
        _require(sample["runtime_pin"] == runtime, "mixed profile runtime")
        metadata = sample.get("runtime")
        _require(type(metadata) is dict
                 and set(metadata) == {"python", "sqlite", "system", "machine", "source"}
                 and all(type(v) is str and v for v in metadata.values())
                 and len(metadata["source"]) == 64
                 and set(metadata["source"]) <= set("0123456789abcdef")
                 and _digest(metadata) == runtime, "profile runtime identity")
        _require(sample.get("model") in ("checked-h1-v4", "checked-h1-event-v1",
                                        "checked-s1-repeat-event-v1", "checked-s1-repeat-v1")
                 and sample.get("scenario") in ("BASE", "ADVERSE", "SEVERE"),
                 "profile configuration")
        stages = ("read", "decode", "feature", "registry", "simulation", "report")
        calls = sample.get("calls")
        _require(type(calls) is dict and set(calls) == set(stages), "profile stage calls")
        for key in stages:
            _uint("stage calls", calls[key])
        for key in ("calendar_state", "calendar_timer"):
            _uint("calendar calls", sample.get(key + "_calls"))
            duration = sample.get(key + "_s")
            _require((type(duration) is int or (type(duration) is float and isfinite(duration)))
                     and duration >= 0, "calendar profile time")
        for key in ("count", "input_bytes", "elapsed_ns", "max_rss_kib", "disk_samples",
                    "sampled_peak_allocated", "retained_allocated", "retained_bytes",
                    "terminal_bytes", "claim_bytes"):
            _uint(key, sample.get(key), 1)
        for key in ("bars", "cycles", "reports", "archive_bytes", "marks", "calendar_rows"):
            _uint(key, sample.get(key))
        _require(sample["bars"] == calls["feature"] and sample["reports"] <= MAX_REPORTS
                 and sample["calendar_rows"] <= 2 * MAX_CALENDAR_ROWS,
                 "profile workload")
        _require(sample["retained_bytes"] >= sample["input_bytes"]
                 and sample["sampled_peak_allocated"] >= sample["retained_allocated"],
                 "profile storage")
        _require(type(sample.get("isolated")) is bool and sample["isolated"]
                 and sample.get("disk_method") == "allocated-path-and-open-fd-v1",
                 "profile method")
        forecast(attempts=1, cycles=sample["cycles"], bars=sample["bars"],
                 archive_bytes=sample["archive_bytes"], terminal_bytes=sample["terminal_bytes"],
                 claim_bytes=sample["claim_bytes"])
        rss = max(rss, sample["max_rss_kib"] * 1024)
        peak = max(peak, retained + sample["sampled_peak_allocated"])
        retained += sample["retained_allocated"]
        elapsed += sample["elapsed_ns"]
        pins.append(_digest([
            "observed-cell-v2", sample["runtime_pin"], sample["input_digest"],
            sample["manifest"], sample["semantic"], sample["model"], sample["scenario"],
            [sample[k] for k in ("count", "input_bytes", "bars", "calendar_rows", "cycles",
                                 "reports", "archive_bytes", "marks", "terminal_bytes",
                                 "claim_bytes", "elapsed_ns", "max_rss_kib", "retained_bytes",
                                 "sampled_peak_allocated", "retained_allocated", "disk_samples",
                                 "calendar_state_s", "calendar_state_calls", "calendar_timer_s",
                                 "calendar_timer_calls")],
            calls, [sample[name + "_s"] for name in stages],
        ]))
    observed = dict(rss_bytes=rss, allocated_bytes=peak, elapsed_ns=elapsed)
    exceeded = tuple(key for key in keys if observed[key] > budget[key])
    return {
        "schema": "observed-serial-profile-v2", "samples": tuple(pins),
        "runtime_pin": runtime, "observed": observed, "retained_allocated": retained,
        "budget": dict(budget), "exceeded": exceeded,
        "status": "observed_over_budget" if exceeded else "observed_within_budget",
        "observed_only": True, "roster_admitted": False, "chunking": False,
        "qualified": False,
    }


def decision_tips(bars, sessions, scope, *, start_at=None):
    """Hash each causal frame. Later bars cannot change an earlier tip."""
    features = DecisionFeatures(scope, sessions, start_at=start_at)
    tips = []
    ready_at = None
    for bar in bars:
        frame = features.push(bar)
        tips.append(frame.tip)
        if ready_at is None and frame.ready:
            ready_at = frame.count
    return {"tips": tuple(tips), "ready_at": ready_at, "warmup": WARMUP}


def prefix_unchanged(left, right):
    shared = min(len(left), len(right))
    changed = [index for index in range(shared) if left[index] != right[index]]
    return {"shared": shared, "first_change": changed[0] if changed else None,
            "changed": len(changed)}


def entry_allowed(*, decision_ms, cutoff_ms, calendar_known):
    """A missing calendar or a tie at the cutoff blocks new exposure."""
    _require(type(decision_ms) is int and type(cutoff_ms) is int, "timestamp")
    if calendar_known is not True:
        return False
    return decision_ms < cutoff_ms


def exit_certificate(*, quote_after):
    """No next executable quote stays unknown. It is not rewritten as flat."""
    if quote_after is None:
        return "unknown"
    _require(type(quote_after) is int, "quote")
    return "executable"


def exposure_at(event, decision_ms):
    """One millisecond on either side of a blackout, and an exact tie, stay distinct."""
    if event is None:
        return False
    _require(type(decision_ms) is int, "timestamp")
    if decision_ms < event["blackout_start"]:
        return "before"
    if decision_ms == event["blackout_start"]:
        return "tie"
    return "inside"


def regime_clocks(name, start):
    """Mechanical session shapes. They are not a signal and not a fill."""
    _require(type(start) is int and start >= 0, "regime")
    if name == "holiday":
        return ((start, start + HOUR), (start + 3 * HOUR, start + 4 * HOUR))
    if name == "early_close":
        return ((start, start + HOUR // 2),)
    if name == "stale":
        return ((start, start + HOUR, start + HOUR + 60_000),)
    if name in ("long", "short", "no_breakout", "equality", "reversal", "trend", "chop", "gap"):
        return tuple((start + index * HOUR, start + (index + 1) * HOUR) for index in range(4))
    raise ValueError("unknown regime")


def hold_until_time_stop(strategy, frames, position):
    """Use the strategy's own 12-bar rule. Do not confirm a stop here."""
    current = position
    reasons = []
    for frame in frames:
        current, intent = manage(strategy, frame, current, adjustment_pending=False,
                                 exit_pending=False)
        reasons.append(intent.reason)
        if intent.reason == "time-stop":
            break
    return current, tuple(reasons)


REGIMES = (
    "long", "short", "no_breakout", "equality", "reversal", "trend", "chop", "gap",
    "holiday", "early_close", "stale",
)


def _bar(scope, origin, index, close, *, high=None, low=None, available=None):
    start = origin + index * HOUR
    if high is None:
        high = close + 1
    if low is None:
        low = close - 1
    if available is None:
        available = start + HOUR
    return Bar(scope, start, start + HOUR, available, index + 1, close, high, low, close, 1)


def _session_frame(scope, clock, close):
    start, end = clock[0], clock[1]
    session = SessionWindow(start, end, end)
    return _frames(scope, start, (close,), sessions=(session,))[0]


def _frames(scope, origin, closes, *, sessions=None, stale=False):
    count = len(closes)
    end = origin + (count + 2) * HOUR
    if sessions is None:
        sessions = (SessionWindow(origin, end, end),)
    features = DecisionFeatures(scope, sessions)
    frames = []
    for index, close in enumerate(closes):
        available = None
        if stale and index == count - 1:
            available = origin + index * HOUR + 3 * HOUR
        frames.append(features.push(_bar(scope, origin, index, close, available=available)))
    return tuple(frames)


def _decision(strategy, frame, *, short_allowed):
    return decide(strategy, frame, occupied=False, short_allowed=short_allowed,
                  entries_allowed=True)


def _round_trip(strategy, entry, later, *, short_allowed):
    """Prices stay on the bar's bid and ask. The proposal is not cash and not a dispatch."""
    intent = _decision(strategy, entry, short_allowed=short_allowed)
    _require(intent.action is Action.ENTER, "regime entry")
    side = intent.side
    stop = entry.bar.close - 10 if side > 0 else entry.bar.close + 10
    position = Position(
        entry.bar.scope, "cd" * 32, strategy.key, side, entry.bar.end, entry.bar.end + 40 * HOUR,
        stop, stop)
    current = position
    exit_intent = None
    for frame in later:
        current, exit_intent = manage(
            strategy, frame, current, adjustment_pending=False, exit_pending=False)
        if exit_intent.action is Action.EXIT:
            return intent, (exit_intent, _exit_bar(later, exit_intent))
    raise ValueError("regime exit")


def _exit_bar(later, exit_intent):
    for frame in later:
        if frame.bar.seq == exit_intent.seq:
            return frame.bar
    raise ValueError("regime exit")


def regime_decisions(scope):
    """Every declared regime keeps a slot. None of these rows is a fill or a cash balance."""
    _require(type(scope) is str and len(scope) == 64, "regime scope")
    strategy = Strategy(Rule.S2)
    origin_step = 300 * HOUR
    rows = []
    for index, name in enumerate(REGIMES):
        origin = index * origin_step
        rows.append(_regime(strategy, scope, name, origin))
    _require(tuple(row["regime"] for row in rows) == REGIMES, "dropped regime")
    return tuple(rows)


def _regime(strategy, scope, name, origin):
    flat = (100,) * 99
    row = {"regime": name, "qualified": False, "dispatch": False, "cash": None, "rewarm": False,
           "eligible": True}
    if name == "early_close":
        clocks = regime_clocks(name, origin)
        session = SessionWindow(clocks[0][0], clocks[0][1], clocks[0][1])
        try:
            _frames(scope, clocks[0][0], (100,), sessions=(session,))
        except ValueError as exc:
            _require(str(exc) == "unexpected bar, scope, watermark or epoch limit", "early close")
        else:
            raise ValueError("early close accepted a full bar")
        row.update(action="NONE", side=0, reason="no eligible bar", bid=None, ask=None, fills=())
        return row
    if name == "holiday":
        clocks = regime_clocks(name, origin)
        _require(clocks[1][0] - clocks[0][1] == 2 * HOUR, "holiday gap")
        first = _session_frame(scope, clocks[0], 100)
        second = _session_frame(scope, clocks[1], 140)
        _require(first.count == second.count == 1 and first.bar.close != second.bar.close,
                 "holiday rewarm")
        row.update(action="NONE", side=0, reason="warmup-or-zero-atr", bid=None, ask=None,
                   fills=(), rewarm=True, eligible=False)
        return row
    if name == "gap":
        first = _frames(scope, origin, (100, 101, 102))
        second_origin = origin + 10 * HOUR
        second = _frames(scope, second_origin, (180, 181, 182))
        _require(second[0].count == 1 and first[-1].bar.close != second[0].bar.close, "gap")
        row.update(action="NONE", side=0, reason="warmup-or-zero-atr", bid=None, ask=None,
                   fills=(), rewarm=True, eligible=False,
                   ignored_jump=(first[-1].bar.close, second[0].bar.close))
        return row
    if name == "stale":
        frames = _frames(scope, origin, flat + (130,), stale=True)
        intent = _decision(strategy, frames[-1], short_allowed=False)
        _require(intent.reason == "expired", "stale decision")
        row.update(action="NONE", side=0, reason=intent.reason, bid=frames[-1].bar.close,
                   ask=frames[-1].bar.close + 1, fills=())
        return row
    if name == "no_breakout":
        frames = _frames(scope, origin, flat + (100,))
        intent = _decision(strategy, frames[-1], short_allowed=False)
    elif name == "equality":
        frames = _frames(scope, origin, flat + (101,))
        intent = _decision(strategy, frames[-1], short_allowed=False)
        prior = max(frame.bar.high for frame in frames[-21:-1])
        _require(frames[-1].bar.close == prior and intent.action is Action.NONE, "equality")
    elif name == "chop":
        closes = tuple(100 + (index % 2) for index in range(100))
        frames = _frames(scope, origin, closes)
        intent = _decision(strategy, frames[-1], short_allowed=False)
    elif name == "long":
        frames = _frames(scope, origin, flat + (130,) + (150,) * 12)
        intent, held = _round_trip(strategy, frames[99], frames[100:], short_allowed=False)
        _require(intent.side == 1 and held[0].reason == "time-stop", "long path")
        return _filled(row, intent, frames[99].bar, held[1], held[0].reason)
    elif name == "trend":
        rise = tuple(102 + index for index in range(20))
        frames = _frames(scope, origin, flat + rise)
        intent, held = _round_trip(strategy, frames[99], frames[100:], short_allowed=False)
        _require(intent.side == 1 and held[0].reason == "time-stop", "trend path")
        return _filled(row, intent, frames[99].bar, held[1], held[0].reason)
    elif name == "reversal":
        frames = _frames(scope, origin, flat + (130, 80))
        intent, held = _round_trip(strategy, frames[99], frames[100:], short_allowed=False)
        _require(held[0].reason == "opposite-signal", "reversal")
        return _filled(row, intent, frames[99].bar, held[1], held[0].reason)
    elif name == "short":
        frames = _frames(scope, origin, flat + (70,) + (50,) * 12)
        intent, held = _round_trip(strategy, frames[99], frames[100:], short_allowed=True)
        _require(intent.side == -1 and held[0].reason == "time-stop", "short path")
        return _filled(row, intent, frames[99].bar, held[1], held[0].reason)
    else:
        raise ValueError("unknown regime")
    _require(intent.action is Action.NONE, name)
    bar = frames[-1].bar
    row.update(action="NONE", side=0, reason=intent.reason, bid=bar.close, ask=bar.close + 1,
               fills=())
    return row


def _filled(row, intent, entry, exit_bar, exit_reason):
    if intent.side > 0:
        fills = ((1, entry.close + 1), (-1, exit_bar.close))
    else:
        fills = ((-1, entry.close), (1, exit_bar.close + 1))
    _require(all(price in (entry.close, entry.close + 1, exit_bar.close, exit_bar.close + 1)
                 for _side, price in fills), "midpoint fill")
    row.update(action="ENTER", side=intent.side, reason=intent.reason, bid=entry.close,
               ask=entry.close + 1, fills=fills, exit_reason=exit_reason)
    return row


def path_digest(bars, volume, revisions):
    """Volume and later revisions are recorded, then excluded from the decision hash."""
    tips = tuple(bar.tip if hasattr(bar, "tip") else _digest(["bar", bar.start, bar.close])
                 for bar in bars)
    return {"decisions": _digest(["causal-bars-v1", tips]),
            "ignored": _digest(["ignored-v1", volume, revisions])}
