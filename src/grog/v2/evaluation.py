"""G01 research-only friction transformations and exact performance diagnostics.

These are deterministic hypotheses and accounting consumers, not a fill model,
order authority, historical dataset, empirical cost calibration or release gate.
"""

from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction
from math import ceil, floor
from random import Random

MAX_INT = (1 << 63) - 1


def _uint(value, minimum=0):
    if type(value) is not int or not minimum <= value <= MAX_INT:
        raise ValueError("invalid integer")


def _money(value):
    if type(value) not in (int, Fraction):
        raise ValueError("exact cash units required")
    return Fraction(value)


class Stress(StrEnum):
    BASE = "BASE"
    ADVERSE = "ADVERSE"
    SEVERE = "SEVERE"


@dataclass(frozen=True, slots=True)
class Friction:
    """Explicit inputs. No defaults pretending to describe an actual venue."""

    case: Stress
    latency_ms: int
    max_age_ms: int
    residual_ticks: int
    depth_num: int
    depth_den: int

    def __post_init__(self):
        if type(self.case) is not Stress:
            raise ValueError("unknown stress case")
        for value in (self.latency_ms, self.max_age_ms, self.depth_den):
            _uint(value, 1)
        for value in (self.residual_ticks, self.depth_num):
            _uint(value)
        if self.depth_num > self.depth_den:
            raise ValueError("depth cannot be invented")

    def spread(self, bid: int, ask: int) -> tuple[int, int]:
        _uint(bid, 1)
        _uint(ask, bid + 1)
        multiplier = {Stress.BASE: Fraction(1), Stress.ADVERSE: Fraction(3, 2),
                      Stress.SEVERE: Fraction(2)}[self.case]
        width = (ask - bid) * multiplier
        lo, hi = floor((bid + ask - width) / 2), ceil((bid + ask + width) / 2)
        _uint(lo, 1)
        _uint(hi, lo + 1)
        return lo, hi

    def depth(self, observed: int | None) -> int | None:
        if observed is None:
            return None
        _uint(observed)
        return observed * self.depth_num // self.depth_den

    def price(self, bid: int, ask: int, side: int) -> int:
        """Adverse candidate execution price, not a fill or an extra spread fee."""
        if type(side) is not int or side not in (-1, 1):
            raise ValueError("invalid order side")
        lo, hi = self.spread(bid, ask)
        ticks = hi + self.residual_ticks if side > 0 else lo - self.residual_ticks
        _uint(ticks, 1)
        return ticks

    def eligible(self, *, decision_ms: int, decision_seq: int, expiry_ms: int,
                 event_ms: int, available_ms: int, quote_seq: int) -> bool:
        """No trigger observation, stale delayed event or fill at/before arrival."""
        for value in (decision_ms, expiry_ms, event_ms, available_ms):
            _uint(value)
        for value in (decision_seq, quote_seq):
            _uint(value, 1)
        if expiry_ms <= decision_ms or available_ms < event_ms:
            raise ValueError("invalid eligibility clocks")
        return (quote_seq > decision_seq and event_ms > decision_ms + self.latency_ms
                and available_ms < expiry_ms and available_ms - event_ms <= self.max_age_ms)


@dataclass(frozen=True, slots=True)
class RoundTrip:
    """Completed, reconciled trip. Gross includes executable-side prices."""

    gross: Fraction | int
    costs: Fraction | int
    initial_risk: Fraction | int
    turnover: Fraction | int
    side: int
    entry_ms: int
    exit_ms: int

    def __post_init__(self):
        for name in ("gross", "costs", "initial_risk", "turnover"):
            object.__setattr__(self, name, _money(getattr(self, name)))
        if self.costs < 0 or self.initial_risk <= 0 or self.turnover <= 0:
            raise ValueError("invalid trip economics")
        if type(self.side) is not int or self.side not in (-1, 1):
            raise ValueError("invalid position side")
        _uint(self.entry_ms)
        _uint(self.exit_ms, self.entry_ms)

    @property
    def net(self):
        return self.gross - self.costs


def loss_excess(trips):
    """One excess formula for the artifact and every later reader."""
    if type(trips) is not tuple or any(type(trip) is not RoundTrip for trip in trips):
        raise ValueError("loss excess")
    return [str(max(Fraction(0), -trip.net - trip.initial_risk)) for trip in trips]


@dataclass(frozen=True, slots=True)
class EquityMark:
    at: int
    seq: int
    equity: Fraction | int

    def __post_init__(self):
        _uint(self.at)
        _uint(self.seq, 1)
        object.__setattr__(self, "equity", _money(self.equity))


@dataclass(frozen=True, slots=True)
class Drawdown:
    amount: Fraction
    fraction: Fraction
    duration_ms: int


