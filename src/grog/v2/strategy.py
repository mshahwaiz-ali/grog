"""Offline G01 causal H1 features and pure intent proposals (no execution authority).

Input bars must come from a separately verified, ordered stream. Neither feature
frames nor intents authenticate market/account facts or grant risk approval.
"""

from collections import deque
from dataclasses import asdict, dataclass, replace
from enum import StrEnum
from fractions import Fraction
from math import ceil

from grog.domain.ids import canonical_json, sha256_hex

HOUR = 3_600_000
MAX_INT = (1 << 63) - 1
MAX_BARS = 50_000  # Research epoch resource bound; never silently reset indicators.
WARMUP = 100
CHANNELS = (12, 20, 36)


def _hash(value):
    return sha256_hex(canonical_json(value).encode("ascii"))


def _integer(value, minimum=0):
    if type(value) is not int or not minimum <= value <= MAX_INT:
        raise ValueError("invalid integer")


def _pin(value):
    if type(value) is not str or len(value) != 64 or set(value) - set("0123456789abcdef"):
        raise ValueError("invalid SHA-256 pin")


def _flag(value):
    if type(value) is not bool:
        raise ValueError("invalid control flag")


@dataclass(frozen=True, slots=True)
class Bar:
    """Same column order as the B1 closed-bid-bar projection, with a stream/epoch pin."""

    scope: str
    start: int
    end: int
    available: int
    seq: int
    open: int
    high: int
    low: int
    close: int
    n: int

    def __post_init__(self):
        _pin(self.scope)
        for value in (self.start, self.end, self.available):
            _integer(value)
        for value in (self.seq, self.open, self.high, self.low, self.close, self.n):
            _integer(value, 1)
        if (
            self.end - self.start != HOUR
            or self.available < self.end
            or not self.low <= min(self.open, self.close)
            or not max(self.open, self.close) <= self.high
        ):
            raise ValueError("invalid finalized H1 bar")


@dataclass(frozen=True, slots=True)
class SessionWindow:
    """Known half-open UTC session and predeclared flatten deadline."""

    start: int
    end: int
    flatten_at: int

    def __post_init__(self):
        for value in (self.start, self.end, self.flatten_at):
            _integer(value)
        if not self.start < self.flatten_at <= self.end:
            raise ValueError("invalid session window")


@dataclass(frozen=True, slots=True)
class Frame:
    bar: Bar
    tip: str
    count: int
    expires: int
    atr: Fraction | None
    ema_fast: Fraction | None
    ema_slow: Fraction | None
    cross: int
    momentum: int
    channels: tuple[tuple[int, int, int], ...]

    @property
    def ready(self):
        return self.count >= WARMUP and self.atr is not None and self.atr > 0

    def breakout(self, length):
        return _breakout(self.bar, self.channels, length)

    def stop_distance(self, atr_half_units):
        return ceil(self.atr * atr_half_units / 2)


def _breakout(bar, channels, length):
    for n, high, low in channels:
        if n == length:
            return (bar.close > high) - (bar.close < low)
    return 0


@dataclass(frozen=True, slots=True)
class DecisionFrame:
    """Compact exact decision observables, not rounded indicator measurements.

    The three ATR distances are exact ceilings at 1.5, 2 and 2.5 ATR.
    No growing rational state is retained in emitted frames. Like Frame,
    this is a proposal input, not authenticated market evidence.
    """

    bar: Bar
    tip: str
    count: int
    expires: int
    distances: tuple[int, int, int] | None
    cross: int
    momentum: int
    channels: tuple[tuple[int, int, int], ...]

    @property
    def ready(self):
        return self.count >= WARMUP and self.distances is not None and self.distances[0] > 0

    def breakout(self, length):
        return _breakout(self.bar, self.channels, length)

    def stop_distance(self, atr_half_units):
        if self.distances is None or atr_half_units not in (3, 4, 5):
            raise ValueError("unavailable or unregistered ATR distance")
        return self.distances[atr_half_units - 3]


def _ema(previous, closes, period, count):
    if previous is None:
        if count < period:
            return None
        return Fraction(sum(closes[-period:]), period)
    return ((period - 1) * previous + 2 * closes[-1]) / (period + 1)


