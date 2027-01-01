import json
from dataclasses import replace

import pytest
from test_trial_entry import H, setup

from grog.v2.research import Outcome
from grog.v2.trial_run import commit_trial, prepare_trial, read_receipt, run_trial


def args_for(tmp_path, **changes):
    _, args = setup(tmp_path, checked=True, **changes)
    del args["checked"]
    folder = tmp_path / "artifacts"
    folder.mkdir()
    return dict(**args, artifacts=folder)


@pytest.mark.parametrize(("changes", "reason", "ok"), [
    ({"closeout": True}, "reconciled synthetic replay", True),
    ({"breakout": False}, "no signal", True),
    ({}, "unresolved exposure", False),
    ({"silence": True}, "halted", False),
    ({"repeated": True}, "replay validation failed", False),
])
def test_terminal_result_and_lost_reply(tmp_path, changes, reason, ok):
    args = args_for(tmp_path, **changes)
    result = run_trial(**args)
    assert result.reason == reason and (result.outcome is Outcome.COMPLETE) == ok
    assert read_receipt(args["registry"], args["attempt"], expected_tip=result.tip,
                        artifacts=args["artifacts"]) == result
    data = json.loads((args["artifacts"] / result.artifact).read_bytes())
    assert data["qualified"] is False
    if not ok:
        assert args["gate"].status().halted and data["halted"]
    if changes.get("closeout"):
        assert data["cash"] == "499961/5" and len(data["trips"]) == 1
    elif not changes:
        assert data["position"] == 2 and args["gate"].status().attempts == 1
    with pytest.raises(ValueError, match="terminal"):
        run_trial(**(args | {"expected_tip": result.tip}))


def test_two_cycles_open_suffix_and_modified_artifact(tmp_path):
    args = args_for(tmp_path, repeated=True)
    account = replace(args["snapshot"], revision=2, bid=120, ask=121,
                      observed=101 * H + 1, quote_observed=101 * H,
                      available_margin=9998980, equity=9998980)
    result = run_trial(**args, accounts=(account,))
    assert result.reason == "unresolved exposure" and args["gate"].status().attempts == 2
    (args["artifacts"] / result.artifact).write_bytes(b"{}")
    with pytest.raises(ValueError, match="artifact mismatch"):
        read_receipt(args["registry"], args["attempt"], expected_tip=result.tip,
                     artifacts=args["artifacts"])


def test_interrupted_finish_and_lost_reply(tmp_path, monkeypatch):
    args = args_for(tmp_path, closeout=True)
    registry, folder = args["registry"], args["artifacts"]
    prepared = prepare_trial(**args)
    assert registry.view(prepared.before).attempts[0].outcome is None
    original = registry.finish

    def lose_reply(*values, **kwargs):
        original(*values, **kwargs)
        raise TimeoutError("simulated")

    monkeypatch.setattr(registry, "finish", lose_reply)
    with pytest.raises(TimeoutError):
        commit_trial(registry, prepared, artifacts=folder)
    assert commit_trial(registry, prepared, artifacts=folder) == prepared.receipt
    assert args["gate"].status().attempts == 1
    assert registry.view(prepared.receipt.tip).attempts[0].outcome is Outcome.COMPLETE


def test_damaged_preparation_never_appends(tmp_path):
    args = args_for(tmp_path, closeout=True)
    registry, folder = args["registry"], args["artifacts"]
    prepared = prepare_trial(**args)
    wrong = replace(prepared, receipt=replace(prepared.receipt, tip="0" * 64))
    with pytest.raises(ValueError, match="incorrect terminal tip"):
        commit_trial(registry, wrong, artifacts=folder)
    (folder / prepared.receipt.artifact).write_bytes(b"bad")
    with pytest.raises(ValueError, match="artifact mismatch"):
        commit_trial(registry, prepared, artifacts=folder)
    assert registry.view(prepared.before).attempts[0].outcome is None


def test_conflicting_finish_never_replaced(tmp_path):
    args = args_for(tmp_path, closeout=True)
    registry = args["registry"]
    prepared = prepare_trial(**args)
    other = registry.finish(prepared.attempt, Outcome.ABORTED, "a" * 64, "operator",
                            expected_tip=prepared.before)
    with pytest.raises(ValueError, match="tip mismatch"):
        commit_trial(registry, prepared, artifacts=args["artifacts"])
    assert registry.view(other).attempts[0].outcome is Outcome.ABORTED


