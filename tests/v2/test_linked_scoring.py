"""Linked scored paths use original synthetic bytes and independently carried accounts."""

import json
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256

import pytest
from test_linked_forward import CAPACITY, PIN, _template
from test_s1_repeat import _filled_cycles, _quotes
from test_s1_replay import AGE, DELAY, FRICTION, GRID, T10, H, source_for, tick, wire

from grog.v2.account_chain import ChainLog
from grog.v2.accounting import Book
from grog.v2.continuous_performance import WindowEvidence
from grog.v2.ledger import create_empty
from grog.v2.linked_scoring import linked_scored_report, scoring_cell_pin
from grog.v2.research import (
    PIN_NAMES,
    Evidence,
    Fold,
    Manifest,
    Outcome,
    Partition,
    Phase,
    Plan,
    Registry,
    Window,
)
from grog.v2.research_input import calendar_pin, contract_pin, scope_pin
from grog.v2.risk import Gate, Policy
from grog.v2.s1_comparison import S1ComparisonDesign
from grog.v2.s1_replay import strategy_pin
from grog.v2.strategy import Rule, SessionWindow, Strategy
from grog.v2.trial_entry import simulator_pin
from grog.v2.trial_run import authenticate_opening, run_linked_forward

PRIMARY = Strategy(Rule.S2)
ROLES = ("H1", "S1")
GENESIS = Decimal(100000)
BUDGET = CAPACITY | {"bars": 512, "cycles": 4, "archive_bytes": 524288}


