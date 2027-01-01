"""Causal synthetic accounts. Cash comes from the ledger, not from a continuity flag."""

from dataclasses import replace
from decimal import Decimal as D
from fractions import Fraction

import pytest
from test_accounting import book
from test_boundary import C

from grog.v2.account_chain import ChainLog, _marks, derive_snapshot, require_transition
from grog.v2.accounting import Book, Fact, Kind
from grog.v2.boundary import Session
from grog.v2.risk import Gate, Policy, Request, Snapshot

GENESIS = "10000"
PIN = "a" * 64


def _contract(contract_id, start, end, multiplier="100"):
    identity = replace(C.grid.identity, contract_id=contract_id)
    grid = replace(book(multiplier).contract.grid, identity=identity)
    return replace(
        book(multiplier).contract, grid=grid, valid_from=start, valid_until=end, known_at=start,
        sessions=(Session(start, end),), max_ticks=100000, max_steps=10,
    )


def _ledger(contract, initial, run="chain"):
    if type(initial) is not str:
        initial = str(int(Fraction(initial)))
    return Book(contract, run, D(initial), D("0.01"), D("0.01"), 10)


def _window(name, start, end, contract):
    return {"id": name, "phase": "FORWARD", "start": start, "end": end, "contract": contract}


def _template(chains):
    return {
        "schema": "study-template-v1", "protocol": PIN, "source_tree": PIN, "lock": PIN,
        "calendar": PIN, "seed": 7, "genesis_equity": GENESIS, "account": "A",
        "evidence": "SYNTHETIC", "qualified": False,
        "predecessor_rule": "immediate-prior-forward-v1",
        "pins": {"data": {"class": "verified-content", "label": "synthetic-fixture", "value": PIN}},
        "chains": tuple(chains),
    }


def _chain(strategy, scenario, profile, windows):
    return {"strategy": strategy, "scenario": scenario, "account": "A", "profile": profile,
            "windows": windows}


def _quote(at):
    return {"available": at, "bid": 1000, "ask": 1001}


def _fills(ledger, start, buy, sell):
    return (
        Fact(ledger.scope, "buy", start + 10, Kind.FILL, 1, buy, D("0")),
        Fact(ledger.scope, "sell", start + 20, Kind.FILL, -1, sell, D("0")),
    )