def drawdown(marks: tuple[EquityMark, ...]) -> Drawdown:
    """Whole chronological marked-equity path, never reset across folds."""
    if type(marks) is not tuple or not marks or any(type(m) is not EquityMark for m in marks):
        raise ValueError("ordered marks required")
    first = marks[0]
    if first.equity <= 0:
        raise ValueError("positive opening equity required")
    peak, peak_at = first.equity, first.at
    previous = first
    max_loss = max_fraction = Fraction(0)
    longest = 0
    underwater = False
    for mark in marks[1:]:
        if mark.at < previous.at or mark.seq <= previous.seq:
            raise ValueError("noncausal equity marks")
        previous = mark
        loss = peak - mark.equity
        if loss > 0:
            underwater = True
            max_loss = max(max_loss, loss)
            max_fraction = max(max_fraction, loss / peak)
            longest = max(longest, mark.at - peak_at)
        else:
            if underwater:
                longest = max(longest, mark.at - peak_at)
            underwater = False
            peak, peak_at = mark.equity, mark.at
    return Drawdown(max_loss, max_fraction, longest)


@dataclass(frozen=True, slots=True)
class Metrics:
    trips: int
    gross: Fraction
    costs: Fraction
    net: Fraction
    expectancy: Fraction | None
    mean_r: Fraction | None
    hit_rate: Fraction | None
    profit_factor: Fraction | None
    net_wins: Fraction
    net_losses: Fraction
    turnover: Fraction
    unresolved: int
    hard_violations: int


def summarize(trips: tuple[RoundTrip, ...], *, unresolved: int, hard_violations: int) -> Metrics:
    """Report incomplete events explicitly; never fabricate a win from them."""
    _uint(unresolved)
    _uint(hard_violations)
    if type(trips) is not tuple or any(type(t) is not RoundTrip for t in trips):
        raise ValueError("reconciled round trips required")
    gross = sum((t.gross for t in trips), Fraction(0))
    costs = sum((t.costs for t in trips), Fraction(0))
    net = gross - costs
    n = len(trips)
    wins = sum((max(t.net, 0) for t in trips), Fraction(0))
    losses = sum((max(-t.net, 0) for t in trips), Fraction(0))
    return Metrics(n, gross, costs, net, net / n if n else None,
                   sum((t.net / t.initial_risk for t in trips), Fraction(0)) / n if n else None,
                   Fraction(sum(t.net > 0 for t in trips), n) if n else None,
                   wins / losses if losses else None, wins, losses,
                   sum((t.turnover for t in trips), Fraction(0)), unresolved, hard_violations)


@dataclass(frozen=True, slots=True)
class SessionNet:
    """Trip P&L grouped by exit session, including zero-trip sessions."""

    session_start: int
    net: Fraction | int
    trips: int

    def __post_init__(self):
        _uint(self.session_start)
        _uint(self.trips)
        object.__setattr__(self, "net", _money(self.net))
        if self.trips == 0 and self.net != 0:
            raise ValueError("idle session has no completed-trip P&L")


@dataclass(frozen=True, slots=True)
class IntervalEstimate:
    block: int
    draws: int
    undefined: int
    lower: Fraction | None
    upper: Fraction | None


def _prefix(fold):
    net, count = [Fraction(0)], [0]
    for session in fold:
        net.append(net[-1] + session.net)
        count.append(count[-1] + session.trips)
    return net, count


def bootstrap(folds: tuple[tuple[SessionNet, ...], ...], block: int, *,
              draws: int = 10_000, seed: int = 4201) -> IntervalEstimate:
    """G01 moving-block bootstrap: resample within folds, truncate the last block.

    Exact expectancy and nearest-rank 2.5/97.5 percentiles. Undefined draws
    invalidate the interval instead of being silently dropped. A controller must
    supply all eligible sessions from the preregistered calendar.
    """
    _uint(draws, 1)
    _uint(seed)
    if draws > 100_000 or type(block) is not int or block not in (5, 10, 20):
        raise ValueError("unsupported bootstrap configuration")
    if type(folds) is not tuple or not folds:
        raise ValueError("folds required")
    last = -1
    prefixes = []
    insufficient = False
    for fold in folds:
        if type(fold) is not tuple or not fold:
            raise ValueError("nonempty fold required")
        for session in fold:
            if type(session) is not SessionNet or session.session_start <= last:
                raise ValueError("overlapping or unordered sessions")
            last = session.session_start
        if len(fold) < block:
            insufficient = True
        prefixes.append((len(fold), *_prefix(fold)))
    if insufficient:
        return IntervalEstimate(block, draws, draws, None, None)
    rng = Random(seed)
    values = []
    undefined = 0
    for _ in range(draws):
        net, trips = Fraction(0), 0
        for length, sums, counts in prefixes:
            for offset in range(0, length, block):
                start = rng.randrange(length - block + 1)
                end = start + min(block, length - offset)
                net += sums[end] - sums[start]
                trips += counts[end] - counts[start]
        if not trips:
            undefined += 1
        else:
            values.append(net / trips)
    if undefined:
        return IntervalEstimate(block, draws, undefined, None, None)
    values.sort()
    lower = values[(draws + 39) // 40 - 1]
    upper = values[(39 * draws + 39) // 40 - 1]
    return IntervalEstimate(block, draws, 0, lower, upper)
