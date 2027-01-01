"""Actual reference and missed-entry terminals from precommitted synthetic matrices."""

from dataclasses import replace
from fractions import Fraction as F

import pytest
import test_trial_entry as entry_fixture
from test_trial_entry import H
from test_trial_run import args_for

from grog.v2 import research as r
from grog.v2.continuous_performance import WindowEvidence
from grog.v2.evaluation import Stress
from grog.v2.ledger import create_empty
from grog.v2.missed_opportunity import OpportunityDesign, missed_opportunity_report
from grog.v2.risk import Gate
from grog.v2.strategy import SessionWindow
from grog.v2.stress_pairs import StressDesign
from grog.v2.trial_entry import simulator_pin
from grog.v2.trial_run import run_trial
from grog.v2.trial_study import run_study


def _matrix_fixture(tmp_path, *, combined=False, multi_cycle=False, repeated=False,
                    repeated_miss=False):
    if repeated:
        cutoff = 101 * H + 5 if repeated_miss else 102 * H - 100
        calendar = tuple(SessionWindow(start, start + 102 * H, start + cutoff)
                         for start in (0, 103 * H))
    else:
        calendar = tuple(SessionWindow(start, start + 101 * H, start + 100 * H + 10)
                         for start in (0, 102 * H))
    parts, manifests, fixtures, frictions = [], [], {}, {}
    stress = None
    for phase, session, close in zip(r.Phase, calendar, (200, 112), strict=True):
        args = args_for(tmp_path / phase.value, origin=session.start, phase=phase,
                        calendar=calendar, closeout=not repeated, closeout_bid=close,
                        repeated=repeated, second_flat=repeated,
                        second_tick_ms=3 if repeated_miss else 4)
        seed = args.pop("registry")
        manifest = seed.view(args.pop("expected_tip")).attempts[0].manifest
        args.pop("attempt")
        parts.append(seed.plan.partition(phase, 0))
        fixtures[phase] = args
        base = args["friction"]
        if repeated_miss:
            delayed = replace(base, latency_ms=2)
        elif repeated:
            delayed = replace(base, case=Stress.ADVERSE)
        else:
            delayed = replace(base, latency_ms=5)
        if combined:
            delayed = replace(delayed, case=Stress.ADVERSE, depth_den=2)
        pins = tuple((k, simulator_pin(delayed, args["short_allowed"], checked=True)
                      if k == "simulator" else v) for k, v in manifest.pins)
        shocked = replace(manifest, pins=pins)
        current = StressDesign(seed.plan.protocol, manifest.profile, shocked.profile, base, delayed)
        assert stress is None or stress == current
        stress = current
        for role, entry, friction in (("base", manifest, base), ("delay", shocked, delayed)):
            manifests.append(replace(entry, attempt=f"{phase.value}-{role}"))
            frictions[entry.profile] = friction
    design = OpportunityDesign(stress, multi_cycle=multi_cycle)
    plan = replace(seed.plan, protocol=design.key, folds=(r.Fold(*parts),),
                   profiles=tuple(sorted(frictions)))
    active = r.Registry.create(tmp_path / "matched.grogresearch", plan)
    tip = plan.key
    for manifest in manifests:
        tip = active.begin(replace(manifest, plan=plan.key), expected_tip=tip)
    folder = tmp_path / "results"
    folder.mkdir()
    with pytest.raises(ValueError, match="unfinished opportunity matrix"):
        missed_opportunity_report(active, tip, artifacts=folder, design=design, evidence={})
    executed = {}

    def execute(registry, manifest, before):
        args = fixtures[manifest.phase].copy()
        policy = args["gate"].policy
        ledger = tmp_path / f"{manifest.attempt}.grogledger"
        create_empty(ledger, policy.book)
        args.update(artifacts=folder, ledger=ledger, friction=frictions[manifest.profile],
                    gate=Gate.create(tmp_path / f"{manifest.attempt}.grogrisk", policy))
        executed[manifest.key] = args
        return run_trial(registry, manifest.key, expected_tip=before,
                         causal_rotations=repeated, **args).tip

    tip, inventory = run_study(active, tip, execute, artifacts=folder,
                               inventory=tmp_path / "inventory.jsonl")
    assert inventory.complete == 4 and inventory.failed == 0
    evidence = {key: WindowEvidence(active, key, tip, folder, args["gate"], args["source"],
                                    args["sessions"]) for key, args in executed.items()}
    return active, tip, folder, design, evidence


