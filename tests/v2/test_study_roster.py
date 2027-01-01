"""The full draft roster is enumerated without starting any trial or opening a seal."""

from dataclasses import replace
from hashlib import sha256

import pytest
from test_s1_replay import source_for

from grog.v2 import research as r
from grog.v2.evaluation import Friction, Stress
from grog.v2.research_input import calendar_pin, scope_pin
from grog.v2.strategy import HOUR, Rule, SessionWindow, Strategy
from grog.v2.study_roster import (
    PartitionInput,
    RosterDesign,
    h1_strategies,
    logical_roster,
    roster_feasibility,
)
from grog.v2.trial_entry import simulator_pin


def _partition(start, end):
    return r.Partition(r.Window(start, end), sha256(f"{start}:{end}".encode()).hexdigest())


def _design(n=8, *, shift=0):
    folds = []
    for i in range(n):
        start = i * 610 * HOUR + shift
        folds.append(r.Fold(_partition(start, start + 300 * HOUR),
                            _partition(start + 301 * HOUR, start + 601 * HOUR)))
    seal = _partition(n * 610 * HOUR + shift, (n * 610 + 300) * HOUR + shift)
    primary = Strategy(Rule.S2).key
    plan = r.Plan("a" * 64, "b" * 64, "c" * 64, HOUR, tuple(folds), seal,
                  tuple(sorted(s.key for s in h1_strategies())), ("d" * 64,), primary)
    cases = (Friction(Stress.BASE, 2, 10, 0, 1, 1),
             Friction(Stress.ADVERSE, 3, 10, 0, 1, 1),
             Friction(Stress.SEVERE, 4, 10, 1, 1, 2))
    return RosterDesign(plan, cases, True, 1, event_bound=True)


def test_eight_fold_complete_logical_roster_and_distinct_s1_references():
    design = _design()
    report = logical_roster(design)
    assert report == logical_roster(design)
    assert (report["groups"], report["h1_cells"], report["s1_cells"]) == (48, 576, 48)
    assert (report["nominal_cells"], report["expanded_cells"]) == (624, 672)
    assert report["aligned_h1_companion_cells"] == 48
    all_rows = report["cells"] + report["aligned_h1_companions"]
    by_id = {row["cell"]: row for row in all_rows}
    assert len(by_id) == 672
    groups = {}
    for row in all_rows:
        groups.setdefault(row["group"], []).append(row)
        part = design.schedule.partition(r.Phase(row["phase"]), row["fold"])
        assert row["input_digest"] == part.digest != design.schedule.holdout.digest
        assert not row["registered"]
        assert row["unsupported"] is None
    for rows in groups.values():
        primary, = [row for row in rows if row["primary"]]
        s1, = [row for row in rows if row["model"] == "S1-common-scored"]
        companion = by_id[s1["reference"]]
        assert primary["strategy"] == companion["strategy"] == design.schedule.primary
        assert companion["model"] == "H1-common-scored" and companion is not primary
        assert not companion["primary"] and not s1["primary"]
        assert len(rows) == 14 and len({row["simulator"] for row in rows}) == 3
        assert set(row["strategy"] for row in rows if row["model"] == "H1") == set(
            design.schedule.trials)
        for row in rows:
            if row["reference"] is not None:
                ref = by_id[row["reference"]]
                assert ref["group"] == row["group"]
        case = next(f for f in design.frictions if f.case == primary["scenario"])
        assert primary["simulator"] == simulator_pin(case, True, checked=True, event_bound=True)
        assert s1["simulator"] == simulator_pin(case, True, checked=True, s1=True, repeat=True,
                                                event_bound=True, common_scored=True)
        assert companion["simulator"] == simulator_pin(case, True, checked=True,
                                                       event_bound=True, common_scored=True)
    assert report["capacity"] == dict(existing_cell_limit=r.MAX_UNQUALIFIED_STUDY_CELLS,
                                      nominal_within_limit=False, expanded_within_limit=False,
                                      chunking=False)
    with pytest.raises(ValueError, match="explicit capacity stop"):
        r.require_study_capacity(report["nominal_cells"])
    assert report["planning_only"] and not report["execution_authorized"]
    assert not report["qualified"] and not report["holdout_access_authorized"]
    assert report["ranking"] is None


def test_unaligned_windows_retain_but_mark_unsupported_comparison_cells():
    report = logical_roster(_design(1, shift=1))
    assert report["nominal_cells"] == 78 and report["expanded_cells"] == 84
    assert len(report["unsupported_cells"]) == 12
    rows = report["cells"] + report["aligned_h1_companions"]
    assert {row["cell"] for row in rows if row["unsupported"]} == set(report["unsupported_cells"])
    assert all(row["model"] != "H1" for row in rows if row["unsupported"])
    assert not report["execution_authorized"]


