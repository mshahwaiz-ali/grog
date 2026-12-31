"""Synthetic T0-D inputs replayed against the GROG implementation, no framework imports."""

import sqlite3
from dataclasses import replace
from decimal import Decimal

import pytest
from test_accounting import B

from grog.v2.risk import Gate, Policy, Request, Snapshot, assess, capacity

GRID = replace(
    B.contract.grid, identity=replace(B.contract.grid.identity, contract_id="SYNTH-GOLD-01")
)
BOOK = replace(
    B,
    contract=replace(
        B.contract, grid=GRID, account="SYNTH-ACCOUNT", max_ticks=100000000, max_steps=100
    ),
)
P = Policy(BOOK, 10, 10, 400, 0, 10)
ORDER = Request(
    "intent-1", "OFFLINE", "SYNTH-ACCOUNT", "SYNTH-GOLD-01", "BUY", 2, 10100, 10000, 1030
)
S = Snapshot(
    BOOK.scope,
    1,
    995,
    997,
    True,
    True,
    True,
    True,
    False,
    False,
    10000000,
    10000000,
    10000000,
    10000000,
    0,
    0,
    10000000,
    100,
    10099,
    10100,
)


def snapshot(order):
    return replace(
        S,
        bid=order.adverse_entry - (order.side == "BUY"),
        ask=order.adverse_entry + (order.side == "SELL"),
    )


@pytest.fixture
def gate(tmp_path):
    return Gate.create(tmp_path / "fixture.grogrisk", P)


@pytest.mark.parametrize(
    ("name", "changes", "reason"),
    [
        ("mode", dict(mode="LIVE"), "mode"),
        ("account", dict(account="OTHER"), "account"),
        ("instrument", dict(instrument="OTHER"), "instrument"),
        ("quantity_zero", dict(quantity=0), "quantity"),
        ("quantity_bool", dict(quantity=True), "quantity"),
        ("quantity_float", dict(quantity=2.0), "quantity"),
        ("expiry", dict(expiry=1000), "expiry"),
        ("stop_direction", dict(stop=10101), "stop_direction"),
        ("per_entry_risk", dict(quantity=17), "per_entry_risk"),
        ("notional", dict(adverse_entry=600000, stop=599900), "notional"),
        ("per_entry_above_ceiling", dict(stop=8899), "per_entry_risk"),
        ("notional_above_ceiling", dict(adverse_entry=500001, stop=499901), "notional"),
    ],
)
def test_order_veto(gate, name, changes, reason):
    o = replace(ORDER, **changes)
    with pytest.raises(ValueError, match=reason):
        gate.reserve(o, snapshot(o), 1000)
    assert gate.status().reserved == gate.status().attempts == 0


@pytest.mark.parametrize(
    ("name", "changes", "reason"),
    [
        ("disarmed", dict(armed=False), "disarmed"),
        ("unreconciled", dict(reconciled=False), "unreconciled"),
        ("lease_lost", dict(lease=False), "lease"),
        ("protection_missing", dict(protection=False), "protection"),
        ("halted", dict(halted=True), "halt"),
        ("existing_exposure", dict(occupied=True), "occupied"),
        ("stale_account", dict(observed=989), "account_stale"),
        ("future_account", dict(observed=1001), "account_stale"),
        ("stale_quote", dict(quote_observed=989), "quote_stale"),
        ("missing_equity", dict(equity=0), "equity"),
        ("aggregate_risk", dict(other_risk=48000), "aggregate_risk"),
        ("margin_cap", dict(margin_used=1990000), "margin_cap"),
        ("margin_available", dict(available_margin=1000), "margin_available"),
        ("liquidity", dict(liquidity=1), "liquidity"),
        ("daily_floor", dict(daily_base=10100000), "daily_floor"),
        ("weekly_floor", dict(weekly_base=10202000), "weekly_floor"),
        ("drawdown_floor", dict(peak=10525000), "drawdown_floor"),
    ],
)
def test_account_veto(gate, name, changes, reason):
    with pytest.raises(ValueError, match=reason):
        gate.reserve(ORDER, replace(S, **changes), 1000)
    assert gate.status().attempts == gate.status().reserved == 0


def test_no_approval(gate):
    with pytest.raises(ValueError):
        gate.dispatch("missing", ORDER, S, 1000)
    assert gate.status().attempts == 0


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("intent", "other-intent"),
        ("mode", "LIVE"),
        ("account", "OTHER"),
        ("instrument", "OTHER"),
        ("side", "SELL"),
        ("quantity", 3),
        ("adverse_entry", 10101),
        ("stop", 10001),
        ("expiry", 1031),
    ],
)
def test_tamper(gate, field, value):
    token = gate.reserve(ORDER, S, 1000)
    with pytest.raises(ValueError):
        gate.dispatch(token, replace(ORDER, **{field: value}), S, 1000)
    assert gate.status().reserved == 3000 and not gate.status().attempts


