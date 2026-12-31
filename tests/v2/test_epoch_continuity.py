"""Cross-epoch risk continuity and fail-closed recovery. Synthetic only."""

import json
import os
import sqlite3
from dataclasses import asdict, replace
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256

import pytest
from test_risk import ORDER, P, S
from test_trial_run import args_for

from grog.domain.ids import canonical_json
from grog.v2.accounting import Book
from grog.v2.boundary import Session
from grog.v2.cycle_history import baseline_pair
from grog.v2.domain import exact_units
from grog.v2.research import Outcome
from grog.v2.risk import CarriedRisk, Gate, assess
from grog.v2.trial_run import authenticate_opening, opening_from_terminal, run_trial


def _floor_book(initial, run):
    contract = replace(P.book.contract, multiplier=Decimal("100"))
    return Book(contract, run, Decimal(initial), Decimal("1"), Decimal("1"), P.book.fx_age_ms)


def _floor_policy(initial, run):
    return replace(P, book=_floor_book(initial, run), round_trip_fee=1, gap_ticks=1, buffer=0)


def _carried(policy, *, cash, peak, daily, weekly, halted):
    return CarriedRisk(
        cash, peak, daily, weekly, halted, policy.book.contract.account,
        policy.book.contract.account_currency, policy.max_age, policy.gap_ticks,
        policy.round_trip_fee, policy.buffer, policy.max_spread, policy.risk_periods,
        "prior-policy", "prior-attempt", "a" * 64, "b" * 64, False,
    )


def _snap(policy, *, equity, peak, daily, weekly):
    return replace(
        S, scope=policy.book.scope, equity=equity, peak=peak, daily_base=daily,
        weekly_base=weekly, available_margin=equity, margin_used=0, other_risk=0,
        bid=100, ask=101, liquidity=10,
    )


def _order():
    # Stop distance 18 with gap 1 and fee 1 reserves exactly 20 units.
    return replace(ORDER, quantity=1, adverse_entry=101, stop=83, expiry=1030)


def test_dictionary_cannot_open_an_epoch():
    with pytest.raises(ValueError, match="unauthenticated terminal"):
        opening_from_terminal({"cash": "9400"}, None)


def test_hard_floor_survives_a_new_epoch(tmp_path):
    """Equity 10,000 then 9,400 keeps the 9,500 floor. 8,930 must not become tradable."""
    assert 95 * 10_000 // 100 == 9_500
    assert 95 * 9_400 // 100 == 8_930
    assert 9_400 < 9_500 and 9_400 >= 8_930
    policy = _floor_policy(9400, "halted-floor")
    carried = _carried(policy, cash=9400, peak=10_000, daily=10_000, weekly=10_000, halted=True)
    gate = Gate.create(tmp_path / "next.grogrisk", policy, carried=carried)
    assert gate.status().halted
    assert gate.carried().peak == 10_000
    with pytest.raises(ValueError, match="halted"):
        gate.reserve(_order(), _snap(policy, equity=9400, peak=10_000, daily=10_000, weekly=10_000),
                     1000)
    assert gate.status().halted
    # A reset peak would sit above its own false floor and is not what this gate stored.
    loose = _floor_policy(9400, "reset-floor")
    false_floor = _carried(loose, cash=9400, peak=9400, daily=9400, weekly=9400, halted=False)
    opened = Gate.create(tmp_path / "false.grogrisk", loose, carried=false_floor)
    assert not opened.status().halted
    reserved = opened.reserve(
        _order(), _snap(loose, equity=9400, peak=9400, daily=9400, weekly=9400), 1000)
    assert reserved and not opened.status().halted


