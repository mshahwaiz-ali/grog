"""Actual checked H1 stress comparisons on identical synthetic input bytes."""

from dataclasses import replace
from fractions import Fraction

import pytest
from test_trial_entry import H
from test_trial_run import args_for

from grog.v2 import research as r
from grog.v2.depth_evidence import depth_report
from grog.v2.evaluation import Stress
from grog.v2.ledger import create_empty
from grog.v2.risk import Gate
from grog.v2.strategy import SessionWindow
from grog.v2.stress_pairs import StressDesign, matched_stress_report
from grog.v2.trial_entry import simulator_pin
from grog.v2.trial_run import run_trial
from grog.v2.trial_study import run_study


@pytest.mark.parametrize("combined", [False, True])
def test_registered_latency_pair_keeps_winning_and_losing_misses(tmp_path, combined):
    calendar = tuple(SessionWindow(start, start + 101 * H, start + 100 * H + 10)
                     for start in (0, 102 * H))
    parts, manifests, fixtures, frictions = [], [], {}, {}
    design = None
    for phase, session, close in zip(r.Phase, calendar, (200, 112), strict=True):
        args = args_for(tmp_path / phase.value, origin=session.start, phase=phase,
                        calendar=calendar, closeout=True, closeout_bid=close)
        seed = args.pop("registry")
        manifest = seed.view(args.pop("expected_tip")).attempts[0].manifest
        args.pop("attempt")
        parts.append(seed.plan.partition(phase, 0))
        fixtures[phase] = args
        base = args["friction"]
        delayed = replace(base, latency_ms=5)
        if combined:
            delayed = replace(delayed, case=Stress.ADVERSE, depth_den=2)
        pins = tuple((k, simulator_pin(delayed, args["short_allowed"], checked=True)
                      if k == "simulator" else v) for k, v in manifest.pins)
        shocked = replace(manifest, pins=pins)
        current = StressDesign(seed.plan.protocol, manifest.profile, shocked.profile, base, delayed)
        assert design is None or design == current
        design = current
        for role, entry, friction in (("base", manifest, base), ("delay", shocked, delayed)):
            manifests.append(replace(entry, attempt=f"{phase.value}-{role}"))
            frictions[entry.profile] = friction
    plan = replace(seed.plan, protocol=design.key, folds=(r.Fold(*parts),),
                   profiles=tuple(sorted(frictions)))
    active = r.Registry.create(tmp_path / "matched.grogresearch", plan)
    tip = plan.key
    for manifest in manifests:
        tip = active.begin(replace(manifest, plan=plan.key), expected_tip=tip)
    folder = tmp_path / "results"
    folder.mkdir()
    with pytest.raises(ValueError, match="unfinished stress matrix"):
        matched_stress_report(active, tip, artifacts=folder, design=design)

    executed = {}

    def execute(registry, manifest, before):
        args = fixtures[manifest.phase].copy()
        policy = args["gate"].policy
        ledger = tmp_path / f"{manifest.attempt}.grogledger"
        create_empty(ledger, policy.book)
        args.update(artifacts=folder, ledger=ledger, friction=frictions[manifest.profile],
                    gate=Gate.create(tmp_path / f"{manifest.attempt}.grogrisk", policy))
        executed[manifest.key] = args
        return run_trial(registry, manifest.key, expected_tip=before, **args).tip

    tip, inventory = run_study(active, tip, execute, artifacts=folder,
                               inventory=tmp_path / "inventory.jsonl")
    assert inventory.complete == 4 and inventory.failed == 0
    report = matched_stress_report(active, tip, artifacts=folder, design=design)
    axes = ["spread", "latency", "depth"] if combined else ["latency"]
    assert report["dimensions"] == axes and report["ranking"] is None
    assert not report["qualified"] and not report["continuity_verified"]
    assert [pair["phase"] for pair in report["pairs"]] == list(r.Phase)
    for pair in report["pairs"]:
        assert pair["status"] == "compared" and pair["reference"]["filled_steps"] == 2
        assert pair["stressed"]["submitted"] == 1 and pair["stressed"]["filled_steps"] == 0
        assert pair["stressed"]["missed_steps"] == (1 if combined else 2)
        assert pair["stressed"]["net"] == "0"
        assert pair["opportunity_net"] is None and not pair["opportunity_in_cash"]
    if combined:
        for record in active.view(tip).attempts:
            key = record.manifest.key
            args = executed[key]
            found = depth_report(active, key, expected_tip=tip, artifacts=folder,
                                 gate=args["gate"], root=args["root"], max_bytes=args["max_bytes"],
                                 source=args["source"], sessions=args["sessions"])
            assert found["coverage"] == "matched marked observations"
            cycle, = found["observations"]["cycles"]
            pending = cycle["pending_side"]
            assert pending["observations"] > 0 and pending["min_raw_steps"] == 2
            assert pending["min_modeled_steps"] == (
                1 if record.manifest.profile == design.stressed_profile else 2)
    assert Fraction(report["pairs"][0]["reference_minus_stressed"]) > 0
    assert Fraction(report["pairs"][1]["reference_minus_stressed"]) == Fraction(-39, 5)
    with pytest.raises(ValueError, match="uncommitted stress design"):
        matched_stress_report(active, tip, artifacts=folder,
                              design=replace(design, stressed=replace(delayed, latency_ms=6)))
    (folder / report["pairs"][0]["stressed_artifact"]).write_bytes(b"changed")
    with pytest.raises(ValueError, match="artifact mismatch"):
        matched_stress_report(active, tip, artifacts=folder, design=design)
