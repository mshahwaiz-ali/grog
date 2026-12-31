"""Three synthetic years with explicit daily sessions and four observations per hour."""

import resource
import sqlite3
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from test_ingest import C, H, M, line, tick

from grog.v2.boundary import Session
from grog.v2.ingest import ingest, verify


def measure(directory: Path):
    store = directory / "years.grog2"
    sessions = tuple(Session(day * 24 * H, (day * 24 + 8) * H) for day in range(1096))
    end = sessions[-1].end
    grid = replace(C.grid, expiry_ms=end)
    contract = replace(C, grid=grid, sessions=sessions, valid_until=end)
    seq = 0
    pins = []
    elapsed = 0.0
    for first in range(0, len(sessions), 32):
        with (directory / "segment").open("w+b") as f:
            digest = sha256()
            for session in sessions[first : first + 32]:
                for ms in range(session.start, session.end, H // 4):
                    seq += 1
                    frame = line(replace(tick(seq, ms, 10 + seq % 4), grid=grid))
                    f.write(frame)
                    digest.update(frame)
            pins.append(replace(M, contract=contract, input_sha256=digest.hexdigest()))
            f.seek(0)
            start = perf_counter()
            state = ingest(store, pins[-1], f)
            elapsed += perf_counter() - start
            if state["blocked"] or state["cursor"] != seq:
                raise RuntimeError(state)
    if verify(store, iter(pins)) != state:
        raise RuntimeError("rebuild mismatch")
    with closing(sqlite3.connect(store)) as db:
        count = db.execute(
            "SELECT count(*) FROM bars WHERE open=11 AND high=13 AND low=10 AND close=10 AND n=4"
        ).fetchone()[0]
        if (
            count != len(sessions) * 8 - 1
            or db.execute("SELECT count(*) FROM bars").fetchone()[0] != count
        ):
            raise RuntimeError(count)
    print(
        seq,
        count,
        elapsed,
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        state["chain"],
        sha256("".join(p.fingerprint for p in pins).encode()).hexdigest(),
    )


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        measure(Path(temp))