def test_near_floor_reservation_is_vetoed(tmp_path):
    policy = _floor_policy(9510, "near-floor")
    carried = _carried(policy, cash=9510, peak=10_000, daily=9_000, weekly=9_000, halted=False)
    strict = _snap(policy, equity=9510, peak=10_000, daily=9_000, weekly=9_000)
    loose = replace(strict, peak=9510, daily_base=9510, weekly_base=9510)
    order = _order()
    assess(policy, order, loose, 1000)
    with pytest.raises(ValueError, match="drawdown_floor"):
        assess(policy, order, strict, 1000)
    gate = Gate.create(tmp_path / "near.grogrisk", policy, carried=carried)
    assert not gate.status().halted
    with gate._transaction() as db:
        assert db.execute("SELECT peak FROM control").fetchone() == (10_000,)
    with pytest.raises(ValueError, match="drawdown_floor"):
        gate.reserve(order, strict, 1000)
    assert gate.status().halted
    fresh = Gate.create(tmp_path / "fresh.grogrisk", policy, carried=carried)
    with pytest.raises(ValueError, match="peak regression"):
        fresh.reserve(order, loose, 1000)


def test_failed_recovery_stays_halted_and_blocks_reserve(tmp_path):
    gate = Gate.create(tmp_path / "recover.grogrisk", P)
    with sqlite3.connect(gate.path) as db:
        db.execute(
            "INSERT INTO intents VALUES(?,?,?,?)",
            ("dead", canonical_json(asdict(ORDER)), canonical_json(asdict(S)), 1000),
        )
    assert not gate.status().halted
    with pytest.raises(ValueError, match="binding"):
        gate.recover(1000)
    assert gate.status().halted
    with pytest.raises(ValueError, match="binding"):
        gate.recover(1001)
    assert gate.status().halted
    with pytest.raises(ValueError, match="halted"):
        gate.reserve(ORDER, S, 1001)


def test_unpersisted_containment_quarantines_the_session(tmp_path):
    path = tmp_path / "disk.grogrisk"
    gate = Gate.create(path, P)
    os.chmod(path, 0o444)
    try:
        with pytest.raises(sqlite3.OperationalError):
            gate.recover(1000)
    finally:
        os.chmod(path, 0o644)
    marker = path.with_name(path.name + ".quarantine")
    assert marker.is_file()
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT halted FROM control").fetchone() == (0,)
    with pytest.raises(ValueError, match="session quarantine"):
        gate.status()
    with pytest.raises(ValueError, match="session quarantine"):
        gate.reserve(ORDER, S, 1000)


def test_calendar_resets_only_on_a_later_verified_boundary():
    contract = replace(
        P.book.contract,
        sessions=(Session(0, 1000), Session(1000, 2000), Session(2000, 3000)),
    )
    book = replace(P.book, contract=contract, run="calendar")
    same_week = replace(P, book=book, risk_periods=((0, 0), (1, 0), (1, 0)))
    new_week = replace(P, book=book, risk_periods=((0, 0), (1, 0), (2, 1)))
    assert baseline_pair(same_week, 10_000, 10_000, 9600, False, 0, True, 500) == (10_000, 10_000)
    assert baseline_pair(same_week, 10_000, 10_000, 9600, False, 0, True, 1500) == (9600, 10_000)
    assert baseline_pair(new_week, 10_000, 10_000, 9600, False, 1, True, 2500) == (9600, 9600)
    with pytest.raises(ValueError, match="session continuity"):
        baseline_pair(same_week, 10_000, 10_000, 9600, True, 0, True, 1500)


def _prior(args, receipt):
    return dict(registry=args["registry"], attempt=args["attempt"], receipt=receipt,
                artifacts=args["artifacts"], gate=args["gate"], now=1)


