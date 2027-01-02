"""I2a fixture-only regression: modeled custody, risk/OMS and publication."""

import json
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256

import pytest

from grog.v2.accounting import Book
from grog.v2.boundary import Contract, Manifest, Session
from grog.v2.cycle_history import MAX_CYCLES, read_history
from grog.v2.domain import StreamRole, _digest
from grog.v2.evaluation import Friction, Stress
from grog.v2.event_calendar import CalendarCoverage, EventCalendar
from grog.v2.indicative_history import HistorySegment, WarmupHistory
from grog.v2.indicative_model import BiquoteReference, IndicativePlan, capture_biquote
from grog.v2.indicative_replay import IndicativeReplay, preflight_replay, start_replay
from grog.v2.ledger import read
from grog.v2.market_admission import HypotheticalEconomics
from grog.v2.market_binding import LocalMarketSource
from grog.v2.market_capture import PLAN_SCHEMA
from grog.v2.market_ingress import DeliveryMode, EvidenceClass, MarketJournal
from grog.v2.market_operations import inspect_local, recover_local_publication
from grog.v2.market_review import EVIDENCE, SCHEMA
from grog.v2.market_supervisor import StepClock
from grog.v2.paired_operator import _bytes
from grog.v2.risk import Gate, Policy
from grog.v2.strategy import HOUR, Rule, SessionWindow, Strategy

BASE = 1798800000000
REF = BiquoteReference("fixture.example", "replay-test", Decimal(".1"))