def test_configuration_changes_rekey_entire_roster():
    design = _design(1)
    original = logical_roster(design)
    changed = logical_roster(replace(design, s1_delay_ms=2))
    assert original["design"] != changed["design"]
    assert {row["cell"] for row in original["cells"]}.isdisjoint(
        row["cell"] for row in changed["cells"])


def test_roster_refuses_missing_controls_wrong_primary_and_invalid_assumptions():
    design = _design(1)
    plan = design.schedule
    flat = Strategy(Rule.FLAT).key
    with pytest.raises(ValueError, match="G01 logical H1 roster"):
        replace(design, schedule=replace(plan, trials=tuple(s for s in plan.trials if s != flat)))
    with pytest.raises(ValueError, match="G01 logical H1 roster"):
        replace(design, schedule=replace(plan, primary=flat))
    with pytest.raises(ValueError, match="G01 scenario roster"):
        replace(design, frictions=tuple(reversed(design.frictions)))
    with pytest.raises(ValueError, match="nonadverse stress change"):
        replace(design, frictions=(design.frictions[0], replace(design.frictions[1], latency_ms=1),
                                   design.frictions[2]))
    with pytest.raises(ValueError, match="G01 execution assumptions"):
        replace(design, short_allowed=1)
    with pytest.raises(ValueError, match="G01 logical H1 roster"):
        _design(9)


def _bound_roster(*, unaligned=False):
    design = _design(1)
    sessions = (SessionWindow(int(unaligned), 300 * HOUR, 299 * HOUR),
                SessionWindow(301 * HOUR, 601 * HOUR, 600 * HOUR))
    source = source_for(sessions)
    plan = replace(design.schedule, scope=scope_pin(source),
                   calendar=calendar_pin(source, sessions))
    design = replace(design, schedule=plan, event_bound=False)
    inputs = {
        (fold, phase.value): PartitionInput(replace(source, input_sha256=part.digest), sessions)
        for fold, phase, part in r.development_cells(plan)
    }
    report = logical_roster(design)
    budget = dict(attempts=1, cycles=8, bars=300, archive_bytes=10000,
                  terminal_bytes=10000, claim_bytes=1000)
    allocations = {c["cell"]: dict(budget)
                   for c in report["cells"] + report["aligned_h1_companions"]}
    return design, inputs, allocations


def test_roster_preflight_does_not_shard_or_drop_missing_cells():
    design = _design()
    found = roster_feasibility(design, inputs={}, allocations={})
    assert found["status"] == "blocked"
    assert len(found["cells"]) == found["expanded_cells"] == 672
    assert found["existing_cell_limit"] == 72 and found["minimum_cell_shortfall"] == 600
    assert found["supplied_allocations"] == 0
    assert found["blockers"] == [
        "explicit study capacity stop", "unresolved or over-budget cells",
    ]
    assert all(row["reasons"] == ["missing partition metadata", "missing cell allocation"]
               and row["scheduled_bars"] is None for row in found["cells"])
    assert not any(found[k] for k in ("chunking", "measured_resources", "bytes_verified",
                                      "execution_authorized", "qualified",
                                      "holdout_access_authorized"))


def test_valid_partition_metadata_and_budgets_still_cannot_admit_one_complete_fold():
    design, inputs, allocations = _bound_roster()
    found = roster_feasibility(design, inputs=inputs, allocations=allocations)
    assert found == roster_feasibility(design, inputs=inputs, allocations=allocations)
    assert found["minimum_cell_shortfall"] == 12 and found["supplied_allocations"] == 84
    assert found["status"] == "blocked"
    assert found["blockers"] == ["explicit study capacity stop"]
    assert all(row["status"] == "declared within limits" and not row["reasons"]
               and row["scheduled_bars"] == 300 for row in found["cells"])
    assert found["allocated_totals"] == dict(
        attempts=84, cycles=672, bars=25200, archive_bytes=840000,
        terminal_bytes=840000, claim_bytes=84000)
    assert not found["execution_authorized"] and not found["bytes_verified"]
    assert not found["measured_resources"]


def test_underallocated_bars_and_over_limit_cycles_remain_visible():
    design, inputs, allocations = _bound_roster()
    first, second, third, *_ = allocations
    allocations[first]["bars"] = 299
    allocations[second]["cycles"] = 129
    del allocations[third]
    found = roster_feasibility(design, inputs=inputs, allocations=allocations)
    rows = {row["cell"]: row for row in found["cells"]}
    assert rows[first]["reasons"] == ["scheduled bars exceed cell allocation"]
    assert rows[second]["reasons"] == ["explicit capacity stop"]
    assert rows[second]["exceeded"] == ["cycles"]
    assert rows[third]["reasons"] == ["missing cell allocation"]
    assert len(rows) == 84 and found["supplied_allocations"] == 83


