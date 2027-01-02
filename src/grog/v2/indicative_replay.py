"""I2a: finite sealed indicative replay using the existing local paper authority.

No provider I/O, real-time scheduling, broker execution or research acceptance.
Model-local sequence, availability and fixed depth describe the model only.
Original REFERENCE observations are never admitted as execution quotes.
"""

from dataclasses import asdict, dataclass, field
from hashlib import sha256
from pathlib import Path

from grog.v2.cycle_history import MAX_CYCLES
from grog.v2.domain import (
    EventStamp,
    InstrumentGrid,
    InstrumentIdentity,
    QuoteEvent,
    SourceStream,
    StreamRole,
    _digest,
    _uint,
)
from grog.v2.event_calendar import EventCalendar
from grog.v2.indicative_history import HistoryProof, HistorySegment, WarmupHistory
from grog.v2.indicative_model import IndicativePlan, IndicativeSeries, project_biquote
from grog.v2.ledger import create_empty
from grog.v2.market_admission import HypotheticalEconomics, preview_first_entry
from grog.v2.market_cycle import LocalPaperResult, open_local_cycle
from grog.v2.market_decisions import MarketDecisions
from grog.v2.market_ingress import (
    MAX_DELIVERIES,
    MODEL_GRID_VERSION,
    MODEL_SOURCE_ID,
    DeliveryMode,
    Evidence,
    EvidenceClass,
    MarketJournal,
    MarketPolicy,
)
from grog.v2.market_supervisor import StepClock
from grog.v2.paired_operator import _bytes, _directory, _read_record, _sync_directory, _write_record
from grog.v2.risk import _require
from grog.v2.session import release_identity
from grog.v2.strategy import Action, SessionWindow, Strategy
from grog.v2.stream_model import StreamModelPlan, project_stream, stream_review

SCHEMA = "indicative-replay-v1"


@dataclass(frozen=True, slots=True)
class ModelFrame:
    quote: QuoteEvent
    raw: bytes
    mode: DeliveryMode

    @property
    def delivery(self):
        return self.quote.canonical_record(), self.raw, self.quote.payload_hash


