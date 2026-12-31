import sqlite3
from dataclasses import replace
from hashlib import sha256
from io import BytesIO

import pytest
from test_boundary import RAW, C, M, Q

from grog.domain.ids import canonical_json
from grog.v2.boundary import Session
from grog.v2.ingest import ingest, snapshot

H = 3600000


def tick(seq, ms, price=10, source=None):
    return replace(
        Q,
        stamp=replace(
            Q.stamp,
            source_event_key=str(seq),
            arrival_sequence=seq,
            source_sequence=seq if source is None else source,
            event_time_ms=ms,
            source_available_ms=ms,
            received_time_ms=ms + 1,
        ),
        bid_ticks=price,
        ask_ticks=price + 1,
    )


def line(q):
    return (canonical_json([q.canonical_record(), RAW.hex(), q.payload_hash]) + "\n").encode()


def run(path, *events, manifest=M):
    data = b"".join(map(line, events))
    return ingest(path, replace(manifest, input_sha256=sha256(data).hexdigest()), BytesIO(data))


def dbrows(path, table):
    with sqlite3.connect(path) as db:
        return db.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()


def test_restart_prefix_and_sealed_retry(tmp_path):
    path = tmp_path / "s.grog2"
    events = [tick(1, 0), tick(2, 0, 15), tick(3, H - 1, 8)]
    initial = run(path, *events)
    assert snapshot(path) == initial
    assert run(path, *events) == initial
    assert not dbrows(path, "bars")
    end = run(path, tick(4, H, 90))
    bars = dbrows(path, "bars")
    assert bars == [(0, H, H + 1, 4, 10, 15, 8, 8, 3)]
    assert run(tmp_path / "one.grog2", *events, tick(4, H, 90)) == end
    run(path, tick(5, H + 1, 99))
    assert dbrows(path, "bars") == bars
    assert dbrows(path, "deliveries")[:4] == dbrows(tmp_path / "one.grog2", "deliveries")


def test_duplicate_and_conflict(tmp_path):
    path = tmp_path / "d.grog2"
    first = tick(1, 0)
    duplicate = replace(first, stamp=replace(first.stamp, arrival_sequence=2, received_time_ms=2))
    conflict = replace(duplicate, stamp=replace(duplicate.stamp, arrival_sequence=3), ask_ticks=19)
    run(path, first, duplicate, conflict, tick(4, H, source=2))
    assert [r[-2] for r in dbrows(path, "deliveries")] == [
        "accepted",
        "duplicate",
        "conflict",
        "blocked",
    ]
    assert not dbrows(path, "bars")


@pytest.mark.parametrize(
    ("second", "reason"),
    [
        (tick(2, H, source=3), "sequence gap"),
        (tick(2, 0), "receipt regression"),
        (tick(2, H, source=1), "sequence regression"),
        (replace(tick(2, H), source_flags=frozenset({"late"})), "unsupported market state"),
    ],
)
def test_break(tmp_path, second, reason):
    path = tmp_path / "q.grog2"
    run(path, tick(1, 5), second)
    assert dbrows(path, "deliveries")[-1][-2] == reason
    run(path, tick(3, H + 1))
    assert not dbrows(path, "bars")


def test_session_anchored(tmp_path):
    path = tmp_path / "s.grog2"
    m = replace(M, contract=replace(C, sessions=(Session(20, H + 100), Session(H + 200, 8000000))))
    run(
        path,
        tick(1, 20),
        tick(2, H + 19),
        tick(3, H + 20),
        tick(4, H + 200),
        tick(5, H * 2 + 200),
        manifest=m,
    )
    assert [r[0] for r in dbrows(path, "bars")] == [20, H + 200]


def test_rollback(tmp_path):
    path = tmp_path / "s.grog2"
    before = run(path, tick(1, 0))
    for data in (line(tick(2, H)), line(tick(2, H)) + b"bad", b"a" * 300000, b""):
        with pytest.raises(ValueError):
            ingest(path, M, BytesIO(data))
        assert snapshot(path) == before
    with pytest.raises(ValueError):
        run(path, tick(3, H))
    with pytest.raises(ValueError):
        run(path, tick(2, H), manifest=replace(M, max_age_ms=15))
    assert snapshot(path) == before
    assert not dbrows(path, "bars")


def test_no_legacy_database(tmp_path):
    path = tmp_path / "legacy.sqlite"
    path.write_bytes(b"untouched")
    with pytest.raises(ValueError):
        run(path, tick(1, 0))
    assert path.read_bytes() == b"untouched"


def test_partial_first_and_missing_hours(tmp_path):
    path = tmp_path / "partial.grog2"
    run(path, tick(1, 99), tick(2, H), tick(3, H * 2))
    assert [r[0] for r in dbrows(path, "bars")] == [H]
    other = tmp_path / "missing.grog2"
    assert run(other, tick(1, 0), tick(2, 2 * H))["blocked"]
    assert not dbrows(other, "bars")