def test_independent_store_cannot_repeat_prepared_attempt(tmp_path):
    args = args_for(tmp_path, closeout=True)
    prepared = prepare_trial(**args)
    gate = args["gate"]
    fresh = type(gate).create(tmp_path / "second.grogrisk", gate.policy)
    other = tmp_path / "other"
    other.mkdir()
    with pytest.raises(ValueError, match="already claimed"):
        prepare_trial(**(args | {"gate": fresh, "artifacts": other}))
    assert not fresh.status().attempts and not list(other.iterdir())
    assert commit_trial(args["registry"], prepared, artifacts=args["artifacts"]) == prepared.receipt


def test_claim_corruption_blocks_finish(tmp_path):
    args = args_for(tmp_path, closeout=True)
    prepared = prepare_trial(**args)
    claim, = tmp_path.glob(".*.claim")
    claim.write_bytes(b"bad")
    with pytest.raises(ValueError, match="claim mismatch"):
        commit_trial(args["registry"], prepared, artifacts=args["artifacts"])
    assert args["registry"].view(prepared.before).attempts[0].outcome is None


def test_exact_drawdown_includes_unrealized_and_fee(tmp_path):
    args = args_for(tmp_path, closeout=True)
    receipt = run_trial(**args)
    marks = json.loads((args["artifacts"] / receipt.artifact).read_bytes())["marks"]
    assert marks["count"] == 7
    assert marks["peak"] == "100000" and marks["last"] == "499961/5"
    assert marks["loss"] == "39/5" and marks["fraction"] == "39/500000"
    assert marks["duration_ms"] == 9  # Last equal peak at +5, final mark at +14.


def test_financial_bridge_and_funnel(tmp_path):
    args = args_for(tmp_path, closeout=True, partial=True)
    result = run_trial(**args)
    body = json.loads((args["artifacts"] / result.artifact).read_bytes())
    assert body["verdict"] == "INSUFFICIENT" and body["evidence"] == "SYNTHETIC"
    assert body["decisions"] == {"warmup-or-zero-atr": 99, "signal": 1}
    assert body["execution"] == dict(submitted=1, unfilled=0, partial=1, full=0,
                                     closed=1, long=1, short=0)
    report = body["economics"]
    assert report["currency"] == "USD" and report["opening"] == "100000"
    assert report["gross"] == "1/10" and report["fees"] == "4"
    assert report["net"] == report["expectancy"] == "-39/10"
    assert report["closing"] == "999961/10"
    assert report["turnover"] == "223/10" and report["break_even_cost_per_turnover"] == "1/223"


