"""Small deterministic H1 development roster. No sealed data or venue access."""

import json
from dataclasses import replace
from hashlib import sha256

import pytest
from test_trial_entry import F, H
from test_trial_run import args_for

from grog.v2 import research as r
from grog.v2.evaluation import Stress
from grog.v2.ledger import create_empty
from grog.v2.risk import Gate
from grog.v2.strategy import CHANNELS, Rule, SessionWindow, Strategy
from grog.v2.trial_entry import simulator_pin
from grog.v2.trial_run import run_trial
from grog.v2.trial_study import run_study


def roster(root, *, full=False, omit=0, duplicate=False, folds=1):
    calendar = tuple(SessionWindow(start, start + 101 * H, start + 100 * H + 10)
                     for start in range(0, 204 * folds * H, 102 * H))
    strategies = [Strategy(Rule.FLAT), Strategy(Rule.S2)]
    if full:
        strategies = [Strategy(Rule.S2, c, a) for c in CHANNELS for a in (3, 4, 5)]
        strategies.extend(Strategy(rule) for rule in (Rule.EMA, Rule.MOMENTUM, Rule.FLAT))
    strategies = {s.key: s for s in strategies}
    manifests, parts, by_phase, profiles = [], [], {}, {}
    for ordinal, session in enumerate(calendar):
        fold = ordinal // 2
        phase = r.Phase.FORWARD if ordinal % 2 else r.Phase.TRAIN
        args = args_for(root / f"{fold}-{phase.value}", origin=session.start, phase=phase,
                        calendar=calendar, closeout=True)
        seed = args.pop("registry")
        base = seed.view(args.pop("expected_tip")).attempts[0].manifest
        args.pop("attempt")
        parts.append(seed.plan.partition(phase, 0))
        by_phase[fold, phase] = args
        for stress in (tuple(Stress) if full else (Stress.BASE,)):
            friction = replace(F, case=stress)
            for key in strategies:
                pins = dict(base.pins)
                pins.update(strategy=key, simulator=simulator_pin(friction, False, checked=True))
                m = replace(base, fold=fold, attempt=f"cell-{len(manifests)}",
                            pins=tuple(pins.items()))
                profiles[m.profile] = friction
                manifests.append(m)
    pairs = tuple(r.Fold(parts[i], parts[i + 1]) for i in range(0, len(parts), 2))
    plan = replace(seed.plan, folds=pairs, trials=tuple(sorted(strategies)),
                   profiles=tuple(sorted(profiles)))
    active = r.Registry.create(root / "study.grogresearch", plan)
    tip = plan.key
    if duplicate:
        manifests[-1] = replace(manifests[0], attempt="duplicate")
    for m in manifests[:len(manifests) - omit]:
        tip = active.begin(replace(m, plan=plan.key), expected_tip=tip)
    folder = root / "results"
    folder.mkdir()

    def execute(registry, m, before):
        args = by_phase[m.fold, m.phase].copy()
        policy = args["gate"].policy
        ledger = root / f"{m.attempt}.grogledger"
        create_empty(ledger, policy.book)
        args.update(artifacts=folder, strategy=strategies[dict(m.pins)["strategy"]],
                    friction=profiles[m.profile], ledger=ledger,
                    gate=Gate.create(root / f"{m.attempt}.grogrisk", policy))
        return run_trial(registry, m.key, expected_tip=before, **args).tip

    return active, tip, execute, dict(artifacts=folder, inventory=root / "study.jsonl")


@pytest.mark.parametrize("changes", [{"omit": 1}, {"duplicate": True}])
def test_preflight_before_any_execution(tmp_path, changes):
    active, tip, _, options = roster(tmp_path, **changes)
    with pytest.raises(ValueError, match="incomplete study roster|duplicate study cell"):
        run_study(active, tip, lambda *_: pytest.fail("executed"), **options)
    assert not options["inventory"].exists()


def test_resume_verified_prefix(tmp_path):
    active, tip, execute, options = roster(tmp_path)
    calls = []

    def pause(registry, m, before):
        if calls:
            raise InterruptedError
        calls.append(execute(registry, m, before))
        return calls[-1]

    with pytest.raises(InterruptedError):
        run_study(active, tip, pause, **options)
    assert not options["inventory"].exists()
    tip, report = run_study(active, calls[0], execute, **options)
    assert report.complete == report.cells == 4
    assert report.failed == report.active == report.missing == 0
    assert len(active.view(tip).attempts) == 4
    artifact = next(options["artifacts"].iterdir())
    artifact.write_bytes(b"{}")
    options["inventory"] = tmp_path / "another.jsonl"
    with pytest.raises(ValueError, match="artifact mismatch"):
        run_study(active, tip, execute, **options)


def test_synthetic_h1_matrix(tmp_path):
    active, tip, execute, options = roster(tmp_path, full=True)
    tip, report = run_study(active, tip, execute, **options)
    assert report.cells == report.attempts == 72
    assert report.missing == report.active == report.aborted == report.repeated_cells == 0
    rows = [json.loads(line) for line in options["inventory"].read_text().splitlines()]
    assert rows[0]["tip"] == tip
    assert len(rows) == 73
    assert report.complete == 60 and report.failed == 12
    narrow = {Strategy(Rule.S2, channel, 3).key for channel in CHANNELS}
    for row in rows[1:]:
        result = row["attempts"][0]["result"]
        assert result["verified"]
        if row["strategy"] in narrow and result["stress"] != "BASE":
            assert result["state"] == "FAILED" and result["verdict"] == "REJECT"
            assert result["error_digest"] == sha256(b"profile stop").hexdigest()
            assert result["halted"] and "economics" not in result
        else:
            assert result["state"] == "COMPLETE" and result["verdict"] == "INSUFFICIENT"
        if row["strategy"] == Strategy(Rule.FLAT).key:
            assert "economics" not in result


def test_full_h1_matrix_is_blocked_before_any_claim(tmp_path):
    active, tip, _, options = roster(tmp_path, full=True, folds=8, omit=576)
    assert len(active.plan.folds) * 2 * len(active.plan.trials) * len(active.plan.profiles) == 576
    with pytest.raises(ValueError, match="explicit capacity stop"):
        run_study(active, tip, lambda *_: pytest.fail("executed"), **options)
    assert active.view(tip).attempts == ()
    assert not options["inventory"].exists() and not list(options["artifacts"].iterdir())
    assert not list(tmp_path.glob(".*.claim"))