@dataclass(frozen=True, slots=True)
class IndicativeReplay:
    """Regenerate one bounded modeled input from the original sealed capture."""

    capture_directory: Path
    plan: IndicativePlan | StreamModelPlan
    expected_model_sha256: str
    capture_seal_sha256: str
    first_current_sequence: int
    max_age_ms: int
    max_silence_ms: int
    history: WarmupHistory | None = None
    history_proof: HistoryProof | None = field(init=False)
    series: IndicativeSeries = field(init=False, repr=False)
    policy: MarketPolicy = field(init=False)
    frames: tuple[ModelFrame, ...] = field(init=False, repr=False)
    economics_sha256: str = field(init=False)
    calendar_sha256: str = field(init=False)

    def __post_init__(self):
        root = _directory(self.capture_directory)
        object.__setattr__(self, "capture_directory", root)
        series = self._original()
        if type(self.plan) is StreamModelPlan:
            review = stream_review(root, self.plan)
        else:
            body, _ = _read_record(
                root / "capture-plan.json", self.plan.capture_plan_sha256, 65536,
            )
            review = body["review"]
        evidence = review["evidence"]
        _uint("first modeled current sequence", self.first_current_sequence, 1)
        _uint("modeled maximum age", self.max_age_ms, 1)
        _uint("modeled maximum silence", self.max_silence_ms, 1)
        _require(
            self.first_current_sequence <= len(series.observations) < MAX_DELIVERIES
            and self.max_age_ms <= review["max_age_ms"]
            and self.max_silence_ms <= review["max_gap_ms"],
            "indicative replay bounds",
        )
        _require(evidence["calendar"] is not None and evidence["economics"] is not None,
                 "indicative calendar and economics records required")
        history_proof = self._verify_history()
        _require(history_proof is None or history_proof.active_tip == series.tip,
                 "indicative history active binding")
        object.__setattr__(self, "history_proof", history_proof)
        key = _digest([
            SCHEMA, series.tip, self.plan.key, self.capture_seal_sha256,
            self.first_current_sequence, self.max_age_ms, self.max_silence_ms,
            review["end_ms"],
            *([history_proof.tip] if history_proof is not None else []),
        ])
        stream = SourceStream(MODEL_SOURCE_ID, key, StreamRole.MODELED)
        grid = InstrumentGrid(
            InstrumentIdentity("SIM", "XAUUSD", key, "local-model", "replay"),
            MODEL_GRID_VERSION, "USD", self.plan.reference.price_tick,
            self.plan.quantity_step, review["end_ms"],
        )
        # The permission field retains the rights DOCUMENT pin, not a verdict.
        policy = MarketPolicy(
            stream, grid, Evidence(EvidenceClass.INDICATIVE_MODEL, key, evidence["rights"]),
            1, self.max_age_ms, self.max_silence_ms, len(series.observations) + 1,
        )
        frames = []
        for observation in series.observations:
            seq = observation.model_sequence
            raw = _bytes([SCHEMA, key, asdict(observation)])
            # Model availability is the retained local receipt, not a claim
            # about provider availability. Keep the source event time for age.
            quote = QuoteEvent(
                EventStamp(
                    stream, str(seq), observation.source_event_ms,
                    observation.received_ms, seq, sha256(raw).hexdigest(),
                    seq, observation.received_ms,
                ),
                grid, observation.bid_ticks, observation.ask_ticks,
                observation.hypothetical_bid_steps, observation.hypothetical_ask_steps,
            )
            mode = (DeliveryMode.CATCHUP if seq < self.first_current_sequence
                    else DeliveryMode.CURRENT)
            frames.append(ModelFrame(quote, raw, mode))
        object.__setattr__(self, "series", series)
        object.__setattr__(self, "policy", policy)
        object.__setattr__(self, "frames", tuple(frames))
        object.__setattr__(self, "economics_sha256", evidence["economics"])
        object.__setattr__(self, "calendar_sha256", evidence["calendar"])

    @property
    def key(self):
        return self.policy.stream.stream_id

    def _original(self):
        if type(self.plan) is StreamModelPlan:
            return project_stream(
                self.capture_directory, self.plan,
                expected_model_sha256=self.expected_model_sha256,
                capture_seal_sha256=self.capture_seal_sha256,
            ).series
        return project_biquote(
            self.capture_directory, self.plan,
            expected_model_sha256=self.expected_model_sha256,
            capture_seal_sha256=self.capture_seal_sha256,
        )

    def _active_segment(self):
        return HistorySegment(
            self.capture_directory, self.plan, self.expected_model_sha256,
            self.capture_seal_sha256,
        )

    def _verify_history(self, consume=None):
        if self.history is None:
            return None
        _require(type(self.history) is WarmupHistory, "indicative warmup history")
        return self.history.fold(self._active_segment(), consume=consume)

    def verify_origin(self):
        """Recheck retained original bytes at launch, arm and publication."""
        _require(self._original() == self.series, "indicative original capture changed")
        _require(self._verify_history() == self.history_proof, "indicative history changed")

    def warm_projection(self, projection):
        """Rebuild from original history, without a matching receipt or intent."""
        if self.history is None:
            return 0
        _require(not projection.started and projection.sessions == self.history.sessions
                 and projection.starts[0] == self.history.start_at, "indicative history calendar")

        def consume(sequence, observation):
            projection.push_ticks(
                observation.source_event_ms, observation.received_ms, sequence,
                observation.bid_ticks,
            )

        proof = self._verify_history(consume=consume)
        _require(proof == self.history_proof, "indicative history changed")
        return proof.rows

    def check_frame(self, quote, raw, mode):
        seq = quote.stamp.arrival_sequence
        _require(1 <= seq <= len(self.frames)
                 and self.frames[seq - 1] == ModelFrame(quote, raw, mode),
                 "unbound indicative model frame")


@dataclass(frozen=True, slots=True)
class IndicativeReplayOutcome:
    status: str
    reason: str
    consumed: int
    receipt_chain: str
    result: LocalPaperResult | None
    mode: str = "INDICATIVE_MODEL"
    qualified: bool = False
    external_entry_enabled: bool = False


