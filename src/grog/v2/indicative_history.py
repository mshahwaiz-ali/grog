"""I2b: sealed multi-segment indicative warm-up, separate from matching.

Read one original capture at a time; no source I/O, synthetic bars, persisted
indicator-state injection, provider continuity or order authority.
"""

import json
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path

from grog.v2.domain import _digest, _uint
from grog.v2.indicative_model import IndicativePlan, project_biquote
from grog.v2.market_ingress import MAX_DELIVERIES, _sha
from grog.v2.market_review import EVIDENCE, MAX_SAMPLE_BYTES
from grog.v2.paired_operator import _directory, _read_record, _record_stream
from grog.v2.risk import _require
from grog.v2.strategy import HOUR, SessionWindow
from grog.v2.stream_model import StreamModelPlan, project_stream

SCHEMA = "indicative-history-v1"
MAX_SEGMENTS = 256


@dataclass(frozen=True, slots=True)
class HistorySegment:
    directory: Path
    plan: IndicativePlan | StreamModelPlan
    model_sha256: str
    seal_sha256: str

    def __post_init__(self):
        object.__setattr__(self, "directory", _directory(self.directory))
        _require(type(self.plan) in (IndicativePlan, StreamModelPlan)
                 and self.model_sha256 == self.plan.key, "history model pin")
        _sha(self.seal_sha256)
        _require(self.seal_sha256 != "0" * 64, "history seal pin")

    def record(self):
        return [self.plan.capture_plan_sha256, self.model_sha256, self.seal_sha256]


@dataclass(frozen=True, slots=True)
class HistoryProof:
    """Verified captured prefix and adjacent active segment identity."""

    rows: int
    segments: int
    tip: str
    active_tip: str
    last_event_ms: int
    last_receipt_ms: int
    clock_mode: str


@dataclass(frozen=True, slots=True)
class _Loaded:
    series: object
    spec: dict
    first_mono: int
    last_mono: int
    min_offset: int
    max_offset: int


def _load(segment):
    if type(segment.plan) is StreamModelPlan:
        return project_stream(
            segment.directory, segment.plan, expected_model_sha256=segment.model_sha256,
            capture_seal_sha256=segment.seal_sha256,
        )
    series = project_biquote(
        segment.directory, segment.plan, expected_model_sha256=segment.model_sha256,
        capture_seal_sha256=segment.seal_sha256,
    )
    body, _ = _read_record(
        segment.directory / "capture-plan.json", segment.plan.capture_plan_sha256, 65536,
    )
    seal, _ = _read_record(
        segment.directory / "capture-seal.json", segment.seal_sha256, 65536,
    )
    with _record_stream(segment.directory / "raw.jsonl", MAX_SAMPLE_BYTES) as (_, raw):
        _require(sha256(raw).hexdigest() == seal["raw_sha256"], "history raw digest")
        first = last = low = high = None
        count = 0
        for i, line in enumerate(raw.splitlines(), 1):
            _, wall, mono, _ = json.loads(line)
            _require(i <= len(series.observations)
                     and wall == series.observations[i - 1].received_ms,
                     "history clock binding")
            if first is None:
                first = mono
            last = mono
            offset = wall - mono
            low = offset if low is None else min(low, offset)
            high = offset if high is None else max(high, offset)
            count = i
        _require(count == seal["rows"] == len(series.observations) and count > 0,
                 "history row coverage")
    return _Loaded(series, body["review"], first, last, low, high)


