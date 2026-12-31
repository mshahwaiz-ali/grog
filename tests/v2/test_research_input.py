"""Synthetic cross-boundary checks using real B1 ingestion and research registry."""

import sqlite3
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from time import perf_counter

import pytest

from grog.domain.ids import canonical_json
from grog.v2 import research as r
from grog.v2.boundary import Contract, Manifest, Session
from grog.v2.domain import (
    EventStamp,
    InstrumentGrid,
    InstrumentIdentity,
    QuoteEvent,
    SourceStream,
    StreamRole,
)
from grog.v2.ingest import ingest, verify, verify_bars
from grog.v2.research_input import (
    _schedule,
    calendar_pin,
    contract_boundary,
    contract_pin,
    read_epoch,
    scope_pin,
    session_rewarm,
)
from grog.v2.strategy import HOUR, Features, Rule, SessionWindow, Strategy

H = HOUR
RAW = b"adapter synthetic fixture"
STREAM = SourceStream("fixture", "adapter", StreamRole.SYNTHETIC)
GRID = InstrumentGrid(InstrumentIdentity("SIM", "X", "C1", "fake", "local"), "1",
                      "USD", Decimal(".1"), Decimal("1"), 100_000 * H)
DEFAULT = (SessionWindow(0, 3 * H + 100, 3 * H + 50),)
W = r.Window(0, 3 * H + 100)


def digest(data):
    return sha256(data).hexdigest()


def tick(n, at, bid=10, *, receipt=None, source=None):
    return QuoteEvent(EventStamp(STREAM, str(n), at, at + 1 if receipt is None else receipt,
                                 n, digest(RAW), n if source is None else source, at),
                      GRID, bid, bid + 1)


def wire(q):
    return (canonical_json([q.canonical_record(), RAW.hex(), q.payload_hash]) + "\n").encode()


def source_for(data, sessions=DEFAULT, **changes):
    c = Contract(GRID, "A", "USD", "USD", Decimal("1"), 1, 10, 1, 10_000, 0,
                 GRID.expiry_ms, 0, "fee", "tax", "margin", "daily", "limits", "caps",
                 "calendar", tuple(Session(s.start, s.end) for s in sessions))
    return Manifest(STREAM, replace(c, **changes), "adapter1", 10, digest(data))


class Case:
    def __init__(self, tmp, events, *, window=W, sessions=DEFAULT, source=None,
                 phase=r.Phase.TRAIN, evidence=r.Evidence.SYNTHETIC, wrong_contract=False,
                 event_calendar=None):
        data = events if isinstance(events, bytes) else b"".join(map(wire, events))
        self.source = source or source_for(data, sessions)
        self.sessions = sessions
        self.event_calendar = event_calendar
        self.root = tmp / "development"
        self.root.mkdir(parents=True)
        self.path = self.root / digest(data)
        self.path.write_bytes(data)
        p = r.Partition(window, digest(data))
        if phase is r.Phase.TRAIN:
            fold = r.Fold(p, r.Partition(r.Window(window.end + H, window.end + 2 * H), "1" * 64))
        else:
            fold = r.Fold(r.Partition(r.Window(0, window.start - H), "1" * 64), p)
        holdout = r.Partition(r.Window(fold.forward.window.end + H,
                                       fold.forward.window.end + 2 * H), digest(b"sealed"))
        (self.root / holdout.digest).write_bytes(b"sealed")
        strategy = Strategy(Rule.S2).key
        pins = dict.fromkeys(r.PIN_NAMES, "a" * 64)
        pins.update(calendar=calendar_pin(self.source, sessions, event_calendar=event_calendar),
                    strategy=strategy,
                    contract="0" * 64 if wrong_contract else contract_pin(self.source))
        m = r.Manifest("b" * 64, "first", phase, 0, p.digest, evidence, "c" * 40,
                       tuple((k, pins[k]) for k in r.PIN_NAMES), 4201)
        plan = r.Plan("d" * 64, scope_pin(self.source), pins["calendar"], H, (fold,), holdout,
                      (strategy,), (m.profile,), strategy)
        self.manifest = replace(m, plan=plan.key)
        self.registry = r.Registry.create(tmp / "registry.grogresearch", plan)
        self.tip = self.registry.begin(self.manifest, expected_tip=plan.key)
        self.max_bytes = len(data) + 1

    def read(self, **overrides):
        args = dict(expected_tip=self.tip, root=self.root, max_bytes=self.max_bytes,
                    source=self.source, sessions=self.sessions,
                    event_calendar=self.event_calendar)
        args.update(overrides)
        return read_epoch(self.registry, self.manifest.key, **args)