@pytest.mark.parametrize(
    ("name", "o", "s", "now"),
    [
        ("changed_state", ORDER, replace(S, lease=False), 1000),
        ("stale_at_send", ORDER, S, 1006),
        ("expired_at_send", replace(ORDER, expiry=1001), S, 1001),
    ],
)
def test_changed(gate, name, o, s, now):
    token = gate.reserve(o, S, 1000)
    with pytest.raises(ValueError):
        gate.dispatch(token, o, s, now)
    assert gate.status().reserved == 3000 and not gate.status().attempts


def test_reservation_mismatch(gate):
    token = gate.reserve(ORDER, S, 1000)
    with sqlite3.connect(gate.path) as db:
        db.execute("UPDATE outbox SET reserved=1")
    with pytest.raises(ValueError):
        gate.dispatch(token, ORDER, S, 1000)
    assert gate.status().attempts == 0 and gate.status().halted


@pytest.mark.parametrize("stage", ["approval_write_failure", "dispatch_write_failure"])
def test_write_failure(gate, stage):
    approval = stage.startswith("approval")
    token = None if approval else gate.reserve(ORDER, S, 1000)
    with sqlite3.connect(gate.path) as db:
        op = "INSERT" if approval else "UPDATE"
        db.execute(
            f"CREATE TRIGGER fail BEFORE {op} ON outbox BEGIN SELECT RAISE(ABORT,'fault'); END"
        )
    with pytest.raises(sqlite3.DatabaseError):
        if approval:
            gate.reserve(ORDER, S, 1000)
        else:
            gate.dispatch(token, ORDER, S, 1000)
    assert gate.status().reserved == (0 if approval else 3000) and not gate.status().attempts
    if approval:
        with sqlite3.connect(gate.path) as db:
            assert db.execute("SELECT count(*) FROM intents").fetchone() == (0,)


@pytest.mark.parametrize(
    ("name", "o", "risk"),
    [
        ("authorized_long_once", ORDER, 3000),
        ("authorized_short_once", replace(ORDER, side="SELL", stop=10200), 3000),
        ("per_entry_exact_ceiling", replace(ORDER, stop=8900), 25000),
        ("notional_exact_ceiling", replace(ORDER, adverse_entry=500000, stop=499900), 3000),
    ],
)
def test_authorized(gate, name, o, risk):
    s = snapshot(o)
    token = gate.reserve(o, s, 1000)
    assert gate.status().reserved == risk
    with pytest.raises(ValueError):
        gate.reserve(replace(o, intent="second"), s, 1000)
    gate.dispatch(token, o, s, 1000)
    with pytest.raises(ValueError):
        gate.dispatch(token, o, s, 1000)
    with pytest.raises(ValueError):
        gate.reserve(replace(o, intent="second"), s, 1000)
    assert gate.status().attempts == 1 and gate.status().reserved == risk


def test_timeout_no_resend(gate):
    token = gate.reserve(ORDER, S, 1000)
    with pytest.raises(TimeoutError):
        gate.dispatch(token, ORDER, S, 1000, lose_reply=True)
    restarted = Gate(gate.path, P)
    assert restarted.status().state == "UNKNOWN" and restarted.status().halted
    with pytest.raises(ValueError):
        restarted.dispatch(token, ORDER, S, 1000)
    with pytest.raises(ValueError):
        restarted.reserve(replace(ORDER, intent="second"), S, 1000)
    assert restarted.status().attempts == 1 and restarted.status().reserved == 3000


def test_capacity():
    assert capacity(P, ORDER, S, 1000) == 16
    assert capacity(P, ORDER, replace(S, liquidity=3), 1000) == 3
    assert capacity(P, replace(ORDER, stop=7600), S, 1000) == 0
    assert capacity(P, replace(ORDER, stop=9050), S, 1000) == 2
    assert capacity(replace(P, gap_ticks=200), ORDER, S, 1000) == 7
    assert assess(P, ORDER, S, 1000).margin == 20200
    with pytest.raises(ValueError):
        replace(
            P,
            book=replace(
                BOOK,
                quantum=Decimal("0.001"),
                contract=replace(BOOK.contract, account_currency="PKR"),
            ),
        )