def test_parallel_paths_keep_separate_peaks_and_reconstruct(tmp_path):
    first = _contract("C1", 0, 3000)
    second = _contract("C2", 4000, 8000)
    require_transition(first, second)
    with pytest.raises(ValueError, match="overlapping contract"):
        require_transition(first, replace(second, valid_from=2999))
    windows = (
        _window("gain", 1000, 2000, "C1"),
        _window("idle", 2000, 3000, "C1"),
        _window("loss", 4000, 5000, "C2"),
    )
    overlap = ChainLog.create(tmp_path / "overlap.sqlite", _template((
        _chain(PIN, "BASE", "b" * 64, (
            _window("one", 1000, 2000, "C1"), _window("two", 1999, 3000, "C1"))),)))
    opened = _ledger(first, GENESIS, "overlap")
    opened_spec = {"strategy": PIN, "scenario": "BASE", "account": "A", "window": "one",
                   "phase": "FORWARD", "start": 1000, "end": 2000, "book_scope": opened.scope,
                   "policy_key": PIN, "predecessor": None}
    opened_tip = overlap.bind(opened_spec, expected_tip=overlap.tip(), book=opened,
                              quote=_quote(1000))
    opened_tip = overlap.finish(
        {**opened_spec, "halted": False, "reason": "flat", "external_flow": "0"},
        expected_tip=opened_tip, book=opened, facts=(), marks=((1500, Fraction(GENESIS)),))
    nxt = _ledger(first, GENESIS, "overlap-next")
    with pytest.raises(ValueError, match="overlapping window"):
        overlap.bind({**opened_spec, "window": "two", "start": 1999, "end": 3000,
                      "book_scope": nxt.scope, "predecessor": opened_tip},
                     expected_tip=opened_tip, book=nxt, quote=_quote(1999))
    chains = (
        _chain(PIN, "BASE", "b" * 64, windows),
        _chain("c" * 64, "ADVERSE", "d" * 64, windows),
    )
    template = _template(chains)
    assert "10200" not in str(template)
    log = ChainLog.create(tmp_path / "chain.sqlite", template)
    tip = log.tip()
    stale = tip
    base_gain = _ledger(first, GENESIS, "base-gain")
    adverse_gain = _ledger(first, GENESIS, "adverse-gain")
    spec = {"strategy": PIN, "scenario": "BASE", "account": "A", "window": "gain",
            "phase": "FORWARD", "start": 1000, "end": 2000, "book_scope": base_gain.scope,
            "policy_key": PIN, "predecessor": None}
    bad = {**derive_snapshot(base_gain, (), _quote(1000), PIN, 0, 1000), "cash": "10001"}
    with pytest.raises(ValueError, match="snapshot oracle"):
        log.bind(spec, expected_tip=tip, book=base_gain, quote=_quote(1000), supplied=bad)
    tip = log.bind(spec, expected_tip=tip, book=base_gain, quote=_quote(1000))
    with pytest.raises(ValueError, match="stale chain tip"):
        log.bind({**spec, "strategy": "c" * 64, "scenario": "ADVERSE",
                  "book_scope": adverse_gain.scope}, expected_tip=stale, book=adverse_gain,
                 quote=_quote(1000))
    gain_facts = _fills(base_gain, 1000, 1000, 1200)
    from grog.v2.accounting import project
    gained = project(base_gain, gain_facts)[-1].cash
    assert gained == Fraction(10200)
    tip = log.finish({**spec, "halted": False, "reason": "gain", "external_flow": "0"},
                     expected_tip=tip, book=base_gain, facts=gain_facts,
                     marks=((1500, gained),))
    base_parent = tip
    adverse = {**spec, "strategy": "c" * 64, "scenario": "ADVERSE",
               "book_scope": adverse_gain.scope}
    tip = log.bind(adverse, expected_tip=tip, book=adverse_gain, quote=_quote(1000))
    loss_facts = _fills(adverse_gain, 1000, 1200, 1000)
    lost = project(adverse_gain, loss_facts)[-1].cash
    assert lost == Fraction(9800)
    tip = log.finish({**adverse, "halted": False, "reason": "adverse", "external_flow": "0"},
                     expected_tip=tip, book=adverse_gain, facts=loss_facts,
                     marks=((1500, lost),))
    idle = _ledger(first, gained, "base-idle")
    idle_spec = {**spec, "window": "idle", "start": 2000, "end": 3000, "book_scope": idle.scope,
                 "predecessor": base_parent}
    with pytest.raises(ValueError, match="stale parent"):
        log.bind({**idle_spec, "predecessor": tip}, expected_tip=tip, book=idle, quote=_quote(2000))
    deposit = _ledger(first, int(gained + 1), "deposit")
    with pytest.raises(ValueError, match="opening cash"):
        log.bind({**idle_spec, "book_scope": deposit.scope}, expected_tip=tip, book=deposit,
                 quote=_quote(2000))
    with pytest.raises(ValueError, match="missing observation"):
        log.bind(idle_spec, expected_tip=tip, book=idle, quote=None)
    assert log.tip() == tip
    tip = log.bind(idle_spec, expected_tip=tip, book=idle, quote=_quote(2000))
    with pytest.raises(ValueError, match="open binding"):
        log.bind(idle_spec, expected_tip=tip, book=idle, quote=_quote(2000))
    with pytest.raises(ValueError, match="stale mark"):
        log.finish({**idle_spec, "halted": False, "reason": "idle", "external_flow": "0"},
                   expected_tip=tip, book=idle, facts=(), marks=((1999, gained),))
    other = _ledger(first, gained, "other-run")
    with pytest.raises(ValueError, match="changed destination"):
        log.finish({**idle_spec, "halted": False, "reason": "idle", "external_flow": "0"},
                   expected_tip=tip, book=other, facts=(), marks=((2500, gained),))
    tip = log.finish({**idle_spec, "halted": False, "reason": "idle", "external_flow": "0"},
                     expected_tip=tip, book=idle, facts=(), marks=((2500, gained),))
    rolled = _ledger(second, gained, "base-roll")
    roll_spec = {**spec, "window": "loss", "start": 4000, "end": 5000,
                 "book_scope": rolled.scope, "predecessor": tip}
    overlap = _ledger(second, gained, "overlap")
    foreign = replace(second, account_currency="PKR")
    foreign_book = _ledger(foreign, gained, "fx")
    with pytest.raises(ValueError, match="currency"):
        log.bind({**roll_spec, "book_scope": foreign_book.scope}, expected_tip=tip,
                 book=foreign_book, quote=_quote(4000), previous=first)
    tip = log.bind(roll_spec, expected_tip=tip, book=rolled, quote=_quote(4000), previous=first)
    roll_facts = _fills(rolled, 4000, 1200, 1000)
    closed = project(rolled, roll_facts)[-1].cash
    assert closed == Fraction(10000)
    tip = log.finish({**roll_spec, "halted": False, "reason": "loss", "external_flow": "0"},
                     expected_tip=tip, book=rolled, facts=roll_facts, marks=((4500, closed),))
    # Adverse still has two planned windows. Finish them without borrowing the base peak.
    adverse_idle = _ledger(first, lost, "adverse-idle")
    adverse_idle_spec = {**adverse, "window": "idle", "start": 2000, "end": 3000,
                         "book_scope": adverse_idle.scope, "predecessor": None}
    # The adverse predecessor is the tip returned by its own first finish, not base.
    # Recover it from the verified slots.
    state = log.verify()
    adverse_state = state["chains"]["c" * 64, "ADVERSE", "A"]
    assert adverse_state["peak"] == Fraction(10000)
    assert state["chains"][PIN, "BASE", "A"]["peak"] == Fraction(10200)
    adverse_parent = adverse_state["last_forward"]
    adverse_idle_spec["predecessor"] = adverse_parent
    tip = log.bind(adverse_idle_spec, expected_tip=tip, book=adverse_idle, quote=_quote(2000))
    tip = log.finish({**adverse_idle_spec, "halted": False, "reason": "idle",
                      "external_flow": "0"}, expected_tip=tip, book=adverse_idle, facts=(),
                     marks=((2500, lost),))
    adverse_roll = _ledger(second, lost, "adverse-roll")
    adverse_roll_spec = {**adverse, "window": "loss", "start": 4000, "end": 5000,
                         "book_scope": adverse_roll.scope, "predecessor": tip}
    tip = log.bind(adverse_roll_spec, expected_tip=tip, book=adverse_roll, quote=_quote(4000),
                   previous=first)
    final = project(adverse_roll, _fills(adverse_roll, 4000, 1000, 900))[-1].cash
    tip = log.finish({**adverse_roll_spec, "halted": False, "reason": "loss",
                      "external_flow": "0"}, expected_tip=tip, book=adverse_roll,
                     facts=_fills(adverse_roll, 4000, 1000, 900), marks=((4500, final),))
    base = log.performance_curve(PIN, "BASE")
    other_path = log.performance_curve("c" * 64, "ADVERSE")
    assert base["qualified"] is False and other_path["qualified"] is False
    assert base["peak"] == "10200" and base["cash"] == "10000"
    assert other_path["peak"] == "10000" and other_path["cash"] != base["cash"]
    assert [slot["daily_base"] for slot in base["slots"]] == [GENESIS, GENESIS, GENESIS]
    assert base["slots"][1]["peak_at"] == 2500
    assert base["slots"][2]["underwater_ms"] > 0


