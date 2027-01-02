"""M2a causal projection, replay fence, parity, and no-quote health checks."""

from dataclasses import replace
from decimal import Decimal

import pytest

from grog.domain.ids import sha256_hex
from grog.v2.accounting import Book
from grog.v2.boundary import Contract, Session
from grog.v2.domain import (
    EventStamp,
    InstrumentGrid,
    InstrumentIdentity,
    QuoteEvent,
    SourceStream,
    StreamRole,
)
from grog.v2.evaluation import Friction, Stress
from grog.v2.event_calendar import CalendarCoverage, EventCalendar
from grog.v2.ledger import create_empty
from grog.v2.market_admission import HypotheticalEconomics, checked_current, preview_first_entry
from grog.v2.market_decisions import MarketDecisions
from grog.v2.market_ingress import (
    DeliveryMode,
    Evidence,
    EvidenceClass,
    MarketJournal,
    MarketPolicy,
)
from grog.v2.risk import Policy
from grog.v2.strategy import HOUR, Action, Bar, DecisionFeatures, Rule, SessionWindow, Strategy


class Clock:
    def __init__(self):
        self.wall = 0
        self.mono = 0

    def now_ms(self):
        return self.wall

    def elapsed_ms(self):
        return self.mono


def fixture(tmp_path, *, role=StreamRole.SYNTHETIC, calendar=True, sessions=None, complete=False):
    clock = Clock()
    sessions = sessions or (SessionWindow(0, 102 * HOUR, 102 * HOUR),)
    schedule = EventCalendar(
        (CalendarCoverage(0, sessions[-1].end, 0),) if calendar else (), (),
    )
    grid = InstrumentGrid(
        InstrumentIdentity("fixture", "GOLD", "test"), "1", "USD", Decimal("0.1"), Decimal(1),
    )
    if complete:
        grid = replace(
            grid, identity=replace(grid.identity, broker="fixture", server="local"),
            expiry_ms=sessions[-1].end,
        )
    policy = MarketPolicy(
        SourceStream("local", "test", role), grid,
        Evidence(EvidenceClass.LOCAL_TEST, "a" * 64, "b" * 64),
        1, 100, 50, 200,
    )
    journal = MarketJournal.create(
        tmp_path / "test.grogmarket", policy, clock, clock.elapsed_ms,
    )
    strategy = Strategy(Rule.S2)
    runtime = MarketDecisions(journal, sessions, strategy, schedule, start_at=0)
    return runtime, clock, sessions, schedule


def observation(
    runtime, clock, seq, event, price=100, *, depth=2, receipt=None, source=None, available=True,
):
    raw = f"{seq}:{event}:{price}:{depth}".encode()
    p = runtime.journal.policy
    received = event + 1 if receipt is None else receipt
    clock.wall = received
    quote = QuoteEvent(
        EventStamp(
            p.stream, str(seq), event, received, seq, sha256_hex(raw),
            seq if source is None else source, event if available else None,
        ),
        p.grid, price, price + 1, depth, depth,
    )
    return quote.canonical_record(), raw, quote.payload_hash


def deliver(runtime, clock, seq, event, price=100, *, mode=DeliveryMode.CATCHUP, **options):
    return runtime.observe(*observation(runtime, clock, seq, event, price, **options), mode)


def warm(runtime, clock):
    frames = []
    for i in range(100):
        price = 110 if i == 99 else 100 + i % 2
        row = deliver(runtime, clock, i + 1, i * HOUR, price)
        assert row.proposal is None
        if row.frame is not None:
            frames.append(row.frame)
    return frames


def test_prefix_parity_and_fresh_breakout(tmp_path):
    runtime, clock, sessions, _ = fixture(tmp_path)
    actual = warm(runtime, clock)
    assert len(actual) == 99
    independent = DecisionFeatures(runtime.scope, sessions, start_at=0)
    expected = []
    for i in range(100):
        price = 110 if i == 99 else 100 + i % 2
        expected.append(independent.push(Bar(
            runtime.scope, i * HOUR, (i + 1) * HOUR, (i + 1) * HOUR + 1, i + 2,
            price, price, price, price, 1,
        )))
    assert actual == expected[:-1]
    result = deliver(runtime, clock, 101, 100 * HOUR, 110, mode=DeliveryMode.CURRENT)
    assert result.frame == expected[-1]
    assert result.proposal.action is Action.ENTER
    assert result.proposal.side == 1 and runtime.watchdog()
    assert result.proposal.decision_ms == 100 * HOUR + 1


@pytest.mark.parametrize("role,depth,calendar,reason", [
    (StreamRole.REFERENCE, 2, True, "reference-only observation"),
    (StreamRole.SYNTHETIC, None, True, "unknown or zero displayed depth"),
    (StreamRole.SYNTHETIC, 0, True, "unknown or zero displayed depth"),
    (StreamRole.SYNTHETIC, 2, False, "calendar or session veto"),
])
def test_proposal_vetoes(tmp_path, role, depth, calendar, reason):
    runtime, clock, _, _ = fixture(tmp_path, role=role, calendar=calendar)
    warm(runtime, clock)
    result = deliver(
        runtime, clock, 101, 100 * HOUR, 110, mode=DeliveryMode.CURRENT, depth=depth,
    )
    assert result.frame.ready
    assert result.proposal is None and result.reason == reason