def full():
    return [tick(1, 0, 10), tick(2, H - 1, 12, receipt=H - 1), tick(3, H, 15),
            tick(4, 2 * H, 20), tick(5, 3 * H, 90)]


def test_verified_ohlc_availability_and_provenance(tmp_path):
    case = Case(tmp_path, full())
    result = case.read()
    assert result == case.read()
    assert result.input_digest == case.manifest.input_digest
    assert result.manifest == case.source.fingerprint
    assert result.registry_tip == case.tip
    assert result.expected_bars == 3 and result.unfinalized_start is None
    assert [(b.start, b.end, b.available, b.seq, b.open, b.high, b.low, b.close, b.n)
            for b in result.bars] == [
        (0, H, H + 1, 3, 10, 12, 10, 12, 2),
        (H, 2 * H, 2 * H + 1, 4, 15, 15, 15, 15, 1),
        (2 * H, 3 * H, 3 * H + 1, 5, 20, 20, 20, 20, 1),
    ]
    frames = tuple(result.frames())
    assert len(frames) == 3 and not any(f.ready for f in frames)
    assert frames[-1].expires == 3 * H + 50
    assert result.last_receipt_ms == 3 * H + 1
    result.check_label(H + 1, W.end - 1)
    for decision, resolved in ((H + 1, W.end), (H + 1, H), (W.end, W.end), (-1, H)):
        with pytest.raises(ValueError):
            result.check_label(decision, resolved)
    assert case.registry.view(case.tip).attempts[0].outcome is None


def test_two_segments_match_one_file_and_skip_the_gap(tmp_path):
    events = full()
    left, right = events[:3], events[3:]
    files = [b"".join(map(wire, part)) for part in (left, right)]
    sources = [source_for(files[0])]
    sources.append(replace(sources[0], input_sha256=digest(files[1])))
    root = tmp_path / "development"
    root.mkdir()
    for blob in files:
        (root / digest(blob)).write_bytes(blob)
    pin = r.input_pin(tuple(digest(blob) for blob in files))
    part = r.Partition(W, pin)
    fold = r.Fold(part, r.Partition(r.Window(W.end + H, W.end + 2 * H), "1" * 64))
    holdout = r.Partition(r.Window(fold.forward.window.end + H,
                                   fold.forward.window.end + 2 * H), digest(b"sealed"))
    strategy = Strategy(Rule.S2).key
    pins = dict.fromkeys(r.PIN_NAMES, "a" * 64)
    pins.update(calendar=calendar_pin(sources[0], DEFAULT), strategy=strategy,
                contract=contract_pin(sources[0]))
    manifest = r.Manifest("b" * 64, "segments", r.Phase.TRAIN, 0, pin, r.Evidence.SYNTHETIC,
                          "c" * 40, tuple((key, pins[key]) for key in r.PIN_NAMES), 4201)
    plan = r.Plan("d" * 64, scope_pin(sources[0]), pins["calendar"], H, (fold,), holdout,
                  (strategy,), (manifest.profile,), strategy)
    manifest = replace(manifest, plan=plan.key)
    registry = r.Registry.create(tmp_path / "registry.grogresearch", plan)
    tip = registry.begin(manifest, expected_tip=plan.key)
    started = perf_counter()
    result = read_epoch(registry, manifest.key, expected_tip=tip, root=root,
                        max_bytes=sum(map(len, files)) + 1, source=sources[0], sessions=DEFAULT,
                        segments=tuple(sources))
    assert perf_counter() - started < 1
    assert result.input_digest == pin != digest(files[0])
    assert [bar.start for bar in result.bars] == [0, H, 2 * H]
    changed = replace(sources[1], contract=replace(sources[1].contract, account="B"))
    with pytest.raises(ValueError, match="overlapping contract"):
        read_epoch(registry, manifest.key, expected_tip=tip, root=root,
                   max_bytes=sum(map(len, files)) + 1, source=sources[0], sessions=DEFAULT,
                   segments=(sources[0], changed))
    sessions = (SessionWindow(0, 2 * H, 2 * H - 1), SessionWindow(4 * H, 6 * H, 6 * H - 1))
    selected, starts = _schedule(r.Window(0, 6 * H), sessions)
    assert [item.start for item in selected] == [0, 4 * H]
    assert starts == (0, H, 4 * H, 5 * H)


