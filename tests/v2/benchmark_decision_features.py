"""Offline Linux streaming benchmark; run one named synthetic sequence per process."""

from argparse import ArgumentParser
from random import Random
from resource import RUSAGE_SELF, getrusage
from time import perf_counter

from grog.v2 import strategy as st


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("sequence", choices=("random", "constant", "large", "plateau"))
    kind = parser.parse_args().sequence
    n, h = st.MAX_BARS, st.HOUR
    rng = Random(21)
    stream = st.DecisionFeatures("1" * 64, (st.SessionWindow(0, n * h, n * h),))
    rules = (st.Strategy(st.Rule.EMA), st.Strategy(st.Rule.S2))
    crossings = []
    counts = [0, 0]
    start = perf_counter()
    for i in range(n):
        if kind == "random":
            x = 1000 + rng.randrange(-100, 101)
        elif kind == "constant":
            x = 1000
        elif kind == "large":
            x = st.MAX_INT - 1000 + rng.randrange(-100, 101)
        else:
            x = 1100 if i == 99 else 1000
        f = stream.push(st.Bar("1" * 64, i * h, (i + 1) * h, (i + 1) * h,
                               i + 1, x, x + 1, x - 1, x, 1))
        if f.cross:
            crossings.append((i, f.cross))
        for j, rule in enumerate(rules):
            intent = st.decide(rule, f, occupied=False, short_allowed=True, entries_allowed=True)
            counts[j] += int(intent.action is st.Action.ENTER)
    print(kind, "bars", f.count, "seconds", round(perf_counter() - start, 3),
          "rss_KiB", getrusage(RUSAGE_SELF).ru_maxrss,
          "EMA_den_bits", stream._ema_den.bit_length(),
          "ATR_den_bits", stream._atr_den.bit_length(), "crosses", len(crossings),
          "last_cross", crossings[-2:], "distances", f.distances, "entry_proposals", counts)
    if f.count != n:
        raise RuntimeError("incomplete epoch")
    if kind == "plateau" and (crossings != [(99, 1), (114, -1)] or f.distances != (4, 5, 6)):
        raise RuntimeError("lost exact decay or ceiling tie")
    if kind == "constant" and (crossings or f.distances != (3, 4, 5)):
        raise RuntimeError("incorrect equilibrium")
    if kind in ("random", "large") and (len(crossings), f.distances, counts) != (
        8875, (87, 116, 144), [8863, 4028]
    ):
        raise RuntimeError("unexpected deterministic fixture results")
    try:
        stream.push(st.Bar("1" * 64, n * h, (n + 1) * h, (n + 1) * h,
                           n + 1, x, x + 1, x - 1, x, 1))
    except ValueError:
        pass
    else:
        raise RuntimeError("epoch accepted an extra bar")


if __name__ == "__main__":
    main()
