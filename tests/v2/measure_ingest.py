"""Linux synthetic B1 import and reconstruction measurement. Run explicitly from repo root."""

import json
import resource
import sqlite3
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from test_ingest import M, line, tick

from grog.v2.ingest import ingest, verify


def measure(directory: Path):
    store = directory / "test.grog2"
    source = directory / "segment"
    pins = []
    elapsed = 0.0
    for first in range(1, 100001, 1000):
        digest = sha256()
        with source.open("wb") as stream:
            for seq in range(first, first + 1000):
                frame = line(tick(seq, (seq - 1) * 75, 10 + seq % 50))
                digest.update(frame)
                stream.write(frame)
        pin = replace(M, input_sha256=digest.hexdigest())
        pins.append(pin)
        with source.open("rb") as stream:
            start = perf_counter()
            state = ingest(store, pin, stream)
            elapsed += perf_counter() - start
        if state["blocked"] or state["cursor"] != first + 999:
            raise RuntimeError(state)
    start = perf_counter()
    if verify(store, iter(pins)) != state:
        raise RuntimeError("divergence")
    replay = perf_counter() - start
    with closing(sqlite3.connect(store)) as db:
        bars = db.execute("SELECT * FROM bars ORDER BY start").fetchall()
        if bars != [
            (0, 3600000, 3600001, 48001, 11, 59, 10, 10, 48000),
            (3600000, 7200000, 7200001, 96001, 11, 59, 10, 10, 48000),
        ]:
            raise RuntimeError(bars)
    print(
        json.dumps(
            dict(
                events=state["cursor"],
                chain=state["chain"],
                bars=bars,
                pins_sha256=sha256("".join(p.fingerprint for p in pins).encode()).hexdigest(),
                ingest_s=elapsed,
                rebuild_compare_s=replay,
                bytes=store.stat().st_size,
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            ),
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        measure(Path(temp))
