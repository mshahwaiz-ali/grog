"""Offline single-entry gate. The only simulated send effect is a local attempt row."""

import json
import os
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass, replace
from fractions import Fraction
from math import ceil
from pathlib import Path

from grog.domain.ids import canonical_json
from grog.v2.accounting import Book, Fact, Kind, project
from grog.v2.boundary import Manifest
from grog.v2.domain import QuoteEvent, _digest, _text, _uint, exact_units
from grog.v2.ledger import _decode, read


@dataclass(frozen=True, slots=True)
class Policy:
    book: Book
    max_age: int
    gap_ticks: int
    round_trip_fee: int
    buffer: int
    max_spread: int
    risk_periods: tuple[tuple[int, int], ...] = ()

    def __post_init__(self):
        if (
            type(self.book) is not Book
            or self.book.contract.account_currency != self.book.contract.settlement_currency
        ):
            raise ValueError("single currency required")
        for name in ("max_age", "gap_ticks", "round_trip_fee", "buffer", "max_spread"):
            _uint(name, getattr(self, name), 0 if name == "buffer" else 1)
        periods = self.risk_periods
        _require(type(periods) is tuple and (not periods or
                 len(periods) == len(self.book.contract.sessions)), "risk calendar coverage")
        prior = (0, 0)
        for i, pair in enumerate(periods):
            _require(type(pair) is tuple and len(pair) == 2, "risk period")
            day, week = pair
            _uint("risk day", day)
            _uint("risk week", week)
            _require((i or pair == prior) and 0 <= week - prior[1] <= day - prior[0] <= 1,
                     "risk calendar ordering")
            prior = pair
        if self.tick_units.denominator != 1:
            raise ValueError("fractional tick cash increment")

    @property
    def tick_units(self):
        return self.book.tick_value / Fraction(self.book.quantum)

    @property
    def key(self):
        return _digest(
            [
                "entry-v1",
                self.book.scope,
                self.max_age,
                self.gap_ticks,
                self.round_trip_fee,
                self.buffer,
                self.max_spread,
                *([self.risk_periods] if self.risk_periods else []),
            ]
        )


@dataclass(frozen=True, slots=True)
class Request:
    intent: str
    mode: str
    account: str
    instrument: str
    side: str
    quantity: int
    adverse_entry: int
    stop: int
    expiry: int


@dataclass(frozen=True, slots=True)
class Snapshot:
    """Trusted synthetic observations in book increments and virtual UTC milliseconds."""

    scope: str
    revision: int
    observed: int
    quote_observed: int
    armed: bool
    reconciled: bool
    lease: bool
    protection: bool
    halted: bool
    occupied: bool
    equity: int
    daily_base: int
    weekly_base: int
    peak: int
    other_risk: int
    margin_used: int
    available_margin: int
    liquidity: int
    bid: int
    ask: int
    evidence: str | None = None


@dataclass(frozen=True, slots=True)
class Reservation:
    risk: int
    notional: int
    margin: int


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def through_floor(units, percent, base):
    """True when equity has reached the floor. Equality is already through it."""
    if type(units) not in (int, Fraction) or type(percent) is not int or type(base) not in (
        int, Fraction,
    ):
        raise ValueError("floor")
    if percent not in (95, 98, 99) or base <= 0:
        raise ValueError("floor")
    return units * 100 <= percent * base


