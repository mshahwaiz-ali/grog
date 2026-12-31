"""Independent synthetic experiment registry and partition boundary checks."""

import json
import sqlite3
from dataclasses import FrozenInstanceError, asdict, replace
from hashlib import sha256

import pytest

from grog.v2 import research as r
from grog.v2.strategy import Rule, Strategy

TRAIN = b"synthetic train\n"
FORWARD = b"synthetic forward\n"
HOLDOUT = b"sealed fixture\n"


def digest(data):
    return sha256(data).hexdigest()


TRIAL = Strategy(Rule.S2).key
FLAT = Strategy(Rule.FLAT).key
PINS = tuple((name, TRIAL if name == "strategy" else "a" * 64) for name in r.PIN_NAMES)
DUMMY = r.Manifest("c" * 64, "first", r.Phase.TRAIN, 0, digest(TRAIN),
                   r.Evidence.SYNTHETIC, "d" * 40, PINS, 4201)
FOLD = r.Fold(r.Partition(r.Window(0, 100), digest(TRAIN)),
              r.Partition(r.Window(110, 200), digest(FORWARD)))
SEALED = r.Partition(r.Window(210, 300), digest(HOLDOUT))
PLAN = r.Plan("b" * 64, "e" * 64, "a" * 64, 10, (FOLD,), SEALED,
              tuple(sorted((TRIAL, FLAT))), (DUMMY.profile,), TRIAL)
BASE = replace(DUMMY, plan=PLAN.key)


@pytest.fixture
def registry(tmp_path):
    return r.Registry.create(tmp_path / "registry.grogresearch", PLAN)


def test_development_cells_are_ordered_and_exclude_holdout():
    cells = r.development_cells(PLAN)
    assert [(fold, phase) for fold, phase, _ in cells] == [(0, r.Phase.TRAIN), (0, r.Phase.FORWARD)]
    assert all(partition.digest != PLAN.holdout.digest for _, _, partition in cells)
    assert cells[0][2].window.start < cells[1][2].window.start
    seen = []
    result = r.walk_forward(PLAN, lambda fold, phase, partition: seen.append(
        (fold, phase, partition.digest)) or "recorded")
    assert seen == [(fold, phase, partition.digest) for fold, phase, partition in cells]
    assert [item[2] for item in result] == ["recorded", "recorded"]
    with pytest.raises(ValueError, match="cell executor"):
        r.walk_forward(PLAN, None)


@pytest.mark.parametrize("incomplete", [False, True])
def test_registered_walk_keeps_a_failed_forward_cell(tmp_path, incomplete):
    from grog.v2.trial_run import _publish

    registry = r.Registry.create(tmp_path / "registry.grogresearch", PLAN)
    folder = tmp_path / "artifacts"
    folder.mkdir()
    tip = PLAN.key
    for phase, partition in ((r.Phase.TRAIN, FOLD.train), (r.Phase.FORWARD, FOLD.forward)):
        manifest = replace(DUMMY, plan=PLAN.key, attempt=phase.value, phase=phase,
                           input_digest=partition.digest)
        tip = registry.begin(manifest, expected_tip=tip)

    def finish(active, attempt, expected):
        outcome = r.Outcome.FAILED if attempt.phase is r.Phase.FORWARD else r.Outcome.COMPLETE
        claim = active.path.with_name(f".{active.path.name}.{attempt.key}.claim")
        claim_hash = _publish(claim.parent, dict(
            schema="trial-claim-v1", attempt=attempt.key, plan=active.plan.key, before=expected,
            policy=dict(attempt.pins)["policy"], fixtures=digest(b"fixture")), name=claim.name)
        failed = outcome is r.Outcome.FAILED
        reason = "FORWARD" if failed else "no signal"
        part = active.plan.partition(attempt.phase, attempt.fold)
        body = dict(schema="checked-h1-result-v1", attempt=attempt.key, qualified=False,
                    outcome=outcome.value, reason=reason, evidence="SYNTHETIC",
                    registry=expected, claim=claim_hash, policy=dict(attempt.pins)["policy"],
                    phase=attempt.phase, fold=attempt.fold, window=asdict(part.window),
                    input_digest=part.digest, profile=attempt.profile, strategy=TRIAL,
                    stress="BASE", trips=[], halted=failed, verdict="REJECT" if failed
                    else "INSUFFICIENT", criterion=reason if failed else "synthetic evidence only")
        if incomplete:
            del body["window"]
        artifact = _publish(folder, body)
        return active.finish(attempt.key, outcome, artifact, reason, expected_tip=expected)

    if incomplete:
        with pytest.raises(ValueError, match="terminal provenance"):
            r.run_registered_walk(registry, tip, finish, artifacts=folder)
        return
    tip, results = r.run_registered_walk(registry, tip, finish, artifacts=folder)
    assert [item[2] for item in results] == [r.Outcome.COMPLETE, r.Outcome.FAILED]
    assert registry.view(tip).attempts[1].reason == "FORWARD"
    with pytest.raises(ValueError, match="registered cell"):
        r.run_registered_walk(registry, tip, finish, artifacts=folder)