def _run_body(model, economics, sessions, strategy, calendar, start_at, short_allowed,
              max_cycles):
    _require(type(model) is IndicativeReplay and type(economics) is HypotheticalEconomics
             and type(strategy) is Strategy and type(calendar) is EventCalendar
             and type(short_allowed) is bool, "indicative run configuration")
    _require(type(max_cycles) is int and 1 <= max_cycles <= MAX_CYCLES,
             "indicative cycle bound")
    model.verify_origin()
    policy = economics.policy
    contract = policy.book.contract
    _require(contract.grid == model.policy.grid and policy.book.run == model.key
             and economics.assumptions_sha256 == model.economics_sha256
             and policy.max_age <= model.max_age_ms
             and economics.friction.max_age_ms <= model.max_age_ms,
             "indicative economics identity or freshness")
    _require(type(sessions) is tuple and bool(sessions)
             and all(type(s) is SessionWindow for s in sessions)
             and tuple((s.start, s.end) for s in sessions)
             == tuple((s.start, s.end) for s in contract.sessions),
             "indicative session calendar")
    _uint("indicative feature start", start_at)
    if model.history is None:
        _require(model.frames[0].quote.stamp.event_time_ms == start_at
                 and any(s.start <= start_at < s.end for s in sessions),
                 "indicative feature start coverage")
    else:
        _require(model.history.sessions == sessions and model.history.start_at == start_at,
                 "indicative history calendar")
    body = dict(
        schema=SCHEMA, mode=EvidenceClass.INDICATIVE_MODEL.value,
        qualified=False, external_entry_enabled=False, replay=model.key,
        model_sha256=model.plan.key, capture_plan_sha256=model.plan.capture_plan_sha256,
        capture_seal_sha256=model.capture_seal_sha256, capture_clock=model.series.clock_mode,
        original_tip=model.series.tip, source=model.policy.record(),
        first_current_sequence=model.first_current_sequence, economics=economics.key,
        economics_sha256=model.economics_sha256, calendar_sha256=model.calendar_sha256,
        calendar=calendar.key, sessions=[asdict(s) for s in sessions],
        strategy=strategy.key, start_at=start_at, short_allowed=short_allowed,
        max_cycles=max_cycles, release=release_identity(),
    )
    if type(model.plan) is StreamModelPlan:
        body["sampling"] = "first-received-snapshot-per-source-second"
        body["source_format"] = "sealed-biquote-signalr"
    if model.history_proof is not None:
        body["history"] = asdict(model.history_proof)
        body["history_key"] = model.history.key
    return body


def preflight_replay(model, economics, sessions, strategy, calendar, *, start_at,
                     short_allowed=False, max_cycles=1):
    """Read-only plan pin; no account creation or approval."""
    body = _run_body(
        model, economics, sessions, strategy, calendar, start_at, short_allowed, max_cycles,
    )
    return dict(body, run_sha256=sha256(_bytes(body)).hexdigest())


def _flat(state):
    return not (state.pending or state.position or state.unknown or state.breach)


def _stop_requested(callback):
    if callback is None:
        return False
    requested = callback()
    _require(type(requested) is bool, "indicative stop callback")
    return requested


def _flat_reason(cycle, state, clock):
    if not _flat(state):
        return None
    if cycle._stop_requested:
        return "operator or risk veto; reconciled flat"
    if cycle.cycles >= cycle._max_cycles:
        return "cycle limit reached; reconciled flat"
    if clock.now_ms() >= cycle._session_end:
        return "session complete; reconciled flat"
    if not cycle._runtime.watchdog() or not cycle._source.journal.fresh(
        max_age_ms=cycle._age,
    ):
        # No retroactive entry on the next quote after a health lapse.
        return "observation freshness lost while flat"
    return None


def _drive_active(cycle, clock, frames, stop_requested):
    for frame in frames:
        # Sample a veto before advancing to another matching opportunity.
        # Closeout must be requested at the last processed logical time,
        # never as if an already observed later price had caused the request.
        if not cycle._stop_requested and _stop_requested(stop_requested):
            state = cycle.request_close()
            if cycle.fault is not None:
                return "CONTAINED", cycle.fault, None
            if _flat(state):
                return "COMPLETED", "operator stop; reconciled flat", cycle.finish()
        clock.advance_to(frame.quote.stamp.received_time_ms)
        state = cycle.tick()
        if cycle.fault is not None:
            return "CONTAINED", cycle.fault, None
        reason = _flat_reason(cycle, state, clock)
        if reason is not None:
            return "COMPLETED", reason, cycle.finish()
        state = cycle.observe(*frame.delivery)
        if cycle.fault is not None:
            return "CONTAINED", cycle.fault, None
        reason = _flat_reason(cycle, state, clock)
        if reason is not None:
            return "COMPLETED", reason, cycle.finish()
    state = cycle.request_close()
    if cycle.fault is None and _flat(state):
        return "COMPLETED", "flat at capture exhaustion", cycle.finish()
    return "CONTAINED", cycle.fault or "capture exhausted with unresolved exposure", None