def test_segments_drive_decisions_walk_and_reject_holdout(tmp_path):
    import json

    from test_risk import S

    from grog.v2.accounting import Book
    from grog.v2.decision_stream import open_decisions
    from grog.v2.evaluation import Friction, Stress
    from grog.v2.ledger import create_empty
    from grog.v2.research import run_registered_walk
    from grog.v2.risk import Gate, Policy
    from grog.v2.strategy import Rule, Strategy
    from grog.v2.trial_entry import simulator_pin
    from grog.v2.trial_run import commit_trial, prepare_trial

    events = full()
    parts = [b"".join(map(wire, events[:3])), b"".join(map(wire, events[3:]))]
    contract = replace(source_for(parts[0]).contract, settlement="variation-v1",
                       fees="aggregate-half-up-v1", tax="zero-v1", margin="fixed-v1")
    sources = [replace(source_for(parts[0]), contract=contract)]
    sources.append(replace(sources[0], input_sha256=digest(parts[1])))
    outside = wire(tick(1, 0))
    forward_source = replace(sources[0], input_sha256=digest(outside))
    root = tmp_path / "development"
    root.mkdir()
    for blob in (*parts, outside):
        (root / digest(blob)).write_bytes(blob)
    strategy = Strategy(Rule.S2)
    book = Book(contract, "walk", Decimal(100000), Decimal(".01"), Decimal(25), 10)
    policy = Policy(book, 10, 10, 400, 0, 500)
    friction = Friction(Stress.BASE, 1, 10, 0, 1, 1)
    pin = r.input_pin((sources[0].input_sha256, sources[1].input_sha256))
    train = r.Partition(W, pin)
    forward = r.Partition(r.Window(W.end + H, W.end + 2 * H), forward_source.input_sha256)
    fold = r.Fold(train, forward)
    holdout = r.Partition(r.Window(forward.window.end + H, forward.window.end + 2 * H),
                          digest(b"sealed"))
    (root / holdout.digest).write_bytes(b"sealed")
    pins = dict.fromkeys(r.PIN_NAMES, "a" * 64)
    pins.update(calendar=calendar_pin(sources[0], DEFAULT), strategy=strategy.key,
                contract=contract_pin(sources[0]), policy=policy.key,
                simulator=simulator_pin(friction, False, checked=True))
    rows = []
    cells = (("train", r.Phase.TRAIN, train), ("forward", r.Phase.FORWARD, forward))
    for attempt, phase, part in cells:
        rows.append(r.Manifest("b" * 64, attempt, phase, 0, part.digest, r.Evidence.SYNTHETIC,
                               "c" * 40, tuple((key, pins[key]) for key in r.PIN_NAMES), 4201))
    plan = r.Plan("d" * 64, scope_pin(sources[0]), pins["calendar"], H, (fold,), holdout,
                  (strategy.key,), (rows[0].profile,), strategy.key)
    rows = [replace(item, plan=plan.key) for item in rows]
    registry = r.Registry.create(tmp_path / "registry.grogresearch", plan)
    tip = plan.key
    for item in rows:
        tip = registry.begin(item, expected_tip=tip)
    with open_decisions(registry, rows[0].key, expected_tip=tip, root=root,
                        max_bytes=sum(map(len, parts)) + 1, source=sources[0], sessions=DEFAULT,
                        strategy=strategy, segments=tuple(sources)) as steps:
        assert len(tuple(steps)) == len(events)
    with pytest.raises(ValueError, match="holdout segment"):
        read_epoch(registry, rows[0].key, expected_tip=tip, root=root,
                   max_bytes=sum(map(len, parts)) + len(outside) + 1, source=sources[0],
                   sessions=DEFAULT, segments=(sources[0], replace(
                       sources[1], input_sha256=holdout.digest)))

    def replay(active, attempt, expected):
        cell = tmp_path / attempt.attempt
        cell.mkdir()
        gate = Gate.create(cell / "trial.grogrisk", policy)
        create_empty(cell / "opening.grogledger", book)
        snapshot = replace(S, scope=book.scope)
        selected = sources if attempt.phase is r.Phase.TRAIN else None
        prepared = prepare_trial(
            active, attempt.key, expected_tip=expected, artifacts=cell, root=root,
            max_bytes=sum(map(len, parts)) + 1, source=sources[0] if selected else forward_source,
            sessions=DEFAULT, strategy=strategy, friction=friction, short_allowed=False, gate=gate,
            ledger=cell / "opening.grogledger", snapshot=snapshot,
            segments=tuple(sources) if selected else None)
        return commit_trial(active, prepared, artifacts=cell).tip, cell

    tip, results = run_registered_walk(registry, tip, replay)
    assert [(phase, outcome) for _, phase, outcome, _ in results] == [
        (r.Phase.TRAIN, r.Outcome.COMPLETE), (r.Phase.FORWARD, r.Outcome.FAILED)]
    assert all(item.outcome is not None for item in registry.view(tip).attempts)
    train_body = json.loads(next((tmp_path / "train").iterdir()).read_bytes())
    assert train_body["schema"] == "checked-h1-result-v1" and train_body["reason"] == "no signal"
    assert "economics" not in train_body and train_body["qualified"] is False


