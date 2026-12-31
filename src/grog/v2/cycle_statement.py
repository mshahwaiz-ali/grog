"""Independent signed-flow check for single-currency, flat-to-flat synthetic cycles."""

from dataclasses import dataclass
from fractions import Fraction
from math import floor

from grog.v2.accounting import Kind
from grog.v2.cycle_history import _load
from grog.v2.evaluation import RoundTrip
from grog.v2.execution_profile import read_profile
from grog.v2.lifecycle import Lifecycle
from grog.v2.risk import Gate, _require


@dataclass(frozen=True, slots=True)
class CycleStatement:
    tip: str
    trips: tuple[RoundTrip, ...]
    unfilled: int
    cash: Fraction
    halted: bool


def _flows(policy, history):
    book = policy.book
    c = book.contract
    tick = Fraction(c.grid.price_tick) * Fraction(c.grid.quantity_step) * Fraction(c.multiplier)
    quantum = Fraction(book.quantum)
    cash = Fraction(book.initial)
    seen = set()
    accrued = charged = Fraction(0)
    trips = []
    for archived in history.cycles:
        cycle = archived.closed
        _require(cash == cycle.snapshot.equity * quantum, "statement opening")
        order = cycle.request
        sign = 1 if order.side == "BUY" else -1
        inventory = entered = 0
        gross = turnover = Fraction(0)
        active = {}
        first = last = None
        for f in cycle.facts:
            _require(f.identity not in seen and f.scope == book.scope, "statement identity")
            seen.add(f.identity)
            if f.kind is Kind.REVISE_FEE:
                _require(f.link in active, "statement revision")
                del active[f.link]
            else:
                _require(f.kind is Kind.FILL and f.fx is None, "statement economics")
                flow = f.steps * f.ticks * tick
                gross -= flow
                turnover += abs(flow)
                inventory += sign * f.steps
                if sign * f.steps > 0:
                    entered += abs(f.steps)
                    if first is None:
                        first = f.at
                else:
                    last = f.at
                _require(0 <= inventory <= entered <= order.quantity, "statement quantity")
            active[f.identity] = Fraction(f.fee)
        _require(not inventory and entered == cycle.proof.filled, "statement not flat")
        accrued += sum(active.values())
        total = floor(accrued / quantum + Fraction(1, 2)) * quantum
        costs = total - charged
        charged = total
        cash += gross - costs
        _require(cash == cycle.proof.cash, "statement cash")
        if entered:
            distance = abs(order.adverse_entry - order.stop) + policy.gap_ticks
            risk = entered * (distance * tick + policy.round_trip_fee * quantum)
            trips.append(RoundTrip(gross, costs, risk, turnover, sign, first, last))
    _require(cash == history.cash, "statement closing")
    return tuple(trips)


def reconcile_archive(gate: Gate, *, expected_tip: str) -> CycleStatement:
    """Reject an unfinished suffix, changed proof, unknown state or crossed label."""
    with gate._transaction() as db:
        history = _load(db, gate, expected_tip)
        _require(history.cycles, "no archived cycles")
        tail = history.cycles[-1].closed
        life = Lifecycle(gate, tail.proof.token)
        _require(life._closed_cycle(db, tail.proof) == tail, "archive tail changed")
        profile = read_profile(db)
        if profile:
            for row in history.cycles:
                cycle = row.closed
                end = max(cycle.report_at, row.control_clock, (cycle.last_quote or (0, 0))[1])
                profile.window.check_label(row.created_at, end)
        trips = _flows(gate.policy, history)
        return CycleStatement(history.tip, trips, len(history.cycles) - len(trips),
                              history.cash, any(r.closed.halted for r in history.cycles))