def test_peak_halt_persists(gate):
    with pytest.raises(ValueError, match="drawdown_floor"):
        gate.reserve(ORDER, replace(S, peak=10525000), 1000)
    reopened = Gate(gate.path, P)
    assert reopened.status().halted
    with pytest.raises(ValueError):
        reopened.reserve(ORDER, S, 1001)


def test_policy_and_clock(gate):
    token = gate.reserve(ORDER, S, 1000)
    with pytest.raises(ValueError):
        Gate(gate.path, replace(P, gap_ticks=20)).dispatch(token, ORDER, S, 1000)
    with pytest.raises(ValueError):
        gate.dispatch(token, ORDER, S, 999)
    assert gate.status().halted and gate.status().attempts == 0


def test_minimum_and_margin_buffer():
    book = replace(BOOK, contract=replace(BOOK.contract, min_steps=3))
    p = replace(P, book=book)
    s = replace(S, scope=book.scope, liquidity=2)
    assert capacity(p, ORDER, s, 1000) == 0
    with pytest.raises(ValueError):
        assess(p, ORDER, s, 1000)
    with pytest.raises(ValueError):
        assess(replace(P, buffer=1), ORDER, replace(S, available_margin=20200), 1000)


def test_competing_consumers(gate):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    barrier = Barrier(2)

    def reserve(i):
        barrier.wait()
        try:
            return gate.reserve(replace(ORDER, intent=str(i)), S, 1000), i
        except ValueError:
            return None

    with ThreadPoolExecutor(2) as pool:
        wins = list(filter(None, pool.map(reserve, range(2))))
        assert len(wins) == 1
        token, i = wins[0]

        def consume(_):
            barrier.wait()
            try:
                Gate(gate.path, P).dispatch(token, replace(ORDER, intent=str(i)), S, 1000)
                return True
            except ValueError:
                return False

        assert sum(pool.map(consume, range(2))) == 1
    assert gate.status().attempts == 1


def test_dispatch_gap(gate):
    token = gate.reserve(ORDER, S, 1000)
    with sqlite3.connect(gate.path) as db:
        db.execute(
            "CREATE TRIGGER fail BEFORE INSERT ON attempts BEGIN SELECT RAISE(ABORT,'lost'); END"
        )
    with pytest.raises(sqlite3.DatabaseError):
        gate.dispatch(token, ORDER, S, 1000)
    reopened = Gate(gate.path, P)
    assert reopened.status().state == "UNKNOWN" and reopened.status().halted
    with pytest.raises(ValueError):
        reopened.dispatch(token, ORDER, S, 1000)
    assert reopened.status().attempts == 0 and reopened.status().reserved == 3000


def test_new_observation_invalidates_old_approval(gate):
    token = gate.reserve(ORDER, S, 1000)
    with pytest.raises(ValueError):
        gate.reserve(ORDER, replace(S, revision=2, lease=False), 1001)
    with pytest.raises(ValueError):
        gate.dispatch(token, ORDER, S, 1001)
    assert gate.status().attempts == 0


def test_partial_and_late(gate):
    from test_accounting import fact

    token = gate.reserve(ORDER, S, 1000)
    gate.dispatch(token, ORDER, S, 1000)
    first = fact(1001, 1, 10100, "2", b=BOOK)
    late = fact(1002, 1, 10110, "2", b=BOOK)
    partial = gate.observe_fill(token, first, protected_steps=1)
    assert (partial.filled, partial.pending, partial.risk) == (1, 1, 3000)
    assert Gate(gate.path, P).observe_fill(token, first, protected_steps=1) == partial
    full = gate.observe_fill(token, late, protected_steps=1)
    assert (full.filled, full.pending, full.risk) == (2, 0, 3100)
    assert gate.status().halted and gate.status().reserved == 3100


def test_unknown_fill_never_rearms(gate):
    from test_accounting import fact

    token = gate.reserve(ORDER, S, 1000)
    with pytest.raises(TimeoutError):
        gate.dispatch(token, ORDER, S, 1000, lose_reply=True)
    r = gate.observe_fill(token, fact(1001, 1, 10100, "2", b=BOOK), protected_steps=1)
    assert r.pending == 1 and gate.status().halted
    assert gate.status().state == "UNKNOWN"


def test_fee_conflict_halts(gate):
    from test_accounting import fact

    token = gate.reserve(ORDER, S, 1000)
    gate.dispatch(token, ORDER, S, 1000)
    first = fact(1001, 1, 10100, "2", b=BOOK)
    gate.observe_fill(token, first, protected_steps=1)
    with pytest.raises(ValueError):
        gate.observe_fill(token, replace(first, fee=Decimal(7)), protected_steps=1)
    assert gate.status().halted