def test_nested_provenance_rejects_a_boolean_count_and_a_short_mark():
    from grog.v2.trial_run import _validate_terminal

    part = PLAN.partition(r.Phase.TRAIN, 0)
    body = dict(
        schema="checked-h1-result-v1", attempt=BASE.key, qualified=False,
        outcome=r.Outcome.COMPLETE, reason="no signal", evidence="SYNTHETIC",
        phase=BASE.phase, fold=0, window=asdict(part.window), input_digest=part.digest,
        profile=BASE.profile, strategy=TRIAL, stress="BASE", policy=dict(BASE.pins)["policy"],
        trips=[], halted=False, verdict="INSUFFICIENT", criterion="synthetic evidence only",
        decisions={"no-signal": 1})
    _validate_terminal(body, BASE, PLAN)
    body["decisions"] = {"no-signal": True}
    with pytest.raises(ValueError, match="decision provenance"):
        _validate_terminal(body, BASE, PLAN)
    body["decisions"] = {"no-signal": 1}
    body["marks"] = {"tip": "ab", "count": 0, "duration_ms": 0, "peak": "1", "last": "1",
                     "loss": "0", "fraction": "0"}
    with pytest.raises(ValueError, match="mark provenance"):
        _validate_terminal(body, BASE, PLAN)


def test_placeholder_hash_does_not_finish_a_walk(tmp_path):
    registry = r.Registry.create(tmp_path / "registry.grogresearch", PLAN)
    tip = PLAN.key
    for phase, partition in ((r.Phase.TRAIN, FOLD.train), (r.Phase.FORWARD, FOLD.forward)):
        manifest = replace(DUMMY, plan=PLAN.key, attempt=phase.value, phase=phase,
                           input_digest=partition.digest)
        tip = registry.begin(manifest, expected_tip=tip)

    def placeholder(active, attempt, expected):
        outcome = r.Outcome.COMPLETE
        return active.finish(attempt.key, outcome, "a" * 64, attempt.phase.value,
                             expected_tip=expected)

    with pytest.raises(ValueError, match="invalid trial artifact"):
        r.run_registered_walk(registry, tip, placeholder, artifacts=tmp_path)


def test_control_uses_a_different_strategy_and_stress():
    pins = tuple((name, FLAT if name == "strategy" else "b" * 64 if name == "simulator" else value)
                 for name, value in BASE.pins)
    control = replace(BASE, attempt="control", pins=pins)
    assert r.control_comparison(BASE, control) == (BASE.key, control.key)
    with pytest.raises(ValueError, match="control identity"):
        r.control_comparison(BASE, replace(BASE, attempt="same"))


def test_one_segment_keeps_its_historical_digest():
    one = digest(TRAIN)
    assert r.input_pin((one,)) == one
    combined = r.input_pin((one, digest(FORWARD)))
    assert combined not in (one, digest(FORWARD))
    assert r.input_pin((one, digest(FORWARD))) == combined
    with pytest.raises(ValueError, match="repeated segment"):
        r.input_pin((one, one))