def test_second_epoch_opens_on_terminal_cash_and_fills(tmp_path):
    from decimal import Decimal
    from fractions import Fraction

    from test_trial_entry import H

    from grog.v2.domain import exact_units
    from grog.v2.research import Phase

    first_dir = tmp_path / "first"
    first_dir.mkdir()
    args = args_for(first_dir, closeout=True)
    first = run_trial(**args)
    first_body = json.loads((args["artifacts"] / first.artifact).read_bytes())
    assert first.outcome is Outcome.COMPLETE and len(first_body["trips"]) == 1
    cash = Fraction(first_body["cash"])
    second_dir = tmp_path / "second"
    second_dir.mkdir()
    prior = dict(registry=args["registry"], attempt=args["attempt"], receipt=first,
                 artifacts=args["artifacts"], gate=args["gate"], now=1)
    _, later = setup(second_dir, checked=True, closeout=True, origin=102 * H, phase=Phase.FORWARD,
                     initial=Decimal(cash.numerator) / Decimal(cash.denominator),
                     carried_from=prior)
    later["artifacts"] = second_dir / "artifacts"
    later["artifacts"].mkdir()
    carried = later["gate"].carried()
    cash_units = exact_units(later["gate"].policy.book.initial, later["gate"].policy.book.quantum)
    assert carried is not None and carried.cash == cash_units and carried.peak > cash_units
    assert carried.rewarm is False and not carried.halted
    with later["gate"]._transaction() as db:
        assert db.execute("SELECT peak, halted FROM control").fetchone() == (carried.peak, 0)
    del later["checked"]
    second = run_trial(**later)
    second_body = json.loads((later["artifacts"] / second.artifact).read_bytes())
    assert second.outcome is Outcome.COMPLETE and len(second_body["trips"]) == 1
    assert second_body["economics"]["opening"] == first_body["cash"]
    quantum = Fraction(later["gate"].policy.book.quantum)
    assert Fraction(second_body["marks"]["peak"]) / quantum >= carried.peak
    assert second_body["phase"] == "FORWARD" and second_body["qualified"] is False
    third_dir = tmp_path / "third"
    third_dir.mkdir()
    third_cash = Fraction(second_body["cash"])
    third_prior = dict(registry=later["registry"], attempt=later["attempt"], receipt=second,
                       artifacts=later["artifacts"], gate=later["gate"], now=1)
    _, third = setup(third_dir, checked=True, closeout=True, origin=204 * H, phase=Phase.FORWARD,
                     initial=Decimal(third_cash.numerator) / Decimal(third_cash.denominator),
                     carried_from=third_prior)
    third["artifacts"] = third_dir / "artifacts"
    third["artifacts"].mkdir()
    assert third["gate"].carried().peak >= carried.peak
    del third["checked"]
    done = run_trial(**third)
    done_body = json.loads((third["artifacts"] / done.artifact).read_bytes())
    assert done.outcome is Outcome.COMPLETE
    assert done_body["economics"]["opening"] == second_body["cash"]
    assert done_body["qualified"] is False


def test_no_signal_has_no_invented_returns(tmp_path):
    args = args_for(tmp_path, breakout=False)
    result = run_trial(**args)
    body = json.loads((args["artifacts"] / result.artifact).read_bytes())
    assert body["decisions"] == {"warmup-or-zero-atr": 99, "no-signal": 1}
    assert not body["trips"] and "economics" not in body


def test_checked_inventory_validates_before_publication(tmp_path):
    from grog.v2.trial_inventory import export_inventory

    args = args_for(tmp_path, closeout=True)
    receipt = run_trial(**args)
    path = tmp_path / "cells.jsonl"
    registry, folder = args["registry"], args["artifacts"]
    inventory = export_inventory(registry, receipt.tip, path, artifacts=folder)
    assert inventory.complete == inventory.missing == 1
    header, train, forward = map(json.loads, path.read_text().splitlines())
    assert header["schema"] == "checked-inventory-v1"
    assert not forward["attempts"]
    row = train["attempts"][0]["result"]
    assert row["verified"] and row["verdict"] == "INSUFFICIENT"
    assert row["economics"]["net"] == "-39/5"
    (folder / receipt.artifact).write_bytes(b"changed")
    bad = tmp_path / "invalid.jsonl"
    with pytest.raises(ValueError, match="artifact mismatch"):
        export_inventory(registry, receipt.tip, bad, artifacts=folder)
    assert not bad.exists()


def test_sealed_digest_rejected_before_artifact_access(tmp_path):
    args = args_for(tmp_path)
    registry = args["registry"]
    tip = registry.finish(args["attempt"], Outcome.FAILED, registry.plan.holdout.digest,
                          "wrong pointer", expected_tip=args["expected_tip"])
    with pytest.raises(ValueError, match="partition cannot"):
        read_receipt(registry, args["attempt"], expected_tip=tip, artifacts=args["artifacts"])


@pytest.mark.parametrize("interrupted", [True, False])
def test_restart_claim(tmp_path, monkeypatch, interrupted):
    from grog.v2 import trial_run

    args = args_for(tmp_path, closeout=True)
    if interrupted:
        def crash(*args):
            raise InterruptedError
        monkeypatch.setattr(trial_run, "_replay", crash)
        with pytest.raises(InterruptedError):
            prepare_trial(**args)
    else:
        prepared = prepare_trial(**args)
    options = {k: args[k] for k in ("registry", "attempt", "expected_tip", "artifacts", "gate")}
    other = tmp_path / "other"
    other.mkdir()
    with pytest.raises(ValueError, match="recovery binding"):
        trial_run.recover_trial(**(options | {"artifacts": other}))
    result = trial_run.recover_trial(**options)
    if interrupted:
        assert result.outcome is Outcome.FAILED and args["gate"].status().halted
        assert args["gate"].status().attempts == 0
    else:
        assert result == prepared.receipt and args["gate"].status().attempts == 1