@dataclass(frozen=True, slots=True)
class WarmupHistory:
    """Pinned ordered prefix; rebuild features from original reference observations."""

    segments: tuple[HistorySegment, ...]
    sessions: tuple[SessionWindow, ...]
    start_at: int
    max_gap_ms: int
    max_age_ms: int
    max_clock_drift_ms: int

    def __post_init__(self):
        _require(type(self.segments) is tuple and 1 <= len(self.segments) <= MAX_SEGMENTS
                 and all(type(s) is HistorySegment for s in self.segments),
                 "bounded history segments")
        _require(type(self.sessions) is tuple and 1 <= len(self.sessions) <= MAX_DELIVERIES
                 and all(type(s) is SessionWindow for s in self.sessions),
                 "history session coverage")
        _require(all(a.end <= b.start for a, b in zip(
            self.sessions, self.sessions[1:], strict=False,
        )), "history session ordering")
        _uint("history start", self.start_at)
        _uint("history gap", self.max_gap_ms, 1)
        _uint("history age", self.max_age_ms, 1)
        _uint("history clock drift", self.max_clock_drift_ms)
        _require(any(s.start <= self.start_at and self.start_at + HOUR <= s.end
                     and (self.start_at - s.start) % HOUR == 0 for s in self.sessions),
                 "history start must cover a full scheduled bar")

    @property
    def key(self):
        return _digest([
            SCHEMA, [s.record() for s in self.segments], [asdict(s) for s in self.sessions],
            self.start_at, self.max_gap_ms, self.max_age_ms, self.max_clock_drift_ms,
        ])

    def fold(self, active: HistorySegment, consume=None) -> HistoryProof:
        """Verify the original segments and the cutover; emit history only.

        A consumer may rebuild an in-memory feature accumulator. If any later
        validation fails, discard it. Never publish an order or checkpoint
        from this callback. Known closed-session gaps are distinct from gaps
        inside a scheduled session. Clock consistency is not clock authority.
        """
        _require(type(active) is HistorySegment and (consume is None or callable(consume)),
                 "history active segment")
        segments = (*self.segments, active)
        _require(len({s.directory for s in segments}) == len(segments)
                 and len({s.seal_sha256 for s in segments}) == len(segments),
                 "repeated history segment")
        reference = active.plan.reference
        depth, step = active.plan.depth_steps, active.plan.quantity_step
        expected_start = self.start_at
        previous = previous_mono = previous_session = None
        clock_mode = evidence = spread = low = high = None
        rows = 0
        tip = self.key
        last_history = None
        for i, segment in enumerate(segments):
            _require(type(segment.plan) is type(active.plan)
                     and segment.plan.reference == reference
                     and segment.plan.depth_steps == depth
                     and segment.plan.quantity_step == step, "history source or model drift")
            loaded = _load(segment)
            series, spec = loaded.series, loaded.spec
            _require(all(spec["evidence"][name] is not None for name in EVIDENCE),
                     "history documentation required")
            _require(spec["max_gap_ms"] <= self.max_gap_ms
                     and spec["max_age_ms"] <= self.max_age_ms, "history quality bounds")
            if evidence is None:
                evidence, spread, clock_mode = (
                    spec["evidence"], spec["max_spread_ticks"], series.clock_mode,
                )
            _require(spec["evidence"] == evidence and spec["max_spread_ticks"] == spread
                     and series.clock_mode == clock_mode, "history evidence or clock domain drift")
            start, end = spec["start_ms"], spec["end_ms"]
            _require(start == expected_start, "history window discontinuity")
            session_index = next((j for j, s in enumerate(self.sessions)
                                  if s.start <= start < s.end and end <= s.end), None)
            _require(session_index is not None, "history segment crosses session boundary")
            session = self.sessions[session_index]
            if end < session.end:
                expected_start = end
            elif session_index + 1 < len(self.sessions):
                expected_start = self.sessions[session_index + 1].start
            else:
                expected_start = None
            _require(previous_mono is None or loaded.first_mono >= previous_mono,
                     "history monotonic clock regression")
            previous_mono = loaded.last_mono
            low = loaded.min_offset if low is None else min(low, loaded.min_offset)
            high = loaded.max_offset if high is None else max(high, loaded.max_offset)
            _require(high - low <= self.max_clock_drift_ms, "history clock divergence")
            for observation in series.observations:
                event, receipt = observation.source_event_ms, observation.received_ms
                _require(session.start <= event <= receipt < session.end,
                         "history event outside scheduled session")
                if previous is None:
                    _require(event == self.start_at, "history first bar boundary")
                else:
                    _require(event > previous.source_event_ms
                             and receipt >= previous.received_ms, "history observation regression")
                    if previous_session == session_index:
                        _require(receipt - previous.received_ms <= self.max_gap_ms
                                 and event - previous.source_event_ms <= self.max_gap_ms,
                                 "history observation gap")
                previous, previous_session = observation, session_index
                if i < len(self.segments):
                    rows += 1
                    _require(rows <= MAX_SEGMENTS * MAX_DELIVERIES, "history row capacity")
                    if consume is not None:
                        consume(rows, observation)
                    last_history = observation
            tip = _digest([tip, segment.record(), series.tip, start, end,
                           loaded.first_mono, loaded.last_mono, low, high])
        _require(last_history is not None, "empty warmup history")
        return HistoryProof(
            rows, len(self.segments), tip, series.tip, last_history.source_event_ms,
            last_history.received_ms, clock_mode,
        )
