"""Deterministic synthetic paths, calendars and capacity stops. No venue evidence."""

from datetime import datetime
from zoneinfo import ZoneInfo

from grog.v2.cycle_history import MAX_CYCLES
from grog.v2.domain import _digest
from grog.v2.research import MAX_ATTEMPTS
from grog.v2.risk import _require
from grog.v2.strategy import (
    HOUR,
    MAX_BARS,
    WARMUP,
    DecisionFeatures,
    manage,
)

ARTIFACT_BYTES = 2**20
CLAIM_BYTES = 4096
NY = ZoneInfo("America/New_York")
# A lost reply after a send is not permission to transmit the order again.
RECOVERY = {
    "submit": "halt-unknown",
    "partial": "halt-unknown",
    "cancel": "halt-unknown",
    "stop_replacement": "halt-keep-stop",
    "timeout": "halt-unknown",
    "final_fill": "compare-no-resend",
    "archive": "compare-no-resend",
    "prepared_result": "no-order-yet",
}


def recovery_requirement(stage, *, lost_reply):
    """Exact continuation is not invented. Unknown transmission never resends."""
    _require(stage in RECOVERY and type(lost_reply) is bool, "recovery boundary")
    action = RECOVERY[stage]
    if stage == "prepared_result" and lost_reply:
        action = "halt-unknown"
    return {"stage": stage, "action": action, "resend": False, "qualified": False}


def forecast(*, attempts, cycles, bars, archive_bytes, terminal_bytes, claim_bytes):
    """Stop above a limit. Chunking is not enabled and caps are not raised."""
    checks = (
        ("attempts", attempts, MAX_ATTEMPTS),
        ("cycles", cycles, MAX_CYCLES),
        ("bars", bars, MAX_BARS),
        ("archive_bytes", archive_bytes, ARTIFACT_BYTES),
        ("terminal_bytes", terminal_bytes, ARTIFACT_BYTES),
        ("claim_bytes", claim_bytes, CLAIM_BYTES),
    )
    breached = []
    for name, value, limit in checks:
        _require(type(value) is int and value >= 0, "capacity input")
        if value > limit:
            breached.append(name)
    _require(not breached, "explicit capacity stop")
    return {"schema": "capacity-forecast-v1", "status": "within_limits", "chunking": False,
            "limits": {name: limit for name, _value, limit in checks}}


def record_measurement(samples):
    """Keep an engineering measurement. It does not skip validation or qualify a path."""
    _require(type(samples) is tuple and samples, "measurement")
    for sample in samples:
        _require(sample.get("validated") is True and type(sample.get("count")) is int,
                 "measurement")
        for name in ("read_s", "decode_s", "feature_s", "registry_s", "simulation_s", "report_s"):
            _require(type(sample.get(name)) in (int, float) and sample[name] >= 0, name)
    return {"schema": "capacity-measurement-v1", "samples": len(samples), "optimizes": False,
            "qualified": False}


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


def utc_ms(local, *, fold=0):
    """Explicit New York local time, including the repeated fall-back hour."""
    _require(type(local) is datetime and local.tzinfo is None, "local time")
    _require(fold in (0, 1), "fold")
    aware = local.replace(tzinfo=NY, fold=fold)
    return int(aware.timestamp() * 1000)


def visible_revision(revisions, decision_ms):
    """The latest release whose availability is at or before the decision."""
    _require(type(revisions) is tuple and type(decision_ms) is int, "revision")
    known = [item for item in revisions if item["available_ms"] <= decision_ms]
    if not known:
        return None
    return max(known, key=lambda item: (item["available_ms"], item["revision"]))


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


def path_digest(bars, volume, revisions):
    """Volume and later revisions are recorded, then excluded from the decision hash."""
    tips = tuple(bar.tip if hasattr(bar, "tip") else _digest(["bar", bar.start, bar.close])
                 for bar in bars)
    return {"decisions": _digest(["causal-bars-v1", tips]),
            "ignored": _digest(["ignored-v1", volume, revisions])}