def test_registered_train_forward_replay(tmp_path):
    from grog.v2 import research as r
    from grog.v2.strategy import SessionWindow
    from grog.v2.trial_inventory import export_inventory

    calendar = tuple(SessionWindow(start, start + 101 * H, start + 100 * H + 10)
                     for start in (0, 102 * H))
    cells = {}
    manifests = []
    parts = []
    for phase, session in zip((r.Phase.TRAIN, r.Phase.FORWARD), calendar, strict=True):
        args = args_for(tmp_path / phase.value, origin=session.start, phase=phase,
                        calendar=calendar, closeout=True)
        registry = args.pop("registry")
        manifest = registry.view(args.pop("expected_tip")).attempts[0].manifest
        args.pop("attempt")
        manifests.append(replace(manifest, attempt=phase.value))
        parts.append(registry.plan.partition(phase, 0))
        cells[phase] = args
    plan = replace(registry.plan, folds=(r.Fold(*parts),))
    active = r.Registry.create(tmp_path / "walk.grogresearch", plan)
    tip = plan.key
    for manifest in manifests:
        tip = active.begin(replace(manifest, plan=plan.key), expected_tip=tip)
    folder = tmp_path / "results"
    folder.mkdir()

    def execute(registry, manifest, before):
        args = cells[manifest.phase] | {"artifacts": folder}
        result = run_trial(registry, manifest.key, expected_tip=before, **args)
        assert result.reason == "reconciled synthetic replay"
        return result.tip

    tip, results = r.run_registered_walk(active, tip, execute, artifacts=folder)
    assert len(results) == 2
    report = export_inventory(active, tip, tmp_path / "walk.jsonl", artifacts=folder)
    assert report.complete == 2 and report.failed == 0