def _raw(at, bid):
    return json.dumps(dict(
        symbol="XAUUSD", source=REF.upstream,
        timestamp=datetime.fromtimestamp(at // 1000, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        bid=bid / 10, ask=(bid + 1) / 10, marketState="open",
        stale=False, quoteAgeSeconds=0,
    )).encode()


def capture_segment(tmp_path, label, points, start, end, clock, *, age=10000):
    plan_dir = tmp_path / (label + "-plan")
    plan_dir.mkdir()
    pins = {}
    for name in EVIDENCE:
        data = f"TEST ONLY: {name}".encode()
        (plan_dir / (name + ".evidence")).write_bytes(data)
        pins[name] = sha256(data).hexdigest()
    body = dict(
        schema=PLAN_SCHEMA, clock_mode="INJECTED", max_rows=len(points), max_clock_drift_ms=1,
        review=dict(
            schema=SCHEMA, source_sha256=_digest(REF.stream.record()),
            grid_sha256=REF.grid.fingerprint, role="REFERENCE", first_source_sequence=0,
            start_ms=start, end_ms=end, min_rows=len(points), max_gap_ms=HOUR + 1,
            max_age_ms=age, max_spread_ticks=10, evidence=pins,
        ),
    )
    raw = _bytes(body)
    (plan_dir / "capture-plan.json").write_bytes(raw)
    plan = IndicativePlan(REF, sha256(raw).hexdigest(), 2, Decimal(1))

    def frames():
        for at, price in points:
            clock.advance_to(at + 1)
            yield _raw(at, price)

    capture = tmp_path / label
    seal = capture_biquote(
        plan_dir, capture, expected_sha256=plan.capture_plan_sha256,
        reference=REF, frames=frames(), clock=clock, monotonic_ms=clock.elapsed_ms,
    )
    return HistorySegment(capture, plan, plan.key, seal["seal_sha256"])


def setup(tmp_path, scenario="stop", *, segmented=False):
    series = scenario == "series"
    # Sparse synthetic series fixture only: no real quote may be assumed fresh for an hour.
    age = HOUR + 1 if series else 10000
    health = age if series else 8000
    end = BASE + (102 if series else 101) * HOUR
    points = [
        (BASE + i * HOUR, 100 if scenario == "idle" else 110 if i >= 99 else 100 + i % 2)
        for i in range(101)
    ]
    if scenario != "idle" or segmented:
        points.append((BASE + 100 * HOUR + 2000, 110 if scenario != "idle" else 100))
    if scenario in ("stop", "series"):
        points.append((BASE + 100 * HOUR + 4000, 100))
    if series:
        points.extend((
            (BASE + 100 * HOUR + 8000, 130),
            (BASE + 101 * HOUR, 130),
            (BASE + 101 * HOUR + 2000, 130),
            (BASE + 101 * HOUR + 4000, 90),
        ))
    sessions = (SessionWindow(BASE, end, end),)
    clock = StepClock()
    history = None
    if segmented:
        split, cutover = BASE + 50 * HOUR, BASE + 100 * HOUR
        segments = (
            capture_segment(tmp_path, "history-1", points[:50], BASE, split, clock, age=age),
            capture_segment(tmp_path, "history-2", points[50:100], split, cutover, clock, age=age),
        )
        history = WarmupHistory(segments, sessions, BASE, HOUR + 1, age, 1)
        segment = capture_segment(
            tmp_path, "capture", points[100:], cutover, end, clock, age=age,
        )
        first_current = 1
    else:
        segment = capture_segment(tmp_path, "capture", points, BASE, end, clock, age=age)
        first_current = 101
    model = IndicativeReplay(
        segment.directory, segment.plan, segment.model_sha256, segment.seal_sha256,
        first_current, age, health, history=history,
    )
    contract = Contract(
        model.policy.grid, "LOCAL-INDICATIVE-TEST", "USD", "USD", Decimal(1),
        1, 10, 1, 10000, BASE, end, BASE,
        "aggregate-half-up-v1", "zero-v1", "fixed-v1", "variation-v1",
        "fixture", "bracket", "fixture", (Session(BASE, end),),
    )
    book = Book(contract, model.key, Decimal(100000), Decimal(".01"), Decimal(25), 10)
    economics = HypotheticalEconomics(
        Policy(book, health, 10, 400, 0, 10),
        Friction(Stress.BASE, 250, health, 0, 1, 1), model.economics_sha256,
    )
    calendar = EventCalendar((CalendarCoverage(BASE, end, 0),), ())
    return model, economics, sessions, Strategy(Rule.S2), calendar


def run(tmp_path, scenario="stop", *, segmented=False, max_cycles=1):
    args = setup(tmp_path, scenario, segmented=segmented)
    plan = preflight_replay(*args, start_at=BASE, max_cycles=max_cycles)
    announced = []
    path = tmp_path / "run"
    outcome = start_replay(
        path, *args, start_at=BASE, expected_run_sha256=plan["run_sha256"],
        arm=True, announce=announced.append, max_cycles=max_cycles,
    )
    return path, args, outcome, announced


def status(path, args):
    model, economics, *_ = args
    clock = StepClock()
    journal = MarketJournal(
        path / "source.grogmarket", model.policy, clock, clock.elapsed_ms, model=model,
    )
    return LocalMarketSource(journal, economics), path / "account.grogledger"


def test_modeled_quotes_cannot_be_research_or_local_test(tmp_path):
    model, economics, *_ = setup(tmp_path)
    first = model.frames[0]
    assert first.quote.stamp.stream.role is StreamRole.MODELED
    assert first.quote.stamp.source_sequence == 1
    assert first.quote.stamp.source_available_ms == first.quote.stamp.received_time_ms
    assert first.mode is DeliveryMode.CATCHUP
    assert model.frames[100].mode is DeliveryMode.CURRENT
    assert model.plan.reference.stream.role is StreamRole.REFERENCE
    with pytest.raises(ValueError, match="synthetic only"):
        Manifest(model.policy.stream, economics.policy.book.contract, "test", 10000, "a" * 64)
    with pytest.raises(ValueError, match="model namespace"):
        replace(
            model.policy, evidence=replace(model.policy.evidence, kind=EvidenceClass.LOCAL_TEST),
        )


def test_journal_requires_exact_original_frames_and_modes(tmp_path):
    model, *_ = setup(tmp_path)
    path = tmp_path / "test.grogmarket"
    clock = StepClock()
    with pytest.raises(ValueError, match="original indicative model"):
        MarketJournal.create(path, model.policy, clock, clock.elapsed_ms)
    assert not path.exists()
    journal = MarketJournal.create(
        path, model.policy, clock, clock.elapsed_ms, model=model,
    )
    first = model.frames[0]
    clock.advance_to(first.quote.stamp.received_time_ms)
    with pytest.raises(ValueError, match="unbound indicative"):
        journal.append(*first.delivery, DeliveryMode.CURRENT)
    q = replace(first.quote, ask_ticks=first.quote.ask_ticks + 1)
    with pytest.raises(ValueError, match="unbound indicative"):
        journal.append(q.canonical_record(), first.raw, q.payload_hash, first.mode)
    assert journal.verify().sequence == 0
    receipt = journal.append(*first.delivery, first.mode)
    assert receipt.status == "historical"
    assert journal.verify().sequence == 1
    with pytest.raises(ValueError, match="original indicative model"):
        MarketJournal(path, model.policy, clock, clock.elapsed_ms)


def test_reconciled_indicative_stop_and_recovery(tmp_path):
    path, args, outcome, announced = run(tmp_path)
    assert outcome.status == "COMPLETED"
    assert outcome.mode == "INDICATIVE_MODEL" and not outcome.qualified
    assert not outcome.external_entry_enabled and outcome.consumed == 103
    assert outcome.result is not None and outcome.result.mode == outcome.mode
    assert outcome.result.proof.cash == Fraction(499949, 5)
    assert [x["event"] for x in announced] == ["indicative-plan", "before-indicative-arm"]
    source, ledger = status(path, args)
    observed = inspect_local(source, ledger)
    assert observed.mode == outcome.mode and observed.publication == "COMPLETED"
    assert observed.position == observed.pending == observed.reserved == 0
    before = ledger.read_bytes()
    recovered = recover_local_publication(source, ledger)
    assert recovered.mode == outcome.mode and recovered.proof == outcome.result.proof
    assert ledger.read_bytes() == before


def test_open_capture_exhaustion_contains_without_fabricated_exit(tmp_path):
    path, args, outcome, _ = run(tmp_path, "open")
    assert outcome.status == "CONTAINED" and outcome.result is None
    assert outcome.consumed == 102
    source, ledger = status(path, args)
    observed = inspect_local(source, ledger)
    assert observed.mode == outcome.mode and observed.halted
    assert observed.position == observed.protected == 2
    assert observed.reserved > 0 and observed.publication == "RECONCILIATION_REQUIRED"
    assert not read(ledger, source.economics.policy.book).rows


def test_idle_replay_never_creates_risk_claim(tmp_path):
    path, args, outcome, announced = run(tmp_path, "idle")
    assert outcome.status == "IDLE" and outcome.result is None and outcome.consumed == 101
    assert len(announced) == 1 and not (path / "account.grogrisk").exists()
    assert not read(path / "account.grogledger", args[1].policy.book).rows


def test_run_pin_arm_and_original_custody_are_mandatory(tmp_path):
    args = setup(tmp_path)
    plan = preflight_replay(*args, start_at=BASE)
    path = tmp_path / "run"
    kwargs = dict(start_at=BASE, expected_run_sha256=plan["run_sha256"],
                  arm=True, announce=lambda row: None)
    with pytest.raises(ValueError, match="explicit indicative arm"):
        start_replay(path, *args, **dict(kwargs, arm=False))
    with pytest.raises(ValueError, match="indicative run pin"):
        start_replay(path, *args, **dict(kwargs, expected_run_sha256="a" * 64))
    with pytest.raises(ValueError, match="indicative economics"):
        preflight_replay(args[0], replace(args[1], assumptions_sha256="a" * 64),
                         *args[2:], start_at=BASE)
    sample = args[0].capture_directory / "sample.jsonl"
    sample.write_bytes(sample.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="sample digest"):
        start_replay(path, *args, **kwargs)
    assert not path.exists()

def test_segmented_history_executes_without_matching_warmup(tmp_path):
    path, args, outcome, _ = run(tmp_path, segmented=True)
    model = args[0]
    assert model.history_proof.rows == 100 and model.history_proof.segments == 2
    assert outcome.status == "COMPLETED" and outcome.consumed == 3
    assert outcome.result is not None and outcome.result.proof.cash == Fraction(499949, 5)
    source, ledger = status(path, args)
    observed = inspect_local(source, ledger)
    assert observed.publication == "COMPLETED" and observed.position == 0
    assert source.journal.verify().sequence == 3
    assert source.journal.policy.max_deliveries == 4
    plan = preflight_replay(*args, start_at=BASE)
    assert plan["history"]["rows"] == 100 and plan["history_key"] == model.history.key


def test_segmented_history_refuses_missing_reordered_or_changed_prefix(tmp_path):
    model, *_ = setup(tmp_path, segmented=True)
    history = model.history
    with pytest.raises(ValueError, match="history window discontinuity"):
        replace(model, history=replace(history, segments=history.segments[1:]))
    with pytest.raises(ValueError, match="history window discontinuity"):
        replace(model, history=replace(history, segments=history.segments[::-1]))
    with pytest.raises(ValueError, match="repeated history segment"):
        replace(model, history=replace(history, segments=(history.segments[0],) * 2))
    sample = history.segments[0].directory / "sample.jsonl"
    sample.write_bytes(sample.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="sample digest"):
        model.verify_origin()


def test_history_allows_only_declared_closed_session_gap(tmp_path):
    clock = StepClock()
    first_end = BASE + 2 * HOUR
    second_start, end = BASE + 3 * HOUR, BASE + 5 * HOUR
    first = capture_segment(
        tmp_path, "first", [(BASE, 100), (BASE + HOUR, 101)],
        BASE, first_end, clock,
    )
    active = capture_segment(
        tmp_path, "active", [(second_start, 102), (second_start + HOUR, 103)],
        second_start, end, clock,
    )
    sessions = (SessionWindow(BASE, first_end, first_end),
                SessionWindow(second_start, end, end))
    history = WarmupHistory((first,), sessions, BASE, HOUR + 1, 10000, 1)
    seen = []
    proof = history.fold(active, consume=lambda seq, row: seen.append((seq, row.bid_ticks)))
    assert seen == [(1, 100), (2, 101)] and proof.rows == 2
    assert proof.last_event_ms == BASE + HOUR
    with pytest.raises(ValueError, match="history window discontinuity"):
        replace(history, sessions=(SessionWindow(BASE, end, end),)).fold(active)


def test_history_rejects_cross_segment_observation_gap(tmp_path):
    clock = StepClock()
    boundary, end = BASE + 2 * HOUR, BASE + 5 * HOUR
    first = capture_segment(
        tmp_path, "first", [(BASE, 100), (BASE + HOUR, 101)],
        BASE, boundary, clock,
    )
    active = capture_segment(
        tmp_path, "active", [(BASE + 3 * HOUR, 102), (BASE + 4 * HOUR, 103)],
        boundary, end, clock,
    )
    history = WarmupHistory(
        (first,), (SessionWindow(BASE, end, end),), BASE, HOUR + 1, 10000, 1,
    )
    with pytest.raises(ValueError, match="history observation gap"):
        history.fold(active)


def test_history_rejects_monotonic_domain_reset(tmp_path):
    boundary, end = BASE + 2 * HOUR, BASE + 4 * HOUR
    first = capture_segment(
        tmp_path, "first", [(BASE, 100), (BASE + HOUR, 101)],
        BASE, boundary, StepClock(),
    )
    active = capture_segment(
        tmp_path, "active", [(boundary, 102), (boundary + HOUR, 103)],
        boundary, end, StepClock(BASE),
    )
    history = WarmupHistory(
        (first,), (SessionWindow(BASE, end, end),), BASE, HOUR + 1, 10000, 1,
    )
    with pytest.raises(ValueError, match="history (monotonic clock regression|clock divergence)"):
        history.fold(active)


def test_cumulative_indicative_cycles_preserve_cash_and_archive(tmp_path):
    path, args, outcome, announced = run(
        tmp_path, "series", segmented=True, max_cycles=2,
    )
    assert outcome.status == "COMPLETED" and outcome.consumed == 7
    result = outcome.result
    assert result is not None and result.cycles == 2 and result.archive_tip is not None
    assert result.mode == "INDICATIVE_MODEL" and not result.qualified
    assert result.proof.cash == Fraction(499868, 5)
    source, ledger = status(path, args)
    gate = Gate(ledger.with_suffix(".grogrisk"), args[1].policy)
    archive = read_history(gate, expected_tip=result.archive_tip)
    assert len(archive.cycles) == 2 and archive.cash == result.proof.cash
    first, second = archive.cycles
    assert first.closed.proof.cash == Fraction(499949, 5)
    assert second.closed.snapshot.equity == int(first.closed.proof.cash * 100)
    assert len(archive.facts) == 4 and len({f.identity for f in archive.facts}) == 4
    assert gate.status().attempts == 2 and gate.status().reserved == 0
    assert read(ledger, args[1].policy.book, expected_tip=result.ledger_tip).rows[-1].cash == (
        result.proof.cash
    )
    before = ledger.read_bytes()
    assert recover_local_publication(source, ledger).archive_tip == result.archive_tip
    assert ledger.read_bytes() == before
    assert len(announced) == 2


def test_cycle_limit_pinned_and_checked_before_writes(tmp_path):
    args = setup(tmp_path)
    single = preflight_replay(*args, start_at=BASE)
    double = preflight_replay(*args, start_at=BASE, max_cycles=2)
    assert single["max_cycles"] == 1 and double["max_cycles"] == 2
    assert single["run_sha256"] != double["run_sha256"]
    for bound in (0, True, MAX_CYCLES + 1):
        with pytest.raises(ValueError, match="indicative cycle bound"):
            preflight_replay(*args, start_at=BASE, max_cycles=bound)
    path = tmp_path / "run"
    with pytest.raises(ValueError, match="indicative run pin"):
        start_replay(
            path, *args, start_at=BASE, expected_run_sha256=single["run_sha256"],
            arm=True, announce=lambda _: None, max_cycles=2,
        )
    assert not path.exists()


def test_stop_veto_after_preview_does_not_reserve(tmp_path):
    args = setup(tmp_path)
    plan = preflight_replay(*args, start_at=BASE, max_cycles=2)
    stopped = False

    def announce(row):
        nonlocal stopped
        if row["event"] == "before-indicative-arm":
            stopped = True

    path = tmp_path / "run"
    result = start_replay(
        path, *args, start_at=BASE, expected_run_sha256=plan["run_sha256"],
        arm=True, announce=announce, max_cycles=2, stop_requested=lambda: stopped,
    )
    assert result.status == "STOPPED" and result.consumed == 101 and result.result is None
    assert not (path / "account.grogrisk").exists()
    assert not read(path / "account.grogledger", args[1].policy.book).rows


def test_stop_veto_while_exposed_prevents_rotation(tmp_path):
    args = setup(tmp_path, "series")
    plan = preflight_replay(*args, start_at=BASE, max_cycles=2)
    announced = False
    checks = 0

    def announce(row):
        nonlocal announced
        if row["event"] == "before-indicative-arm":
            announced = True

    def stop_requested():
        nonlocal checks
        if announced:
            checks += 1
        # Final pre-arm check, then before first fill, then veto before the stop quote.
        return checks >= 3

    path = tmp_path / "run"
    outcome = start_replay(
        path, *args, start_at=BASE, expected_run_sha256=plan["run_sha256"],
        arm=True, announce=announce, max_cycles=2, stop_requested=stop_requested,
    )
    assert outcome.status == "COMPLETED" and outcome.consumed == 103
    assert outcome.result is not None and outcome.result.cycles == 1
    source, ledger = status(path, args)
    observed = inspect_local(source, ledger)
    assert observed.halted and observed.attempts == 1 and observed.position == 0
    assert observed.reserved == 0 and observed.publication == "COMPLETED"


def test_two_cycle_plan_finishes_single_cycle_at_eof(tmp_path):
    path, args, outcome, _ = run(tmp_path, max_cycles=2)
    assert outcome.status == "COMPLETED" and outcome.result.cycles == 1
    assert outcome.result.archive_tip is not None and outcome.consumed == 103
    source, ledger = status(path, args)
    assert inspect_local(source, ledger).attempts == 1
