"""SIGKILL during an unconfirmed H1 stop replacement. Frozen S1 is a different fixture."""

import json
import os
import pickle
import signal
import subprocess
import sys
from pathlib import Path

from execution_evidence import prove_contained_recovery, read_execution, report_actions

from grog.v2.lifecycle import Lifecycle
from grog.v2.risk import Gate

ROOT = Path(__file__).resolve().parents[2]
CHILD = Path(__file__).resolve().parent / "h1_stop_kill_child.py"


def test_unconfirmed_stop_survives_kill_recovery_and_reconciliation(tmp_path):
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join((
        str(ROOT / "src"), str(ROOT / "tests"), str(ROOT / "tests" / "v2"),
        env.get("PYTHONPATH", "")))
    proc = subprocess.Popen(
        [sys.executable, str(CHILD), str(tmp_path)],
        cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    line = proc.stdout.readline()
    if line.strip() != "READY":
        proc.kill()
        raise AssertionError(proc.stderr.read())
    os.kill(proc.pid, signal.SIGKILL)
    proc.wait(timeout=10)
    assert proc.returncode < 0
    marker = json.loads((tmp_path / "ready.json").read_text())
    assert marker["stage"] == "stop_replacement" and marker["halted"] is False
    assert marker["replacement"] > marker["stop"]
    with open(tmp_path / "policy.pkl", "rb") as handle:
        policy = pickle.load(handle)
    gate = Gate(tmp_path / "trial.grogrisk", policy)
    before = read_execution(gate.path)
    assert len(before["attempts"]) == marker["attempts"] == 1
    assert report_actions(before).count("REPLACE_REQUEST") == 1
    assert "REPLACED" not in report_actions(before)
    assert "REPLACE_SUPERSEDED" not in report_actions(before)
    _first, second, results, after = prove_contained_recovery(gate, before, marker["clock"])
    assert second.state == "UNKNOWN" and second.halted and second.attempts == 1
    assert results[0] == results[1]
    actions = report_actions(after)
    assert actions.count("REPLACE_REQUEST") == 1 and "REPLACED" not in actions
    view = Lifecycle(gate, after["intents"][0][0]).view()
    assert view.stop == marker["stop"] and view.replacement == marker["replacement"]
    assert read_execution(gate.path)["reports"] == before["reports"]