def test_authenticated_opening_rejects_substituted_evidence(tmp_path):
    args = args_for(tmp_path / "first", closeout=True)
    receipt = run_trial(**args)
    body = json.loads((args["artifacts"] / receipt.artifact).read_bytes())
    cash = Fraction(body["cash"])
    initial = Decimal(cash.numerator) / Decimal(cash.denominator)
    book = args["gate"].policy.book
    carried = authenticate_opening(
        args["registry"], args["attempt"], expected_tip=receipt.tip, artifacts=args["artifacts"],
        book=replace(book, initial=initial, run="next"), prior_gate=args["gate"], now=1)
    assert carried.peak > carried.cash and not carried.halted and carried.rewarm is False

    other = replace(book.contract, account="OTHER")
    foreign = replace(book, contract=other, initial=initial, run="other")
    with pytest.raises(ValueError, match="account"):
        authenticate_opening(
            args["registry"], args["attempt"], expected_tip=receipt.tip,
            artifacts=args["artifacts"], book=foreign, prior_gate=args["gate"], now=1)

    grid = replace(
        book.contract.grid, price_currency="EUR",
        identity=replace(book.contract.grid.identity, contract_id="EUR-1"),
    )
    eur = replace(
        book.contract, grid=grid, account_currency="EUR", settlement_currency="EUR",
    )
    eur_book = replace(book, contract=eur, initial=initial, run="eur")
    with pytest.raises(ValueError, match="currency"):
        authenticate_opening(
            args["registry"], args["attempt"], expected_tip=receipt.tip,
            artifacts=args["artifacts"], book=eur_book, prior_gate=args["gate"], now=1)

    overlap = replace(
        book.contract.grid, identity=replace(book.contract.grid.identity, contract_id="ROLL"),
    )
    with pytest.raises(ValueError, match="overlapping contract"):
        authenticate_opening(
            args["registry"], args["attempt"], expected_tip=receipt.tip,
            artifacts=args["artifacts"],
            book=replace(book, contract=replace(book.contract, grid=overlap), initial=initial,
                         run="overlap"),
            prior_gate=args["gate"], now=1)

    expiry = book.contract.grid.expiry_ms
    rolled_grid = replace(
        book.contract.grid, expiry_ms=expiry + 10_000,
        identity=replace(book.contract.grid.identity, contract_id="ROLL-2"),
    )
    rolled = replace(
        book.contract, grid=rolled_grid, valid_from=expiry, valid_until=expiry + 1000,
        known_at=expiry, sessions=(Session(expiry, expiry + 1000),),
    )
    rolled_book = replace(book, contract=rolled, initial=initial, run="rolled")
    opened = authenticate_opening(
        args["registry"], args["attempt"], expected_tip=receipt.tip, artifacts=args["artifacts"],
        book=rolled_book, prior_gate=args["gate"], now=expiry)
    assert opened.rewarm is True and opened.peak == carried.peak
    gate = Gate.create(tmp_path / "rolled.grogrisk", replace(
        args["gate"].policy, book=rolled_book), carried=opened)
    assert gate.carried().peak == carried.peak

    deposited = replace(book, initial=initial + 1, run="deposit")
    with pytest.raises(ValueError, match="unsupported cash flow"):
        authenticate_opening(
            args["registry"], args["attempt"], expected_tip=receipt.tip,
            artifacts=args["artifacts"], book=deposited, prior_gate=args["gate"], now=1)

    args["gate"].halt("late incident", 2)
    with pytest.raises(ValueError, match="stale halt"):
        authenticate_opening(
            args["registry"], args["attempt"], expected_tip=receipt.tip,
            artifacts=args["artifacts"], book=replace(book, initial=initial, run="stale"),
            prior_gate=args["gate"], now=1)


def test_changed_bytes_and_missing_claim_are_not_authority(tmp_path):
    root = tmp_path / "evidence"
    root.mkdir()
    args = args_for(root, closeout=True)
    receipt = run_trial(**args)
    artifact = args["artifacts"] / receipt.artifact
    original = artifact.read_bytes()
    cash = Fraction(json.loads(original)["cash"])
    book = replace(
        args["gate"].policy.book, run="changed",
        initial=Decimal(cash.numerator) / Decimal(cash.denominator))
    artifact.write_bytes(original + b"\n")
    with pytest.raises(ValueError, match="artifact mismatch"):
        authenticate_opening(
            args["registry"], args["attempt"], expected_tip=receipt.tip,
            artifacts=args["artifacts"], book=book, prior_gate=args["gate"], now=1)
    artifact.write_bytes(original)
    forged = json.loads(original)
    forged["outcome"] = "FAILED"
    forged_bytes = canonical_json(forged).encode("ascii") + b"\n"
    digest = sha256(forged_bytes).hexdigest()
    (args["artifacts"] / digest).write_bytes(forged_bytes)
    assert digest != receipt.artifact
    restored = authenticate_opening(
        args["registry"], args["attempt"], expected_tip=receipt.tip,
        artifacts=args["artifacts"], book=book, prior_gate=args["gate"], now=1)
    assert restored.peak > restored.cash
    claim = args["registry"].path.with_name(
        f".{args['registry'].path.name}.{args['attempt']}.claim")
    claim.write_bytes(b"bad")
    with pytest.raises(ValueError, match="claim"):
        authenticate_opening(
            args["registry"], args["attempt"], expected_tip=receipt.tip,
            artifacts=args["artifacts"], book=book, prior_gate=args["gate"], now=1)


