import sqlite3

import pytest
from test_execution_profile import setup_life
from test_lifecycle import MANIFEST, quote

from grog.v2.recovery_pin import recovery_pin


def test_mark_without_new_report_requires_fresh_store_pin(tmp_path):
    life = setup_life(tmp_path)
    v = life.quote(MANIFEST, quote(2, 1004, 10095, 10097, 4))
    prior = recovery_pin(life)
    assert life.quote(MANIFEST, quote(3, 1005, 10400, 10401)) == v
    current = recovery_pin(life)
    assert prior != current
    path = tmp_path / "restore.grogrisk"
    for stale in (None, prior):
        with pytest.raises(ValueError, match="store checkpoint"):
            life.backup(path, v.tip, 1006, expected_store=stale)
        assert not path.exists()
    with pytest.raises(ValueError, match="clock regression"):
        life.backup(path, v.tip, 1004, expected_store=current)
    copy = life.backup(path, v.tip, 1006, expected_store=current)
    assert copy.view().unknown and copy.gate.status().halted
    assert recovery_pin(life) == current


@pytest.mark.parametrize("statement", [
    "UPDATE control SET peak=10000001",
    "DELETE FROM audit WHERE reason LIKE '%mark-v1%'",
    "UPDATE quotes SET digest='bad'",
    "DELETE FROM seen",
])
def test_backup_rejects_changed_evidence(tmp_path, statement):
    life = setup_life(tmp_path)
    v = life.quote(MANIFEST, quote(2, 1004, 10095, 10097, 4))
    pin = recovery_pin(life)
    with sqlite3.connect(life.gate.path) as db:
        db.execute(statement)
    with pytest.raises(ValueError, match="store checkpoint"):
        life.backup(tmp_path / "restore.grogrisk", v.tip, 1006, expected_store=pin)
