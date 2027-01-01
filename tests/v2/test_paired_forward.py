"""Native orchestration: precommit, execute, contain, and resume original receipts."""

import json
from dataclasses import replace
from fractions import Fraction
from hashlib import sha256
from multiprocessing import get_context

import pytest
from test_linked_forward import _template
from test_linked_scoring import (
    BUDGET,
    GENESIS,
    PRIMARY,
    ROLES,
    _epoch,
    _h1_loss_events,
    _quiet,
    _registered_pair,
)
from test_s1_repeat import _filled_cycles, _quotes
from test_s1_replay import T10, H

from grog.v2 import paired_forward, trial_run
from grog.v2.account_chain import ChainLog
from grog.v2.accounting import Kind
from grog.v2.cycle_history import read_history
from grog.v2.paired_forward import (
    PairedForwardEpoch,
    freeze_paired_forward,
    inspect_paired_forward,
    restore_paired_prefix,
    run_paired_forward,
)
from grog.v2.research import Partition, Window


def _configuration(tmp, *, incident=False, streams=None, closeout_epochs=()):
    development, work = tmp / "development", tmp / "work"
    development.mkdir()
    work.mkdir()
    epochs = []
    start = T10
    for i in range(3):
        events = _quiet(start) if streams is None else list(streams[i](start))
        if incident and i == 1:
            stamp = replace(events[1].stamp, source_sequence=events[1].stamp.source_sequence + 1)
            events[1] = replace(events[1], stamp=stamp)
        flatten_at = events[-3].stamp.event_time_ms if i in closeout_epochs else None
        native = _epoch(events, f"C{i}", flatten_at=flatten_at)
        name, _, data, sessions, source, window = native
        design, manifests, policies = _registered_pair(native, dict.fromkeys(ROLES, GENESIS))
        (development / source.input_sha256).write_bytes(data)
        epochs.append(PairedForwardEpoch(name, design, manifests["H1"], policies["H1"],
                                         source, sessions, development, len(data) + 1, BUDGET))
        start = window.end + H
    # All independently registered forward cells use one sealed future partition.
    seal = Partition(Window(start + H, start + 2 * H), "2" * 64)
    epochs = [replace(epoch, design=replace(
        epoch.design, base=replace(epoch.design.base, holdout=seal))) for epoch in epochs]
    first = epochs[0]
    header = _template(first.policy.book.contract.account, PRIMARY.key,
                       first.manifest.profile, ())
    header.pop("chains")
    header.update(seed=first.manifest.seed, lock=dict(first.manifest.pins)["lock"])
    return tuple(epochs), work, header


def test_paired_controller_executes_and_authenticates_three_epochs(tmp_path):
    epochs, work, header = _configuration(tmp_path)
    chain = freeze_paired_forward(work / "chain.sqlite", epochs, header=header)
    genesis = chain.tip()
    tip, evidence, report = run_paired_forward(
        chain, expected_tip=genesis, epochs=epochs, work_root=work)
    assert tip == chain.tip() and tip != genesis
    assert report["continuity_verified"] and report["common_coverage_verified"]
    assert report["observed_h1_minus_s1_net"] == "0"
    assert all(w["status"] == "insufficient warmup" for w in report["windows"])
    assert not report["qualified"]
    assert len(list(work.glob("???-*"))) == 6
    for role in ROLES:
        assert list(evidence[role]) == ["C0", "C1", "C2"]
        for i, item in enumerate(evidence[role].values()):
            assert item.gate.status().attempts == 0
            carry = item.gate.carried()
            assert (carry is None) == (i == 0)
            if carry is not None:
                assert carry.rewarm and carry.cash == 10_000_000
                assert carry.prior_attempt == evidence[role][f"C{i - 1}"].attempt
    # A complete original prefix is inspection-only on resume.
    before = chain.path.read_bytes()
    again, originals, found = run_paired_forward(
        chain, expected_tip=tip, epochs=epochs, work_root=work, evidence=evidence)
    assert again == tip and originals == evidence and found == report
    assert chain.path.read_bytes() == before
    with pytest.raises(ValueError, match="original paired prefix"):
        run_paired_forward(chain, expected_tip=tip, epochs=epochs, work_root=work,
                           evidence={"H1": {}, "S1": evidence["S1"]})


