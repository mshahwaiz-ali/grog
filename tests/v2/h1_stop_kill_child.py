"""Stop a checked H1 process after a committed stop replacement. The parent sends SIGKILL."""

import json
import os
import pickle
import sqlite3
import sys
import time
from pathlib import Path

from test_trial_entry import setup

from grog.v2.trial_entry import open_first


def hold(root, gate, view):
    with sqlite3.connect(gate.path) as db:
        clock = db.execute("SELECT clock FROM control").fetchone()[0]
        attempts = db.execute("SELECT count(*) FROM attempts").fetchone()[0]
    status = gate.status()
    payload = {
        "stage": "stop_replacement", "attempts": attempts, "state": status.state,
        "halted": bool(status.halted), "clock": clock, "stop": view.stop,
        "replacement": view.replacement,
    }
    blob = json.dumps(payload).encode()
    marker = Path(root) / "ready.json"
    fd = os.open(marker, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
    os.write(fd, blob)
    os.fsync(fd)
    os.close(fd)
    print("READY", flush=True)
    time.sleep(60)


def main(root):
    root = Path(root)
    _quote, args = setup(root, checked=True, trailing=True)
    with open(root / "policy.pkl", "wb") as handle:
        pickle.dump(args["gate"].policy, handle)
    gate = args["gate"]
    with open_first(**args) as (_life, steps):
        for _step in steps:
            view = steps.match()
            if view.replacement is not None:
                hold(root, gate, view)
                return
    print("boundary not reached", file=sys.stderr)
    sys.exit(3)


if __name__ == "__main__":
    main(sys.argv[1])