def test_append_reopen_and_all_outcomes(registry):
    assert registry.view(PLAN.key).attempts == ()
    tip = registry.begin(BASE, expected_tip=PLAN.key)
    assert registry.view(tip).attempts == (r.Attempt(BASE),)
    reopened = r.Registry(registry.path, PLAN)
    first = reopened.finish(BASE.key, r.Outcome.FAILED, "1" * 64, "fixture mismatch",
                            expected_tip=tip)
    retry = replace(BASE, attempt="retry", parent=BASE.key)
    second = reopened.begin(retry, expected_tip=first)
    third = reopened.finish(retry.key, r.Outcome.ABORTED, "2" * 64, "manual stop",
                            expected_tip=second)
    final_run = replace(BASE, attempt="third", parent=retry.key)
    fourth = reopened.begin(final_run, expected_tip=third)
    final = reopened.finish(final_run.key, r.Outcome.COMPLETE, "3" * 64, "synthetic",
                            expected_tip=fourth)
    view = registry.view(final)
    assert [a.outcome for a in view.attempts] == list((r.Outcome.FAILED, r.Outcome.ABORTED,
                                                    r.Outcome.COMPLETE))
    # Independent chain oracle uses only SQLite and stdlib JSON/sha256.
    tip = PLAN.key
    with sqlite3.connect(registry.path) as db:
        for n, body, chain in db.execute("SELECT seq,body,chain FROM events ORDER BY seq"):
            assert body == json.dumps(json.loads(body), sort_keys=True, separators=(",", ":"))
            tip = digest(json.dumps([tip, n, body], separators=(",", ":")).encode())
            assert tip == chain
    assert tip == final
    with pytest.raises(FrozenInstanceError):
        BASE.seed = 9


@pytest.mark.parametrize("changes", [dict(embargo_ms=11),
                                     dict(holdout=r.Partition(r.Window(209, 300), "4" * 64)),
                                     dict(holdout=replace(SEALED, digest=digest(TRAIN))),
                                     dict(folds=(FOLD, FOLD)),
                                     dict(primary="5" * 64), dict(profiles=())])
def test_reject_invalid_plan(changes):
    with pytest.raises(ValueError):
        replace(PLAN, **changes)


def test_overlapping_rolling_train_allowed_nonoverlapping_forwards_required():
    second = r.Fold(r.Partition(r.Window(50, 200), "5" * 64),
                    r.Partition(r.Window(210, 300), "6" * 64))
    later = r.Partition(r.Window(310, 400), "7" * 64)
    assert len(replace(PLAN, folds=(FOLD, second), holdout=later).folds) == 2
    overlap = replace(second, forward=r.Partition(r.Window(190, 300), "6" * 64),
                      train=r.Partition(r.Window(50, 180), "5" * 64))
    with pytest.raises(ValueError):
        replace(PLAN, folds=(FOLD, overlap), holdout=later)


@pytest.mark.parametrize("changes", [dict(input_digest=digest(HOLDOUT)), dict(fold=1),
                                     dict(phase="HOLDOUT"), dict(phase=r.Phase.FORWARD),
                                     dict(code_tree="0" * 40), dict(plan="0" * 64),
                                     dict(pins=tuple((k, "0" * 64 if k == "strategy" else v)
                                                     for k, v in PINS))])
def test_reject_holdout_wrong_profile_and_unregistered_trial(registry, changes):
    with pytest.raises(ValueError):
        registry.begin(replace(BASE, **changes), expected_tip=PLAN.key)
    assert not registry.view(PLAN.key).attempts


def test_registered_control_and_forward(registry):
    pins = tuple((k, FLAT if k == "strategy" else v) for k, v in PINS)
    manifest = replace(BASE, phase=r.Phase.FORWARD, input_digest=digest(FORWARD), pins=pins)
    tip = registry.begin(manifest, expected_tip=PLAN.key)
    assert registry.view(tip).attempts[0].manifest == manifest


def test_reject_stale_tip_duplicate_orphan_and_second_finish(registry):
    with pytest.raises(ValueError):
        registry.begin(replace(BASE, parent="5" * 64), expected_tip=PLAN.key)
    tip = registry.begin(BASE, expected_tip=PLAN.key)
    with pytest.raises(ValueError):
        registry.begin(BASE, expected_tip=tip)
    with pytest.raises(ValueError):
        registry.begin(replace(BASE, seed=1), expected_tip=tip)
    with pytest.raises(ValueError):
        registry.begin(replace(BASE, attempt="new"), expected_tip=PLAN.key)
    after = registry.finish(BASE.key, r.Outcome.COMPLETE, "1" * 64, "done", expected_tip=tip)
    with pytest.raises(ValueError):
        registry.finish(BASE.key, r.Outcome.FAILED, "2" * 64, "changed", expected_tip=after)
    assert registry.view(after).attempts[0].outcome is r.Outcome.COMPLETE


def test_tamper_and_whole_database_rollback_detected(registry):
    initial = registry.path.read_bytes()
    tip = registry.begin(BASE, expected_tip=PLAN.key)
    with sqlite3.connect(registry.path) as db:
        db.execute("UPDATE events SET body='[]'")
    with pytest.raises(ValueError):
        registry.view(tip)
    registry.path.write_bytes(initial)
    with pytest.raises(ValueError, match="tip mismatch"):
        registry.view(tip)


