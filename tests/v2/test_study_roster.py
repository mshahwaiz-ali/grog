"""The full draft roster is enumerated without starting any trial or opening a seal."""

from dataclasses import replace
from hashlib import sha256

import pytest

from grog.v2 import research as r
from grog.v2.evaluation import Friction, Stress
from grog.v2.strategy import HOUR, Rule, Strategy
from grog.v2.study_roster import RosterDesign, h1_strategies, logical_roster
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