def test_interruption_after_fill_does_not_replay(tmp_path, monkeypatch):
    from grog.v2 import trial_run

    args = args_for(tmp_path)
    original = trial_run._publish

    def interrupt(root, body, **kwargs):
        if root == args["artifacts"]:
            raise InterruptedError
        return original(root, body, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(trial_run, "_publish", interrupt)
        with pytest.raises(InterruptedError):
            prepare_trial(**args)
    gate = args["gate"]
    assert gate.status().attempts == 1
    receipt = trial_run.recover_trial(args["registry"], args["attempt"], gate=gate,
                                      expected_tip=args["expected_tip"],
                                      artifacts=args["artifacts"])
    assert receipt.outcome is Outcome.FAILED and gate.status().halted
    assert gate.status().attempts == 1
    body = json.loads((args["artifacts"] / receipt.artifact).read_bytes())
    assert body["unresolved"] and "cash" not in body and "position" not in body
    with gate._transaction() as db:
        marks = [json.loads(row) for row, in db.execute(
            """SELECT reason FROM audit WHERE reason LIKE '["mark-v1",%' ORDER BY seq""")]
    assert marks and marks[-1][5] != 0


@pytest.mark.parametrize("target", ["sealed", "train", "forward"])
def test_restart_rejects_reserved_marker_before_open(tmp_path, monkeypatch, target):
    import os
    from pathlib import Path

    from grog.v2.trial_run import recover_trial

    args = args_for(tmp_path, breakout=False)
    prepared = prepare_trial(**args)
    plan = args["registry"].plan
    part = {"sealed": plan.holdout, "train": plan.folds[0].train,
            "forward": plan.folds[0].forward}[target]
    marker, = tmp_path.glob(".*.prepared")
    marker.write_text(json.dumps(part.digest))
    sentinel = args["artifacts"] / part.digest
    sentinel.write_bytes(b"synthetic sentinel")
    original_read, original_open = Path.read_bytes, os.open

    def guard_read(self):
        assert self != sentinel
        return original_read(self)

    def guard_open(path, *a, **kwargs):
        assert Path(path).name != part.digest
        return original_open(path, *a, **kwargs)

    monkeypatch.setattr(Path, "read_bytes", guard_read)
    monkeypatch.setattr(os, "open", guard_open)
    with pytest.raises(ValueError, match="partition cannot"):
        recover_trial(args["registry"], args["attempt"], gate=args["gate"],
                      expected_tip=prepared.before, artifacts=args["artifacts"])
    assert args["registry"].view(prepared.before).attempts[0].outcome is None


@pytest.mark.parametrize("mode", ["hardlink", "directory_alias", "marker_fifo", "claim_oversize"])
def test_local_evidence_boundary(tmp_path, mode):
    import os

    args = args_for(tmp_path, breakout=False)
    result = run_trial(**args)
    folder = args["artifacts"]
    if mode == "hardlink":
        os.link(folder / result.artifact, tmp_path / "alias")
    elif mode == "directory_alias":
        folder = tmp_path / "linked"
        folder.symlink_to(args["artifacts"], target_is_directory=True)
    elif mode == "marker_fifo":
        marker, = tmp_path.glob(".*.prepared")
        marker.unlink()
        os.mkfifo(marker)
    else:
        claim, = tmp_path.glob(".*.claim")
        claim.write_bytes(b"x" * 4096)
    with pytest.raises(ValueError, match="artifact|prepared evidence|claim mismatch"):
        read_receipt(args["registry"], args["attempt"], expected_tip=result.tip, artifacts=folder)


def test_one_filled_cell_bounds_the_unreplayed_roster(tmp_path):
    from grog.v2.comparisons import measure_cell, planning_cells, roster_budget

    args = args_for(tmp_path, time_stop=True)
    sample = measure_cell(lambda: run_trial(**args))
    assert sample["schema"] == "cell-resource-v1"
    assert sample["isolated"] is False and sample["roster_replayed"] is False
    assert sample["qualified"] is False
    assert sample["elapsed_ms"] >= 0 and sample["max_rss_kb"] > 0
    cells = planning_cells()
    budget = roster_budget(
        cells, available_bytes=sample["max_rss_kb"] * 1024,
        per_cell_bytes=sample["max_rss_kb"] * 1024)
    assert budget["replayed"] is False and budget["chunking"] is False
    assert budget["cells"] == 624 and budget["admitted"] == 1
    assert budget["status"] == "explicit capacity stop"


@pytest.mark.parametrize("mutation", ["strip", "extra", "idle", "idle_peak"])
def test_prepared_restart_rejects_changed_store(tmp_path, mutation):
    from grog.v2 import trial_run

    changes = {"breakout": False} if mutation.startswith("idle") else {"closeout": True}
    args = args_for(tmp_path, **changes)
    prepared = prepare_trial(**args)
    assert prepared.receipt.outcome is Outcome.COMPLETE
    gate = args["gate"]
    before = gate.status().attempts
    with gate._transaction() as db:
        if mutation == "strip":
            assert db.execute("""DELETE FROM audit WHERE reason LIKE '["mark-v2",%'""").rowcount
        elif mutation == "extra":
            gate._audit(db, "unexpected restart event", db.execute(
                "SELECT max(at) FROM audit").fetchone()[0])
        elif mutation == "idle_peak":
            db.execute("UPDATE control SET peak=peak+1")
        else:
            db.execute("UPDATE control SET halted=1")
    options = {k: args[k] for k in ("registry", "attempt", "expected_tip", "artifacts", "gate")}
    for _ in range(2):
        with pytest.raises(ValueError, match="prepared store"):
            trial_run.recover_trial(**options)
        assert gate.status().halted and gate.status().attempts == before
        assert args["registry"].view(args["expected_tip"]).attempts[0].outcome is None


def test_idle_preparation_recovers_once(tmp_path):
    from grog.v2 import trial_run

    args = args_for(tmp_path, breakout=False)
    prepared = prepare_trial(**args)
    options = {k: args[k] for k in ("registry", "attempt", "expected_tip", "artifacts", "gate")}
    assert trial_run.recover_trial(**options) == prepared.receipt
    assert args["gate"].status().attempts == 0


def test_direct_finish_checks_original_store(tmp_path):
    args = args_for(tmp_path, closeout=True)
    prepared = prepare_trial(**args)
    gate = args["gate"]
    with gate._transaction() as db:
        db.execute("UPDATE control SET peak=peak+1")
    with pytest.raises(ValueError, match="prepared store"):
        commit_trial(args["registry"], prepared, artifacts=args["artifacts"])
    assert gate.status().halted
    assert args["registry"].view(prepared.before).attempts[0].outcome is None


def test_cost_v4_partial_fill_and_prepared_store_binding(tmp_path):
    from copy import deepcopy

    from grog.v2.execution_cost import MANAGEMENT_COST_SCHEMA, attribute_execution
    from grog.v2.missed_execution import missed_entries
    from grog.v2.trial_run import _check_prepared_store, _require_cost_explanation

    args = args_for(tmp_path, closeout=True, partial=True)
    prepared = prepare_trial(**args)
    body = json.loads((args["artifacts"] / prepared.receipt.artifact).read_bytes())
    assert body["cost_schema"] == MANAGEMENT_COST_SCHEMA
    assert body["execution"]["partial"] == 1
    shown = body["cost_explanation"]
    rows = shown["attribution"]
    assert shown["shortfall"] == "unknown" and shown["reconciliation_residual"] == "0"
    assert shown["coverage"]["execution"] == shown["coverage"]["fills"] == len(rows)
    assert shown["coverage"]["complete"] == sum(r["action"] == "ENTRY" for r in rows)
    assert all(r["decision_at"] is None and r["spread"] is None and r["delay"] is None
               for r in rows if r["action"] != "ENTRY")
    found = attribute_execution(rows, schema=MANAGEMENT_COST_SCHEMA)
    assert found["gross"] == body["economics"]["gross"]
    assert found["turnover"] == body["economics"]["turnover"]
    missed = body["missed_execution"]
    assert missed["partial"] == 1 and missed["unfilled"] == 0
    assert missed["requested_steps"] - missed["filled_steps"] == missed["missed_steps"] > 0
    assert missed["opportunity_net"] is None and missed["opportunity_in_cash"] is False
    tampered = deepcopy(body)
    tampered["missed_execution"]["opportunity_net"] = "100"
    with pytest.raises(ValueError, match="missed entry summary"):
        _require_cost_explanation(tampered)

    # A fabricated benchmark can be internally consistent; the original store
    # rather than arithmetic alone must decide whether it is authentic.
    altered = deepcopy(body)
    cost = altered["cost_explanation"]
    entry = next(r for r in cost["attribution"] if r["action"] == "ENTRY")
    entry["decision_ask"] += 1
    recomputed = attribute_execution(cost["attribution"], schema=MANAGEMENT_COST_SCHEMA)
    cost["attribution"] = recomputed["rows"]
    for field in ("shortfall", "coverage", "known_components", "fx_basis"):
        cost[field] = recomputed[field]
    _require_cost_explanation(altered)
    with args["gate"]._transaction() as db:
        _check_prepared_store(db, args["gate"], body)
        with pytest.raises(ValueError, match="prepared cost evidence"):
            _check_prepared_store(db, args["gate"], altered)
        substituted = deepcopy(body)
        order = substituted["missed_execution"]["rows"][0]
        order["requested"] += 1
        substituted["missed_execution"] = missed_entries((order,))
        _require_cost_explanation(substituted)
        with pytest.raises(ValueError, match="prepared missed entry evidence"):
            _check_prepared_store(db, args["gate"], substituted)
    missing = deepcopy(body)
    del missing["cost_explanation"]["attribution"]
    with pytest.raises(ValueError, match="cost explanation"):
        _require_cost_explanation(missing)
    assert commit_trial(args["registry"], prepared, artifacts=args["artifacts"]) == prepared.receipt


def test_causal_changed_fee_replay_resizes_and_reconciles_original_quotes(tmp_path):
    from fractions import Fraction

    from grog.v2.cycle_history import read_history

    rows = []
    # The per-entry ceiling is 250 USD. Increasing the round-trip charge
    # from 4 to 150 USD per step leaves room for one step, not two.
    for fee, quantity in ((400, 2), (15000, 1)):
        args = args_for(tmp_path / str(fee), closeout=True, round_trip_fee=fee)
        manifest, = (a.manifest for a in args["registry"].view(args["expected_tip"]).attempts)
        receipt = run_trial(**args)
        assert receipt.outcome is Outcome.COMPLETE
        assert read_receipt(args["registry"], args["attempt"], expected_tip=receipt.tip,
                            artifacts=args["artifacts"]) == receipt
        body = json.loads((args["artifacts"] / receipt.artifact).read_bytes())
        history = read_history(args["gate"], expected_tip=body["archive"])
        cycle, = history.cycles
        assert cycle.closed.request.quantity == cycle.closed.proof.filled == quantity
        assert cycle.closed.proof.position == 0
        assert body["execution"]["full"] == body["execution"]["closed"] == 1
        assert not body["qualified"] and not body["halted"]
        gross = Fraction(quantity, 10)
        charges = Fraction(fee * quantity, 100)
        economics = body["economics"]
        assert Fraction(economics["gross"]) == gross
        assert Fraction(economics["fees"]) == charges
        assert Fraction(economics["net"]) == gross - charges
        assert history.cash == Fraction(body["cash"]) == 100000 + gross - charges
        assert body["cost_explanation"]["reconciliation_residual"] == "0"
        rows.append((manifest, body, cycle.closed))
    base, expensive = rows
    assert base[0].input_digest == expensive[0].input_digest
    assert base[0].profile != expensive[0].profile
    pins = [dict(row[0].pins) for row in rows]
    assert {k for k in pins[0] if pins[0][k] != pins[1][k]} == {"policy", "costs"}
    assert base[1]["decisions"] == expensive[1]["decisions"]
    assert base[2].request.intent == expensive[2].request.intent
    assert base[2].snapshot.equity == expensive[2].snapshot.equity == 10000000
    assert base[1]["cash"] != expensive[1]["cash"]


@pytest.mark.parametrize(("exit_bid", "expected_net"), [(112, "-39/5"), (160, "9/5")])
def test_native_winning_and_losing_statement_against_independent_oracle(
        tmp_path, exit_bid, expected_net):
    from fractions import Fraction as F

    from grog.v2.accounting import Kind
    from grog.v2.cycle_history import read_history
    from grog.v2.economic_statement import RULE, Charge, FeeRule, Fill, Terms, statement_report

    args = args_for(tmp_path, closeout=True, closeout_bid=exit_bid)
    receipt = run_trial(**args)
    assert receipt.outcome is Outcome.COMPLETE
    assert read_receipt(args["registry"], args["attempt"], expected_tip=receipt.tip,
                        artifacts=args["artifacts"]) == receipt
    body = json.loads((args["artifacts"] / receipt.artifact).read_bytes())
    history = read_history(args["gate"], expected_tip=body["archive"])
    cycle, = history.cycles
    # Check the two executable sides against the fixture, not the reported P&L.
    entry, exit_ = cycle.closed.facts
    assert entry.kind is exit_.kind is Kind.FILL
    assert (entry.steps, entry.ticks, exit_.steps, exit_.ticks) == (2, 111, -2, exit_bid)
    assert F(entry.fee) == F(exit_.fee) == 4
    assert entry.at < exit_.at
    terms = Terms("USD", "USD", "USD", "USD", "USD", "USD",
                  F(1, 10), F(1, 100), RULE, "half-away")
    fee = FeeRule(2, 0, F(1, 100))
    events = (Fill("entry", entry.at, "open", "OPEN", 2, 111),
              Charge("entry-fee", entry.at, "open", fee),
              Fill("exit", exit_.at, "close", "CLOSE", 2, exit_bid),
              Charge("exit-fee", exit_.at, "close", fee))
    oracle = statement_report(terms, opening_cash=100000, side="BUY",
                              events=events, as_of=exit_.at)
    economics = body["economics"]
    assert oracle["status"] == "illustrated" and oracle["position"] == 0
    for key in ("gross", "fees", "net"):
        assert F(oracle[key]) == F(economics[key])
    assert F(oracle["net"]) == F(expected_net)
    assert F(oracle["cash"]) == F(body["cash"]) == history.cash == F(body["marks"]["last"])
    assert body["execution"]["closed"] == body["execution"]["full"] == 1
    assert not oracle["qualified"] and not body["qualified"]