def test_later_contract_rewarms_and_keeps_cash_continuous(tmp_path):
    from dataclasses import asdict

    from grog.v2.domain import _digest
    from grog.v2.strategy import Rule, Strategy
    first_events = [tick(1, 0), tick(2, H - 1), tick(3, H)]
    second_events = [tick(4, 2 * H), tick(5, 3 * H - 1), tick(6, 3 * H)]
    files = [b"".join(map(wire, first_events)), b"".join(map(wire, second_events))]
    early = (SessionWindow(0, 2 * H, 2 * H - 1),)
    late = (SessionWindow(2 * H, 4 * H, 4 * H - 1),)
    first = replace(source_for(files[0], sessions=early).contract, valid_until=2 * H)
    second = replace(first, valid_from=2 * H, known_at=2 * H, valid_until=4 * H,
                     sessions=(Session(2 * H, 4 * H),))
    sources = [replace(source_for(files[0], sessions=early), contract=first)]
    sources.append(replace(source_for(files[1], sessions=late), contract=second,
                           input_sha256=digest(files[1])))
    root = tmp_path / "development"
    root.mkdir()
    for blob in files:
        (root / digest(blob)).write_bytes(blob)
    sessions = early + late
    pin = r.input_pin(tuple(item.input_sha256 for item in sources))
    part = r.Partition(r.Window(0, 4 * H), pin)
    fold = r.Fold(part, r.Partition(r.Window(5 * H, 6 * H), "1" * 64))
    holdout = r.Partition(r.Window(7 * H, 8 * H), digest(b"sealed"))
    strategy = Strategy(Rule.S2).key
    calendar = _digest(["g01-b1-calendar-v2", [asdict(item) for item in sessions]])
    pins = dict.fromkeys(r.PIN_NAMES, "a" * 64)
    pins.update(calendar=calendar, strategy=strategy, contract=contract_pin(sources[0]))
    manifest = r.Manifest("b" * 64, "transition", r.Phase.TRAIN, 0, pin, r.Evidence.SYNTHETIC,
                          "c" * 40, tuple((key, pins[key]) for key in r.PIN_NAMES), 4201)
    plan = r.Plan("d" * 64, scope_pin(sources[0]), calendar, H, (fold,), holdout, (strategy,),
                  (manifest.profile,), strategy)
    manifest = replace(manifest, plan=plan.key)
    registry = r.Registry.create(tmp_path / "registry.grogresearch", plan)
    tip = registry.begin(manifest, expected_tip=plan.key)
    # One B1 store has one stream policy. A changed contract cannot be appended to it.
    with pytest.raises(ValueError, match="changed stream policy"):
        read_epoch(registry, manifest.key, expected_tip=tip, root=root,
                   max_bytes=sum(map(len, files)) + 1, source=sources[0], sessions=sessions,
                   segments=tuple(sources))
    assert contract_boundary(first, second)["cash"] == "continuous"
    assert contract_boundary(first, second)["rewarm"] is True