def _bounds(p: Policy, o: Request, s: Snapshot, now: int):
    _require(type(p) is Policy and type(o) is Request and type(s) is Snapshot, "invalid types")
    c = p.book.contract
    _text("intent", o.intent)
    _require(o.mode == "OFFLINE", "mode")
    _require(o.account == c.account and s.scope == p.book.scope, "account")
    _require(o.instrument == c.grid.identity.contract_id, "instrument")
    _require(o.side in ("BUY", "SELL"), "side")
    _require(s.armed is True, "disarmed")
    _require(s.reconciled is True, "unreconciled")
    _require(s.lease is True, "lease")
    _require(s.protection is True, "protection")
    _require(s.halted is False, "halt")
    _require(s.occupied is False, "occupied")
    _uint("clock", now)
    for field in ("revision", "equity", "daily_base", "weekly_base", "peak"):
        _uint(field, getattr(s, field), 1)
    for field in (
        "other_risk",
        "margin_used",
        "available_margin",
        "liquidity",
        "observed",
        "quote_observed",
    ):
        _uint(field, getattr(s, field))
    _require(s.peak >= s.equity, "peak below equity")
    _require(0 <= now - s.observed <= p.max_age, "account_stale")
    _require(0 <= now - s.quote_observed <= p.max_age, "quote_stale")
    _uint("expiry", o.expiry)
    index = c.session_index(now)
    _require(
        index >= 0
        and c.session_index(s.quote_observed) == index
        and s.quote_observed >= c.known_at,
        "session",
    )
    _require(now < o.expiry <= c.sessions[index].end, "expiry")
    for price in (s.bid, s.ask, o.adverse_entry, o.stop):
        p.book.price(price)
    _require(0 < s.ask - s.bid <= p.max_spread, "spread")
    buy = o.side == "BUY"
    _require(o.adverse_entry >= s.ask if buy else o.adverse_entry <= s.bid, "entry")
    _require(o.stop < s.bid if buy else o.stop > s.ask, "stop_direction")
    tick = int(p.tick_units)
    loss = (abs(o.adverse_entry - o.stop) + p.gap_ticks) * tick + p.round_trip_fee
    notional = max(o.adverse_entry, s.ask) * tick
    fixed = exact_units(p.book.margin_per_step, p.book.quantum)
    return loss, notional, fixed


