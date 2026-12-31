"""B1 verified quote projection for a later causal comparator/controller."""

import sqlite3
from contextlib import closing
from dataclasses import replace
from io import BytesIO

import pytest
from test_research_input import Case, H, W, full, source_for, tick, wire

from grog.v2.ingest import ingest, open_verified_replay, verify_bars
from grog.v2.research_input import open_epoch_replay


def replay(case, **overrides):
    args = dict(expected_tip=case.tip, root=case.root, max_bytes=case.max_bytes,
                source=case.source, sessions=case.sessions)
    args.update(overrides)
    return open_epoch_replay(case.registry, case.manifest.key, **args)


def store(tmp_path, events):
    data = b"".join(map(wire, events))
    manifest = source_for(data)
    path = tmp_path / "quotes.grog2"
    state = ingest(path, manifest, BytesIO(data))
    return path, manifest, state, len(data)


def test_epoch_replay_matches_existing_projection_and_exact_events(tmp_path):
    events = full()
    case = Case(tmp_path, events)
    expected = case.read()
    with replay(case) as (epoch, quotes):
        assert epoch == expected
        assert tuple(quotes) == tuple(events)
        assert tuple(quotes) == ()
    with replay(case) as (epoch, quotes):
        assert epoch == expected and tuple(quotes) == tuple(events)


def test_duplicates_do_not_become_market_events_or_resequence(tmp_path):
    q = tick(1, 0)
    dup = replace(q, stamp=replace(q.stamp, arrival_sequence=2, received_time_ms=2))
    accepted = [q, tick(3, H, source=2), tick(4, 2 * H, source=3), tick(5, 3 * H, source=4)]
    case = Case(tmp_path, [q, dup, *accepted[1:]])
    with replay(case) as (epoch, quotes):
        actual = tuple(quotes)
        assert actual == tuple(accepted)
        assert [q.stamp.arrival_sequence for q in actual] == [1, 3, 4, 5]
        assert [bar.seq for bar in epoch.bars] == [3, 4, 5]
        assert epoch.bars[0].n == 1


def test_equal_clock_distinct_observations_preserve_depth(tmp_path):
    events = [replace(tick(1, 0), bid_size_steps=0, ask_size_steps=7),
              replace(tick(2, 0, 12), bid_size_steps=None, ask_size_steps=0),
              tick(3, H), tick(4, 2 * H), tick(5, 3 * H)]
    with replay(Case(tmp_path, events)) as (epoch, quotes):
        assert tuple(quotes) == tuple(events)
        assert epoch.bars[0].n == 2
        assert epoch.bars[0].close == 12


def test_multiple_segments_and_identical_retry(tmp_path):
    events = full()
    first, second = (b"".join(map(wire, part)) for part in (events[:2], events[2:]))
    pins = (source_for(first), source_for(second))
    path = tmp_path / "multi.grog2"
    ingest(path, pins[0], BytesIO(first))
    state = ingest(path, pins[1], BytesIO(second))
    assert ingest(path, pins[0], BytesIO(first)) == state
    with open_verified_replay(path, pins, max_bars=3,
                              max_bytes=len(first) + len(second)) as (actual, rows, quotes):
        assert actual == state and len(rows) == 3
        assert tuple(quotes) == tuple(events)


def test_early_exit_closes_single_pass_stream(tmp_path):
    events = full()
    case = Case(tmp_path, events)
    with replay(case) as (_, quotes):
        assert next(quotes) == events[0]
    with pytest.raises(StopIteration):
        next(quotes)
    with pytest.raises(RuntimeError, match="abort consumer"):
        with replay(case) as (_, quotes):
            assert next(quotes) == events[0]
            raise RuntimeError("abort consumer")
    with pytest.raises(StopIteration):
        next(quotes)


def test_open_terminal_bar_quotes_remain_observations_not_bars(tmp_path):
    events = full()[:-1]
    with replay(Case(tmp_path, events)) as (epoch, quotes):
        assert tuple(quotes) == tuple(events)
        assert len(epoch.bars) == 2 and epoch.unfinalized_start == 2 * H