def test_actual_session_alignment_blocks_both_comparison_roles_only():
    design, inputs, allocations = _bound_roster(unaligned=True)
    found = roster_feasibility(design, inputs=inputs, allocations=allocations)
    blocked = [row for row in found["cells"] if row["status"] == "blocked"]
    assert len(blocked) == 6
    assert all(row["phase"] == "TRAIN" and row["model"] != "H1"
               and row["scheduled_bars"] == 299
               and row["reasons"] == ["S1 requires aligned sessions"] for row in blocked)
    assert all(row["status"] == "declared within limits" for row in found["cells"]
               if row["model"] == "H1")


def test_roster_rejects_substituted_metadata_sealed_segment_and_unknown_slots():
    design, inputs, allocations = _bound_roster()
    key = (0, "TRAIN")
    item = inputs[key]
    with pytest.raises(ValueError, match="roster partition binding"):
        roster_feasibility(design, inputs=inputs | {key: replace(
            item, source=replace(item.source, input_sha256="f" * 64))}, allocations=allocations)
    sealed = replace(item.source, input_sha256=design.schedule.holdout.digest)
    with pytest.raises(ValueError, match="holdout segment"):
        roster_feasibility(design, inputs=inputs | {key: replace(
            item, segments=(item.source, sealed))}, allocations=allocations)
    with pytest.raises(ValueError, match="unexpected roster partition"):
        roster_feasibility(design, inputs=inputs | {(0, "HOLDOUT"): item}, allocations={})
    with pytest.raises(ValueError, match="unexpected roster allocation"):
        roster_feasibility(design, inputs=inputs, allocations=allocations | {"0" * 64: {}})
    first = next(iter(allocations))
    allocations[first]["bars"] = True
    with pytest.raises(ValueError, match="invalid roster allocation"):
        roster_feasibility(design, inputs=inputs, allocations=allocations)


def test_synthetic_freeze_record_retains_all_cells_and_explicit_blockers(tmp_path):
    import json

    from grog.domain.ids import canonical_json
    from grog.v2.domain import _digest
    from grog.v2.study_roster import synthetic_freeze_record

    design = _design()
    record = synthetic_freeze_record(design, inputs={}, allocations={})
    body = {k: v for k, v in record.items() if k != "digest"}
    assert record["digest"] == _digest(body)
    assert record == synthetic_freeze_record(design, inputs={}, allocations={})
    roster, feasibility = record["roster"], record["feasibility"]
    cells = roster["cells"] + roster["aligned_h1_companions"]
    assert len(cells) == len(feasibility["cells"]) == 672
    assert [r["cell"] for r in cells] == [r["cell"] for r in feasibility["cells"]]
    assert all(r["input_digest"] != design.schedule.holdout.digest for r in cells)
    assert all(not r["registered"] for r in cells)
    assert feasibility["minimum_cell_shortfall"] == 600
    assert feasibility["existing_cell_limit"] == 72
    assert feasibility["status"] == "blocked"
    with pytest.raises(ValueError, match="explicit capacity stop"):
        r.require_study_capacity(feasibility["expanded_cells"])
    assert record["draft"] and record["unresolved_qualification_fields"]
    assert not any(record[k] for k in ("historical_protocol_frozen", "qualified",
                                       "execution_authorized", "holdout_access_authorized"))
    # Persist and verify the exact canonical planning artifact in disposable test evidence.
    before = set(tmp_path.iterdir())
    output = tmp_path / "g01-synthetic-freeze.json"
    output.write_text(canonical_json(record) + "\n", encoding="ascii")
    saved = json.loads(output.read_text(encoding="ascii"))
    digest = saved.pop("digest")
    assert _digest(saved) == digest == record["digest"]
    changed = synthetic_freeze_record(replace(design, s1_delay_ms=2), inputs={}, allocations={})
    assert changed["digest"] != digest
    assert set(tmp_path.iterdir()) == before | {output}


def test_synthetic_freeze_record_binds_declared_inputs_and_allocations():
    from grog.v2.study_roster import synthetic_freeze_record

    design, inputs, allocations = _bound_roster()
    original = synthetic_freeze_record(design, inputs=inputs, allocations=allocations)
    reversed_inputs = dict(reversed(tuple(inputs.items())))
    reversed_allocations = dict(reversed(tuple(allocations.items())))
    assert original == synthetic_freeze_record(design, inputs=reversed_inputs,
                                               allocations=reversed_allocations)
    assert original["declared_metadata"][0]["metadata"]["source"] == (
        inputs[0, "FORWARD"].source.fingerprint)
    cell = next(iter(allocations))
    changed = allocations | {cell: allocations[cell] | {"bars": 299}}
    revised = synthetic_freeze_record(design, inputs=inputs, allocations=changed)
    assert revised["digest"] != original["digest"]
    assert revised["design"] == original["design"]
    assert revised["feasibility"]["status"] == "blocked"
    assert not revised["execution_authorized"]
    with pytest.raises(ValueError, match="unexpected roster partition"):
        synthetic_freeze_record(design, inputs=inputs | {(0, "HOLDOUT"): inputs[0, "TRAIN"]},
                                allocations=allocations)
