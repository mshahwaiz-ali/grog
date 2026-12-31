"""Small isolated engineering sample. Timings are inclusive and cannot be added."""

import cProfile
import json
import multiprocessing
import os
import platform
import resource
import sqlite3
import stat
import tempfile
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from threading import Event, Thread
from time import perf_counter_ns

import pytest
from test_trial_run import args_for

from grog.v2 import ingest, research, trial_entry, trial_run
from grog.v2.domain import _digest
from grog.v2.event_calendar import EventCalendar
from grog.v2.path_exercise import profile_envelope, record_measurement
from grog.v2.research import Outcome
from grog.v2.strategy import DecisionFeatures

CASES = {
    "long": {"time_stop": True},
    "short": {"short": True},
    "trailing": {"trailing": True},
    "idle": {"breakout": False},
    "calendar": {},
    "multi_cycle": {"repeated": True, "second_flat": True},
    "s1_calendar": {},
    "s1_repeat_dense": {},
}


def _s1_calendar(folder):
    from test_s1_repeat import T10, H, _bundle, _opening_ready, _quotes, _renumber, _sized
    from test_trial_crash import _event_calendar

    raw = _quotes(15301)
    q = _opening_ready(raw)
    raw = raw[:q.stamp.arrival_sequence]
    at = q.stamp.received_time_ms
    end = (q.stamp.event_time_ms // H + 1) * H
    calendar = _event_calendar(T10, end, at + 4)
    tail = [_sized(at + i, f"event-{i}", q.bid_ticks, q.ask_ticks, 2)
            for i in (2, 3, 4, 5, 6, 7)]
    args = _bundle(folder, _renumber(raw + tail), opening=q, event_calendar=calendar)
    del args["policy"]
    return args


def _repeat_fixture(folder):
    """Mechanical two-cycle workload; no strategy-selected market performance."""
    from datetime import datetime, timedelta

    from test_s1_repeat import T10, H, _bundle, _filled_cycles, _quotes, _rotation_accounts

    from grog.v2.event_calendar import CalendarCoverage, ScheduledRelease

    events, opening = _filled_cycles(_quotes(15586))
    at = opening.stamp.received_time_ms
    end = (events[-1].stamp.event_time_ms // H + 1) * H
    rows = []
    for i in range(256):
        release = T10 + (i + 1) * H // 2
        assert release + 101 < at
        wall = datetime(1970, 1, 1) + timedelta(milliseconds=release)
        name = f"dense-{i:04}"
        rows.append(ScheduledRelease(name, 1, release - H // 4, wall,
                                     100, 100, 100, timezone="UTC"))
        rows.append(ScheduledRelease(name, 2, release - 1000,
                                     wall + timedelta(milliseconds=1),
                                     100, 100, 100, timezone="UTC"))
    wall = datetime(1970, 1, 1) + timedelta(milliseconds=at + 203)
    rows.append(ScheduledRelease("fixture", 1, at + 3, wall, 100, 100, 100, timezone="UTC"))
    calendar = EventCalendar((CalendarCoverage(T10, end, 0),), tuple(rows))
    folder.mkdir()
    probe = _bundle(folder, events, opening=opening, event_calendar=calendar)
    accounts = tuple(_rotation_accounts(probe, probe.pop("policy")))
    assert len(accounts) == 1
    return events, opening, calendar, accounts


def _cell(folder, case, profile=None, fixture=None):
    folder.mkdir()
    if case in ("s1_calendar", "s1_repeat_dense"):
        if case == "s1_calendar":
            args = _s1_calendar(folder)
        else:
            from test_s1_repeat import _bundle

            events, opening, calendar, accounts = fixture
            args = _bundle(folder, events, opening=opening, event_calendar=calendar)
            del args["policy"]
            args["accounts"] = accounts

        def execute(**options):
            prepared = trial_run.prepare_s1_trial(**options)
            return trial_run.commit_trial(options["registry"], prepared,
                                          artifacts=options["artifacts"])
    else:
        options = dict(CASES[case])
        if case == "calendar":
            from test_calendar_execution import _calendar, _release, _ticks

            options.update(event_calendar=_calendar(_release(6)), event_ticks=_ticks())
        args = args_for(folder, **options)
        if case == "multi_cycle":
            args["causal_rotations"] = True
        execute = trial_run.run_trial
    start = perf_counter_ns()
    receipt = execute(**args) if profile is None else profile.runcall(execute, **args)
    elapsed = perf_counter_ns() - start
    assert receipt.outcome is Outcome.COMPLETE
    assert trial_run.read_receipt(args["registry"], args["attempt"], expected_tip=receipt.tip,
                                  artifacts=args["artifacts"]) == receipt
    body = json.loads((args["artifacts"] / receipt.artifact).read_bytes())
    if case == "idle":
        assert not body["trips"] and receipt.reason == "no signal"
    else:
        assert len(body["trips"]) == (2 if case in ("multi_cycle", "s1_repeat_dense") else 1)
        assert body["economics"]["closing"] == body["marks"]["last"]
        if case not in ("s1_calendar", "s1_repeat_dense"):
            assert body["trips"][0]["side"] == (-1 if case == "short" else 1)
        else:
            assert body["simulator"] == "checked-s1-repeat-event-v1"
    return args, body, elapsed, receipt


def _runtime():
    # Hash the actual imported package sources, rather than a possibly stale
    # manifest code-tree placeholder. This is not a dependency-lock attestation.
    root = Path(ingest.__file__).resolve().parents[1]
    sources = [(str(p.relative_to(root)), sha256(p.read_bytes()).hexdigest())
               for p in sorted(root.rglob("*.py"))]
    return dict(python=platform.python_version(), sqlite=sqlite3.sqlite_version,
                system=platform.system(), machine=platform.machine(), source=_digest(sources))


def _workload(args, body, receipt, stats):
    gate = args["gate"]
    with gate._transaction() as db:
        exists = db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='cycle_archive'"
        ).fetchone()
        rows = db.execute("SELECT body FROM cycle_archive").fetchall() if exists else ()
    calendar = args.get("event_calendar")
    manifest = args["registry"].view(receipt.tip).attempts[0].manifest
    return dict(
        input_digest=manifest.input_digest, manifest=manifest.key,
        model=body.get("simulator", "checked-h1-event-v1" if calendar else "checked-h1-v4"),
        scenario=args["friction"].case.value, bars=stats["feature"],
        calendar_rows=0 if calendar is None else len(calendar.coverage) + len(calendar.revisions),
        cycles=len(rows), archive_bytes=sum(len(raw.encode("ascii")) for raw, in rows),
        reports=sum(len(json.loads(raw)["reports"]) for raw, in rows),
        marks=body.get("marks", {}).get("count", 0),
        terminal_bytes=(args["artifacts"] / receipt.artifact).stat().st_size,
        claim_bytes=trial_run._claim_path(args["registry"], args["attempt"]).stat().st_size,
    )


def _collect_profile(folder, case, fixture):
    profile = cProfile.Profile()
    args, body, elapsed, receipt = _cell(folder, case, profile, fixture)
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
    runtime = _runtime()
    sample.update(count=count, input_bytes=source.stat().st_size, elapsed_s=elapsed / 1e9,
                  elapsed_ns=elapsed, runtime=runtime, runtime_pin=_digest(runtime),
                  calls={k: getattr(stats.get(v.__code__), "callcount", 0)
                         for k, v in stages.items()},
                  max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                  retained_bytes=sum(p.stat().st_size for p in folder.rglob("*") if p.is_file()))
    sample.update(_workload(args, body, receipt, sample["calls"]))
    for name, func in (("calendar_state", EventCalendar.state_at),
                       ("calendar_timer", EventCalendar.next_change)):
        row = stats.get(func.__code__)
        sample[name + "_s"] = getattr(row, "totaltime", 0)
        sample[name + "_calls"] = getattr(row, "callcount", 0)
    return sample, body


def _profile(folder, case, fixture):
    # Measure within the spawned worker, including anonymous replay spools.
    # No cross-process /proc access or privileged inspection is required.
    tempfile.tempdir = str(folder)
    with _sample_disk(folder) as disk:
        sample, body = _collect_profile(folder, case, fixture)
    retained = _disk_sample(folder)
    sample.update(disk, retained_allocated=retained,
                  sampled_peak_allocated=max(disk["sampled_peak_allocated"], retained),
                  max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    (folder / "sample.json").write_text(json.dumps([sample, body]))


def _disk_sample(folder, *, open_files=False):
    # Linux st_blocks counts 512-byte units. Count each inode once, including
    # the anonymous/unlinked TemporaryFile replay spool held by the worker.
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
    if open_files:
        prefix = str(folder.resolve()) + os.sep
        descriptors = tuple(Path("/proc/self/fd").iterdir())
        for fd in descriptors:
            try:
                name = os.readlink(fd)
                if not name.startswith(prefix):
                    continue
                info = fd.stat()
                if name != os.readlink(fd):
                    continue  # descriptor changed while sampling
            except FileNotFoundError:
                continue
            if stat.S_ISREG(info.st_mode):
                key = info.st_dev, info.st_ino
                files[key] = max(files.get(key, 0), info.st_blocks * 512)
    return sum(files.values())


@contextmanager
def _sample_disk(folder):
    """Sample from the worker's own process; fail if measurements are unavailable."""
    stop = Event()
    stats = dict(disk_samples=0, sampled_peak_allocated=0)
    failures = []

    def scan():
        allocated = _disk_sample(folder, open_files=True)
        stats["disk_samples"] += 1
        stats["sampled_peak_allocated"] = max(stats["sampled_peak_allocated"], allocated)

    def watch():
        try:
            while not stop.wait(0.002):
                scan()
        except Exception as exc:
            failures.append(exc)
            stop.set()

    scan()
    sampler = Thread(target=watch, name="profile-disk-sampler")
    sampler.start()
    try:
        yield stats
    finally:
        stop.set()
        sampler.join()
    if failures:
        raise failures[0]
    scan()


@pytest.mark.parametrize("case", CASES)
def test_profile_matches_uninstrumented_cell(tmp_path, case, monkeypatch):
    # The dense repeat case needs the independently verified rotation snapshot.
    # Prepare it outside the isolated measured worker and both result folders.
    fixture = _repeat_fixture(tmp_path / "probe") if case == "s1_repeat_dense" else None
    folder = tmp_path / "profiled"
    worker = multiprocessing.get_context("spawn").Process(
        target=_profile, args=(folder, case, fixture))
    worker.start()
    try:
        worker.join(timeout=45)
        assert worker.exitcode == 0
    finally:
        if worker.is_alive():
            worker.kill()
            worker.join(timeout=5)
    sample, measured = json.loads((folder / "sample.json").read_text())
    retained = _disk_sample(folder)
    sample["case"] = case
    assert sample["disk_samples"] >= 2 and retained > 0
    assert sample["retained_allocated"] == retained
    with monkeypatch.context() as patch:
        # Independently replay both ordinary event-bound strategies against
        # the original full-scan calendar. The larger fixture also has the
        # separate per-boundary full-scan cursor oracle in test_event_calendar.
        if case in ("calendar", "s1_calendar"):
            patch.setattr(EventCalendar, "cursor", lambda self: self)
        _, reference, _, _ = _cell(tmp_path / "reference", case, fixture=fixture)
    # The durable claim binds independent directory and gate inodes.
    assert measured.pop("claim") != reference.pop("claim")
    assert measured == reference
    assert sample["count"] > 0 and sample["retained_bytes"] > sample["input_bytes"] > 0
    assert sample["max_rss_kib"] > 0
    for stage, count in sample["calls"].items():
        assert (count == 0) == (case == "idle" and stage in ("simulation", "report"))
    sample.update(validated=True, isolated=True, semantic=_digest(measured),
                  disk_method="allocated-path-and-open-fd-v1")
    assert record_measurement((sample,))["qualified"] is False
    budget = dict(rss_bytes=sample["max_rss_kib"] * 1024,
                  allocated_bytes=sample["sampled_peak_allocated"],
                  elapsed_ns=sample["elapsed_ns"])
    envelope = profile_envelope((sample,), budget=budget)
    assert envelope["observed"] == budget and not envelope["roster_admitted"]
    if case in ("calendar", "s1_calendar", "s1_repeat_dense"):
        assert 0 < sample["calendar_state_calls"] < sample["count"]
        assert sample["calendar_timer_calls"] > 0
    if case in ("multi_cycle", "s1_repeat_dense"):
        assert sample["cycles"] == 2
    if case == "s1_repeat_dense":
        assert sample["calendar_rows"] == 514
    print(json.dumps(sample | {"envelope": envelope}, sort_keys=True))


def test_disk_sample_counts_open_unlinked_spool_and_deduplicates_inode(tmp_path):
    linked = tmp_path / "linked"
    linked.write_bytes(b"x" * 8192)
    os.link(linked, tmp_path / "hardlink")
    before = _disk_sample(tmp_path)
    assert before == linked.stat().st_blocks * 512
    with tempfile.TemporaryFile(dir=tmp_path) as spool, linked.open("rb"):
        spool.write(b"x" * 8192)
        spool.flush()
        allocated = os.fstat(spool.fileno()).st_blocks * 512
        assert allocated > 0
        assert _disk_sample(tmp_path, open_files=True) == before + allocated
        with _sample_disk(tmp_path) as stats:
            assert stats["sampled_peak_allocated"] == before + allocated
        assert stats["disk_samples"] >= 2
    assert _disk_sample(tmp_path, open_files=True) == before

def test_disk_sampler_does_not_silently_drop_missing_descriptor_evidence(tmp_path, monkeypatch):
    def denied(_folder, *, open_files):
        assert open_files
        raise PermissionError("descriptor evidence unavailable")

    monkeypatch.setattr(__import__(__name__), "_disk_sample", denied)
    with pytest.raises(PermissionError, match="descriptor evidence unavailable"):
        with _sample_disk(tmp_path):
            pytest.fail("measurement should stop before executing")
