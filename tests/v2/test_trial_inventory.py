import json
from dataclasses import replace
from hashlib import sha256

import pytest
from test_research import BASE, FLAT, PLAN

from grog.v2.research import Evidence, Outcome, Registry
from grog.v2.trial_inventory import export_inventory


def test_all_cells_retries_missing_and_cross_cell_lineage(tmp_path):
    r = Registry.create(tmp_path / "test.grogresearch", PLAN)
    tip = r.begin(BASE, expected_tip=PLAN.key)
    tip = r.finish(BASE.key, Outcome.FAILED, "a" * 64, "failure", expected_tip=tip)
    retry = replace(BASE, attempt="retry", parent=BASE.key)
    tip = r.begin(retry, expected_tip=tip)
    tip = r.finish(retry.key, Outcome.ABORTED, "b" * 64, "aborted", expected_tip=tip)
    other = replace(BASE, attempt="flat", parent=retry.key,
                    pins=tuple((k, FLAT if k == "strategy" else v) for k, v in BASE.pins))
    tip = r.begin(other, expected_tip=tip)
    path = tmp_path / "inventory.jsonl"
    result = export_inventory(r, tip, path)
    assert result.cells == 4 and result.missing == 2
    assert result.foreign_parents == result.repeated_cells == 1
    assert result.attempts == 3 and result.failed == result.active == result.aborted == 1
    assert result.complete == 0
    assert sha256(path.read_bytes()).hexdigest() == result.digest
    header, *cells = map(json.loads, path.read_text().splitlines())
    assert header["tip"] == tip and PLAN.holdout.digest not in path.read_text()
    assert [row["phase"] for row in cells] == ["TRAIN", "TRAIN", "FORWARD", "FORWARD"]
    assert sorted(a["ordinal"] for row in cells for a in row["attempts"]) == [1, 2, 3]
    assert export_inventory(r, tip, tmp_path / "again.jsonl") == result
    with pytest.raises(FileExistsError):
        export_inventory(r, tip, path)


def test_no_output_on_wrong_tip_or_wrong_evidence(tmp_path):
    r = Registry.create(tmp_path / "test.grogresearch", PLAN)
    tip = r.begin(replace(BASE, evidence=Evidence.EXPLORATORY), expected_tip=PLAN.key)
    path = tmp_path / "inventory.jsonl"
    for pin in (PLAN.key, tip):
        with pytest.raises(ValueError):
            export_inventory(r, pin, path)
        assert not path.exists()