def start_replay(
    path: Path, model, economics, sessions, strategy, calendar, *,
    start_at, expected_run_sha256, arm, announce, short_allowed=False, max_cycles=1,
    stop_requested=None,
):
    """One create-only replay of a bounded same-session cumulative account.

    Logical time advances only in the existing StepClock/scheduler. This is
    historical modeled replay, never live observations or a wall-clock service.
    No hidden restart, no quote fabrication at EOF, and no new financial engine.
    Exceptions retain all existing artifacts and the cycle's containment path.
    """
    _require(arm is True and callable(announce), "explicit indicative arm and pin announcer")
    _require(stop_requested is None or callable(stop_requested), "indicative stop callback")
    _require(not _stop_requested(stop_requested), "indicative replay stopped before arm")
    body = _run_body(
        model, economics, sessions, strategy, calendar, start_at, short_allowed, max_cycles,
    )
    _require(sha256(_bytes(body)).hexdigest() == expected_run_sha256, "indicative run pin")
    _require(isinstance(path, Path) and not path.exists() and not path.is_symlink(),
             "new indicative run directory required")
    parent = _directory(path.parent)
    path = parent / path.name
    originals = [model.capture_directory]
    if model.history is not None:
        originals.extend(s.directory for s in model.history.segments)
    _require(all(not path.is_relative_to(root) and not root.is_relative_to(path)
                 for root in originals), "separate original capture and replay directories")
    path.mkdir(mode=0o700)
    _sync_directory(parent)
    _write_record(path / "plan.json", _bytes(body))
    announce(dict(event="indicative-plan", mode=body["mode"],
                  run_sha256=expected_run_sha256, replay=model.key))
    clock = StepClock()
    journal = MarketJournal.create(
        path / "source.grogmarket", model.policy, clock, clock.elapsed_ms, model=model,
    )
    ledger = path / "account.grogledger"
    create_empty(ledger, economics.policy.book)
    runtime = MarketDecisions(
        journal, sessions, strategy, calendar, start_at=start_at, short_allowed=short_allowed,
    )
    status, reason, result = "IDLE", "no admitted entry in retained capture", None
    for i, frame in enumerate(model.frames):
        if _stop_requested(stop_requested):
            status, reason = "STOPPED", "operator stop before first entry"
            break
        clock.advance_to(frame.quote.stamp.received_time_ms)
        decision = runtime.observe(*frame.delivery, frame.mode)
        if decision.proposal is None or decision.proposal.action is not Action.ENTER:
            continue
        preview = preview_first_entry(runtime, economics, ledger)
        if not preview.quantity:
            continue
        announce(dict(event="before-indicative-arm", mode=body["mode"],
                      run_sha256=expected_run_sha256, preview_sha256=preview.evidence))
        if _stop_requested(stop_requested):
            status, reason = "STOPPED", "operator stop before first entry"
            break
        with open_local_cycle(
            runtime, economics, ledger, expected_preview=preview.evidence,
            arm=arm, max_cycles=max_cycles,
        ) as cycle:
            status, reason, result = _drive_active(
                cycle, clock, model.frames[i + 1:], stop_requested,
            )
        break
    model.verify_origin()
    tip = journal.verify()
    outcome = IndicativeReplayOutcome(status, reason, tip.sequence, tip.chain, result)
    report = asdict(outcome)
    if result is not None:
        report["result"]["proof"]["cash"] = str(result.proof.cash)
    _write_record(path / "outcome.json", _bytes(dict(
        schema=SCHEMA, run_sha256=expected_run_sha256, **report,
    )))
    return outcome