def test_paired_controller_contains_bad_input_and_keeps_suffix(tmp_path):
    epochs, work, header = _configuration(tmp_path, incident=True)
    chain = freeze_paired_forward(work / "chain.sqlite", epochs, header=header)
    tip, evidence, report = run_paired_forward(
        chain, expected_tip=chain.tip(), epochs=epochs, work_root=work)
    assert tip == chain.tip() and report["incident"]
    assert not report["continuity_verified"] and not report["qualified"]
    for role in ROLES:
        assert list(evidence[role]) == ["C0", "C1"]
        first, failed, blocked = report["paths"][role]["windows"]
        assert first["status"] == "linked flat terminal"
        assert failed["status"] == "recorded unresolved incident"
        assert failed["original_receipt_verified"] is True
        assert blocked["status"] == "blocked"
        assert evidence[role]["C1"].gate.status().halted
        assert evidence[role]["C1"].gate.status().attempts == 0
        assert report["paths"][role]["performance"]["closing"] == "100000"
    assert not (work / "002-H1").exists() and not (work / "002-S1").exists()
    assert report["observed_h1_minus_s1_net"] is None


def test_paired_controller_refuses_roster_changes_and_abandoned_cells(tmp_path):
    epochs, work, header = _configuration(tmp_path)
    with pytest.raises(ValueError, match="explicit capacity stop"):
        freeze_paired_forward(work / "too-large.sqlite", epochs * 13, header=header)
    assert not (work / "too-large.sqlite").exists()
    seal = epochs[1].design.base.holdout
    other = replace(epochs[1], design=replace(
        epochs[1].design, base=replace(epochs[1].design.base,
                                      holdout=replace(seal, digest="3" * 64))))
    with pytest.raises(ValueError, match="common holdout seal"):
        freeze_paired_forward(work / "changed-seal.sqlite", (epochs[0], other, epochs[2]),
                              header=header)
    assert not (work / "changed-seal.sqlite").exists()
    chain = freeze_paired_forward(work / "chain.sqlite", epochs, header=header)
    tip = chain.tip()
    revised = (replace(epochs[0], capacity=BUDGET | {"cycles": 3}), *epochs[1:])
    with pytest.raises(ValueError, match="changed frozen paired roster"):
        run_paired_forward(chain, expected_tip=tip, epochs=revised, work_root=work)
    (work / "001-S1").mkdir()
    with pytest.raises(ValueError, match="abandoned paired cell"):
        run_paired_forward(chain, expected_tip=tip, epochs=epochs, work_root=work)
    assert chain.tip() == tip and not (work / "000-H1").exists()