def test_writer_lock_and_interrupted_insert_rollback(registry):
    with sqlite3.connect(registry.path) as db:
        db.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.OperationalError):
            registry.begin(BASE, expected_tip=PLAN.key)
        db.rollback()
    with pytest.raises(RuntimeError):
        with registry._db(write=True) as db:
            db.execute("INSERT INTO events VALUES(1,'[]','x')")
            raise RuntimeError("injected interruption")
    assert registry.view(PLAN.key).attempts == ()


def test_partition_open_after_logged_attempt_only(registry, tmp_path):
    root = tmp_path / "development"
    root.mkdir()
    (root / digest(TRAIN)).write_bytes(TRAIN)
    (root / digest(HOLDOUT)).write_bytes(HOLDOUT)  # Deliberately present, never selected.
    with pytest.raises(ValueError):
        with r.open_development(registry, BASE.key, expected_tip=PLAN.key,
                                root=root, max_bytes=100):
            pytest.fail("unregistered data access")
    tip = registry.begin(BASE, expected_tip=PLAN.key)
    with r.open_development(registry, BASE.key, expected_tip=tip,
                            root=root, max_bytes=100) as data:
        assert data.read() == TRAIN and not data.writable()
    final = registry.finish(BASE.key, r.Outcome.COMPLETE, "1" * 64, "done", expected_tip=tip)
    with pytest.raises(ValueError):
        with r.open_development(registry, BASE.key, expected_tip=final,
                                root=root, max_bytes=100):
            pytest.fail("terminal data access")


@pytest.mark.parametrize("mode", ["corrupt", "oversize", "symlink", "hardlink", "fifo"])
def test_data_boundary_rejects_before_yield(registry, tmp_path, mode):
    import os

    root = tmp_path / "development"
    root.mkdir()
    data = root / digest(TRAIN)
    limit = 100
    if mode == "corrupt":
        data.write_bytes(HOLDOUT)
    elif mode == "oversize":
        data.write_bytes(TRAIN)
        limit = len(TRAIN) - 1
    elif mode == "hardlink":
        target = tmp_path / "other-partition"
        target.write_bytes(TRAIN)
        os.link(target, data)
    elif mode == "symlink":
        target = tmp_path / "sealed"
        target.write_bytes(TRAIN)
        data.symlink_to(target)
    else:
        os.mkfifo(data)
    tip = registry.begin(BASE, expected_tip=PLAN.key)
    with pytest.raises((ValueError, OSError)):
        with r.open_development(registry, BASE.key, expected_tip=tip,
                                root=root, max_bytes=limit):
            pytest.fail("invalid partition exposed")
    assert registry.view(tip).attempts[0].outcome is None


def test_half_open_observation_and_label_boundaries():
    window = r.Window(10, 20)
    window.check_observation(10, 19)
    window.check_label(10, 19)
    for event, available in ((9, 10), (10, 20), (15, 14), (20, 20)):
        with pytest.raises(ValueError):
            window.check_observation(event, available)
        with pytest.raises(ValueError):
            window.check_label(event, available)


def test_seed_is_frozen_with_execution_profile(registry):
    changed = replace(BASE, attempt="different-seed", seed=4202)
    assert changed.profile != BASE.profile
    with pytest.raises(ValueError):
        registry.begin(changed, expected_tip=PLAN.key)
    assert registry.view(PLAN.key).attempts == ()


def test_registered_walk_refuses_unqualified_scale_before_executor(tmp_path):
    folds = tuple(
        r.Fold(r.Partition(r.Window(i * 210, i * 210 + 100), digest(f"train-{i}".encode())),
               r.Partition(r.Window(i * 210 + 110, i * 210 + 200),
                           digest(f"forward-{i}".encode())))
        for i in range(37)
    )
    plan = replace(PLAN, folds=folds,
                   holdout=r.Partition(r.Window(37 * 210, 37 * 210 + 100), digest(HOLDOUT)))
    registry = r.Registry.create(tmp_path / "large.grogresearch", plan)
    with pytest.raises(ValueError, match="explicit capacity stop"):
        r.run_registered_walk(registry, plan.key, lambda *_: pytest.fail("executed"))
    assert registry.view(plan.key).attempts == ()