def test_authenticated_carry_does_not_replace_template_bases(tmp_path):
    from grog.v2.accounting import project
    from grog.v2.domain import exact_units
    from grog.v2.risk import CarriedRisk

    first = _contract("C1", 0, 5000)
    windows = (_window("gain", 1000, 2000, "C1"),)
    log = ChainLog.create(tmp_path / "carry.sqlite", _template((
        _chain(PIN, "BASE", "b" * 64, windows),)))
    ledger = _ledger(first, GENESIS)
    units = exact_units(ledger.initial, ledger.quantum)
    spec = {"strategy": PIN, "scenario": "BASE", "account": "A", "window": "gain",
            "phase": "FORWARD", "start": 1000, "end": 2000, "book_scope": ledger.scope,
            "policy_key": PIN, "predecessor": None}
    tip = log.bind(spec, expected_tip=log.tip(), book=ledger, quote=_quote(1000))
    facts = _fills(ledger, 1000, 1000, 1100)
    closed = project(ledger, facts)[-1].cash
    carry = CarriedRisk(
        units, units, units - 1000, units, False, "A", "USD", 10, 10, 1, 0, 10, (),
        PIN, PIN, PIN, PIN, False)
    tip = log.finish({**spec, "halted": False, "reason": "gain", "external_flow": "0"},
                     expected_tip=tip, book=ledger, facts=facts, marks=((1500, closed),),
                     authenticated=carry)
    slot = log.verify()["chains"][PIN, "BASE", "A"]["slots"][0]
    assert slot["daily_base"] == slot["weekly_base"] == GENESIS
    assert slot["risk_basis"] == "authenticated"
    assert slot["authenticated_risk"]["daily_base"] == str(units - 1000)
    assert slot["authenticated_risk"]["weekly_base"] == str(units)
    curve = log.performance_curve(PIN, "BASE")
    assert curve["risk_basis"] == "authenticated"
    assert curve["template_daily_base"] == GENESIS
    other = ChainLog.create(tmp_path / "reject.sqlite", _template((
        _chain(PIN, "BASE", "b" * 64, windows),)))
    tip = other.bind(spec, expected_tip=other.tip(), book=ledger, quote=_quote(1000))
    bad = replace(carry, cash=units - 1)
    with pytest.raises(ValueError, match="authenticated cash"):
        other.finish({**spec, "halted": False, "reason": "gain", "external_flow": "0"},
                     expected_tip=tip, book=ledger, facts=facts, marks=((1500, closed),),
                     authenticated=bad)