def test_verified_inputs(tmp_path, gate):
    from test_accounting import fact
    from test_boundary import M, Q

    from grog.v2.ledger import append
    from grog.v2.risk import reconcile

    path = tmp_path / "source.grogledger"
    history = append(path, BOOK, [fact(10, 1, 10100, b=BOOK), fact(11, -1, 10100, b=BOOK)])
    manifest = replace(M, contract=BOOK.contract)
    stamp = replace(Q.stamp, event_time_ms=997, source_available_ms=997, received_time_ms=998)
    q = replace(Q, stamp=stamp, grid=GRID, bid_ticks=10099, ask_ticks=10100, ask_size_steps=100)
    state = reconcile(P, ORDER, S, manifest, q, path, history.tip, 1000)
    token = gate.reserve(ORDER, state, 1000)
    with pytest.raises(ValueError):
        reconcile(P, ORDER, S, manifest, replace(q, ask_size_steps=None), path, history.tip, 1000)
    with pytest.raises(ValueError):
        reconcile(P, ORDER, replace(S, equity=9999999), manifest, q, path, history.tip, 1000)
    with pytest.raises(ValueError):
        reconcile(P, ORDER, S, manifest, q, path, "old", 1000)
    with pytest.raises(ValueError):
        gate.dispatch(token, ORDER, S, 1000)
    assert not gate.status().attempts


@pytest.mark.parametrize(
    "changes",
    [
        dict(quote_observed=1001),
        dict(equity=True),
        dict(lease=1),
        dict(reconciled=None),
        dict(ask=10099),
        dict(bid=10001),
        dict(peak=9999999),
    ],
)
def test_invalid_state(gate, changes):
    with pytest.raises(ValueError):
        gate.reserve(ORDER, replace(S, **changes), 1000)
    assert not gate.status().attempts


def test_operator_halt(gate):
    token = gate.reserve(ORDER, S, 1000)
    gate.halt("operator", 1001)
    with pytest.raises(ValueError):
        Gate(gate.path, P).dispatch(token, ORDER, S, 1002)
    assert gate.status().halted and gate.status().reserved == 3000 and not gate.status().attempts


def test_approval_cannot_survive_updated_revision(gate):
    token = gate.reserve(ORDER, S, 1000)
    with pytest.raises(ValueError):
        gate.reserve(replace(ORDER, quantity=999), replace(S, revision=2), 1001)
    with pytest.raises(ValueError):
        gate.dispatch(token, ORDER, S, 1001)


def test_invalidated_protection_after_partial(gate):
    from test_accounting import fact

    token = gate.reserve(ORDER, S, 1000)
    gate.dispatch(token, ORDER, S, 1000)
    first = fact(1001, 1, 10100, "2", b=BOOK)
    gate.observe_fill(token, first, protected_steps=0)
    assert gate.status().halted
    extra = gate.observe_fill(token, fact(1002, 1, 10120, "2", b=BOOK), protected_steps=2)
    assert extra.risk == 3200 and gate.status().halted


def test_process_interrupted_after_consumption(gate, tmp_path):
    import os
    import subprocess
    import sys
    from pathlib import Path

    token = gate.reserve(ORDER, S, 1000)
    child = """
import os,sys
from pathlib import Path
from contextlib import contextmanager
from test_risk import Gate, P, ORDER, S
class Crash(Gate):
    @contextmanager
    def _transaction(self,create=False):
        with super()._transaction(create) as db:
            yield db
        os._exit(73)
Crash(Path(sys.argv[1]),P).dispatch(sys.argv[2],ORDER,S,1000)
"""
    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (root / "src", root / "tests/v2"))))
    result = subprocess.run(
        [sys.executable, "-c", child, str(gate.path), token], cwd=tmp_path, env=env, timeout=20
    )
    assert result.returncode == 73
    restarted = Gate(gate.path, P)
    assert restarted.status().state == "UNKNOWN" and restarted.status().reserved == 3000
    with pytest.raises(ValueError):
        restarted.dispatch(token, ORDER, S, 1000)
    assert not restarted.status().attempts


def test_repricing_at_limit(gate):
    from test_accounting import fact

    order = replace(ORDER, stop=8900)
    token = gate.reserve(order, S, 1000)
    gate.dispatch(token, order, S, 1000)
    exposure = gate.observe_fill(token, fact(1001, 1, 10101, "2", b=BOOK), protected_steps=1)
    assert exposure.risk == 25010 and exposure.pending == 1
    assert gate.status().halted
