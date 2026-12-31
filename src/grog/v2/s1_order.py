"""Translate a frozen synthetic READY into risk inputs. No send or sizing authority."""

from dataclasses import dataclass
from decimal import localcontext
from fractions import Fraction

from grog.domain.enums import ExecutionFidelity, Side
from grog.strategies.s1_pullback import record_to_dict
from grog.v2.domain import _digest, _uint, exact_units
from grog.v2.evaluation import Friction
from grog.v2.risk import Request, _require
from grog.v2.s1_replay import S1Ready, S1Step


def _identity(ready):
    with localcontext(capitals=1):
        return _digest(["frozen-s1-order-v1", ready.strategy, ready.scope, ready.tip,
                        ready.observation.canonical_record(), ready.cutoff_ms,
                        record_to_dict(ready.signal)])


@dataclass(frozen=True, slots=True)
class FrozenOrder:
    identity: str
    side: str
    ready_ms: int
    expiry: int
    entry: int
    stop: int
    target: int
    trigger: int
    event_ms: int
    bid: int
    ask: int
    depth: int

    def __post_init__(self):
        _require(self.side in ("BUY", "SELL") and len(self.identity) == 64, "S1 identity")
        _uint("trigger", self.trigger, 1)
        _uint("event", self.event_ms)
        _uint("ready", self.ready_ms, self.event_ms)
        _uint("bid", self.bid, 1)
        _uint("ask", self.ask, self.bid + 1)
        _uint("depth", self.depth, 1)
        _uint("expiry", self.expiry, self.ready_ms + 1)
        for ticks in (self.entry, self.stop, self.target):
            _uint("price", ticks, 1)
        _require(self.stop < self.entry < self.target if self.side == "BUY"
                 else self.target < self.entry < self.stop, "S1 levels")

    def request(self, policy, quantity):
        c = policy.book.contract
        policy.book.price(self.target)
        return Request(self.identity, "OFFLINE", c.account, c.grid.identity.contract_id,
                       self.side, quantity, self.entry, self.stop, self.expiry)

    def eligibility(self, step, quote, friction):
        """Return current legacy eligibility and later-quote execution permission."""
        if type(step) is not S1Step or step.observation != quote:
            return False, False
        active = [item for item in step.unblocked if _identity(item) == self.identity]
        if len(active) != 1 or freeze_order(active[0], friction, short_allowed=True) != self:
            return False, False
        return True, active[0] in step.candidates(friction)


def freeze_order(ready: S1Ready, friction, *, short_allowed: bool) -> FrozenOrder:
    _require(type(ready) is S1Ready and type(short_allowed) is bool
             and type(friction) is Friction, "S1 input")
    q, sig = ready.observation, ready.signal
    tick = q.grid.price_tick
    _require(sig.execution_fidelity is ExecutionFidelity.SIMULATED
             and sig.price_step == tick and type(sig.side) is Side
             and sig.first_ready_ms == q.stamp.received_time_ms
             and sig.first_quote_provider_ms == q.stamp.event_time_ms
             and sig.first_quote_event_key == q.stamp.source_event_key
             and exact_units(sig.original_bid, tick) == q.bid_ticks
             and exact_units(sig.original_ask, tick) == q.ask_ticks
             and sig.expiry_ms == (q.stamp.event_time_ms // 300000 + 1) * 300000,
             "S1 provenance")
    buy = sig.side is Side.BUY
    _require(buy or short_allowed, "short disabled")
    expiry = min(sig.expiry_ms, ready.cutoff_ms)
    _require(sig.first_ready_ms + friction.latency_ms < expiry, "S1 latency")
    entry = friction.price(q.bid_ticks, q.ask_ticks, 1 if buy else -1)
    _require(sig.entry_low <= Fraction(tick) * entry <= sig.entry_high, "S1 adverse band")
    depth = q.ask_size_steps if buy else q.bid_size_steps
    _require(friction.depth(depth), "S1 trigger depth")
    return FrozenOrder(_identity(ready), sig.side.value, sig.first_ready_ms, expiry, entry,
                       exact_units(sig.sl0, tick), exact_units(sig.tp2, tick),
                       q.stamp.arrival_sequence, q.stamp.event_time_ms,
                       q.bid_ticks, q.ask_ticks, depth)