def test_halt_blocks_later_exposure_and_keeps_the_slot(tmp_path):
    first = _contract("C1", 0, 5000)
    windows = (_window("gain", 1000, 2000, "C1"), _window("lose", 2000, 3000, "C1"),
               _window("after", 3000, 4000, "C1"),
               _window("last", 4000, 5000, "C1"))
    log = ChainLog.create(
        tmp_path / "halt.sqlite", _template((_chain(PIN, "BASE", "b" * 64, windows),)))
    ledger = _ledger(first, GENESIS)
    spec = {"strategy": PIN, "scenario": "BASE", "account": "A", "window": "gain",
            "phase": "FORWARD", "start": 1000, "end": 2000, "book_scope": ledger.scope,
            "policy_key": PIN, "predecessor": None}
    tip = log.bind(spec, expected_tip=log.tip(), book=ledger, quote=_quote(1000))
    from grog.v2.accounting import project
    facts = _fills(ledger, 1000, 1000, 1200)
    gained = project(ledger, facts)[-1].cash
    tip = log.finish({**spec, "halted": False, "reason": "gain", "external_flow": "0"},
                     expected_tip=tip, book=ledger, facts=facts, marks=((1500, gained),))
    down = _ledger(first, gained, "down")
    down_spec = {**spec, "window": "lose", "start": 2000, "end": 3000, "book_scope": down.scope,
                 "predecessor": tip}
    tip = log.bind(down_spec, expected_tip=tip, book=down, quote=_quote(2000))
    crashed = _fills(down, 2000, 1200, 600)
    closed = project(down, crashed)[-1].cash
    assert closed == Fraction(9600)
    with pytest.raises(ValueError, match="inconsistent drawdown"):
        log.finish({**down_spec, "halted": False, "reason": "loss", "external_flow": "0"},
                   expected_tip=tip, book=down, facts=crashed, marks=((2500, closed),))
    tip = log.finish({**down_spec, "halted": True, "reason": "halted", "external_flow": "0"},
                     expected_tip=tip, book=down, facts=crashed, marks=((2500, closed),))
    later = _ledger(first, closed, "later")
    with pytest.raises(ValueError, match="halted path"):
        log.bind({**spec, "window": "after", "start": 3000, "end": 4000, "book_scope": later.scope,
                  "predecessor": tip}, expected_tip=tip, book=later, quote=_quote(3000))
    tip = log.block({"strategy": PIN, "scenario": "BASE", "account": "A", "window": "after"},
                    expected_tip=tip, cause="protective halt")
    with pytest.raises(ValueError, match="block"):
        log.block({"strategy": PIN, "scenario": "BASE", "account": "A", "window": "after"},
                  expected_tip=tip, cause="protective halt")
    tip = log.block({"strategy": PIN, "scenario": "BASE", "account": "A", "window": "last"},
                    expected_tip=tip, cause="protective halt")
    with pytest.raises(ValueError, match="incident path"):
        log.performance_curve(PIN, "BASE")
    state = log.verify()
    slots = state["chains"][PIN, "BASE", "A"]["slots"]
    assert [slot["status"] for slot in slots] == [
        "finished", "finished", "blocked", "blocked",
    ]
    assert len(slots) == 4
    del tip


