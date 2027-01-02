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
from grog.v2.domain import StreamRole, _digest
from grog.v2.evaluation import Friction, Stress
from grog.v2.event_calendar import CalendarCoverage, EventCalendar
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
from grog.v2.risk import Policy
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


def setup(tmp_path, scenario="stop"):
    plan_dir = tmp_path / "plan"
    plan_dir.mkdir()
    pins = {}
    for name in EVIDENCE:
        data = f"TEST ONLY: {name}".encode()
        (plan_dir / (name + ".evidence")).write_bytes(data)
        pins[name] = sha256(data).hexdigest()
    end = BASE + 101 * HOUR
    points = [
        (BASE + i * HOUR, 100 if scenario == "idle" else 110 if i >= 99 else 100 + i % 2)
        for i in range(101)
    ]
    if scenario != "idle":
        points.append((BASE + 100 * HOUR + 2000, 110))
    if scenario == "stop":
        points.append((BASE + 100 * HOUR + 4000, 100))
    body = dict(
        schema=PLAN_SCHEMA, clock_mode="INJECTED", max_rows=len(points), max_clock_drift_ms=1,
        review=dict(
            schema=SCHEMA, source_sha256=_digest(REF.stream.record()),
            grid_sha256=REF.grid.fingerprint, role="REFERENCE", first_source_sequence=0,
            start_ms=BASE, end_ms=end, min_rows=len(points), max_gap_ms=HOUR + 1,
            max_age_ms=10000, max_spread_ticks=10, evidence=pins,
        ),
    )
    raw = _bytes(body)
    (plan_dir / "capture-plan.json").write_bytes(raw)
    plan = IndicativePlan(REF, sha256(raw).hexdigest(), 2, Decimal(1))
    clock = StepClock()

    def frames():
        for at, price in points:
            clock.advance_to(at + 1)
            yield _raw(at, price)

    capture = tmp_path / "capture"
    seal = capture_biquote(
        plan_dir, capture, expected_sha256=plan.capture_plan_sha256,
        reference=REF, frames=frames(), clock=clock, monotonic_ms=clock.elapsed_ms,
    )
    model = IndicativeReplay(
        capture, plan, plan.key, seal["seal_sha256"], 101, 10000, 8000,
    )
    sessions = (SessionWindow(BASE, end, end),)
    contract = Contract(
        model.policy.grid, "LOCAL-INDICATIVE-TEST", "USD", "USD", Decimal(1),
        1, 10, 1, 10000, BASE, end, BASE,
        "aggregate-half-up-v1", "zero-v1", "fixed-v1", "variation-v1",
        "fixture", "bracket", "fixture", (Session(BASE, end),),
    )
    book = Book(contract, model.key, Decimal(100000), Decimal(".01"), Decimal(25), 10)
    economics = HypotheticalEconomics(
        Policy(book, 8000, 10, 400, 0, 10),
        Friction(Stress.BASE, 250, 8000, 0, 1, 1), model.economics_sha256,
    )
    calendar = EventCalendar((CalendarCoverage(BASE, end, 0),), ())
    return model, economics, sessions, Strategy(Rule.S2), calendar


def run(tmp_path, scenario="stop"):
    args = setup(tmp_path, scenario)
    plan = preflight_replay(*args, start_at=BASE)
    announced = []
    path = tmp_path / "run"
    outcome = start_replay(
        path, *args, start_at=BASE, expected_run_sha256=plan["run_sha256"],
        arm=True, announce=announced.append,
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