def test_flat_no_trade_epoch_carries_opening_peak(tmp_path):
    args = args_for(tmp_path, breakout=False)
    receipt = run_trial(**args)
    assert receipt.outcome is Outcome.COMPLETE and receipt.reason == "no signal"
    book = args["gate"].policy.book
    carried = authenticate_opening(
        args["registry"], args["attempt"], expected_tip=receipt.tip, artifacts=args["artifacts"],
        book=book, prior_gate=args["gate"], now=1)
    units = exact_units(book.initial, book.quantum)
    assert carried.cash == carried.peak == carried.daily_base == units and not carried.halted


def test_open_exposure_cannot_start_the_next_epoch(tmp_path):
    args = args_for(tmp_path, closeout=False)
    receipt = run_trial(**args)
    assert receipt.reason == "unresolved exposure"
    with pytest.raises(ValueError, match="unreconciled terminal|flat transition"):
        authenticate_opening(
            args["registry"], args["attempt"], expected_tip=receipt.tip,
            artifacts=args["artifacts"], book=args["gate"].policy.book, prior_gate=args["gate"],
            now=1)


def test_contract_sequence(tmp_path):
    from test_trial_entry import H

    from grog.v2.trial_run import run_contracts

    epochs = []

    def build(previous):
        i = len(epochs)
        origin = i * 101 * H
        if previous:
            previous["now"] = origin
        args = args_for(tmp_path / str(i), origin=origin, contract_id=f"X{i}",
                        initial=Decimal(100000) - Decimal("7.8") * min(i, 3),
                        carried_from=previous, closeout=i < 3, breakout=i != 3)
        epochs.append(args)
        return args

    receipts = run_contracts([build] * 6)
    assert len(epochs) == len(receipts) == 5
    assert all(r.outcome is Outcome.COMPLETE for r in receipts[:4])
    assert receipts[-1].reason == "unresolved exposure"
    assert epochs[-1]["gate"].status().halted
    for i, args in enumerate(epochs):
        body = json.loads((args["artifacts"] / receipts[i].artifact).read_bytes())
        if i < 3:
            assert len(body["trips"]) == 1 and body["position"] == 0
        if i:
            carried = args["gate"].carried()
            assert carried.rewarm and carried.peak == 10_000_000
            assert carried.cash == 10_000_000 - min(i, 3) * 780


def test_controller_rejects_a_return_to_a_closed_contract(tmp_path):
    from test_trial_entry import H

    from grog.v2.trial_run import run_contracts

    made = []

    def build(previous):
        i = len(made)
        origin = i * 101 * H
        if previous:
            previous["now"] = origin
        contract = "C2" if i == 1 else "C1"
        args = args_for(tmp_path / str(i), breakout=False, origin=origin, contract_id=contract,
                        contract_from=origin, contract_until=origin + 101 * H,
                        carried_from=previous)
        made.append(args)
        return args

    with pytest.raises(ValueError, match="reused contract"):
        run_contracts([build, build, build])
    assert len(made) == 3 and made[2]["gate"].status().attempts == 0
    assert made[0]["gate"].carried() is None and made[1]["gate"].carried().rewarm is True