def test_contract_gap_and_session_gap_require_a_flat_rewarm():
    first = replace(source_for(b"one", sessions=(SessionWindow(0, 2 * H, 2 * H - 1),)).contract,
                    valid_until=4 * H)
    later = replace(first, valid_from=4 * H, known_at=4 * H, valid_until=8 * H,
                    sessions=(Session(4 * H, 6 * H),))
    assert contract_boundary(first, later) == {
        "flat": True, "rewarm": True, "cash": "continuous", "gap_ms": 0}
    with pytest.raises(ValueError, match="overlapping contract"):
        contract_boundary(first, replace(later, valid_from=first.valid_until - 1))
    assert session_rewarm(SessionWindow(0, H, H - 1), SessionWindow(H, 2 * H, 2 * H - 1)) is False
    assert session_rewarm(SessionWindow(0, H, H - 1),
                          SessionWindow(2 * H, 3 * H, 3 * H - 1)) is True


def test_no_eof_flush_and_unobserved_tail_rejected(tmp_path):
    case = Case(tmp_path / "one", full()[:-1])
    result = case.read()
    assert result.expected_bars == 3
    assert result.unfinalized_start == 2 * H
    assert len(result.bars) == 2
    missing = Case(tmp_path / "two", full()[:-2])
    with pytest.raises(ValueError, match="unobserved scheduled tail"):
        missing.read()


def test_future_append_preserves_prefix_not_input_seal(tmp_path):
    first = Case(tmp_path / "one", full()[:-1]).read()
    extended = full()[:-1] + [tick(5, 2 * H + 2, 900), tick(6, 3 * H, 90)]
    later = Case(tmp_path / "two", extended).read()
    assert first.input_digest != later.input_digest
    assert first.delivery_chain != later.delivery_chain
    assert first.scope == later.scope
    assert tuple(first.frames()) == tuple(later.frames())[:2]
    assert later.bars[-1].high == 900


def test_partial_head_and_cutoff_preserve_original_anchor(tmp_path):
    sessions = (SessionWindow(0, 5 * H, 5 * H - 50),)
    window = r.Window(10, 3 * H + 100)
    events = [tick(1, 10), tick(2, H, 11), tick(3, 2 * H, 12), tick(4, 3 * H, 13)]
    result = Case(tmp_path, events, window=window, sessions=sessions).read()
    assert result.start_at == H
    assert [b.start for b in result.bars] == [H, 2 * H]
    assert result.sessions == (SessionWindow(0, window.end, window.end - 50),)
    assert tuple(result.frames())[-1].expires == window.end - 50


def test_scheduled_break_late_watermark_never_backdated(tmp_path):
    sessions = (SessionWindow(0, H, H - 20), SessionWindow(2 * H, 3 * H + 100, 3 * H + 50))
    result = Case(tmp_path, [tick(1, 0), tick(2, 2 * H, 20), tick(3, 3 * H, 30)],
                  sessions=sessions).read()
    first, second = tuple(result.frames())
    assert first.bar.available == 2 * H + 1 and first.expires == H - 20
    assert second.bar.start == 2 * H and second.count == 2


