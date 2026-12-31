"""SIGKILL after a committed S1 boundary. Recovery must not dispatch again."""

import json
import os
import pickle
import signal
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from grog.v2.risk import Gate

ROOT = Path(__file__).resolve().parents[2]
CHILD = Path(__file__).resolve().parent / "s1_kill_child.py"
STAGES = ("submit", "partial", "cancel", "timeout", "final_fill", "archive", "prepared_result")


def _kill(tmp_path, stage):
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join((
        str(ROOT / "src"), str(ROOT / "tests"), str(ROOT / "tests" / "v2"),
        env.get("PYTHONPATH", "")))
    proc = subprocess.Popen(
        [sys.executable, str(CHILD), stage, str(tmp_path)],
        cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    line = proc.stdout.readline()
    if line.strip() != "READY":
        proc.kill()
        raise AssertionError(proc.stderr.read())
    os.kill(proc.pid, signal.SIGKILL)
    proc.wait(timeout=10)
    assert proc.returncode < 0
    marker = json.loads((tmp_path / "ready.json").read_text())
    with open(tmp_path / "policy.pkl", "rb") as handle:
        policy = pickle.load(handle)
    gate = Gate(tmp_path / "fixture.grogrisk", policy)
    with sqlite3.connect(gate.path) as db:
        attempts = db.execute("SELECT count(*) FROM attempts").fetchone()[0]
    assert attempts == marker["attempts"]
    assert attempts >= 1
    recovered = gate.recover(marker["clock"])
    with sqlite3.connect(gate.path) as db:
        after = db.execute("SELECT count(*) FROM attempts").fetchone()[0]
    assert after == attempts and recovered.halted and recovered.attempts == attempts
    return marker, recovered


@pytest.mark.parametrize("stage", STAGES)
def test_s1_process_kill_does_not_dispatch_again(tmp_path, stage):
    marker, recovered = _kill(tmp_path, stage)
    assert marker["stage"] == stage
    assert recovered.state == "UNKNOWN"
