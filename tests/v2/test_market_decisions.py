"""M2a causal projection, replay fence, parity, and no-quote health checks."""

from decimal import Decimal

import pytest

from grog.domain.ids import sha256_hex
from grog.v2.domain import (
    EventStamp,
    InstrumentGrid,
    InstrumentIdentity,
    QuoteEvent,
    SourceStream,
    StreamRole,
)
from grog.v2.event_calendar import CalendarCoverage, EventCalendar
from grog.v2.market_decisions import MarketDecisions
from grog.v2.market_ingress import (
    DeliveryMode,
    Evidence,
    EvidenceClass,
    MarketJournal,
    MarketPolicy,
)
from grog.v2.strategy import HOUR, Action, Bar, DecisionFeatures, Rule, SessionWindow, Strategy


class Clock:
    def __init__(self):
        self.wall = 0
        self.mono = 0

    def now_ms(self):
        return self.wall

    def elapsed_ms(self):
        return self.mono


def fixture(tmp_path, *, role=StreamRole.SYNTHETIC, calendar=True, sessions=None):
    clock = Clock()
    sessions = sessions or (SessionWindow(0, 102 * HOUR, 102 * HOUR),)
    schedule = EventCalendar(
        (CalendarCoverage(0, sessions[-1].end, 0),) if calendar else (), (),
    )
    grid = InstrumentGrid(
        InstrumentIdentity("fixture", "GOLD", "test"), "1", "USD", Decimal("0.1"), Decimal(1),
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


def observation(runtime, clock, seq, event, price=100, *, depth=2, receipt=None, source=None):
    raw = f"{seq}:{event}:{price}:{depth}".encode()
    p = runtime.journal.policy
    received = event + 1 if receipt is None else receipt
    clock.wall = received
    quote = QuoteEvent(
        EventStamp(
            p.stream, str(seq), event, received, seq, sha256_hex(raw),
            seq if source is None else source,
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