def _shift_events(events, start):
    # Keep the original weekday and UTC clock, and leave an explicit contract gap.
    delta = ((start - T10 + 7 * 24 * H - 1) // (7 * 24 * H)) * (7 * 24 * H)
    return [replace(q, stamp=replace(
        q.stamp, event_time_ms=q.stamp.event_time_ms + delta,
        received_time_ms=q.stamp.received_time_ms + delta,
        source_available_ms=q.stamp.source_available_ms + delta)) for q in events]


def _later_s1(start):
    events, _ = _filled_cycles(_quotes(15586), partial=False)
    # Predeclared closeout followed by fresh executable observations.
    last = events[-1]
    at = (last.stamp.received_time_ms // 60000 + 1) * 60000
    for i in range(3):
        n = len(events) + 1
        now = at + i * 60000
        events.append(replace(last, stamp=replace(
            last.stamp,
            source_event_key=f"paired-closeout-{n}",
            event_time_ms=now,
            received_time_ms=now,
            source_available_ms=now,
            arrival_sequence=n,
            source_sequence=n)))
    return _shift_events(events, start)


def _later_h1(start):
    return _shift_events(_h1_loss_events(), start)


def _pins(evidence):
    return {role: {name: item.expected_tip for name, item in cells.items()}
            for role, cells in evidence.items()}


def _tree_bytes(root):
    return {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


def _resume_child(chain_path, tip, epochs, work, pins, destination):
    chain = ChainLog(chain_path)
    evidence = restore_paired_prefix(chain, expected_tip=tip, epochs=epochs,
                                     work_root=work, receipt_tips=pins)
    after, found, report = run_paired_forward(
        chain, expected_tip=tip, epochs=epochs, work_root=work, evidence=evidence)
    destination.write_text(json.dumps(dict(tip=after, pins=_pins(found), report=report)))


def _spawn_resume(chain, tip, epochs, work, pins, destination):
    child = get_context("spawn").Process(
        target=_resume_child, args=(chain.path, tip, epochs, work, pins, destination))
    child.start()
    try:
        child.join(600)
        assert child.exitcode == 0
    finally:
        if child.is_alive():
            child.terminate()
            child.join()
        child.close()
    return json.loads(destination.read_text())


def _cash_oracle(item):
    receipt = trial_run.read_receipt(item.registry, item.attempt,
                                     expected_tip=item.expected_tip, artifacts=item.artifacts)
    body = json.loads((item.artifacts / receipt.artifact).read_bytes())
    opening = Fraction(item.gate.policy.book.initial)
    if receipt.reason == "no signal":
        assert item.gate.status().attempts == 0
        return opening, 0
    history = read_history(item.gate, expected_tip=body["archive"])
    # Independently compare actual fills with the original delivered quotes.
    quotes = {}
    with (item.root / item.source.input_sha256).open() as stream:
        for line in stream:
            record = json.loads(json.loads(line)[0])
            quotes.setdefault(record["received_time_ms"], []).append(record)
    cash = opening
    for row in history.cycles:
        closed = row.closed
        facts = closed.facts
        assert all(f.kind is Kind.FILL and f.fx is None for f in facts)
        assert sum(f.steps for f in facts) == 0
        assert closed.proof.position == 0
        s, o = closed.snapshot, closed.request
        assert s.equity == cash * 100
        side = 1 if o.side == "BUY" else -1
        for fact in facts:
            field = "ask_ticks" if fact.steps > 0 else "bid_ticks"
            size = "ask_size_steps" if fact.steps > 0 else "bid_size_steps"
            exact = fact.steps * side > 0 or item.gate.path.parent.name.endswith("-H1")
            assert any(q[size] >= abs(fact.steps) and (
                q[field] == fact.ticks if exact else
                (q[field] - fact.ticks) * side >= 0)
                for q in quotes[fact.at])
        gross = -sum(Fraction(f.steps * f.ticks, 100) for f in facts)
        fees = sum(Fraction(f.fee) for f in facts)
        # Fixed synthetic profile: one cent per tick, 2 USD per filled step/side.
        assert fees == sum(2 * abs(f.steps) for f in facts)
        cash += gross - fees
        assert closed.proof.cash == cash
        # Exhaustive independent arithmetic on this small bounded fixture. BASE depth
        # is unchanged, quantum is 0.01, fixed margin is 25 USD per step.
        unit_risk = abs(o.adverse_entry - o.stop) + 10 + 400
        unit_notional = max(o.adverse_entry, s.ask)
        valid = []
        for q in range(1, min(10, s.liquidity) + 1):
            risk, notional = q * unit_risk, q * unit_notional
            margin = max(2500 * q, (notional + 9) // 10)
            total = risk + s.other_risk
            post = s.equity - total
            if (400 * risk <= s.equity and 200 * total <= s.equity
                    and notional <= s.equity and 5 * (s.margin_used + margin) <= s.equity
                    and margin <= s.available_margin and 100 * post > 99 * s.daily_base
                    and 100 * post > 98 * s.weekly_base and 100 * post > 95 * s.peak):
                valid.append(q)
        assert valid and o.quantity == max(valid)
    assert cash == Fraction(body["cash"]) == history.cash
    assert cash - opening == Fraction(body["economics"]["net"])
    assert Fraction(body["economics"]["fees"]) > 0
    return cash, body["execution"]["closed"]


def test_filled_pair_carries_independent_cash_and_restarts_without_writes(tmp_path):
    epochs, work, header = _configuration(
        tmp_path, streams=(lambda _: _h1_loss_events(), _later_s1, _later_h1),
        closeout_epochs=(1,))
    chain = freeze_paired_forward(work / "chain.sqlite", epochs, header=header)
    genesis = chain.tip()
    tip, evidence, report = run_paired_forward(
        chain, expected_tip=genesis, epochs=epochs, work_root=work)
    assert report["continuity_verified"] and report["common_coverage_verified"]
    assert not report["qualified"] and not report["incident"]
    assert report["windows"][1]["gap_ms"] > 0
    cash_by_role = {}
    for role in ROLES:
        cash = Fraction(GENESIS)
        peak = cash
        cash_by_role[role] = []
        for index, item in enumerate(evidence[role].values()):
            assert Fraction(item.gate.policy.book.initial) == cash
            if index:
                carry = item.gate.carried()
                assert carry.rewarm and carry.cash == cash * 100
                assert carry.daily_base == carry.weekly_base == GENESIS * 100
                assert carry.peak == -((-peak * 100) // 1)
                assert carry.prior_tip == evidence[role][f"C{index - 1}"].expected_tip
            cash, closed = _cash_oracle(item)
            checked_window = report["paths"][role]["windows"][index]["report"]
            peak = max(peak, Fraction(checked_window["performance"]["drawdown"]["peak"]))
            cash_by_role[role].append(cash)
            if role == "H1" and index == 0:
                assert closed == 1 and cash < GENESIS
            if role == "S1" and index == 0:
                assert closed == 0 and cash == GENESIS
            if role == "S1" and index == 1:
                assert closed == 2
                assert item.gate.status().attempts == 2
            if role == "H1" and index == 2:
                assert closed == 1 and cash < cash_by_role[role][1]
        assert Fraction(report["paths"][role]["performance"]["closing"]) == cash
    assert cash_by_role["H1"][0] != cash_by_role["S1"][0]
    pins = _pins(evidence)
    before = _tree_bytes(tmp_path)
    fresh = _spawn_resume(chain, tip, epochs, work, pins, tmp_path / "reinspection.json")
    assert fresh == json.loads(json.dumps(dict(tip=tip, pins=pins, report=report)))
    after = _tree_bytes(tmp_path)
    assert {p: h for p, h in after.items() if p != "reinspection.json"} == before
    with pytest.raises(ValueError, match="stale chain tip"):
        restore_paired_prefix(chain, expected_tip=genesis, epochs=epochs, work_root=work,
                              receipt_tips=pins)
    substituted = pins | {"H1": pins["H1"] | {"C0": pins["S1"]["C0"]}}
    with pytest.raises(ValueError):
        restore_paired_prefix(chain, expected_tip=tip, epochs=epochs, work_root=work,
                              receipt_tips=substituted)
    missing = pins | {"H1": {k: v for k, v in pins["H1"].items() if k != "C0"}}
    with pytest.raises(ValueError, match="original paired receipt tips"):
        restore_paired_prefix(chain, expected_tip=tip, epochs=epochs, work_root=work,
                              receipt_tips=missing)


@pytest.mark.parametrize("point", ["before-binding", "after-binding", "terminal", "after-link"])
def test_paired_interruption_never_replays_possible_fill(tmp_path, monkeypatch, point):
    streams = (lambda _: _h1_loss_events(), _quiet, _quiet) if point == "terminal" else None
    epochs, work, header = _configuration(tmp_path, streams=streams)
    chain = freeze_paired_forward(work / "chain.sqlite", epochs, header=header)
    genesis = chain.tip()
    captured = {}

    def interrupt(*_args, **_kwargs):
        raise InterruptedError

    def terminal(_chain, spec, trial, _book, bound, *, retain_incident=False):
        assert retain_incident is True
        captured.update(spec=spec, tip=bound, trial=trial)
        raise InterruptedError

    execute = paired_forward._execute_cell

    def after_link(*args, **kwargs):
        item, tip = execute(*args, **kwargs)
        captured.update(item=item, tip=tip)
        raise InterruptedError

    with monkeypatch.context() as patcher:
        if point == "before-binding":
            patcher.setattr(trial_run, "_preflight_envelope", interrupt)
        elif point == "after-binding":
            patcher.setattr(trial_run, "_execute_linked", interrupt)
        elif point == "terminal":
            patcher.setattr(trial_run, "_finish_link", terminal)
        else:
            patcher.setattr(paired_forward, "_execute_cell", after_link)
        with pytest.raises(InterruptedError):
            run_paired_forward(chain, expected_tip=genesis, epochs=epochs, work_root=work)
    pinned = chain.tip()
    pins = {role: {} for role in ROLES}
    before = _tree_bytes(work)
    if point in ("before-binding", "after-binding"):
        reason = ("abandoned paired cell" if point == "before-binding"
                  else "explicit linked recovery")
        with pytest.raises(ValueError, match=reason):
            restore_paired_prefix(chain, expected_tip=pinned, epochs=epochs,
                                  work_root=work, receipt_tips=pins)
        with pytest.raises(ValueError, match=reason):
            run_paired_forward(chain, expected_tip=pinned, epochs=epochs, work_root=work)
        assert _tree_bytes(work) == before and chain.tip() == pinned
        return
    if point == "terminal":
        trial = captured["trial"]
        with pytest.raises(ValueError, match="explicit linked recovery"):
            restore_paired_prefix(chain, expected_tip=pinned, epochs=epochs,
                                  work_root=work, receipt_tips=pins)
        options = {k: trial[k] for k in ("registry", "attempt", "artifacts", "gate",
                                       "source", "sessions", "event_calendar", "segments")}
        with monkeypatch.context() as patcher:
            patcher.setattr(trial_run, "_execute_linked", interrupt)
            receipt, pinned = trial_run.recover_linked_terminal(
                chain, captured["spec"], chain_tip=pinned, expected_tip=trial["result_tip"],
                **options)
        pins["H1"]["C0"] = receipt.tip
        recovered = _tree_bytes(work)
        assert all(recovered[p] == h for p, h in before.items() if p != "chain.sqlite")
    else:
        pins["H1"]["C0"] = captured["item"].expected_tip
    restored = restore_paired_prefix(chain, expected_tip=pinned, epochs=epochs,
                                     work_root=work, receipt_tips=pins)
    cash, closed = _cash_oracle(restored["H1"]["C0"])
    if point == "terminal":
        assert closed == 1 and cash < GENESIS
    else:
        assert closed == 0 and cash == GENESIS
    original = _tree_bytes(work / "000-H1")
    fresh = _spawn_resume(chain, pinned, epochs, work, pins, tmp_path / "resumed.json")
    assert fresh["tip"] == chain.tip()
    assert fresh["pins"]["H1"]["C0"] == pins["H1"]["C0"]
    assert _tree_bytes(work / "000-H1") == original
    assert fresh["report"]["continuity_verified"]
    assert Fraction(fresh["report"]["observed_h1_minus_s1_net"]) == cash - Fraction(GENESIS)
    assert Fraction(fresh["report"]["paths"]["H1"]["performance"]["closing"]) == cash
    assert not fresh["report"]["incident"]


def test_paired_incident_after_realized_loss_blocks_only_affected_role(tmp_path, monkeypatch):
    epochs, work, header = _configuration(
        tmp_path, streams=(lambda _: _h1_loss_events(), _quiet, _quiet))
    chain = freeze_paired_forward(work / "chain.sqlite", epochs, header=header)
    replay = trial_run._replay

    def failed_h1(registry, attempt, expected_tip, accounts, options, body):
        if options["gate"].path.parent.name == "001-H1":
            # Existing durable claim and failure handling, not a fabricated receipt.
            raise ValueError("synthetic H1-only interruption")
        return replay(registry, attempt, expected_tip, accounts, options, body)

    with monkeypatch.context() as patcher:
        patcher.setattr(trial_run, "_replay", failed_h1)
        tip, evidence, report = run_paired_forward(
            chain, expected_tip=chain.tip(), epochs=epochs, work_root=work)
    loss_cash, closed = _cash_oracle(evidence["H1"]["C0"])
    assert closed == 1 and loss_cash < GENESIS
    assert report["incident"] and not report["continuity_verified"]
    assert report["observed_h1_minus_s1_net"] is None and not report["qualified"]
    assert list(evidence["H1"]) == ["C0", "C1"]
    assert list(evidence["S1"]) == ["C0", "C1", "C2"]
    assert evidence["H1"]["C1"].gate.status().halted
    assert not (work / "002-H1").exists()
    h1, s1 = (report["paths"][role] for role in ROLES)
    assert [r["status"] for r in h1["windows"]] == [
        "linked flat terminal", "recorded unresolved incident", "blocked"]
    assert h1["windows"][1]["original_receipt_verified"]
    assert Fraction(h1["performance"]["closing"]) == loss_cash
    assert s1["continuity_verified"] and Fraction(s1["performance"]["closing"]) == GENESIS
    original = _tree_bytes(work)
    found = restore_paired_prefix(chain, expected_tip=tip, epochs=epochs,
                                  work_root=work, receipt_tips=_pins(evidence))
    after, _, resumed = run_paired_forward(
        chain, expected_tip=tip, epochs=epochs, work_root=work, evidence=found)
    assert after == tip and resumed == report and _tree_bytes(work) == original


def test_paired_controller_refuses_extra_cell_before_any_execution(tmp_path):
    epochs, work, header = _configuration(tmp_path)
    chain = freeze_paired_forward(work / "chain.sqlite", epochs, header=header)
    tip = chain.tip()
    (work / "999-H1").mkdir()
    with pytest.raises(ValueError, match="unexpected paired cell"):
        run_paired_forward(chain, expected_tip=tip, epochs=epochs, work_root=work)
    with pytest.raises(ValueError, match="unexpected paired cell"):
        restore_paired_prefix(chain, expected_tip=tip, epochs=epochs, work_root=work,
                              receipt_tips={role: {} for role in ROLES})
    assert chain.tip() == tip and not (work / "000-H1").exists()


def test_paired_inspection_never_executes_pending_suffix(tmp_path, monkeypatch):
    epochs, work, header = _configuration(tmp_path)
    chain = freeze_paired_forward(work / "chain.sqlite", epochs, header=header)
    genesis = chain.tip()
    pins = {role: {} for role in ROLES}

    def forbidden(*args, **kwargs):
        pytest.fail("inspection attempted execution")

    def inspect(tip):
        before = _tree_bytes(tmp_path)
        with monkeypatch.context() as patch:
            patch.setattr(paired_forward, "_execute_cell", forbidden)
            found = inspect_paired_forward(
                chain, expected_tip=tip, epochs=epochs, work_root=work, receipt_tips=pins)
        assert before == _tree_bytes(tmp_path)
        assert chain.tip() == tip
        assert not found["continuity_verified"] and not found["qualified"]
        assert found["observed_h1_minus_s1_net"] is None
        return found

    fresh = inspect(genesis)
    assert all(row["status"] == "not started" for path in fresh["paths"].values()
               for row in path["windows"])
    execute = paired_forward._execute_cell

    def after_link(*args, **kwargs):
        item, _ = execute(*args, **kwargs)
        pins["H1"]["C0"] = item.expected_tip
        raise InterruptedError

    with monkeypatch.context() as patch:
        patch.setattr(paired_forward, "_execute_cell", after_link)
        with pytest.raises(InterruptedError):
            run_paired_forward(chain, expected_tip=genesis, epochs=epochs, work_root=work)
    prefix = inspect(chain.tip())
    assert prefix["paths"]["H1"]["windows"][0]["status"] == "linked flat terminal"
    assert prefix["paths"]["H1"]["windows"][1]["status"] == "not started"
    assert prefix["paths"]["S1"]["windows"][0]["status"] == "not started"
    assert not (work / "000-S1").exists()
    with pytest.raises(ValueError, match="original paired receipt tips"):
        inspect_paired_forward(chain, expected_tip=chain.tip(), epochs=epochs, work_root=work,
                               receipt_tips={role: {} for role in ROLES})


@pytest.mark.parametrize("incident", [False, True])
def test_paired_inspection_reconciles_terminal_and_incident(tmp_path, monkeypatch, incident):
    epochs, work, header = _configuration(tmp_path, incident=incident)
    chain = freeze_paired_forward(work / "chain.sqlite", epochs, header=header)
    tip, evidence, report = run_paired_forward(
        chain, expected_tip=chain.tip(), epochs=epochs, work_root=work)

    def forbidden(*args, **kwargs):
        pytest.fail("inspection attempted execution")

    monkeypatch.setattr(paired_forward, "_execute_cell", forbidden)
    before = _tree_bytes(tmp_path)
    found = inspect_paired_forward(
        chain, expected_tip=tip, epochs=epochs, work_root=work, receipt_tips=_pins(evidence))
    assert found == report and found["incident"] is incident
    assert before == _tree_bytes(tmp_path)
