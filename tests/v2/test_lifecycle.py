"""Independent synthetic lifecycle and replay vectors on the B2b dispatch boundary."""

import sqlite3
from dataclasses import replace
from decimal import Decimal

import pytest
from test_accounting import fact
from test_boundary import M, Q
from test_risk import BOOK, ORDER, P, S

from grog.v2.accounting import Kind
from grog.v2.lifecycle import Action, Lifecycle, Proof, Report
from grog.v2.risk import Gate


def start(tmp_path, *, lost=False, order=ORDER, s=S):
    gate = Gate.create(tmp_path / "orders.grogrisk", P)
    token = gate.reserve(order, s, 1000)
    if lost:
        with pytest.raises(TimeoutError):
            gate.dispatch(token, order, s, 1000, lose_reply=True)
    else:
        gate.dispatch(token, order, s, 1000)
    return Lifecycle(gate, token)


def report(life, n, kind, deal=None, stop=None, protected=0, at=None):
    return Report(life.token, n, 1000 + n if at is None else at, kind, deal, stop, protected)


def entry(i=1002, qty=1, price=10100):
    return fact(i, qty, price, str(2 * qty), b=BOOK)


def quote(i, at, bid=10099, ask=10100, qty=1):
    return replace(
        Q,
        stamp=replace(
            Q.stamp,
            arrival_sequence=i,
            source_sequence=i,
            source_event_key=str(i),
            event_time_ms=at,
            source_available_ms=at,
            received_time_ms=at,
        ),
        grid=BOOK.contract.grid,
        bid_ticks=bid,
        ask_ticks=ask,
        bid_size_steps=qty,
        ask_size_steps=qty,
    )


MANIFEST = replace(M, contract=BOOK.contract)