def test_train_cash_does_not_fund_forward_and_placeholders_cannot_bind(tmp_path):
    first = _contract("C1", 0, 5000)
    windows = (
        {"id": "train", "phase": "TRAIN", "start": 0, "end": 1000, "contract": "C1"},
        _window("forward", 1000, 2000, "C1"),
    )
    log = ChainLog.create(
        tmp_path / "train.sqlite", _template((_chain(PIN, "BASE", "b" * 64, windows),)))
    train = _ledger(first, "20000", "train")
    spec = {"strategy": PIN, "scenario": "BASE", "account": "A", "window": "train",
            "phase": "TRAIN", "start": 0, "end": 1000, "book_scope": train.scope,
            "policy_key": PIN, "predecessor": None}
    tip = log.bind(spec, expected_tip=log.tip(), book=train, quote=_quote(0))
    from grog.v2.accounting import project
    facts = _fills(train, 10, 1000, 1200)
    gained = project(train, facts)[-1].cash
    tip = log.finish({**spec, "halted": False, "reason": "train", "external_flow": "0"},
                     expected_tip=tip, book=train, facts=facts, marks=((20, gained),))
    funded = _ledger(first, gained, "funded")
    with pytest.raises(ValueError, match="opening cash"):
        log.bind({"strategy": PIN, "scenario": "BASE", "account": "A", "window": "forward",
                  "phase": "FORWARD", "start": 1000, "end": 2000, "book_scope": funded.scope,
                  "policy_key": PIN, "predecessor": None}, expected_tip=tip, book=funded,
                 quote=_quote(1000))
    genesis = _ledger(first, GENESIS, "forward")
    log.bind({"strategy": PIN, "scenario": "BASE", "account": "A", "window": "forward",
              "phase": "FORWARD", "start": 1000, "end": 2000, "book_scope": genesis.scope,
              "policy_key": PIN, "predecessor": None}, expected_tip=tip, book=genesis,
             quote=_quote(1000))
    placeholder = _template((_chain(PIN, "BASE", "b" * 64, windows[:1]),))
    placeholder["pins"] = {"data": {"class": "placeholder", "label": "synthetic-fixture",
                                    "value": PIN}}
    blocked = ChainLog.create(tmp_path / "placeholder.sqlite", placeholder)
    with pytest.raises(ValueError, match="placeholder pins"):
        blocked.bind(spec, expected_tip=blocked.tip(), book=train, quote=_quote(0))


