"""Synthetic three-year B1-to-epoch probe; not historical data or a trading study."""

from pathlib import Path
from resource import RUSAGE_SELF, getrusage
from tempfile import TemporaryDirectory
from time import perf_counter

from test_research_input import Case, H, tick

from grog.v2.research import Window
from grog.v2.strategy import SessionWindow


def main():
    sessions = tuple(SessionWindow(day * 24 * H, (day * 24 + 8) * H,
                                   (day * 24 + 8) * H - 1000) for day in range(1096))
    with TemporaryDirectory() as temp:
        events = []
        for session in sessions:
            for i in range(32):
                events.append(tick(len(events) + 1, session.start + i * H // 4, 10 + i % 4))
        count = len(events)
        case = Case(Path(temp), events, window=Window(0, sessions[-1].end), sessions=sessions)
        size = case.path.stat().st_size
        del events
        start = perf_counter()
        epoch = case.read()
        after = perf_counter()
        n = 0
        for frame in epoch.frames():
            n += 1
            b = frame.bar
            assert (b.open, b.high, b.low, b.close, b.n) == (10, 13, 10, 13, 4)
        assert count == 35072 and n == 8767 and epoch.expected_bars == 8768
        assert epoch.unfinalized_start == sessions[-1].end - H
        print("quotes", count, "bytes", size, "bars", n, "open", 1,
              "verify_s", round(after - start, 3), "features_s", round(perf_counter() - after, 3),
              "rss_KiB", getrusage(RUSAGE_SELF).ru_maxrss, flush=True)


if __name__ == "__main__":
    main()