def test_partial_cancel_late(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    first = report(life, 2, Action.ENTRY, entry(), 10000, 1)
    a = life.apply(first)
    assert (a.phase, a.filled, a.pending, a.position, a.cash) == ("PARTIAL", 1, 1, 1, 99998)
    assert life.apply(first) == a
    assert life.apply(report(life, 3, Action.CANCEL_REQUEST)).pending == 1
    late = report(life, 4, Action.ENTRY, entry(1004), 10000, 2)
    b = life.apply(late)
    assert (b.filled, b.pending, b.position, b.cash) == (2, 0, 2, 99996)
    assert life.gate.status().attempts == 1
    assert Lifecycle(Gate(life.gate.path, P), life.token).view() == b


def test_cancel_holds_unknown_remainder(tmp_path):
    life = start(tmp_path, lost=True)
    assert life.view().unknown
    life.apply(report(life, 1, Action.ACK))
    life.apply(report(life, 2, Action.ENTRY, entry(), 10000, 1))
    life.apply(report(life, 3, Action.CANCEL_REQUEST))
    state = life.apply(report(life, 4, Action.CANCELLED))
    assert state.unknown and state.pending == 1 and life.gate.status().reserved == 3000
    proof = Proof(life.token, 4, state.tip, "CANCELLED", 1, 1, 10000, 1, state.cash)
    with pytest.raises(ValueError):
        life.reconcile(replace(proof, position=0))
    assert life.view().unknown
    final = life.reconcile(proof)
    assert final.pending == 0 and final.position == 1 and not final.unknown
    assert life.gate.status().reserved == 1500 and life.gate.status().halted


def test_gap_and_replay(tmp_path):
    life = start(tmp_path)
    later = report(life, 2, Action.ENTRY, entry(), 10000, 1)
    assert life.apply(later).unknown
    assert life.view().filled == 0
    state = life.apply(report(life, 1, Action.ACK))
    assert state.filled == 1 and state.unknown
    proof = Proof(life.token, 2, state.tip, "PARTIAL", 1, 1, 10000, 1, 99998)
    assert not life.reconcile(proof).unknown
    assert life.apply(later) == life.view()
    assert life.gate.status().halted


@pytest.mark.parametrize("change", [dict(fee=Decimal(7)), dict(ticks=10101), dict(steps=2)])
def test_conflicting_deal(tmp_path, change):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    deal = entry()
    life.apply(report(life, 2, Action.ENTRY, deal, 10000, 1))
    with pytest.raises(ValueError):
        life.apply(report(life, 3, Action.ENTRY, replace(deal, **change), 10000, 1))
    assert life.view().unknown and life.view().cash == 99998 and life.gate.status().halted


def test_linked_correction(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    life.apply(report(life, 2, Action.ENTRY, entry(), 10000, 1))
    revision = fact(1003, fee="7", kind=Kind.REVISE_FEE, link="1002", b=BOOK)
    r = report(life, 3, Action.CORRECTION, revision)
    assert life.apply(r).cash == 99993
    assert life.apply(r).cash == 99993
    assert life.gate.status().reserved >= 3000


def test_replace_reject_keeps_prior(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    life.apply(report(life, 2, Action.ENTRY, entry(qty=2), 10000, 2))
    assert life.apply(report(life, 3, Action.REPLACE_REQUEST, stop=10050)).stop == 10000
    state = life.apply(report(life, 4, Action.REPLACE_REJECTED))
    assert state.stop == 10000 and state.protected == 2 and life.gate.status().halted


def test_stop_gap_while_halted(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    a = life.quote(MANIFEST, quote(1, 1002, qty=2))
    assert (a.position, a.protected, a.stop) == (2, 2, 10000)
    life.gate.halt("operator", 1003)
    z = life.quote(MANIFEST, quote(2, 1004, 9000, 9001, 2))
    assert z.cash == 99772 and z.position == z.protected == 0
    assert life.gate.status().reserved == 0
    assert life.quote(MANIFEST, quote(3, 1005, 8999, 9000, 2)).cash == 99772


def test_no_early_or_repeated_liquidity(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    with pytest.raises(ValueError):
        life.quote(MANIFEST, quote(1, 1000))
    q = quote(1, 1002)
    a = life.quote(MANIFEST, q)
    assert a.position == 1
    assert life.quote(MANIFEST, q) == a
    assert life.quote(MANIFEST, quote(2, 1003)).position == 2


def test_wrong_store_and_wrong_token(tmp_path):
    life = start(tmp_path)
    with pytest.raises(ValueError):
        Lifecycle(life.gate, "wrong").view()
    with pytest.raises(ValueError):
        life.apply(replace(report(life, 1, Action.ACK), token="foreign"))
    assert life.gate.status().attempts == 1


def test_crash_rollback(tmp_path):
    life = start(tmp_path)
    start_state = life.apply(report(life, 1, Action.ACK))
    with sqlite3.connect(life.gate.path) as db:
        db.execute(
            "CREATE TRIGGER fail BEFORE UPDATE ON outbox BEGIN SELECT RAISE(ABORT,'full'); END"
        )
    with pytest.raises(sqlite3.DatabaseError):
        life.apply(report(life, 2, Action.ENTRY, entry(), 10000, 1))
    assert life.view() == start_state


def test_timeout_never_becomes_rejection(tmp_path):
    life = start(tmp_path, lost=True)
    assert life.view().unknown
    with pytest.raises(ValueError):
        life.reconcile(Proof(life.token, 0, life.view().tip, "REJECTED", 0, 0, None, 0, 100000))
    assert life.gate.status().reserved == 3000 and life.gate.status().attempts == 1


def test_zero_depth_stop_stays_triggered(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    life.quote(MANIFEST, quote(1, 1002, qty=2))
    triggered = life.quote(MANIFEST, quote(2, 1003, 9900, 9901, 0))
    assert triggered.triggered and triggered.position == 2
    rebound = life.quote(MANIFEST, quote(3, 1004, 10050, 10051, 1))
    assert rebound.position == 1 and rebound.triggered
    assert life.quote(MANIFEST, quote(4, 1005, 10060, 10061, 2)).position == 0


def test_partial_stop_cannot_reenter(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    life.quote(MANIFEST, quote(1, 1002))
    flat = life.quote(MANIFEST, quote(2, 1003, 9900, 9901))
    assert not flat.position and flat.pending == 1 and life.gate.status().halted
    assert not life.quote(MANIFEST, quote(3, 1004)).position


def test_replayed_source_does_not_refill(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    q = quote(1, 1002)
    life.quote(MANIFEST, q)
    second = replace(q, stamp=replace(q.stamp, arrival_sequence=2, received_time_ms=1003))
    assert life.quote(MANIFEST, second).position == 1
    assert (
        life.quote(
            MANIFEST,
            replace(quote(3, 1004), stamp=replace(quote(3, 1004).stamp, source_sequence=2)),
        ).position
        == 2
    )


def test_late_execution_reported_after_cancel(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    life.apply(report(life, 2, Action.CANCEL_REQUEST))
    life.apply(report(life, 3, Action.CANCELLED))
    late = life.apply(report(life, 4, Action.ENTRY, entry(), 10000, 1))
    assert late.phase == "CANCELLED" and late.filled == 1 and late.unknown
    assert life.gate.status().reserved >= 3000
    with pytest.raises(ValueError):
        life.apply(report(life, 5, Action.ENTRY, entry(1005), 10000, 2))


def test_short_stop(tmp_path):
    short = replace(ORDER, side="SELL", adverse_entry=10099, stop=10200)
    life = start(tmp_path, order=short)
    life.apply(report(life, 1, Action.ACK))
    assert life.quote(MANIFEST, quote(1, 1002, qty=2)).position == -2
    z = life.quote(MANIFEST, quote(2, 1003, 10499, 10500, 2))
    assert z.cash == Decimal("99911.80") and z.position == 0


def test_no_early_duplicate_liquidity_or_price_touch(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    assert life.quote(MANIFEST, quote(1, 1002, qty=0)).filled == 0
    assert life.quote(MANIFEST, quote(2, 1003, 10100, 10101)).filled == 0
    assert life.quote(MANIFEST, quote(3, 1030)).phase == "EXPIRED"


def test_tighten_only(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    life.quote(MANIFEST, quote(1, 1002, qty=2))
    life.apply(report(life, 3, Action.REPLACE_REQUEST, stop=10050))
    v = life.apply(report(life, 4, Action.REPLACED, stop=10050, protected=2))
    assert v.stop == 10050
    with pytest.raises(ValueError):
        life.apply(report(life, 5, Action.REPLACE_REQUEST, stop=10020))
    assert life.view().stop == 10050 and life.gate.status().halted


def test_recovery_before_attempt(tmp_path):
    gate = Gate.create(tmp_path / "pre.grogrisk", P)
    token = gate.reserve(ORDER, S, 1000)
    gate.recover(1001)
    assert gate.status().halted and gate.status().reserved == 3000
    with pytest.raises(ValueError):
        gate.dispatch(token, ORDER, S, 1002)
    assert gate.status().attempts == 0


def test_missing_history_on_restart(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    life.apply(report(life, 2, Action.ENTRY, entry(), 10000, 1))
    with sqlite3.connect(life.gate.path) as db:
        db.execute("DELETE FROM reports WHERE seq=2")
    with pytest.raises(ValueError):
        life.view()


def test_duplicate_protection_conflict(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    life.apply(report(life, 2, Action.ENTRY, entry(), 10000, 1))
    with pytest.raises(ValueError):
        life.apply(report(life, 3, Action.ENTRY, entry(), 9999, 1))
    assert life.view().stop == 10000 and life.gate.status().halted


def test_simulator_rejects_invalid_history(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    with pytest.raises(ValueError):
        life.apply(report(life, 2, Action.EXIT, entry(qty=-1)))
    assert not life.view().position


def test_recovered_closed_position_reserves_until_proof(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    life.apply(report(life, 2, Action.CANCEL_REQUEST))
    v = life.apply(report(life, 3, Action.CANCELLED))
    assert life.gate.status().reserved == 0
    restored = life.backup(tmp_path / "snapshot.grogrisk", v.tip, 1004)
    assert restored.view().tip == v.tip
    assert restored.view().unknown and restored.gate.status().reserved == 3000
    assert not life.view().unknown
    assert (
        restored.reconcile(Proof(life.token, 3, v.tip, "CANCELLED", 0, 0, None, 0, 100000)).pending
        == 0
    )
    assert restored.gate.status().halted and restored.gate.status().reserved == 0
    with pytest.raises(FileExistsError):
        life.backup(tmp_path / "snapshot.grogrisk", v.tip, 1004)


def test_flat_after_partial_exit(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    life.quote(MANIFEST, quote(1, 1002, qty=2))
    life.apply(report(life, 3, Action.EXIT, fact(1003, -1, 10400, "2", b=BOOK), 10000, 1))
    flat = life.apply(report(life, 4, Action.EXIT, fact(1004, -1, 10400, "2", b=BOOK)))
    assert flat.cash == 100052 and flat.position == 0 and flat.filled == 2
    with pytest.raises(ValueError):
        life.apply(report(life, 5, Action.EXIT, fact(1005, -1, 10400, "2", b=BOOK)))
    assert life.view().position == 0 and life.gate.status().halted


def test_b2b_fixture_cannot_bypass(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    with pytest.raises(ValueError):
        life.gate.observe_fill(life.token, entry(), protected_steps=1)
    assert not life.view().filled


def test_venue_duplicate_delivery(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    a = life.apply(report(life, 2, Action.ENTRY, entry(), 10000, 1))
    b = life.apply(report(life, 3, Action.ENTRY, entry(), 10000, 1))
    assert a.cash == b.cash and a.filled == b.filled == 1
    with pytest.raises(ValueError):
        life.apply(report(life, 3, Action.CANCEL_REQUEST))
    assert life.view().unknown


def test_quote_source_gap_halts(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    life.quote(MANIFEST, quote(1, 1002))
    q = quote(2, 1003)
    with pytest.raises(ValueError):
        life.quote(MANIFEST, replace(q, stamp=replace(q.stamp, source_sequence=3)))
    assert life.gate.status().halted and life.view().position == 1


def test_unknown_does_not_disable_confirmed_stop(tmp_path):
    life = start(tmp_path, lost=True)
    life.apply(report(life, 1, Action.ACK))
    life.apply(report(life, 2, Action.ENTRY, entry(qty=2), 10000, 2))
    z = life.quote(MANIFEST, quote(1, 1003, 9000, 9001, 2))
    assert z.position == 0 and z.unknown and z.cash == 99772
    assert life.gate.status().reserved == 3000


def test_delayed_rejection(tmp_path):
    life = start(tmp_path, lost=True)
    v = life.apply(report(life, 1, Action.REJECTED))
    assert v.unknown and v.pending == 2
    z = life.reconcile(Proof(life.token, 1, v.tip, "REJECTED", 0, 0, None, 0, 100000))
    assert z.pending == 0 and life.gate.status().reserved == 0


@pytest.mark.parametrize(
    "cut", ["before_commit", "before_send", "after_send", "mid_recovery", "after_recovery"]
)
def test_five_process_windows(tmp_path, cut):
    """Terminate a real child at a boundary, then reconnect without another dispatch."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    path = tmp_path / "fault.grogrisk"
    gate = Gate.create(path, P)
    child = """
import os,sys
from pathlib import Path
from test_lifecycle import Gate,P,ORDER,S,Lifecycle,Action,report,entry
path,cut=sys.argv[1:]
class FaultGate(Gate):
    @staticmethod
    def _audit(db,reason,now):
        Gate._audit(db,reason,now)
        if (reason,cut) in (("reserved","before_commit"),("ENTRY","mid_recovery")):
            os._exit(74)
g=FaultGate(Path(path),P)
token=g.reserve(ORDER,S,1000)
if cut=="before_send":
    os._exit(74)
try:
    g.dispatch(token,ORDER,S,1000,lose_reply=True)
except TimeoutError:
    pass
if cut=="after_send":
    os._exit(74)
g.recover(1001)
life=Lifecycle(g,token)
life.apply(report(life,1,Action.ACK))
life.apply(report(life,2,Action.ENTRY,entry(),10000,1))
os._exit(74)
"""
    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (root / "src", root / "tests/v2"))))
    result = subprocess.run(
        [sys.executable, "-c", child, str(path), cut], cwd=tmp_path, env=env, timeout=20
    )
    assert result.returncode == 74
    current = gate.recover(1003)
    assert current.halted
    with sqlite3.connect(path) as db:
        row = db.execute("SELECT token FROM intents").fetchone()
    if cut == "before_commit":
        assert not row and not current.attempts and not current.reserved
        return
    token = row[0]
    assert current.reserved == 3000 and current.state == "UNKNOWN"
    with pytest.raises(ValueError):
        gate.dispatch(token, ORDER, S, 1003)
    if cut == "before_send":
        assert not current.attempts
        return
    life = Lifecycle(gate, token)
    assert life.view().filled == int(cut == "after_recovery")
    life.apply(report(life, 1, Action.ACK))
    v = life.apply(report(life, 2, Action.ENTRY, entry(), 10000, 1))
    assert v.unknown and (v.filled, v.pending, v.cash) == (1, 1, 99998)
    assert gate.status().attempts == 1


def test_reproducible_restart_tip(tmp_path):
    tips = []
    for name in ("a", "b"):
        path = tmp_path / name
        path.mkdir()
        life = start(path)
        life.apply(report(life, 1, Action.ACK))
        life.quote(MANIFEST, quote(1, 1002))
        reopened = Lifecycle(Gate(life.gate.path, P), life.token)
        reopened.quote(MANIFEST, quote(2, 1003))
        tips.append(reopened.quote(MANIFEST, quote(3, 1004, 9000, 9001, 2)))
    assert tips[0] == tips[1]


def test_wrong_backup_tip_does_not_publish(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    target = tmp_path / "bad.grogrisk"
    with pytest.raises(ValueError):
        life.backup(target, "0" * 64, 1003)
    assert not target.exists()


def test_tamper_existing_report(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    with sqlite3.connect(life.gate.path) as db:
        db.execute("UPDATE reports SET body='{}'")
    with pytest.raises(ValueError):
        life.view()


def test_contradictory_snapshot_latches(tmp_path):
    life = start(tmp_path)
    v = life.apply(report(life, 1, Action.ACK))
    with pytest.raises(ValueError):
        life.reconcile(Proof(life.token, 1, v.tip, "WORKING", 1, 1, 10000, 1, 99998))
    assert life.view().unknown and life.gate.status().halted


def test_same_approval_cannot_change_scope(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    wrong = replace(entry(), scope="other")
    with pytest.raises(ValueError):
        life.apply(report(life, 2, Action.ENTRY, wrong, 10000, 1))
    assert not life.view().position and life.view().unknown


def test_early_stop_fill_not_at_stop_price(tmp_path):
    life = start(tmp_path)
    life.apply(report(life, 1, Action.ACK))
    life.quote(MANIFEST, quote(1, 1002, qty=2))
    z = life.quote(MANIFEST, quote(2, 1004, 9900, 9901, qty=1))
    assert z.position == 1 and z.cash == 99974
    z = life.quote(MANIFEST, quote(3, 1005, 9800, 9801, qty=1))
    assert z.position == 0 and z.cash == 99942