@pytest.mark.parametrize(("combined", "multi_cycle"), [
    (False, False), (True, False), (False, True),
])
def test_signed_reference_value_does_not_change_realized_cash(tmp_path, combined, multi_cycle):
    active, tip, folder, design, evidence = _matrix_fixture(
        tmp_path, combined=combined, multi_cycle=multi_cycle)
    stress = design.stress
    options = dict(artifacts=folder, design=design)
    report = missed_opportunity_report(active, tip, **options, evidence=evidence)
    assert report["schema"] == f"synthetic-missed-opportunity-v{2 if multi_cycle else 1}"
    assert report["verdict"] == "INSUFFICIENT" and report["ranking"] is None
    assert not report["qualified"] and not report["holdout_access_authorized"]
    assert not report["opportunity_in_cash"]
    missed = 1 if combined else 2
    assert [row["phase"] for row in report["pairs"]] == list(r.Phase)
    for row, gross in zip(report["pairs"], (F(89, 5), F(1, 5)), strict=True):
        assert row["status"] == "priced reference allocation" and row["reference_steps"] == 2
        assert row["stressed"]["requested_steps"] == row["stressed"]["missed_steps"] == missed
        assert row["stressed"]["filled_steps"] == 0 and row["stressed"]["net"] == "0"
        assert F(row["reference"]["net"]) == gross - 8
        assert F(row["opportunity_gross"]) == gross * missed / 2
        assert F(row["opportunity_fees"]) == 4 * missed
        assert F(row["opportunity_net"]) == (gross - 8) * missed / 2
        assert not row["opportunity_in_cash"] and not row["qualified"]
        if multi_cycle:
            entry, = row["cycles"]
            assert entry["same_opening"] and entry["opportunity_net"] == row["opportunity_net"]
            assert row["priced_steps"] == missed and row["unpriced_steps"] == 0
            assert row["unmatched_reference"] == []
    assert F(report["pairs"][0]["opportunity_net"]) > 0
    assert F(report["pairs"][1]["opportunity_net"]) < 0

    records = active.view(tip).attempts
    reference, = (row.manifest.key for row in records if row.manifest.phase is r.Phase.FORWARD
                  and row.manifest.profile == stress.reference_profile)
    missing, = (row.manifest.key for row in records if row.manifest.phase is r.Phase.FORWARD
                and row.manifest.profile == stress.stressed_profile)
    absent = {key: item for key, item in evidence.items() if key != missing}
    row = missed_opportunity_report(active, tip, **options, evidence=absent)["pairs"][-1]
    assert row["status"] == "insufficient" and row["opportunity_net"] is None
    assert row["reference"]["net"] == "-39/5" and row["stressed"]["net"] is None
    with pytest.raises(ValueError, match="reused opportunity store"):
        bad = evidence | {missing: replace(evidence[missing], gate=evidence[reference].gate)}
        missed_opportunity_report(active, tip, **options, evidence=bad)
    altered = replace(design, stress=replace(stress, stressed=replace(
        stress.stressed, latency_ms=6)))
    with pytest.raises(ValueError, match="uncommitted opportunity design"):
        missed_opportunity_report(active, tip, artifacts=folder, design=altered, evidence=evidence)


def test_native_repeated_paths_keep_actual_net_and_distinct_opening_accounts(tmp_path):
    active, tip, folder, design, evidence = _matrix_fixture(
        tmp_path, multi_cycle=True, repeated=True)
    options = dict(artifacts=folder, design=design, evidence=evidence)
    original = {key: item.gate.path.read_bytes() for key, item in evidence.items()}
    registry = active.path.read_bytes()
    report = missed_opportunity_report(active, tip, **options)
    assert report["schema"] == "synthetic-missed-opportunity-v2"
    assert report["verdict"] == "INSUFFICIENT" and not report["qualified"]
    for row in report["pairs"]:
        assert row["reference"]["net"] == "-98/5" and row["stressed"]["net"] == "-102/5"
        assert row["reference"]["submitted"] == row["stressed"]["submitted"] == 2
        assert row["status"] == "no miss" and row["opportunity_net"] == "0"
        assert row["priced_steps"] == row["unpriced_steps"] == 0
        assert row["unmatched_reference"] == []
        first, second = row["cycles"]
        assert first["matched_decision"] and first["same_opening"]
        assert second["matched_decision"] and not second["same_opening"]
        assert first["reference"]["created_at"] < second["reference"]["created_at"]
        assert all(c["stressed"]["filled_steps"] == 2 for c in row["cycles"])
    with pytest.raises(ValueError, match="uncommitted opportunity design"):
        missed_opportunity_report(active, tip, **(options | {
            "design": replace(design, multi_cycle=False)}))
    assert active.path.read_bytes() == registry
    assert all(item.gate.path.read_bytes() == original[key] for key, item in evidence.items())


def test_native_second_cycle_miss_with_matching_first_result(tmp_path, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(entry_fixture, "F", replace(entry_fixture.F, latency_ms=1))
        active, tip, folder, design, evidence = _matrix_fixture(
            tmp_path, multi_cycle=True, repeated=True, repeated_miss=True)
    report = missed_opportunity_report(active, tip, artifacts=folder,
                                       design=design, evidence=evidence)
    for row in report["pairs"]:
        assert row["reference"]["submitted"] == row["stressed"]["submitted"] == 2
        assert row["reference"]["net"] == "-98/5"
        assert row["stressed"]["net"] == "-51/5"
        first, second = row["cycles"]
        assert first["status"] == "no miss" and first["same_opening"]
        assert second["same_opening"] and second["status"] == "priced reference allocation"
        assert second["reference"]["filled_steps"] == second["stressed"]["missed_steps"] == 2
        assert second["stressed"]["filled_steps"] == 0
        assert row["opportunity_net"] == "-47/5" and row["priced_steps"] == 2
        assert row["unpriced_steps"] == 0 and not row["unmatched_reference"]
        assert not row["opportunity_in_cash"] and not row["qualified"]