def test_restart_after_failed_first_segment(tmp_path):
    path = tmp_path / "bad.grog2"
    with pytest.raises(ValueError):
        ingest(path, M, BytesIO(line(tick(1, 0))))
    assert run(path, tick(1, 0))["cursor"] == 1


def test_event_regression_without_receipt_regression(tmp_path):
    path = tmp_path / "late.grog2"
    second = tick(2, 4)
    run(path, tick(1, 5), replace(second, stamp=replace(second.stamp, received_time_ms=7)))
    assert dbrows(path, "deliveries")[-1][-2] == "event regression"


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE bars SET high=999",
        "UPDATE deliveries SET raw=X'00' WHERE seq=1",
        "UPDATE deliveries SET status='duplicate' WHERE seq=1",
        "DELETE FROM segments",
        "UPDATE checkpoint SET state='{}'",
        "DELETE FROM deliveries WHERE seq=1",
    ],
)
def test_verify_store(tmp_path, sql):
    from grog.v2.ingest import verify

    path = tmp_path / "verify.grog2"
    events = [tick(1, 0), tick(2, H)]
    manifests = []
    for event in events:
        run(path, event)
        manifests.append(replace(M, input_sha256=sha256(line(event)).hexdigest()))
    assert verify(path, iter(manifests)) == snapshot(path)
    with pytest.raises(ValueError):
        verify(path, iter(manifests[:-1]))
    with sqlite3.connect(path) as db:
        db.execute(sql)
    with pytest.raises(ValueError):
        verify(path, iter(manifests))


def test_abort_during_frame(tmp_path):
    path = tmp_path / "interrupt.grog2"
    before = run(path, tick(1, 0))

    class Broken(BytesIO):
        def readline(self, size):
            if self.tell():
                raise OSError("simulated read failure")
            return super().readline(size)

    with pytest.raises(OSError):
        ingest(path, M, Broken(line(tick(2, H))))
    assert snapshot(path) == before
    assert not dbrows(path, "bars")


def test_writer_lock(tmp_path):
    path = tmp_path / "lock.grog2"
    before = run(path, tick(1, 0))
    with sqlite3.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.OperationalError):
            run(path, tick(2, H))
    assert snapshot(path) == before


def test_process_exit_mid_transaction(tmp_path):
    """Exit after staging the boundary tick and bar but before digest check and commit."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    path = tmp_path / "crash.grog2"
    before = run(path, tick(1, 0))
    child = """
import os,sys
from pathlib import Path
from test_ingest import BytesIO, H, M, ingest, line, tick

class Crash(BytesIO):
    def readline(self, size):
        if self.tell():
            os._exit(73)
        return super().readline(size)

ingest(Path(sys.argv[1]), M, Crash(line(tick(2,H))))
"""
    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (root / "src", root / "tests/v2"))))
    proc = subprocess.run(
        [sys.executable, "-c", child, str(path)], cwd=tmp_path, env=env, timeout=20
    )
    assert proc.returncode == 73
    assert snapshot(path) == before
    assert not dbrows(path, "bars")
    assert run(path, tick(2, H)) == run(tmp_path / "clean.grog2", tick(1, 0), tick(2, H))


def test_independent_bar_oracle(tmp_path):
    import random

    rng = random.Random(71003)
    events = [tick(i + 1, i * 60000, rng.randrange(1, 99)) for i in range(121)]
    path = tmp_path / "oracle.grog2"
    for i in range(0, len(events), 17):
        run(path, *events[i : i + 17])
    expected = []
    for start in [0, H]:
        prices = [q.bid_ticks for q in events if start <= q.stamp.event_time_ms < start + H]
        expected.append(
            (
                start,
                start + H,
                start + H + 1,
                (start + H) // 60000 + 1,
                prices[0],
                max(prices),
                min(prices),
                prices[-1],
                len(prices),
            )
        )
    assert dbrows(path, "bars") == expected


def test_missing_whole_session_blocks(tmp_path):
    m = replace(
        M,
        contract=replace(
            C, sessions=(Session(0, 100), Session(101, H + 101), Session(H + 200, 8000000))
        ),
    )
    assert run(tmp_path / "gap.grog2", tick(1, 0), tick(2, H + 200), manifest=m)["blocked"]


def test_session_index_boundaries():
    c = replace(C, sessions=(Session(5, 10), Session(20, 30)))
    assert [c.session_index(t) for t in (0, 5, 9, 10, 19, 20, 29, 30)] == [
        -1,
        0,
        0,
        -1,
        -1,
        1,
        1,
        -1,
    ]