def test_controller_stops_before_the_session_after_a_halt(tmp_path):
    from grog.v2.trial_run import run_contracts

    seen = []
    held = {}

    def halt(previous):
        seen.append(previous)
        args = args_for(tmp_path / "halt", silence=True)
        held.update(args)
        return args

    def later(previous):
        seen.append(previous)
        return args_for(tmp_path / "next", breakout=False)

    receipts = run_contracts([halt, later])
    assert seen == [None] and len(receipts) == 1
    assert receipts[0].reason == "halted" and receipts[0].outcome is Outcome.FAILED
    gate = held["gate"]
    assert gate.status().halted and gate.status().attempts == 1
    with pytest.raises(ValueError, match="halted"):
        gate.reserve(ORDER, S, 1)
    body = json.loads((held["artifacts"] / receipts[0].artifact).read_bytes())
    assert body["terminal_class"] == "protective_halt" and body["qualified"] is False
    cash = Fraction(body["cash"])
    book = replace(gate.policy.book, initial=Decimal(cash.numerator) / Decimal(cash.denominator),
                   run="blocked")
    opened = authenticate_opening(
        held["registry"], held["attempt"], expected_tip=receipts[0].tip,
        artifacts=held["artifacts"], book=book, prior_gate=gate, now=1)
    assert opened.halted and opened.peak >= opened.cash
    blocked = Gate.create(tmp_path / "blocked.grogrisk", replace(gate.policy, book=book),
                          carried=opened)
    assert blocked.status().halted and blocked.status().attempts == 0
    with pytest.raises(ValueError, match="halted"):
        blocked.reserve(ORDER, S, 1)


def test_controller_rejects_overlap_even_with_fresh_gate(tmp_path):
    from grog.v2.trial_run import run_contracts

    first = args_for(tmp_path / "first", contract_id="ONE", closeout=True)
    second = args_for(tmp_path / "second", contract_id="TWO", closeout=True,
                      initial=Decimal("99992.2"))
    with pytest.raises(ValueError, match="overlapping contract"):
        run_contracts([lambda _: first, lambda _: second])
    assert second["gate"].status().attempts == 0
    assert second["registry"].view(second["expected_tip"]).attempts[0].outcome is None


@pytest.mark.parametrize("closeout", [False, True])
def test_explicit_contract_expiry(tmp_path, closeout):
    from grog.v2.trial_run import run_contracts

    args = args_for(tmp_path, contract_id="EXP", closeout=closeout)
    gate = args["gate"]
    expiry = gate.policy.book.contract.grid.expiry_ms
    for invalid in (expiry - 1, expiry + 1, float(expiry)):
        with pytest.raises(ValueError, match="contract deadline"):
            run_trial(**args, contract_expiry_ms=invalid)
    assert not list(tmp_path.glob(".*.claim"))
    args["contract_expiry_ms"] = expiry
    result, = run_contracts([lambda _: args] if closeout else [lambda _: args, lambda _: None])
    body = json.loads((args["artifacts"] / result.artifact).read_bytes())
    assert body["contract_expiry_ms"] == expiry
    assert body["expiry_state"]["position"] == body["position"] == (0 if closeout else 2)
    with gate._transaction() as db:
        clock, = db.execute("SELECT clock FROM control").fetchone()
        assert clock < expiry if closeout else clock == expiry
        reason = "flat contract expiry" if closeout else "unresolved contract expiry"
        entries = db.execute("SELECT at FROM audit WHERE reason=?", (reason,)).fetchall()
        assert entries == [(expiry,)]
        assert db.execute("SELECT max(at) FROM quotes").fetchone()[0] < expiry
    if closeout:
        assert result.outcome is Outcome.COMPLETE and len(body["trips"]) == 1
    else:
        assert result.outcome is Outcome.FAILED and result.reason == "unresolved contract expiry"
        assert body["expiry_state"]["reduce_at"] < expiry and gate.status().halted
        assert body["unresolved"] and not body["trips"] and "cash" not in body


def test_no_signal_at_explicit_expiry(tmp_path):
    args = args_for(tmp_path, contract_id="FLAT", breakout=False)
    gate = args["gate"]
    expiry = gate.policy.book.contract.grid.expiry_ms
    result = run_trial(**args, contract_expiry_ms=expiry)
    body = json.loads((args["artifacts"] / result.artifact).read_bytes())
    assert result.reason == "no signal" and gate.status().attempts == 0
    assert body["expiry_state"] == dict(position=0, pending=0, unknown=False, reduce_at=None)
    assert "economics" not in body and not gate.status().halted