class Features:
    """Single forward-only accumulator. A gap latches the epoch; rebuild explicitly."""

    def __init__(self, scope: str, sessions: tuple[SessionWindow, ...], *,
                 start_at: int | None = None):
        _pin(scope)
        if type(sessions) is not tuple or not sessions:
            raise ValueError("known calendar required")
        last = 0
        for session in sessions:
            if type(session) is not SessionWindow or session.start < last:
                raise ValueError("invalid calendar")
            last = session.end
        if start_at is not None:
            _integer(start_at)
            if not any(s.start <= start_at and start_at + HOUR <= s.end
                       and (start_at - s.start) % HOUR == 0 for s in sessions):
                raise ValueError("epoch start must be a scheduled full bar")
        self._scope = scope
        self._calendar = iter(sessions)
        self._session = None
        self._start = None
        self._advance()
        if start_at is not None:
            while self._session is not None and not (
                self._session.start <= start_at < self._session.end
            ):
                self._session = self._start = None
                self._advance()
            self._start = start_at
        self._previous = None
        self._bars = deque(maxlen=50)
        self._ranges = []
        self._atr = self._fast = self._slow = None
        self._count = 0
        self._tip = _hash(["g01-features-v1", scope, start_at, [asdict(s) for s in sessions]])
        self._failed = False

    def _advance(self):
        # Skip only explicitly scheduled short tails/sessions, not missing full bars.
        if self._session is not None:
            self._start += HOUR
            if self._start + HOUR <= self._session.end:
                return
        for session in self._calendar:
            if session.start + HOUR <= session.end:
                self._session, self._start = session, session.start
                return
        self._session = self._start = None

    def push(self, bar: Bar) -> Frame | DecisionFrame:
        if self._failed:
            raise ValueError("epoch blocked; rebuild from verified data")
        if (
            type(bar) is not Bar
            or bar.scope != self._scope
            or bar.start != self._start
            or self._count >= MAX_BARS
            or (self._previous is not None and (
                bar.seq <= self._previous.seq or bar.available < self._previous.available
            ))
        ):
            self._failed = True
            raise ValueError("unexpected bar, scope, watermark or epoch limit")
        previous = self._previous
        past = tuple(self._bars)
        closes = [item.close for item in past] + [bar.close]
        count = self._count + 1
        channels = tuple(
            (n, max(b.high for b in past[-n:]), min(b.low for b in past[-n:]))
            for n in CHANNELS if len(past) >= n
        )
        momentum = 0 if len(past) < 20 else (
            (bar.close > past[-20].close) - (bar.close < past[-20].close)
        )
        tr = None if previous is None else max(
            bar.high - bar.low, abs(bar.high - previous.close), abs(bar.low - previous.close)
        )
        expires = min(bar.end + HOUR, self._session.flatten_at)
        tip = _hash([self._tip, asdict(bar)])
        frame = self._frame(bar, tr, closes, count, expires, tip, momentum, channels)
        self._tip = tip
        self._previous, self._count = bar, count
        self._bars.append(bar)
        self._advance()
        return frame

    def _frame(self, bar, tr, closes, count, expires, tip, momentum, channels):
        if tr is not None:
            if self._atr is None:
                self._ranges.append(tr)
                if len(self._ranges) == 14:
                    self._atr = Fraction(sum(self._ranges), 14)
            else:
                self._atr = (13 * self._atr + tr) / 14
        fast = _ema(self._fast, closes, 20, count)
        slow = _ema(self._slow, closes, 50, count)
        cross = 0
        if self._slow is not None:
            cross = int(self._fast <= self._slow and fast > slow) - int(
                self._fast >= self._slow and fast < slow
            )
        self._fast, self._slow = fast, slow
        return Frame(bar, tip, count, expires, self._atr, fast, slow, cross, momentum, channels)


