"""One immutable synthetic execution hypothesis per isolated risk store."""

import json
from dataclasses import asdict, dataclass, replace

from grog.domain.ids import canonical_json
from grog.v2.domain import _digest, _uint
from grog.v2.evaluation import Friction, Stress
from grog.v2.research import Window
from grog.v2.risk import _require
from grog.v2.s1_order import FrozenOrder


@dataclass(frozen=True, slots=True)
class ExecutionProfile:
    friction: Friction
    window: Window
    trigger_seq: int
    s1: FrozenOrder | None = None

    # Frozen strategy, epoch scope, short permission and first signal ID.
    repeat: tuple[str, str, bool, str] | None = None

    def __post_init__(self):
        if self.repeat is not None:
            strategy, scope, short, signal = self.repeat
            _require(self.s1 is not None and type(self.repeat) is tuple
                     and all(type(x) is str and x for x in (strategy, scope, signal))
                     and type(short) is bool and (short or self.s1.side == "BUY"),
                     "S1 repeat configuration")
        _require(type(self.friction) is Friction and type(self.window) is Window, "profile")
        _uint("trigger", self.trigger_seq, 1)

        if self.s1 is not None:
            _require(type(self.s1) is FrozenOrder and self.s1.expiry <= self.window.end
                     and self.trigger_seq == self.s1.trigger,
                     "S1 profile")
            self.window.check_observation(self.s1.ready_ms, self.s1.ready_ms)

    def record(self):
        body = asdict(self)
        if self.s1 is None:
            del body["s1"]
        if self.repeat is None:
            del body["repeat"]
        return body

    @property
    def key(self):
        return _digest(["execution-v1", self.record()])

    def check_request(self, policy, order, snapshot, now):
        self.window.check_observation(snapshot.quote_observed, now)
        self.window.check_observation(snapshot.observed, now)
        if self.s1 is not None:
            _require(now == self.s1.ready_ms and order == self.s1.request(policy, order.quantity)
                     and snapshot.liquidity <= self.s1.depth
                     and (snapshot.quote_observed, snapshot.bid, snapshot.ask)
                     == (self.s1.event_ms, self.s1.bid, self.s1.ask),
                     "S1 request mismatch")
        f = self.friction
        _require(now - snapshot.quote_observed <= f.max_age_ms, "profile freshness")
        _require(order.quantity <= f.depth(snapshot.liquidity), "profile depth")
        bid, ask = f.spread(snapshot.bid, snapshot.ask)
        policy.book.price(bid)
        policy.book.price(ask)
        _require(ask - bid <= policy.max_spread, "profile spread")
        _require(order.stop < bid if order.side == "BUY" else order.stop > ask,
                 "profile stop")
        _require(f.residual_ticks <= policy.gap_ticks, "unreserved slippage")

    def observed(self, q):
        stamp = q.stamp
        self.window.check_observation(stamp.event_time_ms, stamp.available_at_ms)
        _require(stamp.available_at_ms == stamp.received_time_ms and
                 stamp.available_at_ms - stamp.event_time_ms <= self.friction.max_age_ms,
                 "profile freshness")
        bid, ask = self.friction.spread(q.bid_ticks, q.ask_ticks)
        return replace(q, bid_ticks=bid, ask_ticks=ask,
                       bid_size_steps=self.friction.depth(q.bid_size_steps),
                       ask_size_steps=self.friction.depth(q.ask_size_steps))


def bind_profile(gate, profile: ExecutionProfile):
    """Before first reservation only. No replacement or automatic upgrade."""
    _require(type(profile) is ExecutionProfile, "profile")
    with gate._transaction() as db:
        _require(not db.execute("SELECT 1 FROM intents").fetchone()
                 and not db.execute("SELECT 1 FROM attempts").fetchone(), "late profile")
        _require(read_profile(db) is None, "profile already bound")
        _require(not db.execute("SELECT 1 FROM audit").fetchone(), "nonempty audit")
        db.execute("CREATE TABLE execution_profile(id INTEGER PRIMARY KEY CHECK(id=1),body)")
        db.execute("INSERT INTO execution_profile VALUES(1,?)", (canonical_json(profile.record()),))
        gate._audit(db, "execution-v1 " + profile.key, profile.window.start)


def base_profile(db):
    pin = db.execute("SELECT reason FROM audit WHERE seq=1 AND reason LIKE 'execution-v1 %' "
                     ).fetchone()
    exists = db.execute("SELECT 1 FROM sqlite_master WHERE name='execution_profile'").fetchone()
    if not pin and not exists:
        return None
    _require(pin and exists, "lost execution profile")
    row = db.execute("SELECT body FROM execution_profile WHERE id=1").fetchone()
    _require(row, "missing execution profile")
    try:
        data = json.loads(row[0])
        f = data["friction"]
        f["case"] = Stress(f["case"])
        bracket = FrozenOrder(**data["s1"]) if "s1" in data else None
        repeat = tuple(data["repeat"]) if "repeat" in data else None
        profile = ExecutionProfile(Friction(**f), Window(**data["window"]),
                                   data["trigger_seq"], bracket, repeat)
    except (TypeError, KeyError) as exc:
        raise ValueError("execution profile mismatch") from exc
    _require(pin == ("execution-v1 " + profile.key,), "execution profile mismatch")
    return profile


def rotation_profile(base, evidence):
    """Decode the token-bound trigger without modifying the original session pin."""
    try:
        version, key, binding, signal, data = json.loads(evidence)
    except (TypeError, ValueError) as exc:
        raise ValueError("S1 cycle evidence") from exc
    _require(version == "s1-cycle-v1" and key == base.key and type(signal) is str
             and signal and canonical_json([version, key, binding, signal, data]) == evidence,
             "S1 cycle evidence")
    try:
        bracket = FrozenOrder(**data)
    except (TypeError, KeyError) as exc:
        raise ValueError("S1 cycle evidence") from exc
    return replace(base, s1=bracket, trigger_seq=bracket.trigger), binding, signal


def read_profile(db):
    base = base_profile(db)
    if not (base and base.repeat):
        return base
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='cycle_bindings'").fetchone():
        return base
    rows = db.execute("SELECT token,snapshot FROM intents").fetchall()
    if not rows:
        return base
    _require(len(rows) == 1, "ambiguous S1 cycle")
    token, body = rows[0]
    try:
        evidence = json.loads(body)["evidence"]
        bound = db.execute(
            "SELECT quote_body FROM cycle_bindings WHERE token=?", (token,)
        ).fetchone()
        qrow = json.loads(bound[0]) if bound else None
    except (TypeError, ValueError, KeyError, IndexError) as exc:
        raise ValueError("S1 cycle evidence") from exc
    profile, _, _ = rotation_profile(base, evidence)
    _require(type(qrow) is list and len(qrow) == 4 and qrow[0] == profile.trigger_seq,
             "missing cycle binding")
    return profile