def _evaluate(p, s, quantity, bounds):
    loss, value, fixed = bounds
    risk = quantity * loss
    notional = quantity * value
    margin = max(quantity * fixed, (notional + 9) // 10)
    total = s.other_risk + risk
    _require(risk * 400 <= s.equity, "per_entry_risk")
    _require(total * 200 <= s.equity, "aggregate_risk")
    _require(notional <= s.equity, "notional")
    _require((s.margin_used + margin) * 5 <= s.equity, "margin_cap")
    _require(margin + p.buffer <= s.available_margin, "margin_available")
    _require(quantity <= s.liquidity, "liquidity")
    post = s.equity - total
    _require(not through_floor(post, 99, s.daily_base), "daily_floor")
    _require(not through_floor(post, 98, s.weekly_base), "weekly_floor")
    _require(not through_floor(post, 95, s.peak), "drawdown_floor")
    return Reservation(risk, notional, margin)


def assess(p: Policy, o: Request, s: Snapshot, now: int) -> Reservation:
    bounds = _bounds(p, o, s, now)
    _uint("quantity", o.quantity, p.book.contract.min_steps)
    _require(o.quantity <= p.book.contract.max_steps, "quantity")
    return _evaluate(p, s, o.quantity, bounds)


def capacity(p: Policy, o: Request, s: Snapshot, now: int) -> int:
    """Largest integer step count passing all limits, or zero below minimum."""
    bounds = _bounds(p, o, s, now)
    low, high = 0, min(p.book.contract.max_steps, s.liquidity)
    while low < high:
        mid = (low + high + 1) // 2
        try:
            _evaluate(p, s, mid, bounds)
        except ValueError:
            high = mid - 1
        else:
            low = mid
    return low if low >= p.book.contract.min_steps else 0


@dataclass(frozen=True, slots=True)
class Status:
    state: str
    reserved: int
    attempts: int
    halted: bool


@dataclass(frozen=True, slots=True)
class Exposure:
    filled: int
    pending: int
    risk: int
    notional: int
    margin: int


@dataclass(frozen=True, slots=True)
class CarriedRisk:
    """Authenticated epoch opening. This is not account genesis and not a cash flow."""

    cash: int
    peak: int
    daily_base: int
    weekly_base: int
    halted: bool
    account: str
    currency: str
    max_age: int
    gap_ticks: int
    round_trip_fee: int
    buffer: int
    max_spread: int
    risk_periods: tuple[tuple[int, int], ...]
    prior_policy: str
    prior_attempt: str
    prior_tip: str
    prior_artifact: str
    rewarm: bool
    prior_end_ms: int | None = None
    next_scope: str | None = None
    risk_anchor_ms: int | None = None

    def __post_init__(self):
        if self.prior_end_ms is not None:
            _uint("prior end", self.prior_end_ms, 1)
            _require(type(self.next_scope) is str and len(self.next_scope) == 64
                     and set(self.next_scope) <= set("0123456789abcdef"), "opening scope")
        else:
            _require(self.next_scope is None, "undated opening scope")
        if self.risk_anchor_ms is not None:
            _uint("risk anchor", self.risk_anchor_ms)
            _require(self.prior_end_ms is not None and self.risk_periods, "risk anchor")
        _uint("cash", self.cash, 1)
        _uint("peak", self.peak, 1)
        _uint("daily", self.daily_base, 1)
        _uint("weekly", self.weekly_base, 1)
        _require(self.peak >= self.cash, "peak below equity")
        _require(type(self.halted) is bool and type(self.rewarm) is bool, "carried flags")
        if through_floor(self.cash, 95, self.peak):
            _require(self.halted, "unlatched drawdown")
        for name in ("max_age", "gap_ticks", "round_trip_fee", "max_spread"):
            _uint(name, getattr(self, name), 1)
        _uint("buffer", self.buffer, 0)
        _require(type(self.risk_periods) is tuple, "risk periods")
        for pair in self.risk_periods:
            _require(type(pair) is tuple and len(pair) == 2, "risk period")
            _uint("risk day", pair[0])
            _uint("risk week", pair[1])
        for name in (
            "account", "currency", "prior_policy", "prior_attempt", "prior_tip", "prior_artifact",
        ):
            _text(name, getattr(self, name))

    def to_json(self) -> str:
        body = asdict(self)
        if self.risk_anchor_ms is None:
            body.pop("risk_anchor_ms")
        if self.prior_end_ms is None:
            body.pop("prior_end_ms")
            body.pop("next_scope")
            body["schema"] = "carried-risk-v1"
        else:
            body["schema"] = ("carried-risk-v2" if self.risk_anchor_ms is None
                              else "carried-risk-v3")
        body["risk_periods"] = [list(pair) for pair in self.risk_periods]
        return canonical_json(body)

    @classmethod
    def from_json(cls, raw: str):
        try:
            data = json.loads(raw)
            _require(type(data) is dict, "carried risk")
            schema = data.get("schema")
            if schema in ("carried-risk-v2", "carried-risk-v3"):
                _require(data.get("prior_end_ms") is not None, "missing prior end")
                if schema == "carried-risk-v3":
                    _require(data.get("risk_anchor_ms") is not None, "missing risk anchor")
                else:
                    _require("risk_anchor_ms" not in data, "unexpected risk anchor")
            else:
                _require(schema == "carried-risk-v1"
                         and not {"prior_end_ms", "next_scope", "risk_anchor_ms"}.intersection(
                             data),
                         "carried risk")
            periods = data.pop("risk_periods")
            data.pop("schema")
            _require(type(periods) is list and all(
                type(pair) is list and len(pair) == 2 for pair in periods
            ), "risk periods")
            data["risk_periods"] = tuple(tuple(pair) for pair in periods)
            return cls(**data)
        except (TypeError, KeyError, ValueError, json.JSONDecodeError) as exc:
            raise ValueError("carried risk") from exc


def carried_opening_bases(policy: Policy, carried: CarriedRisk, now: int):
    """Derive first-entry risk bases from flat cash and the authenticated calendar.

    The carry remains the immutable partition-opening evidence. A later decision
    within that partition may advance a day/week, but not cash or peak.
    """
    _require(type(carried) is CarriedRisk, "carried opening")
    daily, weekly = carried.daily_base, carried.weekly_base
    if carried.risk_anchor_ms is None:
        return daily, weekly
    from grog.v2.cycle_history import baseline_pair

    _uint("opening decision", now)
    contract = policy.book.contract
    _require(carried.next_scope == policy.book.scope
             and carried.risk_periods == policy.risk_periods
             and carried.account == contract.account
             and carried.currency == contract.account_currency
             and carried.cash == exact_units(policy.book.initial, policy.book.quantum),
             "opening carry identity")
    _require(not carried.halted and not through_floor(carried.cash, 95, carried.peak),
             "carried drawdown halt")
    anchor = carried.risk_anchor_ms
    first = contract.session_index(anchor)
    _require(carried.prior_end_ms <= anchor <= now and first >= 0,
             "opening risk anchor")
    return baseline_pair(policy, daily, weekly, carried.cash, False, first, True, now)


def check_anchored_opening(policy, carried, snapshot, now):
    """Validate the token-bound first decision independently of its caller."""
    daily, weekly = carried_opening_bases(policy, carried, now)
    _require(type(snapshot) is Snapshot and snapshot.scope == policy.book.scope
             and snapshot.equity == carried.cash == snapshot.available_margin
             and snapshot.peak == carried.peak
             and not snapshot.other_risk and not snapshot.margin_used
             and (snapshot.daily_base, snapshot.weekly_base) == (daily, weekly),
             "opening carry snapshot")


@dataclass(frozen=True, slots=True)
class Gate:
    path: Path
    policy: Policy

    @classmethod
    def create(cls, path: Path, policy: Policy, *, carried: CarriedRisk | None = None):
        _require(path.suffix == ".grogrisk" and type(policy) is Policy, "dedicated risk store")
        halted, peak, daily, weekly, link = 0, 0, None, None, None
        if carried is not None:
            _require(type(carried) is CarriedRisk, "carried risk")
            contract = policy.book.contract
            _require(carried.account == contract.account, "carried account")
            _require(
                carried.currency == contract.account_currency == contract.settlement_currency,
                "carried currency",
            )
            _require(
                exact_units(policy.book.initial, policy.book.quantum) == carried.cash,
                "cash continuity",
            )
            _require(
                (policy.max_age, policy.gap_ticks, policy.round_trip_fee, policy.buffer,
                 policy.max_spread) == (
                    carried.max_age, carried.gap_ticks, carried.round_trip_fee, carried.buffer,
                    carried.max_spread,
                ),
                "carried policy",
            )
            _require(policy.risk_periods == carried.risk_periods, "carried calendar")
            if carried.next_scope is not None:
                _require(carried.next_scope == policy.book.scope, "carried scope mismatch")
            if carried.risk_anchor_ms is not None:
                _require(carried.risk_anchor_ms >= carried.prior_end_ms
                         and contract.session_index(carried.risk_anchor_ms) >= 0,
                         "invalid risk anchor")
            halted, peak = int(carried.halted), carried.peak
            daily, weekly, link = carried.daily_base, carried.weekly_base, carried.to_json()
        with path.open("xb"):
            pass
        gate = cls(path, policy)
        with gate._transaction(create=True) as db:
            db.execute("PRAGMA application_id=1196577585")
            db.execute("PRAGMA user_version=1")
            db.execute(
                "CREATE TABLE control(id INTEGER PRIMARY KEY CHECK(id=1),policy,halted,clock,peak,"
                "daily_base,weekly_base,carried)"
            )
            db.execute(
                "INSERT INTO control(id,policy,halted,clock,peak,daily_base,weekly_base,carried)"
                " VALUES(1,?,?,?,?,?,?,?)",
                (policy.key, halted, max(carried.prior_end_ms or 0,
                                         carried.risk_anchor_ms or 0) if carried else 0,
                 peak, daily, weekly, link),
            )
            db.execute("CREATE TABLE intents(token TEXT PRIMARY KEY,request,snapshot,created)")
            db.execute(
                "CREATE TABLE outbox(id INTEGER PRIMARY KEY CHECK(id=1),token,reserved,"
                "notional,margin,state)"
            )
            db.execute("CREATE TABLE fills(seq INTEGER PRIMARY KEY,identity UNIQUE,body)")
            db.execute("CREATE TABLE attempts(token TEXT PRIMARY KEY,at)")
            db.execute("CREATE TABLE audit(seq INTEGER PRIMARY KEY,reason,at)")
        return gate

    def _quarantine_path(self):
        return self.path.with_name(self.path.name + ".quarantine")

    def _quarantine(self, now: int):
        """Fail closed when the halt itself cannot be stored. Never claim that write succeeded."""
        marker = self._quarantine_path()
        payload = canonical_json(["session-quarantine-v1", self.path.name, now]).encode("ascii")
        try:
            fd = os.open(marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            return
        except OSError as exc:
            raise ValueError("session quarantine required") from exc
        try:
            os.write(fd, payload)
            os.fsync(fd)
        finally:
            os.close(fd)

    @contextmanager
    def _transaction(self, create=False):
        _require(self.path.suffix == ".grogrisk" and not self.path.is_symlink(), "risk path")
        marker = self._quarantine_path()
        _require(not marker.exists() and not marker.is_symlink(), "session quarantine")
        uri = self.path.resolve().as_uri() + "?mode=rw"
        with closing(sqlite3.connect(uri, uri=True, isolation_level=None, timeout=2)) as db, db:
            _require(db.execute("PRAGMA journal_mode").fetchone() == ("delete",), "journal")
            db.execute("PRAGMA synchronous=FULL")
            _require(db.execute("PRAGMA synchronous").fetchone() == (2,), "durability")
            db.execute("BEGIN IMMEDIATE")
            if not create:
                _require(
                    db.execute("PRAGMA application_id").fetchone() == (1196577585,)
                    and db.execute("PRAGMA user_version").fetchone() == (1,),
                    "schema",
                )
                _require(
                    db.execute("SELECT policy FROM control WHERE id=1").fetchone()
                    == (self.policy.key,),
                    "policy",
                )
            yield db

    def status(self) -> Status:
        with self._transaction() as db:
            row = db.execute("SELECT state,reserved FROM outbox").fetchone()
            state, risk = row or ("EMPTY", 0)
            halted = db.execute("SELECT halted FROM control").fetchone()[0]
            attempts = db.execute("SELECT count(*) FROM attempts").fetchone()[0]
            # Pending means consumption committed, but the attempt outcome is unknown.
            if state == "SEND_PENDING":
                return Status("UNKNOWN", risk, attempts, True)
            return Status(state, risk, attempts, bool(halted))

    def carried(self) -> CarriedRisk | None:
        with self._transaction() as db:
            raw, clock = db.execute("SELECT carried,clock FROM control WHERE id=1").fetchone()
        if raw is None:
            return None
        link = CarriedRisk.from_json(raw)
        if link.prior_end_ms is not None:
            _require(link.next_scope == self.policy.book.scope, "carried scope mismatch")
            _require(type(clock) is int and clock >= max(link.prior_end_ms,
                                                        link.risk_anchor_ms or 0),
                     "carried clock regression")
        return link

    def _anchored_carry(self, db):
        """The stored control bases remain the original anchor, not mutable resets."""
        raw, daily, weekly = db.execute(
            "SELECT carried,daily_base,weekly_base FROM control WHERE id=1"
        ).fetchone()
        if raw is None:
            return None
        carry = CarriedRisk.from_json(raw)
        if carry.risk_anchor_ms is None:
            return None
        _require((daily, weekly) == (carry.daily_base, carry.weekly_base)
                 and carry.to_json() == raw, "opening carry controls")
        return carry

    @staticmethod
    def _audit(db, reason, now):
        db.execute("INSERT INTO audit(reason,at) VALUES(?,?)", (reason, now))

    def _contain(self, now: int):
        try:
            with self._transaction() as db:
                db.execute("UPDATE control SET halted=1,clock=max(clock,?)", (now,))
                self._audit(db, "restart containment", now)
        except (sqlite3.OperationalError, OSError):
            self._quarantine(now)
            raise

    def recover(self, now: int) -> Status:
        """Commit the halt before reconstruction. A later failure cannot roll that halt back."""
        _uint("clock", now)
        self._contain(now)
        with self._transaction() as db:
            row = db.execute("SELECT request,snapshot,created,token FROM intents").fetchone()
            if row:
                request, snapshot, created, token = row
                _require(token == _digest([self.policy.key, request, snapshot, created]), "binding")
                budget = assess(
                    self.policy,
                    Request(**json.loads(request)),
                    Snapshot(**json.loads(snapshot)),
                    created,
                )
                db.execute(
                    "UPDATE outbox SET state='UNKNOWN',reserved=max(reserved,?),"
                    "notional=max(notional,?),margin=max(margin,?)",
                    (budget.risk, budget.notional, budget.margin),
                )
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='uncertainty'").fetchone():
                db.execute("UPDATE uncertainty SET latched=1")
            from grog.v2.execution_profile import read_profile

            profile = read_profile(db)
            active = db.execute("SELECT token FROM outbox").fetchone()
            if profile and profile.repeat and active and db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='cycle_bindings'"
            ).fetchone():
                from grog.v2.cycle_history import _active_prefix

                _active_prefix(db, self, active[0])
            self._audit(db, "restart reconciliation required", now)
        return self.status()

    def halt(self, reason: str, now: int):
        _text("reason", reason)
        _uint("clock", now)
        with self._transaction() as db:
            db.execute("UPDATE control SET halted=1")
            self._audit(db, reason, now)

    @contextmanager
    def _checked(self, now, s, *, advance_after=False):
        _uint("clock", now)
        failure = None
        with self._transaction() as db:
            halted, clock, peak = db.execute("SELECT halted,clock,peak FROM control").fetchone()
            _require(halted == 0, "halted")
            db.execute("SAVEPOINT decision")
            try:
                _require(now >= clock, "clock regression")
                _require(type(s) is Snapshot, "snapshot")
                _uint("peak", s.peak, 1)
                _require(s.peak >= peak, "peak regression")
                if not advance_after:
                    db.execute("UPDATE control SET clock=?,peak=?", (now, s.peak))
                yield db
                if advance_after:
                    db.execute("UPDATE control SET clock=?,peak=?", (now, s.peak))
                db.execute("RELEASE decision")
            except ValueError as exc:
                db.execute("ROLLBACK TO decision")
                db.execute("RELEASE decision")
                db.execute("UPDATE control SET clock=max(clock,?)", (now,))
                if type(s) is Snapshot and type(s.peak) is int and 0 < s.peak < 2**63:
                    db.execute("UPDATE control SET peak=max(peak,?)", (s.peak,))
                failure = exc
                if str(exc) not in {
                    "outstanding_reservation",
                    "already_consumed",
                    "missing_approval",
                    "quantity",
                    "notional",
                    "per_entry_risk",
                    "liquidity",
                    "expiry",
                    "stop_direction",
                }:
                    db.execute("UPDATE control SET halted=1")
                self._audit(db, str(exc), now)
        if failure is not None:
            raise failure

    def reserve(self, o: Request, s: Snapshot, now: int) -> str:
        with self._checked(now, s) as db:
            if not db.execute("SELECT 1 FROM intents").fetchone():
                _require(
                    not db.execute("SELECT 1 FROM attempts").fetchone()
                    and not db.execute(
                        "SELECT 1 FROM sqlite_master WHERE name IN "
                        "('cycle_archive','cycle_bindings')"
                    ).fetchone(),
                    "missing active cycle",
                )
                daily, weekly = db.execute(
                    "SELECT daily_base, weekly_base FROM control WHERE id=1"
                ).fetchone()
                if daily is not None:
                    _require(
                        s.daily_base == daily and s.weekly_base == weekly, "baseline reset"
                    )
            return self._reserve(db, o, s, now)

    def _reserve(self, db, o, s, now, *, rotating=False):
        existing = db.execute("SELECT snapshot FROM intents").fetchone()
        if existing:
            _require(existing == (canonical_json(asdict(s)),), "state_changed")
            raise ValueError("outstanding_reservation")
        from grog.v2.execution_profile import read_profile

        if not rotating:
            carry = self._anchored_carry(db)
            if carry is not None:
                _require(not db.execute("SELECT 1 FROM attempts").fetchone()
                         and not db.execute("SELECT 1 FROM outbox").fetchone(),
                         "missing active cycle")
                check_anchored_opening(self.policy, carry, s, now)
        budget = assess(self.policy, o, s, now)
        profile = read_profile(db)
        if rotating and profile and profile.repeat:
            from grog.v2.execution_profile import rotation_profile

            profile = rotation_profile(profile, s.evidence)[0]
        if profile:
            profile.check_request(self.policy, o, s, now)
        request = canonical_json(asdict(o))
        snapshot = canonical_json(asdict(s))
        token = _digest([self.policy.key, request, snapshot, now])
        db.execute("INSERT INTO intents VALUES(?,?,?,?)", (token, request, snapshot, now))
        db.execute(
            "INSERT INTO outbox VALUES(1,?,?,?,?,'APPROVED')",
            (token, budget.risk, budget.notional, budget.margin),
        )
        self._audit(db, "reserved", now)
        return token

    def dispatch(self, token: str, o: Request, s: Snapshot, now: int, *, lose_reply=False):
        """Commit consumption before the isolated simulator records a single attempt."""
        from grog.v2.cycle_history import _active_prefix

        with self._checked(now, s) as db:
            row = db.execute(
                "SELECT request,snapshot,created,reserved,notional,margin,state "
                "FROM intents JOIN outbox USING(token) WHERE token=?",
                (token,),
            ).fetchone()
            _require(row is not None, "missing_approval")
            request, snapshot, created, risk, notional, margin, state = row
            _require(state == "APPROVED", "already_consumed")
            _require(
                type(o) is Request and request == canonical_json(asdict(o)), "approval_mismatch"
            )
            _require(snapshot == canonical_json(asdict(s)), "state_changed")
            _require(
                token == _digest([self.policy.key, request, snapshot, created]), "token mismatch"
            )
            from grog.v2.execution_profile import read_profile

            profile = read_profile(db)
            if profile:
                profile.check_request(self.policy, o, s, now)
            prefix = _active_prefix(db, self, token)
            _require(prefix is None or now == created, "rotated decision clock")
            budget = assess(self.policy, o, s, now)
            _require(budget == Reservation(risk, notional, margin), "reservation_mismatch")
            db.execute("UPDATE outbox SET state='SEND_PENDING'")
            self._audit(db, "consumed", now)
        with self._transaction() as db:
            _require(db.execute("SELECT halted FROM control").fetchone() == (0,), "halted")
            saved = db.execute("SELECT token,reserved,notional,margin,state FROM outbox").fetchone()
            _require(
                saved == (token, budget.risk, budget.notional, budget.margin, "SEND_PENDING"),
                "pending mismatch",
            )
            _require(db.execute("SELECT clock FROM control").fetchone() == (now,), "clock changed")
            _active_prefix(db, self, token)
            db.execute("INSERT INTO attempts VALUES(?,?)", (token, now))
            db.execute("UPDATE outbox SET state=?", ("UNKNOWN" if lose_reply else "SUBMITTED",))
            if lose_reply:
                db.execute("UPDATE control SET halted=1")
                if prefix is not None:
                    db.execute("UPDATE uncertainty SET latched=1")
            self._audit(db, "lost_reply" if lose_reply else "simulated_attempt", now)
        if lose_reply:
            raise TimeoutError("simulated lost response")

    def observe_fill(self, token: str, fact: Fact, *, protected_steps: int) -> Exposure:
        """Consume a synthetic entry observation even when halted. Never release an unknown."""
        failure = None
        with self._transaction() as db:
            db.execute("SAVEPOINT observation")
            try:
                exposure = self._observe(db, token, fact, protected_steps)
            except ValueError as exc:
                db.execute("ROLLBACK TO observation")
                db.execute("UPDATE control SET halted=1")
                self._audit(db, str(exc), db.execute("SELECT clock FROM control").fetchone()[0])
                failure = exc
            db.execute("RELEASE observation")
        if failure is not None:
            raise failure
        return exposure

    def _observe(self, db, token, fact, protected_steps):
        _require(
            not db.execute("SELECT 1 FROM sqlite_master WHERE name='reports'").fetchone(),
            "lifecycle owns observations",
        )
        p = self.policy
        _require(
            type(fact) is Fact and fact.kind is Kind.FILL and fact.scope == p.book.scope,
            "unbound fill",
        )
        row = db.execute(
            "SELECT request,snapshot,created,at FROM intents JOIN attempts "
            "USING(token) WHERE token=?",
            (token,),
        ).fetchone()
        _require(row is not None, "unknown attempt")
        request, snapshot, created, attempted = row
        _require(token == _digest([p.key, request, snapshot, created]), "binding")
        o = Request(**json.loads(request))
        s = Snapshot(**json.loads(snapshot))
        _require(fact.at >= attempted and (fact.steps > 0) == (o.side == "BUY"), "fill mismatch")
        body = canonical_json(fact.record())
        prior = db.execute("SELECT body FROM fills WHERE identity=?", (fact.identity,)).fetchone()
        if prior:
            _require(prior == (body,), "conflicting fill")
        else:
            db.execute("INSERT INTO fills(identity,body) VALUES(?,?)", (fact.identity, body))
        fills = [_decode(r[0]) for r in db.execute("SELECT body FROM fills ORDER BY seq")]
        statement = project(p.book, fills)[-1]
        filled = abs(statement.position)
        remaining = max(0, o.quantity - filled)
        unit_loss, value, fixed = _bounds(p, o, s, attempted)
        tick = int(p.tick_units)
        risk = remaining * unit_loss
        notional = remaining * value
        for fill in fills:
            qty = abs(fill.steps)
            distance = (fill.ticks - o.stop) if o.side == "BUY" else (o.stop - fill.ticks)
            fee = ceil(Fraction(fill.fee) / Fraction(p.book.quantum))
            risk += qty * (max(0, distance) + p.gap_ticks) * tick + max(
                qty * p.round_trip_fee, 2 * fee
            )
            notional += qty * fill.ticks * tick
        margin = max((filled + remaining) * fixed, (notional + 9) // 10)
        for amount in (risk, notional, margin):
            _uint("exposure", amount)
        post = s.equity - s.other_risk - risk
        if (
            type(protected_steps) is not int
            or protected_steps != filled
            or filled > o.quantity
            or risk * 400 > s.equity
            or (s.other_risk + risk) * 200 > s.equity
            or notional > s.equity
            or (s.margin_used + margin) * 5 > s.equity
            or margin + p.buffer > s.available_margin
            or through_floor(post, 99, s.daily_base)
            or through_floor(post, 98, s.weekly_base)
            or through_floor(post, 95, s.peak)
            or any((f.ticks <= o.stop if o.side == "BUY" else f.ticks >= o.stop) for f in fills)
        ):
            db.execute("UPDATE control SET halted=1")
            self._audit(db, "fill protection or risk breach", fact.at)
        db.execute(
            "UPDATE outbox SET reserved=?,notional=?,margin=? WHERE token=?",
            (risk, notional, margin, token),
        )
        if not prior:
            self._audit(db, "fill observed", fact.at)
        return Exposure(filled, remaining, risk, notional, margin)


def reconcile(
    p: Policy,
    o: Request,
    s: Snapshot,
    manifest: Manifest,
    quote: QuoteEvent,
    path: Path,
    expected_tip: str,
    now: int,
    *,
    opening: bool = False,
    carried: CarriedRisk | None = None,
) -> Snapshot:
    """Check trusted synthetic controls against a decoded B1 quote and pinned B2a journal."""
    _text("expected tip", expected_tip)
    _require(
        type(manifest) is Manifest and manifest.contract == p.book.contract, "contract mismatch"
    )
    manifest.check(quote)
    _bounds(p, o, s, now)
    _require(
        quote.stamp.available_at_ms <= now
        and (quote.stamp.event_time_ms, quote.bid_ticks, quote.ask_ticks)
        == (s.quote_observed, s.bid, s.ask),
        "quote mismatch",
    )
    size = quote.ask_size_steps if o.side == "BUY" else quote.bid_size_steps
    _require(size is not None and s.liquidity <= size, "unverified liquidity")
    history = read(path, p.book, expected_tip=expected_tip)
    _require(not history.blocked, "unreconciled ledger")
    unit = Fraction(p.book.quantum)
    if carried is not None:
        _require(opening is False and type(carried) is CarriedRisk, "carried opening")
        _require(not history.rows and expected_tip == p.book.scope, "invalid opening ledger")
        initial = exact_units(p.book.initial, p.book.quantum)
        _require(initial == carried.cash == s.equity, "cash continuity")
        daily, weekly = carried_opening_bases(p, carried, now)
        _require(
            s.peak == carried.peak and (s.daily_base, s.weekly_base) == (daily, weekly),
            "baseline continuity",
        )
        _require(
            s.available_margin == initial and not s.margin_used and not s.other_risk,
            "account mismatch",
        )
        _require(
            carried.account == p.book.contract.account
            and carried.currency == p.book.contract.account_currency,
            "carried account",
        )
        if carried.halted or through_floor(s.equity, 95, s.peak):
            raise ValueError("carried drawdown halt")
    elif opening is True:
        _require(not history.rows and expected_tip==p.book.scope,"invalid opening ledger")
        initial=exact_units(p.book.initial,p.book.quantum)
        _require(s.equity==s.daily_base==s.weekly_base==s.peak==initial and
                 s.available_margin==initial and not s.margin_used and not s.other_risk,
                 "account mismatch")
    else:
        _require(opening is False and history.rows,"unreconciled ledger")
        row = history.rows[-1]
        _require(not row.position and row.at <= s.observed, "occupied or stale")
        mark = row.mark(p.book, s.bid, s.ask, now)
        _require(
            mark.equity == s.equity * unit
            and row.margin == s.margin_used * unit
            and s.available_margin * unit <= mark.free,
            "account mismatch",
        )
    evidence = _digest([history.tip, manifest.fingerprint, quote.canonical_record()])
    return replace(s, evidence=evidence)
