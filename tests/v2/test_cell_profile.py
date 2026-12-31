"""Small isolated engineering sample. Timings are inclusive and cannot be added."""

import cProfile
import json
import multiprocessing
import os
import resource
import stat
import tempfile
from time import perf_counter

import pytest
from test_trial_run import args_for

from grog.v2 import ingest, research, trial_entry, trial_run
from grog.v2.path_exercise import record_measurement
from grog.v2.research import Outcome
from grog.v2.strategy import DecisionFeatures

CASES = {
    "long": {"time_stop": True},
    "short": {"short": True},
    "trailing": {"trailing": True},
    "idle": {"breakout": False},
}


def _cell(folder, case, profile=None):
    folder.mkdir()
    args = args_for(folder, **CASES[case])
    execute = trial_run.run_trial
    start = perf_counter()
    receipt = execute(**args) if profile is None else profile.runcall(execute, **args)
    elapsed = perf_counter() - start
    assert receipt.outcome is Outcome.COMPLETE
    assert trial_run.read_receipt(args["registry"], args["attempt"], expected_tip=receipt.tip,
                                  artifacts=args["artifacts"]) == receipt
    body = json.loads((args["artifacts"] / receipt.artifact).read_bytes())
    if case == "idle":
        assert not body["trips"] and receipt.reason == "no signal"
    else:
        assert len(body["trips"]) == 1 and body["economics"]["closing"] == body["marks"]["last"]
        assert body["trips"][0]["side"] == (-1 if case == "short" else 1)
    return args, body, elapsed


def _profile(folder, case):
    # Keep temporary verified copies and replay databases under the sampled root.
    tempfile.tempdir = str(folder)
    profile = cProfile.Profile()
    args, body, elapsed = _cell(folder, case, profile)
    stats = {row.code: row for row in profile.getstats()}
    stages = {
        "read": research.copy_verified,
        "decode": ingest._decode,
        "feature": DecisionFeatures.push,
        "registry": research.Registry.view,
        "simulation": trial_entry._Remaining.match,
        "report": trial_run._summarize,
    }
    source = args["root"] / args["source"].input_sha256
    with source.open("rb") as data:
        count = sum(1 for _ in data)
    sample = {name + "_s": getattr(stats.get(func.__code__), "totaltime", 0)
              for name, func in stages.items()}
    sample.update(count=count, input_bytes=source.stat().st_size, elapsed_s=elapsed,
                  calls={k: getattr(stats.get(v.__code__), "callcount", 0)
                         for k, v in stages.items()},
                  max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                  retained_bytes=sum(p.stat().st_size for p in folder.rglob("*") if p.is_file()))
    (folder / "sample.json").write_text(json.dumps([sample, body]))


def _disk_sample(folder):
    # Linux st_blocks counts 512-byte units. Count a linked publication once.
    files = {}
    for root, _, names in os.walk(folder):
        for name in names:
            if name == "sample.json":
                continue
            try:
                info = os.stat(os.path.join(root, name), follow_symlinks=False)
            except FileNotFoundError:
                continue
            if stat.S_ISREG(info.st_mode):
                files[info.st_dev, info.st_ino] = info.st_blocks * 512
    return sum(files.values())


@pytest.mark.parametrize("case", CASES)
def test_profile_matches_uninstrumented_cell(tmp_path, case):
    folder = tmp_path / "profiled"
    worker = multiprocessing.get_context("spawn").Process(target=_profile, args=(folder, case))
    worker.start()
    try:
        deadline = perf_counter() + 45
        peak = samples = 0
        while worker.is_alive() and perf_counter() < deadline:
            peak = max(peak, _disk_sample(folder))
            samples += 1
            worker.join(timeout=0.002)
        assert worker.exitcode == 0
    finally:
        if worker.is_alive():
            worker.kill()
            worker.join(timeout=5)
    sample, measured = json.loads((folder / "sample.json").read_text())
    retained = _disk_sample(folder)
    sample.update(case=case, disk_samples=samples, sampled_peak_allocated=max(peak, retained),
                  retained_allocated=retained)
    assert samples and retained > 0
    _, reference, _ = _cell(tmp_path / "reference", case)
    # The durable claim binds independent directory and gate inodes.
    assert measured.pop("claim") != reference.pop("claim")
    assert measured == reference
    assert sample["count"] > 0 and sample["retained_bytes"] > sample["input_bytes"] > 0
    assert sample["max_rss_kib"] > 0
    for stage, count in sample["calls"].items():
        assert (count == 0) == (case == "idle" and stage in ("simulation", "report"))
    sample["validated"] = True
    assert record_measurement((sample,))["qualified"] is False
    print(json.dumps(sample, sort_keys=True))
