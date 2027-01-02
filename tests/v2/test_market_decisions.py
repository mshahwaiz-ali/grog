"""M2a causal projection, replay fence, parity, and no-quote health checks."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from grog.domain.ids import sha256_hex
from grog.v2 import market_supervisor, market_terminal
from grog.v2.accounting import Book
from grog.v2.boundary import Contract, Manifest, Session
from grog.v2.cycle_history import read_history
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
from grog.v2.ledger import create_empty, read
from grog.v2.lifecycle import Lifecycle
from grog.v2.market_admission import HypotheticalEconomics, checked_current, preview_first_entry
from grog.v2.market_binding import LocalMarketSource
from grog.v2.market_cycle import open_local_cycle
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
from grog.v2.market_supervisor import (
    LocalInbox,
    StepClock,
    SupervisorLimits,
    run_local_supervisor,
)
from grog.v2.risk import Gate, Policy
from grog.v2.strategy import HOUR, Action, Bar, DecisionFeatures, Rule, SessionWindow, Strategy


class Clock:
    def __init__(self):
        self.wall = 0
        self.mono = 0

    def now_ms(self):
        return self.wall

    def elapsed_ms(self):
        return self.mono


def fixture(
    tmp_path, *, role=StreamRole.SYNTHETIC, calendar=True, sessions=None, complete=False,
    max_age=100, silence=50, clock=None,
):
    clock = clock if clock is not None else Clock()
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
        1, max_age, silence, 200,
    )
    journal = MarketJournal.create(
        tmp_path / "test.grogmarket", policy, clock, clock.elapsed_ms,
    )
    strategy = Strategy(Rule.S2)
    runtime = MarketDecisions(journal, sessions, strategy, schedule, start_at=0)
    return runtime, clock, sessions, schedule


def observation(
    runtime, clock, seq, event, price=100, *, depth=2, receipt=None, source=None, available=True,
    advance=True,
):
    raw = f"{seq}:{event}:{price}:{depth}".encode()
    p = runtime.journal.policy
    received = event + 1 if receipt is None else receipt
    if advance:
        if type(clock) is StepClock:
            clock.advance_to(received)
        else:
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


def opening_fixture(
    tmp_path, *, role=StreamRole.SYNTHETIC, haircut=1, sessions=None, age=10,
    silence=50, clock=None,
):
    runtime, clock, sessions, _ = fixture(
        tmp_path, complete=True, role=role, sessions=sessions, max_age=max(100, age),
        silence=silence, clock=clock,
    )
    contract = Contract(
        runtime.journal.policy.grid, "LOCAL-PAPER-TEST", "USD", "USD", Decimal(1),
        1, 10, 1, 10_000, 0, sessions[-1].end, 0,
        "aggregate-half-up-v1", "zero-v1", "fixed-v1", "variation-v1",
        "fixture", "bracket", "fixture", tuple(Session(s.start, s.end) for s in sessions),
    )
    book = Book(contract, "market-preview-v1", Decimal(100000), Decimal("0.01"), Decimal(25), 10)
    policy = Policy(book, age, 10, 400, 0, 10)
    economics = HypotheticalEconomics(
        policy, Friction(Stress.BASE, 2, age, 0, haircut, 1), "c" * 64,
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


def cycle_context(runtime, economics, ledger, *, arm=True, max_cycles=1):
    preview = preview_first_entry(runtime, economics, ledger)
    return open_local_cycle(
        runtime, economics, ledger, expected_preview=preview.evidence,
        arm=arm, max_cycles=max_cycles,
    )


def cycle_delivery(cycle, runtime, clock, seq, offset, price=110, *, depth=2):
    return cycle.observe(*observation(
        runtime, clock, seq, 100 * HOUR + offset, price, depth=depth,
    ))


def test_local_cycle_partial_entry_protection_and_stop(tmp_path):
    runtime, clock, economics, ledger, trigger = opening_fixture(tmp_path)
    preview = preview_first_entry(runtime, economics, ledger)
    book = economics.policy.book
    initial = Fraction(book.initial)
    with cycle_context(runtime, economics, ledger) as cycle:
        # ACK is due at the receipt of this observation, but its event preceded
        # simulated order arrival. Neither trigger nor early quote can fill.
        early = cycle_delivery(cycle, runtime, clock, 102, 2)
        assert early.phase == "WORKING" and not early.position
        first = cycle_delivery(cycle, runtime, clock, 103, 4, depth=1)
        assert first.phase == "PARTIAL" and first.position == first.protected == 1
        assert first.stop == preview.stop and first.pending == 1
        with pytest.raises(ValueError, match="not flat"):
            cycle.finish()
        second = cycle_delivery(cycle, runtime, clock, 104, 5, depth=1)
        assert second.phase == "FILLED" and second.position == second.protected == 2
        flat = cycle_delivery(cycle, runtime, clock, 105, 6, preview.stop - 1)
        assert not flat.position and not flat.pending and not flat.protected
        result = cycle.finish()
        assert result.mode == "LOCAL_TEST" and not result.qualified
        assert result.receipt_sequence == 105
        assert result.receipt_chain == runtime.journal.verify().chain
        assert result.proof.position == 0
        assert result.proof.cash == (
            initial + (preview.stop - 1 - 111) * 2 * book.tick_value
            - 2 * economics.policy.round_trip_fee * Fraction(book.quantum)
        )
        assert read(ledger, book, expected_tip=result.ledger_tip).rows[-1].cash == result.proof.cash
        assert Gate(cycle.risk_path, economics.policy).status().attempts == 1
        assert Gate(cycle.risk_path, economics.policy).status().reserved == 0
        with pytest.raises(ValueError, match="not active"):
            cycle.finish()
    assert trigger.receipt.sequence == 101


def test_local_cycle_operator_exit_without_inventing_fill(tmp_path):
    runtime, clock, economics, ledger, _ = opening_fixture(tmp_path)
    with cycle_context(runtime, economics, ledger) as cycle:
        filled = cycle_delivery(cycle, runtime, clock, 102, 4)
        assert filled.position == 2
        requested = cycle.request_close()
        assert requested.position == requested.protected == 2
        assert requested.reduce_at == clock.wall
        assert Gate(cycle.risk_path, economics.policy).status().halted
        early = cycle_delivery(cycle, runtime, clock, 103, 6)
        assert early.position == 2
        flat = cycle_delivery(cycle, runtime, clock, 104, 8)
        assert flat.position == 0
        assert cycle.finish().proof.cash == flat.cash


def test_local_cycle_no_quote_timeout_retains_exposure(tmp_path):
    runtime, clock, economics, ledger, _ = opening_fixture(tmp_path)
    with cycle_context(runtime, economics, ledger) as cycle:
        filled = cycle_delivery(cycle, runtime, clock, 102, 4)
        assert filled.position == 2
        clock.mono += 11
        state = cycle.tick()
        assert state.position == state.protected == 2 and state.reduce_at is not None
        assert cycle.fault == "local observation freshness lost"
        assert Gate(cycle.risk_path, economics.policy).status().halted
        assert not read(ledger, economics.policy.book).rows
        with pytest.raises(ValueError, match="contained"):
            cycle.finish()
    assert Gate(cycle.risk_path, economics.policy).status().reserved > 0


def test_local_cycle_arm_and_create_only_claim(tmp_path):
    runtime, _, economics, ledger, _ = opening_fixture(tmp_path)
    with pytest.raises(ValueError, match="explicit local paper arm"):
        with cycle_context(runtime, economics, ledger, arm=False):
            pytest.fail("unarmed cycle")
    assert not ledger.with_suffix(".grogrisk").exists()
    with cycle_context(runtime, economics, ledger) as cycle:
        with pytest.raises(BlockingIOError):
            with cycle_context(runtime, economics, ledger):
                pytest.fail("second writer")
        path = cycle.risk_path
    assert Gate(path, economics.policy).status().halted
    assert Gate(path, economics.policy).status().attempts == 1
    with pytest.raises(FileExistsError):
        with cycle_context(runtime, economics, ledger):
            pytest.fail("reopened interrupted claim")


def test_local_cycle_rejects_legacy_manifest_and_trigger_reuse(tmp_path):
    runtime, _, economics, ledger, trigger = opening_fixture(tmp_path)
    with cycle_context(runtime, economics, ledger) as cycle:
        q = trigger.receipt.quote
        manifest = Manifest(
            q.stamp.stream, economics.policy.book.contract, "fixture", 10, "d" * 64,
        )
        with pytest.raises(ValueError, match="local source receipt required"):
            cycle._life.quote(manifest, q)
        with pytest.raises(ValueError, match="local source sequence"):
            cycle._life.quote_market(cycle._source, trigger.receipt)
        assert Gate(cycle.risk_path, economics.policy).status().halted
        assert not cycle._life.view().position


def test_local_cycle_unconsumed_foreign_delivery_contains(tmp_path):
    runtime, clock, economics, ledger, _ = opening_fixture(tmp_path)
    with cycle_context(runtime, economics, ledger) as cycle:
        runtime.journal.append(
            *observation(runtime, clock, 102, 100 * HOUR + 4), DeliveryMode.CURRENT,
        )
        with pytest.raises(ValueError, match="terminal source mismatch"):
            cycle.tick()
        assert cycle.fault and Gate(cycle.risk_path, economics.policy).status().halted
        assert not cycle._life.view().position


def test_local_cycle_split_commit_does_not_retry(tmp_path, monkeypatch):
    runtime, clock, economics, ledger, _ = opening_fixture(tmp_path)

    def interrupted(*args, **kwargs):
        raise RuntimeError("interrupted after source commit")

    with cycle_context(runtime, economics, ledger) as cycle:
        monkeypatch.setattr(Lifecycle, "quote_market", interrupted)
        with pytest.raises(RuntimeError, match="interrupted after source commit"):
            cycle_delivery(cycle, runtime, clock, 102, 4)
        assert runtime.journal.verify().sequence == 102
        assert cycle.fault and Gate(cycle.risk_path, economics.policy).status().halted
        assert not cycle._life.view().position
        assert not read(ledger, economics.policy.book).rows
        with pytest.raises(ValueError, match="contained"):
            cycle.tick()


def series_fixture(tmp_path):
    # Sparse, explicitly hypothetical virtual-clock fixture. No claim that
    # a real market quote may remain fresh for an hour.
    return opening_fixture(
        tmp_path, age=HOUR + 100, sessions=(SessionWindow(0, 103 * HOUR, 103 * HOUR),),
    )


def first_flat(cycle, runtime, clock, stop):
    filled = cycle_delivery(cycle, runtime, clock, 102, 4)
    assert filled.position == filled.protected == 2
    flat = cycle_delivery(cycle, runtime, clock, 103, 5, stop - 1)
    assert not flat.position and not flat.pending
    assert not cycle._life.gate.status().halted
    return flat


def second_signal(cycle, runtime, clock):
    idle = cycle_delivery(cycle, runtime, clock, 104, 8, 130)
    assert not idle.position and not idle.pending and cycle.cycles == 1
    return cycle_delivery(cycle, runtime, clock, 105, HOUR, 130)


def test_local_series_carries_cash_risk_and_exact_facts(tmp_path):
    runtime, clock, economics, ledger, _ = series_fixture(tmp_path)
    preview = preview_first_entry(runtime, economics, ledger)
    book = economics.policy.book
    with cycle_context(runtime, economics, ledger, max_cycles=2) as cycle:
        first = first_flat(cycle, runtime, clock, preview.stop)
        first_token = first.token
        second = second_signal(cycle, runtime, clock)
        assert second.phase == "SUBMITTED" and not second.position
        assert second.cash == first.cash and second.token != first_token
        assert cycle.cycles == 2
        assert not read(ledger, book).rows
        witness = cycle._schedule.statement
        stop = witness.order.stop
        assert witness.daily_base == witness.weekly_base == int(
            Fraction(book.initial) / Fraction(book.quantum)
        )
        filled = cycle_delivery(cycle, runtime, clock, 106, HOUR + 4, 130)
        assert filled.position == filled.protected == 2
        flat = cycle_delivery(cycle, runtime, clock, 107, HOUR + 5, stop - 1)
        assert not flat.position and not flat.pending
        with pytest.raises(ValueError, match="already flat"):
            cycle_delivery(cycle, runtime, clock, 108, HOUR + 6, 131)
        assert runtime.journal.verify().sequence == 107
        result = cycle.finish()
        assert result.cycles == 2 and result.archive_tip is not None
        assert result.proof.cash == (
            first.cash + (stop - 1 - 131) * 2 * book.tick_value
            - 2 * economics.policy.round_trip_fee * Fraction(book.quantum)
        )
        gate = Gate(cycle.risk_path, economics.policy)
        archive = read_history(gate, expected_tip=result.archive_tip)
        assert archive.cash == result.proof.cash and len(archive.cycles) == 2
        assert len(archive.facts) == 4 and len({f.identity for f in archive.facts}) == 4
        assert archive.cycles[0].closed.proof.token == first_token
        assert archive.cycles[1].closed.proof.token == result.proof.token
        assert archive.cycles[1].closed.snapshot.equity == int(
            first.cash / Fraction(book.quantum)
        )
        assert archive.cycles[1].closed.snapshot.peak >= archive.cycles[0].control_peak
        assert gate.status().attempts == 2 and gate.status().reserved == 0
        rows = read(ledger, book, expected_tip=result.ledger_tip).rows
        assert rows[-1].cash == archive.cash and not rows[-1].position


def test_local_series_operator_stop_cannot_rotate(tmp_path):
    runtime, clock, economics, ledger, _ = series_fixture(tmp_path)
    with cycle_context(runtime, economics, ledger, max_cycles=2) as cycle:
        filled = cycle_delivery(cycle, runtime, clock, 102, 4)
        assert filled.position == 2
        assert cycle.request_close().position == 2
        flat = cycle_delivery(cycle, runtime, clock, 103, 8)
        assert not flat.position
        with pytest.raises(ValueError, match="already flat"):
            cycle_delivery(cycle, runtime, clock, 104, HOUR, 130)
        result = cycle.finish()
        assert result.cycles == 1 and result.archive_tip is not None
        assert Gate(cycle.risk_path, economics.policy).status().attempts == 1


def test_local_series_tampered_rotation_proof_contains(tmp_path):
    runtime, clock, economics, ledger, _ = series_fixture(tmp_path)
    preview = preview_first_entry(runtime, economics, ledger)
    with cycle_context(runtime, economics, ledger, max_cycles=2) as cycle:
        first_flat(cycle, runtime, clock, preview.stop)
        second_signal(cycle, runtime, clock)
        gate = Gate(cycle.risk_path, economics.policy)
        with gate._transaction() as db:
            db.execute("UPDATE local_market_rotations SET body='{}'")
        with pytest.raises(ValueError, match="local rotation proof digest"):
            cycle.tick()
        assert cycle.fault and gate.status().halted
        assert not read(ledger, economics.policy.book).rows


def test_local_series_interrupted_rotation_preserves_retired_cycle(tmp_path, monkeypatch):
    runtime, clock, economics, ledger, _ = series_fixture(tmp_path)
    preview = preview_first_entry(runtime, economics, ledger)
    with cycle_context(runtime, economics, ledger, max_cycles=2) as cycle:
        first = first_flat(cycle, runtime, clock, preview.stop)
        idle = cycle_delivery(cycle, runtime, clock, 104, 8, 130)
        assert not idle.position

        def interrupted(*args, **kwargs):
            raise RuntimeError("interrupted rotation before dispatch")

        monkeypatch.setattr(Gate, "dispatch", interrupted)
        with pytest.raises(RuntimeError, match="interrupted rotation"):
            cycle_delivery(cycle, runtime, clock, 105, HOUR, 130)
        gate = Gate(cycle.risk_path, economics.policy)
        assert gate.status().halted and gate.status().attempts == 1
        assert gate.status().reserved > 0
        with gate._transaction() as db:
            tip = db.execute("SELECT tip FROM cycle_head").fetchone()[0]
        archive = read_history(gate, expected_tip=tip)
        assert archive.cash == first.cash and len(archive.cycles) == 1
        assert runtime.journal.verify().sequence == 105
        assert not read(ledger, economics.policy.book).rows
        with pytest.raises(ValueError, match="contained"):
            cycle.tick()


@pytest.mark.parametrize("bound", [0, True, 129])
def test_local_series_invalid_bound_no_claim(tmp_path, bound):
    runtime, _, economics, ledger, _ = opening_fixture(tmp_path)
    with pytest.raises(ValueError, match="local cycle bound"):
        with cycle_context(runtime, economics, ledger, max_cycles=bound):
            pytest.fail("invalid series bound")
    assert not ledger.with_suffix(".grogrisk").exists()


def test_local_operator_inspection_and_halt(tmp_path):
    runtime, clock, economics, ledger, _ = opening_fixture(tmp_path)
    with cycle_context(runtime, economics, ledger) as cycle:
        filled = cycle_delivery(cycle, runtime, clock, 102, 4)
        assert filled.position == 2
        source = cycle._source
        risk_before = cycle.risk_path.read_bytes()
        ledger_before = ledger.read_bytes()
        market_before = runtime.journal.path.read_bytes()
        status = inspect_local(source, ledger)
        assert status.position == status.protected == 2
        assert status.source_tip_matches and status.attempts == 1
        assert status.publication == "UNPREPARED" and not status.qualified
        assert cycle.risk_path.read_bytes() == risk_before
        assert ledger.read_bytes() == ledger_before
        assert runtime.journal.path.read_bytes() == market_before
        with pytest.raises(BlockingIOError):
            contain_interrupted_local(source, ledger)
        operator_halt_local(source, ledger)
        stopped = inspect_local(source, ledger)
        assert stopped.halted and stopped.position == 2
        assert cycle.tick().reduce_at == clock.wall
        flat = cycle_delivery(cycle, runtime, clock, 103, 8)
        assert not flat.position
        result = cycle.finish()
        status = inspect_local(source, ledger)
        assert status.publication == "COMPLETED"
        assert status.ledger_tip == result.ledger_tip and status.halted


@pytest.mark.parametrize("commit_first", [False, True])
def test_local_terminal_recovers_only_original_prepared_facts(tmp_path, monkeypatch, commit_first):
    runtime, clock, economics, ledger, _ = series_fixture(tmp_path)
    preview = preview_first_entry(runtime, economics, ledger)
    original_append = market_terminal.append

    def interrupted(*args, **kwargs):
        if commit_first:
            original_append(*args, **kwargs)
        raise RuntimeError("terminal publication interrupted")

    with cycle_context(runtime, economics, ledger, max_cycles=2) as cycle:
        first_flat(cycle, runtime, clock, preview.stop)
        second_signal(cycle, runtime, clock)
        stop = cycle._schedule.statement.order.stop
        assert cycle_delivery(cycle, runtime, clock, 106, HOUR + 4, 130).position == 2
        flat = cycle_delivery(cycle, runtime, clock, 107, HOUR + 5, stop - 1)
        assert not flat.position
        source, path = cycle._source, cycle.risk_path
        monkeypatch.setattr(market_terminal, "append", interrupted)
        with pytest.raises(RuntimeError, match="terminal publication interrupted"):
            cycle.finish()
        assert cycle.fault
    status = inspect_local(source, ledger)
    assert status.halted and status.attempts == 2 and status.reserved == 0
    assert status.publication == (
        "LEDGER_PUBLISHED_AUDIT_PENDING" if commit_first else "PREPARED"
    )
    monkeypatch.setattr(market_terminal, "append", original_append)
    result = recover_local_publication(source, ledger)
    assert result.cycles == 2 and result.proof.cash == flat.cash
    assert read(ledger, economics.policy.book, expected_tip=result.ledger_tip).rows[-1].cash == (
        flat.cash
    )
    status = inspect_local(source, ledger)
    assert status.publication == "COMPLETED" and status.halted
    assert status.attempts == 2 and status.reserved == 0
    original = (path.read_bytes(), ledger.read_bytes(), runtime.journal.path.read_bytes())
    assert recover_local_publication(source, ledger) == result
    assert original == (path.read_bytes(), ledger.read_bytes(), runtime.journal.path.read_bytes())


def test_local_recovery_refuses_missing_independent_preparation(tmp_path):
    runtime, clock, economics, ledger, _ = opening_fixture(tmp_path)
    with cycle_context(runtime, economics, ledger) as cycle:
        assert cycle_delivery(cycle, runtime, clock, 102, 4).position == 2
        source, path = cycle._source, cycle.risk_path
    status = contain_interrupted_local(source, ledger)
    assert status.halted and status.position == 2
    assert status.publication == "RECONCILIATION_REQUIRED" and status.reserved > 0
    with pytest.raises(ValueError, match="no independently prepared local terminal"):
        recover_local_publication(source, ledger)
    assert Gate(path, economics.policy).status().attempts == 1
    assert not read(ledger, economics.policy.book).rows


def test_local_terminal_rejects_tampered_earlier_receipt(tmp_path):
    runtime, clock, economics, ledger, _ = opening_fixture(tmp_path)
    preview = preview_first_entry(runtime, economics, ledger)
    with cycle_context(runtime, economics, ledger) as cycle:
        first_flat(cycle, runtime, clock, preview.stop)
        gate = Gate(cycle.risk_path, economics.policy)
        with gate._transaction() as db:
            db.execute("UPDATE quotes SET digest=? WHERE seq=101", ("f" * 64,))
        with pytest.raises(ValueError, match="local receipt history mismatch"):
            cycle.finish()
        assert cycle.fault and gate.status().halted
        assert not read(ledger, economics.policy.book).rows


def test_local_terminal_tampered_plan_cannot_publish(tmp_path, monkeypatch):
    runtime, clock, economics, ledger, _ = opening_fixture(tmp_path)
    preview = preview_first_entry(runtime, economics, ledger)

    def interrupted(*args, **kwargs):
        raise RuntimeError("terminal publication interrupted")

    with cycle_context(runtime, economics, ledger) as cycle:
        first_flat(cycle, runtime, clock, preview.stop)
        monkeypatch.setattr(market_terminal, "append", interrupted)
        with pytest.raises(RuntimeError, match="terminal publication interrupted"):
            cycle.finish()
        source, path = cycle._source, cycle.risk_path
    gate = Gate(path, economics.policy)
    with gate._transaction() as db:
        db.execute("UPDATE local_terminal SET seal=?", ("f" * 64,))
    with pytest.raises(ValueError, match="local terminal seal"):
        recover_local_publication(source, ledger)
    assert gate.status().halted and gate.status().attempts == 1
    assert not read(ledger, economics.policy.book).rows


class SupervisorPace:
    """Inject elapsed wall pacing only; the actual financial step clock remains original."""

    def __init__(self, monkeypatch, on_wait=None):
        self.ns = 0
        self.on_wait = on_wait
        monkeypatch.setattr(market_supervisor, "monotonic_ns", lambda: self.ns)
        monkeypatch.setattr(LocalInbox, "_wait", self.wait)

    def wait(self, snapshot, milliseconds):
        self.ns += milliseconds * 1_000_000
        if self.on_wait is not None:
            self.on_wait(self.ns // 1_000_000)


def scheduled(inbox, runtime, clock, seq, offset, price=110):
    inbox.offer(*observation(
        runtime, clock, seq, 100 * HOUR + offset, price, advance=False,
    ))


def supervisor_fixture(tmp_path, *, age=100):
    return opening_fixture(tmp_path, clock=StepClock(), age=age, silence=100)


def run_supervisor(runtime, clock, economics, ledger, inbox, *, limits=None, arm=True):
    return run_local_supervisor(
        runtime, economics, ledger, clock, inbox,
        expected_preview=preview_first_entry(runtime, economics, ledger).evidence,
        arm=arm, limits=limits or SupervisorLimits(2, 10, 40, 8),
    )


def test_supervisor_scheduled_autonomous_execution_and_timer(tmp_path, monkeypatch):
    runtime, clock, economics, ledger, _ = supervisor_fixture(tmp_path)
    preview = preview_first_entry(runtime, economics, ledger)
    inbox = LocalInbox()
    scheduled(inbox, runtime, clock, 102, 4)
    scheduled(inbox, runtime, clock, 103, 8, preview.stop - 1)
    # A completed bounded series must not silently match the next accepted frame.
    scheduled(inbox, runtime, clock, 104, 12)
    inbox.seal()
    SupervisorPace(monkeypatch)
    result = run_supervisor(runtime, clock, economics, ledger, inbox)
    assert result.reason == "flat session complete" and result.result is not None
    assert result.processed == 2 and result.remaining == 1 and result.timer_ticks > 0
    assert result.max_observed_lag_ms == 0 and not result.qualified
    assert result.result.receipt_sequence == 103
    assert runtime.journal.verify().sequence == 103
    assert inbox.remaining()[0].sequence == 104
    assert read(ledger, economics.policy.book, expected_tip=result.result.ledger_tip).rows
    with pytest.raises(ValueError, match="closed"):
        scheduled(inbox, runtime, clock, 105, 14)


def test_supervisor_no_quote_independent_timeout(tmp_path, monkeypatch):
    runtime, clock, economics, ledger, _ = supervisor_fixture(tmp_path, age=10)
    inbox = LocalInbox()
    SupervisorPace(monkeypatch)
    result = run_supervisor(runtime, clock, economics, ledger, inbox)
    assert result.result is None and result.processed == 0
    assert result.timer_ticks > 1 and "freshness" in result.reason
    status = inspect_local(LocalMarketSource(runtime.journal, economics), ledger)
    assert status.halted and status.attempts == 1
    assert status.position == 0 and status.reserved > 0
    assert not read(ledger, economics.policy.book).rows


def test_supervisor_operator_closeout_drains_later_quotes(tmp_path, monkeypatch):
    runtime, clock, economics, ledger, _ = supervisor_fixture(tmp_path)
    inbox = LocalInbox()
    scheduled(inbox, runtime, clock, 102, 4)
    scheduled(inbox, runtime, clock, 103, 12)
    SupervisorPace(monkeypatch, lambda at: inbox.request_stop() if at >= 6 else None)
    outcome = run_supervisor(
        runtime, clock, economics, ledger, inbox, limits=SupervisorLimits(2, 10, 40, 20),
    )
    assert outcome.result is not None and outcome.reason == "operator stop"
    assert outcome.processed == 2 and outcome.result.proof.position == 0
    status = inspect_local(LocalMarketSource(runtime.journal, economics), ledger)
    assert status.halted and status.publication == "COMPLETED"


def test_supervisor_eof_never_invents_flatness(tmp_path, monkeypatch):
    runtime, clock, economics, ledger, _ = supervisor_fixture(tmp_path)
    inbox = LocalInbox()
    scheduled(inbox, runtime, clock, 102, 4)
    inbox.seal()
    SupervisorPace(monkeypatch)
    result = run_supervisor(runtime, clock, economics, ledger, inbox)
    assert result.result is None and result.reason == "local shutdown drain expired"
    status = inspect_local(LocalMarketSource(runtime.journal, economics), ledger)
    assert status.halted and status.position == status.protected == 2
    assert status.reserved > 0 and not read(ledger, economics.policy.book).rows


def test_supervisor_overflow_before_arm_preserves_accepted_input(tmp_path, monkeypatch):
    runtime, clock, economics, ledger, _ = supervisor_fixture(tmp_path)
    inbox = LocalInbox(capacity=1)
    scheduled(inbox, runtime, clock, 102, 4)
    with pytest.raises(ValueError, match="overflow"):
        scheduled(inbox, runtime, clock, 103, 8)
    SupervisorPace(monkeypatch)
    with pytest.raises(ValueError, match="not armable"):
        run_supervisor(runtime, clock, economics, ledger, inbox)
    assert len(inbox.remaining()) == 1
    assert not ledger.with_suffix(".grogrisk").exists()


def test_supervisor_overflow_while_exposed_contains(tmp_path, monkeypatch):
    runtime, clock, economics, ledger, _ = supervisor_fixture(tmp_path)
    inbox = LocalInbox(capacity=1)
    scheduled(inbox, runtime, clock, 102, 4)

    def overflow(at):
        if at >= 6:
            scheduled(inbox, runtime, clock, 103, 12)
            with pytest.raises(ValueError, match="overflow"):
                scheduled(inbox, runtime, clock, 104, 14)

    SupervisorPace(monkeypatch, overflow)
    result = run_supervisor(runtime, clock, economics, ledger, inbox)
    assert result.result is None and "overflow" in result.reason
    assert result.processed == 1 and result.remaining == 1
    status = inspect_local(LocalMarketSource(runtime.journal, economics), ledger)
    assert status.halted and status.position == status.protected == 2
    assert runtime.journal.verify().sequence == 102


def test_supervisor_late_arrival_never_backdates(tmp_path, monkeypatch):
    runtime, clock, economics, ledger, _ = supervisor_fixture(tmp_path)
    inbox = LocalInbox()

    def late(at):
        if at >= 6:
            scheduled(inbox, runtime, clock, 102, 2)

    SupervisorPace(monkeypatch, late)
    result = run_supervisor(runtime, clock, economics, ledger, inbox)
    assert result.result is None and result.reason == "local input missed scheduled receipt"
    assert result.remaining == 1 and result.processed == 0
    assert runtime.journal.verify().sequence == 101


def test_supervisor_overrun_and_unarmed_preflight(tmp_path, monkeypatch):
    runtime, clock, economics, ledger, _ = supervisor_fixture(tmp_path)
    inbox = LocalInbox()
    pace = SupervisorPace(monkeypatch)
    with pytest.raises(ValueError, match="explicit local paper arm"):
        run_supervisor(runtime, clock, economics, ledger, inbox, arm=False)
    assert not ledger.with_suffix(".grogrisk").exists()
    pace.on_wait = lambda at: setattr(pace, "ns", pace.ns + 20_000_000)
    result = run_supervisor(runtime, clock, economics, ledger, inbox)
    assert result.result is None and result.reason == "local supervisor timer overrun"
    assert runtime.journal.verify().sequence == 101


def test_supervisor_refuses_wrong_clock_and_excessive_poll(tmp_path, monkeypatch):
    runtime, clock, economics, ledger, _ = supervisor_fixture(tmp_path, age=10)
    inbox = LocalInbox()
    SupervisorPace(monkeypatch)
    with pytest.raises(ValueError, match="original virtual step clock"):
        run_supervisor(runtime, StepClock(), economics, ledger, inbox)
    with pytest.raises(ValueError, match="timing exceeds health bound"):
        run_supervisor(
            runtime, clock, economics, ledger, inbox, limits=SupervisorLimits(11, 10, 40, 8),
        )
    assert not ledger.with_suffix(".grogrisk").exists()


def test_supervisor_runtime_limit_closes_within_drain(tmp_path, monkeypatch):
    runtime, clock, economics, ledger, _ = supervisor_fixture(tmp_path)
    inbox = LocalInbox()
    scheduled(inbox, runtime, clock, 102, 4)
    scheduled(inbox, runtime, clock, 103, 16)
    SupervisorPace(monkeypatch)
    outcome = run_supervisor(
        runtime, clock, economics, ledger, inbox, limits=SupervisorLimits(2, 10, 10, 12),
    )
    assert outcome.reason == "runtime limit" and outcome.result is not None
    assert outcome.processed == 2 and outcome.result.proof.position == 0
    assert inspect_local(LocalMarketSource(runtime.journal, economics), ledger).halted


def test_supervisor_initial_gap_and_sealed_empty_refuse_arm(tmp_path, monkeypatch):
    runtime, clock, economics, ledger, _ = supervisor_fixture(tmp_path)
    inbox = LocalInbox()
    scheduled(inbox, runtime, clock, 103, 4)
    SupervisorPace(monkeypatch)
    with pytest.raises(ValueError, match="initial receipt"):
        run_supervisor(runtime, clock, economics, ledger, inbox)
    empty = LocalInbox()
    empty.seal()
    with pytest.raises(ValueError, match="empty and sealed"):
        run_supervisor(runtime, clock, economics, ledger, empty)
    assert not ledger.with_suffix(".grogrisk").exists()


def test_supervisor_inbox_sequence_fault_retains_original(tmp_path):
    runtime, clock, _, _, _ = supervisor_fixture(tmp_path)
    inbox = LocalInbox()
    scheduled(inbox, runtime, clock, 102, 4)
    with pytest.raises(ValueError, match="order or sequence"):
        scheduled(inbox, runtime, clock, 104, 8)
    assert [item.sequence for item in inbox.remaining()] == [102]
    with pytest.raises(ValueError, match="faulted"):
        scheduled(inbox, runtime, clock, 103, 8)