def test_forward_partition_and_independent_feature_oracle(tmp_path):
    start = 20 * H
    sessions = (SessionWindow(start, start + 120 * H + 100, start + 120 * H + 50),)
    window = r.Window(start, sessions[0].end)
    events = [tick(i + 1, start + i * H, 10 + (i * 17) % 91) for i in range(121)]
    result = Case(tmp_path, events, sessions=sessions, window=window,
                  phase=r.Phase.FORWARD).read()
    assert len(result.bars) == 120
    oracle = Features(result.scope, result.sessions, start_at=start)
    for i, frame in enumerate(result.frames()):
        ref = oracle.push(result.bars[i])
        assert frame.tip == ref.tip and frame.cross == ref.cross
        assert frame.ready == ref.ready and frame.channels == ref.channels
        if ref.atr is not None:
            assert frame.distances == tuple(ref.stop_distance(m) for m in (3, 4, 5))
        assert frame.bar.close == 10 + (i * 17) % 91
    assert frame.ready


def test_duplicate_checked_but_not_counted(tmp_path):
    q = tick(1, 0)
    dup = replace(q, stamp=replace(q.stamp, arrival_sequence=2, received_time_ms=2))
    events = [q, dup, tick(3, H, source=2), tick(4, 2 * H, source=3), tick(5, 3 * H, source=4)]
    result = Case(tmp_path, events).read()
    assert result.bars[0].n == 1 and result.bars[0].seq == 3


@pytest.mark.parametrize("events", [
    [tick(1, 5), tick(2, H), tick(3, 2 * H), tick(4, 3 * H)],  # missing anchor
    [tick(1, 0), tick(2, 2 * H)],  # missing scheduled hour
    [tick(1, 0), tick(2, H, source=3)],  # source gap
    [tick(1, 0), replace(tick(2, H), source_flags=frozenset({"late"}))],
    [tick(1, 0), tick(2, H, receipt=H - 1)],  # clock conflict
    [tick(1, 0), tick(2, H, receipt=H + 11)],  # stale receipt
    [tick(1, 0), replace(tick(2, H), grid=replace(GRID, version="2"))],
])
def test_invalid_epoch_cannot_emit_even_valid_prefix(tmp_path, events):
    with pytest.raises(ValueError):
        Case(tmp_path, events).read()


@pytest.mark.parametrize("events", [
    full() + [tick(6, W.end)],
    full() + [tick(6, W.end - 1, receipt=W.end)],
    full() + [replace(full()[-1], stamp=replace(full()[-1].stamp, arrival_sequence=6,
                                                received_time_ms=W.end))],
])
def test_pinned_bytes_with_future_or_late_observation_rejected(tmp_path, events):
    case = Case(tmp_path, events)
    with pytest.raises(ValueError, match="outside partition"):
        case.read()


def test_pre_partition_observation_rejected(tmp_path):
    case = Case(tmp_path, full(), window=r.Window(1, W.end))
    with pytest.raises(ValueError):
        case.read()


@pytest.mark.parametrize("kind", ["scope", "calendar", "digest", "tip", "size", "file", "finished"])
def test_registration_and_file_pins(tmp_path, kind):
    case = Case(tmp_path, full())
    kwargs = {}
    if kind == "scope":
        kwargs["source"] = replace(case.source, max_age_ms=20)
    elif kind == "calendar":
        kwargs["sessions"] = (replace(DEFAULT[0], flatten_at=DEFAULT[0].flatten_at - 1),)
    elif kind == "digest":
        kwargs["source"] = replace(case.source, input_sha256="a" * 64)
    elif kind == "tip":
        kwargs["expected_tip"] = case.registry.plan.key
    elif kind == "size":
        kwargs["max_bytes"] = 1
    elif kind == "file":
        case.path.write_bytes(case.path.read_bytes() + b"!")
    else:
        case.tip = case.registry.finish(case.manifest.key, r.Outcome.ABORTED, "0" * 64,
                                        "fixture", expected_tip=case.tip)
    with pytest.raises(ValueError):
        case.read(**kwargs)


