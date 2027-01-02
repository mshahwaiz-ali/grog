"""Standalone bounded LOCAL_TEST paper exercise; no external feed or order transport."""

import argparse
import os
import signal
import sqlite3
import sys
from dataclasses import asdict, dataclass
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from grog.domain.ids import canonical_json
from grog.v2.accounting import Book
from grog.v2.boundary import Contract, Session
from grog.v2.domain import (
    EventStamp,
    InstrumentGrid,
    InstrumentIdentity,
    QuoteEvent,
    SourceStream,
    StreamRole,
    _digest,
)
from grog.v2.evaluation import Friction, Stress
from grog.v2.event_calendar import CalendarCoverage, EventCalendar
from grog.v2.ledger import create_empty
from grog.v2.market_admission import HypotheticalEconomics, preview_first_entry
from grog.v2.market_binding import LocalMarketSource
from grog.v2.market_decisions import MarketDecisions
from grog.v2.market_ingress import (
    DeliveryMode,
    Evidence,
    EvidenceClass,
    MarketJournal,
    MarketPolicy,
)
from grog.v2.market_operations import (
    contain_interrupted_local,
    inspect_local,
    operator_halt_local,
    recover_local_publication,
)
from grog.v2.market_supervisor import LocalInbox, StepClock, SupervisorLimits, run_local_supervisor
from grog.v2.paired_operator import _bytes, _directory, _read_record, _record_stream, _write_record
from grog.v2.risk import Policy, _require
from grog.v2.session import release_identity
from grog.v2.strategy import HOUR, Rule, SessionWindow, Strategy

SCHEMA = "local-market-launch-v1"
SCENARIOS = ("protective-stop", "open-eof")
PLAN_BYTES = 65536
INPUT_BYTES = 1024 * 1024