@pytest.mark.parametrize("extra", [tick(6, W.end), tick(6, W.end - 1, receipt=W.end)])
def test_invalid_future_tail_never_yields_verified_prefix(tmp_path, extra):
    case = Case(tmp_path, full() + [extra])
    with pytest.raises(ValueError, match="outside partition"), replay(case):
        pytest.fail("invalid partition exposed a prefix")


def test_missing_scheduled_tail_never_yields_verified_prefix(tmp_path):
    with pytest.raises(ValueError, match="unobserved scheduled tail"), replay(
        Case(tmp_path, full()[:-2])
    ):
        pytest.fail("incomplete coverage exposed a prefix")


def test_blocked_store_never_yields_verified_prefix(tmp_path):
    path, pin, state, size = store(tmp_path, [tick(1, 0), tick(2, 2 * H)])
    assert state["blocked"]
    with pytest.raises(ValueError, match="blocked B1 replay"), open_verified_replay(
        path, (pin,), max_bars=3, max_bytes=size
    ):
        pytest.fail("blocked store exposed a prefix")


@pytest.mark.parametrize("bounds", [dict(max_bars=0), dict(max_bars=True),
                                    dict(max_bytes=0), dict(max_bytes=True)])
def test_invalid_projection_limits_rejected(tmp_path, bounds):
    path, pin, _, size = store(tmp_path, full())
    kwargs = dict(max_bars=3, max_bytes=size)
    kwargs.update(bounds)
    with pytest.raises(ValueError, match="positive .* bound"), open_verified_replay(
        path, (pin,), **kwargs
    ):
        pytest.fail("invalid limits exposed a prefix")


def test_projection_byte_and_bar_caps_are_enforced_before_yield(tmp_path):
    path, pin, _, size = store(tmp_path, full())
    for max_bars, max_bytes, reason in ((3, size - 1, "byte bound"),
                                        (2, size, "bar projection exceeds bound")):
        with pytest.raises(ValueError, match=reason), open_verified_replay(
            path, (pin,), max_bars=max_bars, max_bytes=max_bytes
        ):
            pytest.fail("exceeded bound exposed a prefix")


def test_spool_uses_verified_snapshot_not_later_store(tmp_path):
    events = full()
    path, pin, state, size = store(tmp_path, events)
    with closing(sqlite3.connect(path)) as writer, writer:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)

        def pins():
            writer.execute("UPDATE bars SET high=999 WHERE start=0")
            writer.commit()
            yield pin

        with open_verified_replay(path, pins(), max_bars=3, max_bytes=size) as (
            actual, rows, quotes
        ):
            assert actual == state and rows[0][5] == 12
            writer.execute("UPDATE deliveries SET record='invalid' WHERE seq=1")
            writer.commit()
            assert tuple(quotes) == tuple(events)
    with pytest.raises(ValueError):
        verify_bars(path, (pin,), max_bars=3)


def test_late_projection_mismatch_does_not_expose_spooled_rows(tmp_path):
    path, pin, _, size = store(tmp_path, full())
    with closing(sqlite3.connect(path)) as writer, writer:
        writer.execute("UPDATE bars SET high=999 WHERE start=0")
    with pytest.raises(ValueError, match="bars divergence"), open_verified_replay(
        path, (pin,), max_bars=3, max_bytes=size
    ):
        pytest.fail("spooled observations escaped failed bar verification")


def test_verified_duplicate_callback_is_ordered_and_byte_bounded(tmp_path):
    q = tick(1, 0)
    duplicate = replace(q, stamp=replace(q.stamp, arrival_sequence=2, received_time_ms=2))
    last = tick(3, H, source=2)
    path, source, _, size = store(tmp_path, [q, duplicate, last])
    seen = []
    with pytest.raises(ValueError, match="byte bound"), open_verified_replay(
        path, [source], max_bytes=size - 1, max_bars=1, on_duplicate=seen.append,
    ):
        pytest.fail()
    with open_verified_replay(path, [source], max_bytes=size, max_bars=1,
                              on_duplicate=seen.append) as (_, _, events):
        assert next(events) == q and not seen
        assert next(events) == last and seen == [duplicate]