@pytest.mark.parametrize(
    "changes", [{"wrong_contract": True}, {"evidence": r.Evidence.EXPLORATORY}]
)
def test_reject_unbound_contract_or_non_synthetic_attempt(tmp_path, changes):
    with pytest.raises(ValueError, match="registered synthetic scope"):
        Case(tmp_path, full(), **changes).read()


def test_contract_known_at_boundary(tmp_path):
    data = b"".join(map(wire, full()))
    case = Case(tmp_path, data, source=source_for(data, known_at=1))
    with pytest.raises(ValueError, match="contract validity or known-at"):
        case.read()


def test_contract_end_boundary(tmp_path):
    data = b"".join(map(wire, full()))
    case = Case(tmp_path, data, source=source_for(data, valid_until=W.end),
                window=r.Window(0, W.end + 1))
    with pytest.raises(ValueError, match="contract validity or known-at"):
        case.read()


def test_malformed_canonical_file_rejected_before_ingest(tmp_path):
    case = Case(tmp_path, b"{}\n")
    with pytest.raises(ValueError, match="invalid segment frame"):
        case.read()


def test_epoch_cap_fails_before_reading(tmp_path):
    sessions = (SessionWindow(0, 50_001 * H, 50_001 * H - 1),)
    case = Case(tmp_path, full(), window=r.Window(0, sessions[0].end), sessions=sessions)
    with pytest.raises(ValueError, match="epoch cap"):
        case.read()


def test_verify_bars_bound_and_original_verify(tmp_path):
    data = b"".join(map(wire, full()))
    manifest = source_for(data)
    path = tmp_path / "data.grog2"
    initial = ingest(path, manifest, BytesIO(data))
    assert verify(path, (manifest,)) == initial
    state, rows = verify_bars(path, (manifest,), max_bars=3)
    assert state == initial and len(rows) == 3
    for bound in (2, 0, True):
        with pytest.raises(ValueError):
            verify_bars(path, (manifest,), max_bars=bound)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE bars SET high=999")
    with pytest.raises(ValueError, match="bars divergence"):
        verify_bars(path, (manifest,), max_bars=3)


def test_projection_never_reads_new_snapshot_after_verification(tmp_path):
    data = b"".join(map(wire, full()))
    manifest = source_for(data)
    path = tmp_path / "data.grog2"
    initial = ingest(path, manifest, BytesIO(data))
    # Fault injection only: switch the disposable source to WAL so a concurrent
    # tamper can commit after verification has opened its read snapshot.
    with closing(sqlite3.connect(path)) as writer, writer:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)

        def pins():
            writer.execute("UPDATE bars SET high=999 WHERE start=0")
            writer.commit()
            yield manifest

        state, rows = verify_bars(path, pins(), max_bars=3)
        assert state == initial and rows[0][5] == 12
        assert writer.execute("SELECT high FROM bars WHERE start=0").fetchone() == (999,)
    with pytest.raises(ValueError, match="bars divergence"):
        verify_bars(path, (manifest,), max_bars=3)


def test_short_partition_with_only_observed_open_bar(tmp_path):
    result = Case(tmp_path, [tick(1, 0)], window=r.Window(0, H)).read()
    assert result.expected_bars == 1 and result.unfinalized_start == 0
    assert result.bars == () and tuple(result.frames()) == ()


def test_partition_without_full_bar_fails(tmp_path):
    case = Case(tmp_path, [tick(1, 0)], window=r.Window(0, H - 1))
    with pytest.raises(ValueError, match="no scheduled full bars"):
        case.read()


def test_unrepresentable_flatten_lead_fails_closed(tmp_path):
    sessions = (SessionWindow(0, 3 * H, H),)
    case = Case(tmp_path, [tick(1, 0)], window=r.Window(0, H), sessions=sessions)
    with pytest.raises(ValueError, match="preserve flatten lead"):
        case.read()


def test_changed_calendar_anchor_rejected(tmp_path):
    case = Case(tmp_path, full())
    with pytest.raises(ValueError, match="calendar differs"):
        case.read(sessions=(replace(DEFAULT[0], start=1),))