class DecisionFeatures(Features):
    """Exact decision stream without Fraction reductions or cross-products.

    Keep unreduced integer numerators and a shared EMA denominator. Integer
    widths grow linearly, bounded by the inherited 50,000-bar epoch cap;
    this is not constant-bit arithmetic. Only compact decisions leave state.
    The original Features remains the independent Fraction oracle.
    """

    def __init__(self, scope: str, sessions: tuple[SessionWindow, ...], *,
                 start_at: int | None = None):
        super().__init__(scope, sessions, start_at=start_at)
        self._atr_num = self._ema_fast_num = self._ema_slow_num = 0
        self._atr_den = self._ema_den = 1
        self._relation = 0

    def _atr_distances(self, tr, count):
        if tr is not None:
            if count <= 15:
                self._ranges.append(tr)
                if count == 15:
                    self._atr_num, self._atr_den = sum(self._ranges), 14
            else:
                weighted = tr * self._atr_den
                if self._atr_num == weighted:
                    # Exact equilibrium, not an indicator reset or approximation.
                    self._atr_num, self._atr_den = tr, 1
                else:
                    self._atr_num = 13 * self._atr_num + weighted
                    self._atr_den *= 14
        if count < 15:
            return None
        twice_den = 2 * self._atr_den
        return tuple((m * self._atr_num + twice_den - 1) // twice_den for m in (3, 4, 5))

    def _ema_cross(self, closes, count):
        close = closes[-1]
        if count < 20:
            return 0
        if count == 20:
            self._ema_fast_num, self._ema_den = sum(closes[-20:]), 20
        elif count <= 50:
            self._ema_fast_num = 19 * self._ema_fast_num + 2 * close * self._ema_den
            self._ema_den *= 21
        if count < 50:
            return 0
        if count == 50:
            # Exact SMA50 seed; align both denominators without reduction.
            self._ema_slow_num = sum(closes[-50:]) * self._ema_den
            self._ema_fast_num *= 50
            self._ema_den *= 50
        elif self._ema_fast_num == self._ema_slow_num == close * self._ema_den:
            # Both exact EMAs are at equilibrium with this input.
            self._ema_fast_num = self._ema_slow_num = close
            self._ema_den = 1
        else:
            # lcm(21, 51) = 357. 19/21 = 323/357; 49/51 = 343/357.
            weighted = close * self._ema_den
            self._ema_fast_num = 323 * self._ema_fast_num + 34 * weighted
            self._ema_slow_num = 343 * self._ema_slow_num + 14 * weighted
            self._ema_den *= 357
        relation = int(self._ema_fast_num > self._ema_slow_num) - int(
            self._ema_fast_num < self._ema_slow_num
        )
        cross = 0 if count == 50 else (
            int(self._relation <= 0 and relation > 0)
            - int(self._relation >= 0 and relation < 0)
        )
        self._relation = relation
        return cross

    def _frame(self, bar, tr, closes, count, expires, tip, momentum, channels):
        distances = self._atr_distances(tr, count)
        cross = self._ema_cross(closes, count)
        return DecisionFrame(bar, tip, count, expires, distances, cross, momentum, channels)


class Rule(StrEnum):
    FLAT = "FLAT"
    S2 = "S2"
    EMA = "EMA"
    MOMENTUM = "MOMENTUM"


@dataclass(frozen=True, slots=True)
class Strategy:
    rule: Rule
    channel: int = 20
    atr_half_units: int = 4  # 3, 4, 5 => 1.5, 2, 2.5 ATR.

    def __post_init__(self):
        if (
            type(self.rule) is not Rule
            or type(self.channel) is not int
            or self.channel not in CHANNELS
            or type(self.atr_half_units) is not int
            or self.atr_half_units not in (3, 4, 5)
            or (self.rule is not Rule.S2 and (self.channel, self.atr_half_units) != (20, 4))
        ):
            raise ValueError("unregistered G01 variant")

    @property
    def key(self):
        return _hash(["g01-strategy-v1", self.rule.value, self.channel, self.atr_half_units])

    def direction(self, frame: Frame | DecisionFrame):
        if self.rule is Rule.S2:
            return frame.breakout(self.channel)
        if self.rule is Rule.EMA:
            return frame.cross
        if self.rule is Rule.MOMENTUM:
            return frame.momentum
        return 0


class Action(StrEnum):
    NONE = "NONE"
    ENTER = "ENTER"
    EXIT = "EXIT"
    TIGHTEN = "TIGHTEN"


@dataclass(frozen=True, slots=True)
class Intent:
    strategy: str
    scope: str
    tip: str
    seq: int
    decision_ms: int
    expires: int | None
    action: Action
    side: int
    reason: str
    reference: int | None
    distance: int | None = None
    stop: int | None = None
    position_id: str | None = None

    @property
    def identity(self):
        return _hash(["g01-intent-v1", asdict(self)])


def _intent(strategy, frame, action, side, reason, *, distance=None, stop=None, position_id=None):
    return Intent(strategy.key, frame.bar.scope, frame.tip, frame.bar.seq,
                  frame.bar.available, None if action is Action.EXIT else frame.expires,
                  action, side, reason, frame.bar.close,
                  distance, stop, position_id)


def decide(strategy: Strategy, frame: Frame | DecisionFrame, *, occupied: bool, short_allowed: bool,
           entries_allowed: bool) -> Intent:
    """Pure entry proposal. Risk must price the actual adverse quote and size separately."""
    for flag in (occupied, short_allowed, entries_allowed):
        _flag(flag)
    if strategy.rule is Rule.FLAT:
        reason = "flat-control"
    elif occupied or not entries_allowed:
        reason = "entry-veto"
    elif not frame.ready:
        reason = "warmup-or-zero-atr"
    elif frame.bar.available >= frame.expires:
        reason = "expired"
    else:
        side = strategy.direction(frame)
        if side and (side > 0 or short_allowed):
            distance = frame.stop_distance(strategy.atr_half_units)
            if not 0 < distance <= MAX_INT:
                return _intent(strategy, frame, Action.NONE, 0, "invalid-stop-distance")
            return _intent(strategy, frame, Action.ENTER, side, "signal", distance=distance)
        reason = "short-disabled" if side < 0 else "no-signal"
    return _intent(strategy, frame, Action.NONE, 0, reason)


@dataclass(frozen=True, slots=True)
class Position:
    """Trusted confirmed position observation plus strategy management memory.

    The controller must persist memory, reconcile fills and supply actual acknowledged stops.
    A strategy proposal never changes the confirmed stop or closes a position.
    """

    scope: str
    identity: str
    strategy: str
    side: int
    first_fill_ms: int
    closeout_at: int
    initial_stop: int
    confirmed_stop: int
    best_close: int | None = None
    held_bars: int = 0
    last_seq: int = 0

    def __post_init__(self):
        _pin(self.scope)
        _pin(self.identity)
        _pin(self.strategy)
        _integer(self.closeout_at)
        if type(self.side) is not int or self.side not in (-1, 1):
            raise ValueError("invalid side")
        for value in (self.first_fill_ms, self.held_bars, self.last_seq):
            _integer(value)
        for value in (self.initial_stop, self.confirmed_stop):
            _integer(value, 1)
        if self.best_close is not None:
            _integer(self.best_close, 1)
        if (self.confirmed_stop - self.initial_stop) * self.side < 0:
            raise ValueError("protection loosened")


def manage(strategy: Strategy, frame: Frame | DecisionFrame, position: Position, *,
           adjustment_pending: bool, exit_pending: bool) -> tuple[Position, Intent]:
    """Pure close/monotone stop proposal; no synthetic confirmation or fill."""
    for flag in (adjustment_pending, exit_pending):
        _flag(flag)
    if (
        position.scope != frame.bar.scope
        or position.strategy != strategy.key
        or frame.bar.seq <= position.last_seq
    ):
        raise ValueError("wrong position scope or repeated management decision")
    if strategy.rule is Rule.FLAT:
        raise ValueError("flat control must not hold a position")
    bar = frame.bar

    def proposal(action, reason, *, stop=None):
        return _intent(strategy, frame, action, position.side, reason, stop=stop,
                       position_id=position.identity)

    if bar.end <= position.first_fill_ms:
        return replace(position, last_seq=bar.seq), proposal(Action.NONE, "pre-fill-bar")
    best = bar.close if position.best_close is None else (
        max(position.best_close, bar.close) if position.side > 0
        else min(position.best_close, bar.close)
    )
    held = position.held_bars + int(bar.start >= position.first_fill_ms)
    updated = replace(position, best_close=best, held_bars=held, last_seq=bar.seq)
    if exit_pending:
        return updated, proposal(Action.NONE, "exit-pending")
    if bar.available >= position.closeout_at:
        return updated, proposal(Action.EXIT, "scheduled-closeout")
    if held >= 12:
        return updated, proposal(Action.EXIT, "time-stop")
    # Delayed or expired features cannot initiate a price-derived stop change.
    # A separate quote/timer supervisor must enforce session and emergency close-outs.
    if not frame.ready or bar.available >= frame.expires:
        return updated, proposal(Action.NONE, "unavailable-management-feature")
    if strategy.direction(frame) == -position.side:
        return updated, proposal(Action.EXIT, "opposite-signal")
    if adjustment_pending:
        return updated, proposal(Action.NONE, "adjustment-pending")
    distance = frame.stop_distance(strategy.atr_half_units)
    candidate = best - position.side * distance
    if 0 < candidate <= MAX_INT and (candidate - position.confirmed_stop) * position.side > 0:
        return updated, proposal(Action.TIGHTEN, "trailing-stop", stop=candidate)
    return updated, proposal(Action.NONE, "keep-confirmed-stop")


def closeout(position: Position, *, now: int, clock_seq: int, clock_tip: str,
             exit_pending: bool) -> Intent | None:
    """Timer-only close-out proposal; no quote, price, quantity or fabricated fill.

    The single controller owns the clock and must deduplicate timer events and
    reconcile actual exposure before any risk-reducing dispatch.
    """
    _integer(now, position.first_fill_ms)
    _integer(clock_seq, 1)
    _pin(clock_tip)
    _flag(exit_pending)
    if now < position.closeout_at or exit_pending:
        return None
    return Intent(position.strategy, position.scope, clock_tip, clock_seq, now, None,
                  Action.EXIT, position.side, "scheduled-closeout", None,
                  position_id=position.identity)