def test_rebuild_is_not_live_and_never_replays_proposals(tmp_path):
    runtime, clock, sessions, calendar = fixture(tmp_path)
    warm(runtime, clock)
    result = deliver(runtime, clock, 101, 100 * HOUR, 110, mode=DeliveryMode.CURRENT)
    assert result.proposal is not None
    restored = MarketJournal(
        runtime.journal.path, runtime.journal.policy, clock, clock.elapsed_ms,
    )
    rebuilt = MarketDecisions(restored, sessions, runtime.strategy, calendar, start_at=0)
    assert not rebuilt.watchdog()
    result = deliver(rebuilt, clock, 102, 100 * HOUR + 5, 111, mode=DeliveryMode.CURRENT)
    assert result.frame is None and result.proposal is None
    assert rebuilt.watchdog()


def test_watchdog_latches_without_more_quotes(tmp_path):
    runtime, clock, _, _ = fixture(tmp_path)
    deliver(runtime, clock, 1, 0, mode=DeliveryMode.CURRENT)
    assert runtime.watchdog()
    clock.mono = 51
    assert not runtime.watchdog()
    assert runtime.fault == "observation freshness lost"
    with pytest.raises(ValueError, match="halted"):
        deliver(runtime, clock, 2, 1, mode=DeliveryMode.CURRENT)
    assert runtime.journal.snapshot().sequence == 1


def test_missing_hour_never_fabricates_a_bar(tmp_path):
    runtime, clock, _, _ = fixture(tmp_path)
    deliver(runtime, clock, 1, 0)
    with pytest.raises(ValueError, match="missing scheduled"):
        deliver(runtime, clock, 2, 2 * HOUR)
    assert runtime.fault and not runtime.watchdog()
    assert runtime.journal.verify().sequence == 2


def test_no_partial_start(tmp_path):
    runtime, clock, _, _ = fixture(tmp_path)
    with pytest.raises(ValueError, match="configured bar start"):
        deliver(runtime, clock, 1, 1)
    assert runtime.fault


def test_short_session_tail_does_not_create_bar(tmp_path):
    sessions = (
        SessionWindow(0, HOUR + 5, HOUR + 5),
        SessionWindow(2 * HOUR, 3 * HOUR + 5, 3 * HOUR + 5),
    )
    runtime, clock, _, _ = fixture(tmp_path, sessions=sessions)
    deliver(runtime, clock, 1, 0, 100)
    tail = deliver(runtime, clock, 2, HOUR, 120)
    assert tail.frame.bar.close == 100 and tail.proposal is None
    second = deliver(runtime, clock, 3, 2 * HOUR, 110)
    assert second.frame is None
    last = deliver(runtime, clock, 4, 3 * HOUR, 130)
    assert last.frame.bar.start == 2 * HOUR and last.frame.bar.close == 110


def test_stale_current_is_not_catchup(tmp_path):
    runtime, clock, _, _ = fixture(tmp_path)
    with pytest.raises(ValueError, match="stale current"):
        deliver(runtime, clock, 1, 0, mode=DeliveryMode.CURRENT, receipt=101)
    assert not runtime.watchdog()


def test_foreign_writer_advance_latches(tmp_path):
    runtime, clock, _, _ = fixture(tmp_path)
    runtime.journal.append(*observation(runtime, clock, 1, 0), DeliveryMode.CATCHUP)
    assert not runtime.watchdog()
    assert runtime.fault == "observation custody changed"


def test_missing_source_availability_blocks_decisions(tmp_path):
    runtime, clock, _, _ = fixture(tmp_path)
    with pytest.raises(ValueError, match="missing source availability"):
        deliver(runtime, clock, 1, 0, available=False)
    assert not runtime.watchdog()


def opening_fixture(tmp_path, *, role=StreamRole.SYNTHETIC, haircut=1, sessions=None):
    runtime, clock, sessions, _ = fixture(
        tmp_path, complete=True, role=role, sessions=sessions,
    )
    contract = Contract(
        runtime.journal.policy.grid, "LOCAL-PAPER-TEST", "USD", "USD", Decimal(1),
        1, 10, 1, 10_000, 0, sessions[-1].end, 0,
        "aggregate-half-up-v1", "zero-v1", "fixed-v1", "variation-v1",
        "fixture", "bracket", "fixture", tuple(Session(s.start, s.end) for s in sessions),
    )
    book = Book(contract, "market-preview-v1", Decimal(100000), Decimal("0.01"), Decimal(25), 10)
    policy = Policy(book, 10, 10, 400, 0, 10)
    economics = HypotheticalEconomics(
        policy, Friction(Stress.BASE, 2, 10, 0, haircut, 1), "c" * 64,
    )
    ledger = tmp_path / "paper.grogledger"
    create_empty(ledger, book)
    warm(runtime, clock)
    result = deliver(runtime, clock, 101, 100 * HOUR, 110, mode=DeliveryMode.CURRENT)
    return runtime, clock, economics, ledger, result