def test_partial_fill_at_contract_expiry(tmp_path):
    args = args_for(tmp_path, contract_id="PART", partial=True)
    gate = args["gate"]
    expiry = gate.policy.book.contract.grid.expiry_ms
    result = run_trial(**args, contract_expiry_ms=expiry)
    body = json.loads((args["artifacts"] / result.artifact).read_bytes())
    assert result.reason == "unresolved contract expiry"
    assert body["position"] == 1 and body["pending"] == 0
    assert body["expiry_state"]["reduce_at"] < expiry
    assert body["halted"] and gate.status().halted and not body["trips"]


def test_no_signal_receipt_cannot_reset_risk_with_substituted_gate(tmp_path):
    from test_trial_entry import H

    first = args_for(tmp_path / "first", closeout=True)
    receipt = run_trial(**first)
    idle = args_for(tmp_path / "idle", breakout=False, origin=102 * H,
                    initial=Decimal("99992.2"), carried_from=_prior(first, receipt))
    result = run_trial(**idle)
    original = idle["gate"]
    assert original.carried().peak > original.carried().cash

    def opening(gate):
        return authenticate_opening(
            idle["registry"], idle["attempt"], expected_tip=result.tip, artifacts=idle["artifacts"],
            prior_gate=gate, book=original.policy.book, now=204 * H)

    assert opening(original).peak == 10_000_000
    fresh = Gate.create(tmp_path / "fresh.grogrisk", original.policy)
    with pytest.raises(ValueError, match="prior gate identity"):
        opening(fresh)
    with original._transaction() as db:
        db.execute("UPDATE control SET carried=NULL, peak=0")
    with pytest.raises(ValueError, match="prior carry binding"):
        opening(original)


@pytest.mark.parametrize("offset", [-1, 0])
def test_same_contract_window_boundary(tmp_path, offset):
    from test_trial_entry import H

    first = args_for(tmp_path / "genesis", breakout=False)
    receipt = run_trial(**first)
    boundary = 101 * H
    args = args_for(tmp_path / "next", breakout=False, origin=boundary + offset,
                    carried_from=_prior(first, receipt))
    gate = args["gate"]
    link = gate.carried()
    assert link.prior_end_ms == boundary and not link.rewarm
    with gate._transaction() as db:
        assert db.execute("SELECT clock FROM control").fetchone() == (boundary,)
    if offset < 0:
        with pytest.raises(ValueError, match="overlapping or undated epoch"):
            run_trial(**args)
        assert not list((tmp_path / "next").glob(".*.claim"))
        assert gate.status().attempts == 0
    else:
        assert run_trial(**args).reason == "no signal"
    data = json.loads(link.to_json())
    assert data["schema"] == "carried-risk-v2"
    for bad in (None, True, -1):
        with pytest.raises(ValueError, match="carried risk"):
            CarriedRisk.from_json(json.dumps(data | {"prior_end_ms": bad}))


def test_carry_is_bound_to_checked_destination(tmp_path):
    args = args_for(tmp_path / "epoch", breakout=False)
    receipt = run_trial(**args)
    policy = args["gate"].policy
    book = replace(policy.book, run="intended")

    def carry(destination):
        return authenticate_opening(
            args["registry"], args["attempt"], expected_tip=receipt.tip,
            artifacts=args["artifacts"], book=destination, prior_gate=args["gate"], now=1)

    with pytest.raises(ValueError, match="changed contract identity"):
        carry(replace(book, contract=replace(book.contract, multiplier=Decimal(2))))
    link = carry(book)
    assert CarriedRisk.from_json(link.to_json()) == link
    path = tmp_path / "later.grogrisk"
    for wrong in (replace(book, run="other"), replace(book, margin_per_step=Decimal(1))):
        with pytest.raises(ValueError, match="carried scope mismatch"):
            Gate.create(path, replace(policy, book=wrong), carried=link)
        assert not path.exists()
    gate = Gate.create(path, replace(policy, book=book), carried=link)
    assert gate.carried() == link
    with gate._transaction() as db:
        db.execute("UPDATE control SET clock=clock-1")
    with pytest.raises(ValueError, match="carried clock regression"):
        gate.carried()
    with gate._transaction() as db:
        db.execute("UPDATE control SET clock=clock+1, carried=?",
                   (replace(link, next_scope="a" * 64).to_json(),))
    with pytest.raises(ValueError, match="carried scope mismatch"):
        gate.carried()
