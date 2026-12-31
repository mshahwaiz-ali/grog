"""Stop a live S1 process after a committed boundary. The parent sends SIGKILL."""

import json
import os
import pickle
import sqlite3
import sys
import time
from pathlib import Path

from test_s1_repeat import _bundle, _filled_cycles, _quotes

from grog.v2.cycle_history import archive_cycle, genesis
from grog.v2.trial_entry import open_first
from grog.v2.trial_run import prepare_s1_trial


def hold(root, gate, stage):
    with sqlite3.connect(gate.path) as db:
        clock = db.execute("SELECT clock FROM control").fetchone()[0]
        attempts = db.execute("SELECT count(*) FROM attempts").fetchone()[0]
    status = gate.status()
    payload = {"stage": stage, "attempts": attempts, "state": status.state,
               "halted": bool(status.halted), "clock": clock}
    blob = json.dumps(payload).encode()
    marker = Path(root) / "ready.json"
    fd = os.open(marker, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
    os.write(fd, blob)
    os.fsync(fd)
    os.close(fd)
    print("READY", flush=True)
    time.sleep(60)


def _open(root, stage):
    events, opening = _filled_cycles(_quotes(15586))
    options = _bundle(Path(root), events, opening=opening, repeat=stage != "prepared_result")
    policy = options.pop("policy")
    with open(Path(root) / "policy.pkl", "wb") as handle:
        pickle.dump(policy, handle)
    return options


def main(stage, root):
    options = _open(root, stage)
    gate = options["gate"]
    if stage == "prepared_result":
        prepare_s1_trial(**options, accounts=(), repeat=False)
        hold(root, gate, stage)
        return
    entered = {key: value for key, value in options.items() if key != "artifacts"}
    with open_first(**entered, strategy=None, checked=True, repeat=True) as (life, steps):
        if stage == "submit":
            hold(root, gate, stage)
            return
        if stage == "timeout":
            life.supervise_clock(life.view().at + gate.policy.max_age + 1)
            hold(root, gate, stage)
            return
        flat_after_fill = False
        for _step in steps:
            view = steps.match()
            if stage == "partial" and view.phase == "PARTIAL" and view.position:
                hold(root, gate, stage)
                return
            if stage == "cancel" and view.phase == "CANCEL_PENDING":
                hold(root, gate, stage)
                return
            if stage == "stop_replacement" and view.replacement is not None:
                hold(root, gate, stage)
                return
            if view.position:
                flat_after_fill = True
            if stage in ("final_fill", "archive") and flat_after_fill and view.position == 0 and (
                    view.phase in ("FILLED", "CANCELLED", "EXPIRED")):
                if stage == "archive":
                    archive_cycle(life, steps.statement.proof, expected_tip=genesis(gate.policy))
                hold(root, gate, stage)
                return
    print("boundary not reached", stage, file=sys.stderr)
    sys.exit(3)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