@pytest.mark.parametrize("role", [StreamRole.SYNTHETIC, StreamRole.EXECUTION])
def test_opening_preview_reuses_risk_without_reservation(tmp_path, role):
    runtime, _, economics, ledger, result = opening_fixture(tmp_path, role=role)
    original = ledger.read_bytes()
    preview = preview_first_entry(runtime, economics, ledger)
    assert preview.quantity == 2 and preview.budget is not None
    assert preview.adverse_entry == 111 and preview.stop < 110
    assert preview.receipt_sequence == 101 and preview.receipt_chain == result.receipt.chain
    assert preview.ledger_tip == economics.policy.book.scope
    assert preview.intent == result.proposal.identity
    assert preview_first_entry(runtime, economics, ledger) == preview
    assert ledger.read_bytes() == original
    assert not list(tmp_path.glob("*.grogrisk"))
    assert checked_current(runtime.journal, result.receipt, economics).stamp.stream.role is role


def test_preview_zero_haircut_does_not_invent_depth(tmp_path):
    runtime, _, economics, ledger, _ = opening_fixture(tmp_path, haircut=0)
    preview = preview_first_entry(runtime, economics, ledger)
    assert preview.quantity == 0 and preview.budget is None


def test_preview_cannot_reuse_old_receipt_or_proposal(tmp_path):
    runtime, clock, economics, ledger, result = opening_fixture(tmp_path)
    assert preview_first_entry(runtime, economics, ledger).quantity
    deliver(runtime, clock, 102, 100 * HOUR + 3, 111, mode=DeliveryMode.CURRENT)
    with pytest.raises(ValueError, match="no current entry"):
        preview_first_entry(runtime, economics, ledger)
    with pytest.raises(ValueError, match="stale current receipt"):
        checked_current(runtime.journal, result.receipt, economics)


def test_preview_rejects_fabricated_tail(tmp_path):
    runtime, _, economics, _, result = opening_fixture(tmp_path)
    forged = replace(result.receipt, quote=replace(result.receipt.quote, bid_ticks=109))
    with pytest.raises(ValueError, match="stale current receipt"):
        checked_current(runtime.journal, forged, economics)


def test_preview_rejects_wrong_grid_and_opening_ledger(tmp_path):
    runtime, _, economics, ledger, _ = opening_fixture(tmp_path)
    book = economics.policy.book
    changed = replace(book.contract, grid=replace(book.contract.grid, version="other"))
    other = replace(
        economics, policy=replace(economics.policy, book=replace(book, contract=changed)),
    )
    with pytest.raises(ValueError, match="instrument grid"):
        preview_first_entry(runtime, other, ledger)
    foreign = tmp_path / "foreign.grogledger"
    create_empty(foreign, replace(book, run="foreign"))
    with pytest.raises(ValueError, match="scope or tip"):
        preview_first_entry(runtime, economics, foreign)


def test_preview_freshness_fence_and_reference_only(tmp_path):
    local = tmp_path / "local"
    local.mkdir()
    runtime, clock, economics, ledger, _ = opening_fixture(local)
    clock.mono = 51
    with pytest.raises(ValueError, match="no current entry"):
        preview_first_entry(runtime, economics, ledger)
    reference = tmp_path / "reference"
    reference.mkdir()
    runtime, _, economics, ledger, result = opening_fixture(reference, role=StreamRole.REFERENCE)
    with pytest.raises(ValueError, match="no current entry"):
        preview_first_entry(runtime, economics, ledger)
    with pytest.raises(ValueError, match="unsupported local paper source"):
        checked_current(runtime.journal, result.receipt, economics)


@pytest.mark.parametrize("advance_wall", [True, False])
def test_preview_enforces_risk_age_after_receipt(tmp_path, advance_wall):
    runtime, clock, economics, ledger, _ = opening_fixture(tmp_path)
    if advance_wall:
        clock.wall += 9
    else:
        clock.mono += 9
    assert preview_first_entry(runtime, economics, ledger).quantity == 2
    if advance_wall:
        clock.wall += 1
    else:
        clock.mono += 1
    assert runtime.watchdog()  # Ingress permits 100 ms; economics permits only 10 ms.
    with pytest.raises(ValueError, match="stale current receipt"):
        preview_first_entry(runtime, economics, ledger)
    assert not runtime.watchdog()


def test_preview_refuses_expired_latency_horizon(tmp_path):
    sessions = (SessionWindow(0, 102 * HOUR, 100 * HOUR + 6),)
    runtime, clock, economics, ledger, _ = opening_fixture(tmp_path, sessions=sessions)
    assert preview_first_entry(runtime, economics, ledger).quantity == 2
    clock.mono += 3  # Effective UTC reaches expiry minus the two-ms latency.
    assert runtime.watchdog()
    with pytest.raises(ValueError, match="decision expired during preview"):
        preview_first_entry(runtime, economics, ledger)