def _epoch(events, name, *, flatten_at=None):
    start = events[0].stamp.event_time_ms
    end = (events[-1].stamp.event_time_ms // H + 1) * H
    grid = replace(GRID, expiry_ms=end, identity=replace(GRID.identity, contract_id=name))
    events = tuple(replace(q, grid=grid) for q in events)
    data = b"".join(map(wire, events))
    sessions = (SessionWindow(start, end, end - 1 if flatten_at is None else flatten_at),)
    source = source_for(sessions, data=data, grid=grid)
    contract = replace(source.contract, valid_from=start, known_at=start,
                       settlement="variation-v1", fees="aggregate-half-up-v1",
                       tax="zero-v1", margin="fixed-v1")
    source = replace(source, contract=contract)
    return name, events, data, sessions, source, Window(start, end)


def _policy(epoch, initial):
    name, _, _, _, source, _ = epoch
    return Policy(Book(source.contract, name, initial, Decimal(".01"), Decimal(25), AGE),
                  AGE, 10, 400, 0, 500)


def _registered_pair(epoch, balances):
    _, _, data, sessions, source, window = epoch
    digest = sha256(data).hexdigest()
    policies = {role: _policy(epoch, balances[role]) for role in ROLES}
    pins = dict.fromkeys(PIN_NAMES, "a" * 64)
    pins.update(calendar=calendar_pin(source, sessions), contract=contract_pin(source))
    manifests = {}
    for role in ROLES:
        s1 = role == "S1"
        selected = pins | dict(
            policy=policies[role].key, strategy=strategy_pin(DELAY) if s1 else PRIMARY.key,
            simulator=simulator_pin(FRICTION, True, checked=True, s1=s1, repeat=s1,
                                    common_scored=True))
        manifests[role] = Manifest(PIN, role, Phase.FORWARD, 0, digest, Evidence.SYNTHETIC,
                                   "c" * 40, tuple(selected.items()), 4201)
    train = Partition(Window(window.start - 2 * H, window.start - H), "1" * 64)
    holdout = Partition(Window(window.end + H, window.end + 2 * H), "2" * 64)
    plan = Plan(PIN, scope_pin(source), pins["calendar"], H,
                (Fold(train, Partition(window, digest)),), holdout,
                (PRIMARY.key,), (manifests["H1"].profile,), PRIMARY.key)
    design = S1ComparisonDesign(plan, Phase.FORWARD, 0, manifests["S1"].profile,
                                DELAY, FRICTION, True, alignment=True, scored=True,
                                path_protocol=PIN)
    return design, manifests, policies


def _roster(tmp, epochs):
    windows = []
    for epoch in epochs:
        design, manifests, policies = _registered_pair(epoch, dict.fromkeys(ROLES, GENESIS))
        name, _, _, _, source, window = epoch
        cell = scoring_cell_pin(design, manifests["H1"], policies["H1"])
        assert cell == scoring_cell_pin(design, manifests["S1"], policies["S1"])
        windows.append(dict(id=name, phase="FORWARD", start=window.start, end=window.end,
                            contract=name, capacity=BUDGET, scoring_cell=cell))
    template = _template(source.contract.account, PRIMARY.key, manifests["H1"].profile,
                         tuple(windows))
    row = template["chains"][0]
    template["chains"] = (row, row | dict(strategy=strategy_pin(DELAY),
                                         profile=manifests["S1"].profile))
    return ChainLog.create(tmp / "chain.sqlite", template)


def _run(tmp, chain, epoch, role, pair, previous=None, predecessor=None, *, missing=False):
    name, events, data, sessions, source, window = epoch
    design, manifests, policies = pair
    policy = policies[role]
    book = policy.book
    path = tmp / (name + "-" + role)
    path.mkdir()
    root = path / "development"
    root.mkdir()
    (root / source.input_sha256).write_bytes(data)
    artifacts = path / "artifacts"
    artifacts.mkdir()
    plan = design.plan(role)
    manifest = replace(manifests[role], plan=plan.key)
    registry = Registry.create(path / "cell.grogresearch", plan)
    tip = registry.begin(manifest, expected_tip=plan.key)
    carried = None if previous is None else authenticate_opening(
        previous.registry, previous.attempt, expected_tip=previous.expected_tip,
        artifacts=previous.artifacts, prior_gate=previous.gate, book=book, now=window.start)
    gate = Gate.create(path / "cell.grogrisk", policy, carried=carried)
    ledger = path / "cell.grogledger"
    create_empty(ledger, book)
    spec = dict(strategy=dict(manifest.pins)["strategy"], scenario="BASE",
                account=book.contract.account, window=name, phase="FORWARD",
                start=window.start, end=window.end, contract=name, book_scope=book.scope,
                policy_key=policy.key, predecessor=predecessor, profile=manifest.profile,
                scoring_cell=scoring_cell_pin(design, manifest, policy))
    if previous is not None:
        spec["previous"] = previous.gate.policy.book.contract
    options = dict(book=book, quote=events[0], now=events[0].stamp.received_time_ms,
                   chain_tip=chain.tip(), registry=registry, attempt=manifest.key,
                   expected_tip=tip, artifacts=artifacts, root=root, max_bytes=len(data) + 1,
                   source=source, sessions=sessions, ledger=ledger, gate=gate,
                   friction=FRICTION, short_allowed=True, scoring_design=design,
                   strategy=PRIMARY if role == "H1" else None)
    if role == "S1":
        options["first_postclose_delay_ms"] = DELAY
    if missing:
        with pytest.raises(ValueError, match="original predecessor evidence required"):
            run_linked_forward(chain, spec, **options)
        assert gate.status().attempts == 0 and chain.tip() == options["chain_tip"]
    receipt, link = run_linked_forward(chain, spec, previous_evidence=previous, **options)
    assert receipt.outcome is Outcome.COMPLETE, receipt
    item = WindowEvidence(registry, manifest.key, receipt.tip, artifacts, gate, source,
                          sessions, root=root, max_bytes=len(data) + 1)
    body = json.loads((artifacts / receipt.artifact).read_bytes())
    return item, body, link


def _quiet(start):
    return [replace(tick(i + 1, start + i * H), bid_size_steps=2, ask_size_steps=2)
            for i in range(3)]


def _h1_loss_events():
    minutes = 250 * 60
    events = []
    for i in range(minutes + 5):
        bid = 400000 + 20 * (i % 2)
        if i == 101 * 60 - 1 or minutes - 1 <= i <= minutes + 1:
            bid = 400100
        events.append(replace(tick(i + 1, T10 + i * 60000, bid=bid, ask=bid + 20),
                              bid_size_steps=2, ask_size_steps=2))
    return events


def test_paired_scored_roll_carries_realized_cash_and_rewarms(tmp_path):
    first = _epoch(_h1_loss_events(), "C1")
    second = _epoch(_quiet(first[-1].end + 2 * H), "C2")
    chain = _roster(tmp_path, (first, second))
    p1 = _registered_pair(first, dict.fromkeys(ROLES, GENESIS))
    prior, tips, cash = {}, {}, {}
    evidence = {r: {} for r in ROLES}
    for role in ROLES:
        item, body, tips[role] = _run(tmp_path, chain, first, role, p1)
        prior[role] = evidence[role]["C1"] = item
        cents = Fraction(body.get("cash", str(GENESIS))) * 100
        assert cents.denominator == 1
        cash[role] = Decimal(cents.numerator).scaleb(-2)
        if role == "H1":
            assert body["execution"]["closed"] == 1
            assert cash[role] < GENESIS
        else:
            assert body["reason"] == "no signal"
    assert cash["H1"] != cash["S1"]
    p2 = _registered_pair(second, cash)
    for role in ROLES:
        item, body, _ = _run(tmp_path, chain, second, role, p2, prior[role], tips[role],
                             missing=role == "H1")
        evidence[role]["C2"] = item
        assert item.gate.carried().rewarm
        assert item.gate.policy.book.initial == cash[role]
        assert body["reason"] == "no signal"
        assert body["scored_alignment"]["boundary"] is None
    report = linked_scored_report(chain, expected_tip=chain.tip(),
                                  designs={"C1": p1[0], "C2": p2[0]}, evidence=evidence)
    assert report["continuity_verified"] and report["common_coverage_verified"]
    assert not report["incident"] and not report["qualified"]
    assert report["paired_net_difference"] is None
    assert report["windows"][1]["gap_ms"] == 2 * H
    assert report["windows"][1]["status"] == "insufficient warmup"
    assert report["paths"]["H1"]["performance"]["closing"] != "100000"
    assert report["paths"]["S1"]["performance"]["closing"] == "100000"
    h1_first, h1_second = report["paths"]["H1"]["windows"]
    assert h1_first["eligibility"]["totals"]["candidate_observations"] == 1
    assert h1_first["eligibility"]["totals"]["submitted_on_candidate"] == 1
    assert h1_second["eligibility"]["totals"]["candidate_observations"] == 0
    assert h1_second["eligibility"]["sessions"][0]["status"] == "warmup"


def test_linked_s1_rotates_from_its_own_archive(tmp_path):
    events, _ = _filled_cycles(_quotes(15586), partial=False)
    first = _epoch(events, "C1")
    chain = _roster(tmp_path, (first,))
    pair = _registered_pair(first, dict.fromkeys(ROLES, GENESIS))
    item, body, _ = _run(tmp_path, chain, first, "S1", pair)
    assert item.gate.status().attempts == body["execution"]["closed"] == 2
    assert len(body["cycles"]) == 2
    assert body["qualified"] is False