@dataclass(frozen=True, slots=True)
class LaunchConfig:
    """Explicit scenario and pacing; all economics are declared hypothetical."""

    scenario: str
    step_ms: int = 1000

    def __post_init__(self):
        _require(type(self.scenario) is str and self.scenario in SCENARIOS, "local scenario")
        _require(type(self.step_ms) is int and 500 <= self.step_ms <= 5000,
                 "local pacing interval")

    @property
    def limits(self):
        s = self.step_ms
        return SupervisorLimits(s // 2, 2 * s, 10 * s, 4 * s)


@dataclass(frozen=True, slots=True)
class _Setup:
    body: dict
    data: bytes
    frames: tuple
    policy: MarketPolicy
    economics: HypotheticalEconomics
    sessions: tuple
    strategy: Strategy
    calendar: EventCalendar


def _configuration(config: LaunchConfig) -> _Setup:
    _require(type(config) is LaunchConfig, "local launch configuration")
    s = config.step_ms
    sessions = (SessionWindow(0, 102 * HOUR, 102 * HOUR),)
    grid = InstrumentGrid(
        InstrumentIdentity("SIM", "GOLD-FIXTURE", "MARKET-01", "fixture", "local"),
        "1", "USD", Decimal(".1"), Decimal(1), sessions[0].end,
    )
    run = _digest([SCHEMA, asdict(config)])
    stream = SourceStream("local-market-fixture", run, StreamRole.SYNTHETIC)
    contract = Contract(
        grid, "LOCAL-MARKET-FIXTURE", "USD", "USD", Decimal(1), 1, 10, 1, 10_000,
        0, sessions[0].end, 0, "aggregate-half-up-v1", "zero-v1", "fixed-v1",
        "variation-v1", "fixture", "bracket", "fixture",
        (Session(sessions[0].start, sessions[0].end),),
    )
    book = Book(contract, run, Decimal(100000), Decimal(".01"), Decimal(25), 10)
    age = 8 * s
    policy = Policy(book, age, 10, 400, 0, 10)
    friction = Friction(Stress.BASE, s // 4, age, 0, 1, 1)
    assumptions = dict(
        opening_cash="100000", currency="USD", tick="0.1", quantity_step="1",
        margin_per_step="25", monetary_quantum="0.01", round_trip_fee_minor=400,
        gap_ticks=10, max_spread_ticks=10, max_age_ms=age,
        latency_ms=s // 4, depth_steps=2, evidence="HYPOTHETICAL_LOCAL_TEST",
    )
    economics = HypotheticalEconomics(policy, friction, _digest(assumptions))
    strategy = Strategy(Rule.S2)
    calendar = EventCalendar((CalendarCoverage(0, sessions[0].end, 0),), ())
    points = [(i * HOUR, 110 if i >= 99 else 100 + i % 2) for i in range(101)]
    points.append((100 * HOUR + 2 * s, 110))
    if config.scenario == "protective-stop":
        points.append((100 * HOUR + 4 * s, 100))
    frames = []
    for seq, (at, bid) in enumerate(points, 1):
        raw = _bytes([SCHEMA, seq, at, bid, bid + 1, 2, 2])
        quote = QuoteEvent(
            EventStamp(stream, str(seq), at, at + 1, seq, sha256(raw).hexdigest(), seq, at),
            grid, bid, bid + 1, 2, 2,
        )
        frames.append((quote, raw))
    data = b"".join(_bytes([q.canonical_record(), raw.hex(), q.payload_hash])
                    for q, raw in frames)
    digest = sha256(data).hexdigest()
    evidence = Evidence(EvidenceClass.LOCAL_TEST, digest, _digest([SCHEMA, "generated-only"]))
    source = MarketPolicy(stream, grid, evidence, 1, age, age, 200)
    body = dict(
        schema=SCHEMA, mode="LOCAL_TEST", qualified=False, external_entry_enabled=False,
        config=asdict(config), limits=asdict(config.limits), max_cycles=1,
        assumptions=assumptions, economics=economics.key, policy=policy.key,
        source=source.record(), strategy=strategy.key, calendar=calendar.key,
        input_sha256=digest, input_bytes=len(data), input_count=len(frames),
        release=release_identity(),
    )
    _require(len(_bytes(body)) <= PLAN_BYTES and len(data) <= INPUT_BYTES, "local launch bounds")
    return _Setup(body, data, tuple(frames), source, economics, sessions, strategy, calendar)


def _pin(body):
    return sha256(_bytes(body)).hexdigest()


def preflight(path: Path, config: LaunchConfig):
    """No writes; pin the exact generated fixture, source and runtime versions."""
    setup = _configuration(config)
    _require(not path.exists() and not path.is_symlink(), "new local run directory required")
    parent = _directory(path.parent)
    _require(os.access(parent, os.W_OK | os.X_OK), "local parent not writable")
    space = os.statvfs(parent)
    _require(space.f_bavail * space.f_frsize >= len(setup.data) + 16 * 2**20
             and space.f_favail >= 32, "local storage preflight")
    return dict(setup.body, plan_sha256=_pin(setup.body), state="PREFLIGHT_ONLY",
                quota_verified=False)


def _load(path, expected_sha256):
    path = _directory(path)
    body, _ = _read_record(path / "plan.json", expected_sha256, PLAN_BYTES)
    setup = _configuration(LaunchConfig(**body["config"]))
    _require(body == setup.body, "local release or plan drift")
    with _record_stream(path / "input.jsonl", INPUT_BYTES) as (_, raw):
        _require(raw == setup.data, "original local input changed")
    return setup


def _source(path, setup):
    clock = StepClock()
    journal = MarketJournal(path / "source.grogmarket", setup.policy, clock, clock.elapsed_ms)
    return LocalMarketSource(journal, setup.economics)


def _wire(result):
    body = asdict(result)
    if body["result"] is not None:
        body["result"]["proof"]["cash"] = str(result.result.proof.cash)
    return body


def start(path, config, *, expected_sha256, arm, announce, stop_requested=None):
    """Create once, warm verified features, then run the checked local supervisor."""
    _require(arm is True, "explicit local paper arm required")
    _require(callable(announce), "local independent pin announcer required")
    _require(stop_requested is None or callable(stop_requested), "local stop callback")
    checked = preflight(path, config)
    setup = _configuration(config)
    _require(checked["plan_sha256"] == expected_sha256 == _pin(setup.body),
             "local plan digest mismatch")
    path.mkdir(mode=0o700)
    _write_record(path / "plan.json", _bytes(setup.body))
    _write_record(path / "input.jsonl", setup.data)
    announce(dict(event="local-plan", plan_sha256=expected_sha256,
                  input_sha256=setup.body["input_sha256"]))
    clock = StepClock()
    journal = MarketJournal.create(
        path / "source.grogmarket", setup.policy, clock, clock.elapsed_ms,
    )
    ledger = path / "account.grogledger"
    create_empty(ledger, setup.economics.policy.book)
    runtime = MarketDecisions(
        journal, setup.sessions, setup.strategy, setup.calendar, start_at=0,
    )
    for index, (quote, raw) in enumerate(setup.frames[:101]):
        _require(stop_requested is None or not stop_requested(), "local launch stopped before arm")
        clock.advance_to(quote.stamp.received_time_ms)
        runtime.observe(
            quote.canonical_record(), raw, quote.payload_hash,
            DeliveryMode.CATCHUP if index < 100 else DeliveryMode.CURRENT,
        )
    preview = preview_first_entry(runtime, setup.economics, ledger)
    announce(dict(event="before-local-arm", plan_sha256=expected_sha256,
                  preview_sha256=preview.evidence, receipt_chain=preview.receipt_chain))
    inbox = LocalInbox()
    for quote, raw in setup.frames[101:]:
        inbox.offer(quote.canonical_record(), raw, quote.payload_hash)
    inbox.seal()
    outcome = run_local_supervisor(
        runtime, setup.economics, ledger, clock, inbox, expected_preview=preview.evidence,
        arm=arm, limits=config.limits, stop_requested=stop_requested,
    )
    result = dict(schema=SCHEMA, plan_sha256=expected_sha256, **_wire(outcome))
    _write_record(path / "outcome.json", _bytes(result))
    return result


def operate(path, action, *, expected_sha256):
    """No restart; original plan/source/ledger required for all operator actions."""
    _require(action in ("status", "halt", "contain", "recover"), "local operator action")
    setup = _load(path, expected_sha256)
    source = _source(path, setup)
    ledger = path / "account.grogledger"
    if action == "halt":
        operator_halt_local(source, ledger)
        status = inspect_local(source, ledger)
    elif action == "contain":
        status = contain_interrupted_local(source, ledger)
    elif action == "recover":
        result = recover_local_publication(source, ledger)
        body = asdict(result)
        body["proof"]["cash"] = str(result.proof.cash)
        return dict(schema=SCHEMA, plan_sha256=expected_sha256, mode="LOCAL_TEST",
                    qualified=False, publication=body)
    else:
        status = inspect_local(source, ledger)
    return dict(schema=SCHEMA, plan_sha256=expected_sha256, **asdict(status))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("preflight", "start", "status", "halt", "contain", "recover"):
        command = sub.add_parser(action, allow_abbrev=False)
        command.add_argument("path", type=Path)
        if action in ("preflight", "start"):
            command.add_argument("--scenario", required=True, choices=SCENARIOS)
            command.add_argument("--step-ms", type=int, default=1000)
        if action != "preflight":
            command.add_argument("--sha256", required=True)
        if action == "start":
            command.add_argument("--arm-local-test", action="store_true")
    args = parser.parse_args()
    stopped = False

    def on_signal(signum, frame):
        nonlocal stopped
        stopped = True

    try:
        if args.action == "preflight":
            result = preflight(args.path, LaunchConfig(args.scenario, args.step_ms))
        elif args.action == "start":
            handlers = {s: signal.signal(s, on_signal) for s in (signal.SIGINT, signal.SIGTERM)}
            try:
                result = start(
                    args.path, LaunchConfig(args.scenario, args.step_ms),
                    expected_sha256=args.sha256, arm=args.arm_local_test,
                    announce=lambda row: print(canonical_json(row), file=sys.stderr, flush=True),
                    stop_requested=lambda: stopped,
                )
            finally:
                for sig, handler in handlers.items():
                    signal.signal(sig, handler)
        else:
            result = operate(args.path, args.action, expected_sha256=args.sha256)
    except (ValueError, OSError, sqlite3.Error, TypeError, KeyError, ArithmeticError) as exc:
        print(f"Local market exercise blocked: {exc}", file=sys.stderr)
        return 1
    print(canonical_json(result))
    return int(args.action == "start" and result["result"] is None)


if __name__ == "__main__":
    raise SystemExit(main())
