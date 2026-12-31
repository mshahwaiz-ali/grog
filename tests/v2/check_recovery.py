"""Run offline with PYTHONPATH=src. Bounded SQLite fault and transaction measurements."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from test_lifecycle import MANIFEST, Action, quote, report, start

from grog.v2.lifecycle import Lifecycle
from grog.v2.risk import Gate


class LimitedGate(Gate):
    """Exhaust only this disposable database's page quota."""

    @contextmanager
    def _transaction(self, create=False):
        with super()._transaction(create) as db:
            pages = db.execute("PRAGMA page_count").fetchone()[0]
            db.execute(f"PRAGMA max_page_count={pages}")
            db.execute(
                "CREATE TEMP TRIGGER exhaust AFTER INSERT ON reports BEGIN "
                "INSERT INTO audit(reason,at) VALUES(zeroblob(1048576),0); END"
            )
            yield db


def disk_fault(path):
    life = start(path)
    before = life.apply(report(life, 1, Action.ACK))
    limited = Lifecycle(LimitedGate(life.gate.path, life.gate.policy), life.token)
    try:
        limited.quote(MANIFEST, quote(1, 1002, qty=2))
    except sqlite3.Error as error:
        if error.sqlite_errorcode != sqlite3.SQLITE_FULL:
            raise
    else:
        raise RuntimeError("fault was not exercised")
    if life.view() != before or life.gate.status().attempts != 1:
        raise RuntimeError("partial commit")
    state = life.gate.recover(1003)
    if not state.halted or state.reserved != 3000 or state.attempts != 1:
        raise RuntimeError("bad recovery")
    print("SQLITE_FULL: original projection unchanged, disarmed recovery, one attempt")


def main():
    times = {"ack": [], "entry": [], "stop": [], "backup": []}
    tips = set()
    for _ in range(50):
        with TemporaryDirectory() as root:
            path = Path(root)
            life = start(path)
            t = perf_counter_ns()
            life.apply(report(life, 1, Action.ACK))
            u = perf_counter_ns()
            life.quote(MANIFEST, quote(1, 1002, qty=2))
            v = perf_counter_ns()
            end = life.quote(MANIFEST, quote(2, 1004, 9000, 9001, 2))
            w = perf_counter_ns()
            restored = life.backup(path / "restore.grogrisk", end.tip, 1005)
            x = perf_counter_ns()
            replay = restored.view()
            if (
                end.cash != 99772
                or replay.cash != end.cash
                or replay.position
                or not replay.unknown
            ):
                raise RuntimeError("replay mismatch")
            tips.add(replay.tip)
            for key, elapsed in zip(times, (u - t, v - u, w - v, x - w), strict=True):
                times[key].append(elapsed / 1e6)
    if len(tips) != 1:
        raise RuntimeError("nondeterminism")
    print("50/50 consistent snapshots", tips.pop())
    for key, values in times.items():
        print(key, "median/max ms", round(median(values), 3), round(max(values), 3))
    with TemporaryDirectory() as root:
        disk_fault(Path(root))


if __name__ == "__main__":
    main()