def test_drawdown_floor_uses_the_gate_and_initial_cash_stays_in_the_key(tmp_path):
    first = _contract("C1", 0, 8000000, "1")
    ledger = _ledger(first, "10000")
    changed = _ledger(first, "10001", "changed")
    assert ledger.scope != changed.scope
    policy = Policy(ledger, 10, 1, 1, 0, 10)
    other = Policy(changed, 10, 1, 1, 0, 10)
    assert policy.key != other.key
    order = Request("intent-1", "OFFLINE", first.account, "C1", "BUY", 1, 100, 82, 1030)
    snap = Snapshot(ledger.scope, 1, 1000, 1000, True, True, True, True, False, False,
                    9700, 9700, 9700, 10200, 0, 0, 9700, 10, 99, 100)

    def reserve(peak, stop):
        gate = Gate.create(tmp_path / f"{peak}-{stop}.grogrisk", policy)
        gate.reserve(replace(order, stop=stop), replace(snap, peak=peak), 1000)

    with pytest.raises(ValueError, match="drawdown_floor"):
        reserve(10200, 82)
    with pytest.raises(ValueError, match="drawdown_floor"):
        reserve(10200, 92)
    reserve(10200, 93)
    with pytest.raises(ValueError, match="drawdown_floor"):
        reserve(10200, 91)
    reserve(9700, 82)
    with pytest.raises(ValueError, match="account_stale"):
        gate = Gate.create(tmp_path / "stale.grogrisk", policy)
        gate.reserve(order, replace(snap, observed=989), 1000)
    with pytest.raises(ValueError, match="single currency"):
        Policy(_ledger(replace(first, account_currency="PKR"), "10000", "pkr"), 10, 1, 1, 0, 10)
    derived = derive_snapshot(ledger, (), _quote(0), policy.key, 0, 0)
    assert derived["cash"] == "10000" and derived["position"] == 0
    assert derived["cash"] != "10001"


def test_mark_clock_keeps_completed_underwater_period_after_new_high():
    marks = ((0, 100), (5, 90), (10, 100), (12, 110), (13, 109), (14, 110))
    first = _marks(Fraction(100), None, 0, 0, marks[:3], Fraction(100),
                   opening=Fraction(100))
    assert first == (100, 10, 10)
    peak, at, longest = _marks(*first, 11, marks[3:], Fraction(110), opening=Fraction(100))
    assert (peak, at, longest) == (110, 14, 10)


def test_legacy_mark_clock_is_readable_but_cannot_continue(tmp_path):
    contract = _contract("C1", 0, 5000)
    windows = (_window("one", 1000, 2000, "C1"), _window("two", 2000, 3000, "C1"))
    log = ChainLog.create(tmp_path / "legacy.sqlite", _template((
        _chain(PIN, "BASE", "b" * 64, windows),)))
    ledger = _ledger(contract, GENESIS, "one")
    spec = {"strategy": PIN, "scenario": "BASE", "account": "A", "window": "one",
            "phase": "FORWARD", "start": 1000, "end": 2000, "book_scope": ledger.scope,
            "policy_key": PIN, "predecessor": None}
    tip = log.bind(spec, expected_tip=log.tip(), book=ledger, quote=_quote(1000))
    terminal = log._terminal(
        log.verify(), {**spec, "halted": False, "reason": "idle", "external_flow": "0"},
        ledger, (), ((1500, Fraction(GENESIS)),), None)
    del terminal["mark_clock"]
    tip = log._append(terminal, tip)
    assert log.verify()["chains"][PIN, "BASE", "A"]["mark_clock"] == "legacy-v1"
    later = _ledger(contract, GENESIS, "two")
    with pytest.raises(ValueError, match="legacy mark clock"):
        log.bind({**spec, "window": "two", "start": 2000, "end": 3000,
                  "book_scope": later.scope, "predecessor": tip},
                 expected_tip=tip, book=later, quote=_quote(2000))
    assert log.tip() == tip
