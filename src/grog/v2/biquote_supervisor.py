"""I3c2: independent, single-child acquisition deadline, no financial authority.

A supervised stream is still only a reference transcript. No retries, account
access, restart, cleanup, or promotion. A lost supervisor is not a completed run.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from grog.domain.clock import SystemClock
from grog.domain.ids import canonical_json
from grog.v2.biquote_stream import _plan, inspect_stream
from grog.v2.market_capture import _system_elapsed_ms
from grog.v2.paired_operator import (
    _bytes,
    _directory,
    _read_record,
    _sync_directory,
    _write_record,
)
from grog.v2.risk import _require

SCHEMA = "biquote-supervised-stream-v1"
FINALIZATION_MS = 10000
MAX_REPORT_BYTES = 65536


def preflight(directory: Path, *, expected_sha256: str):
    """Read-only validation of the original pinned acquisition plan."""
    body, _, _, _ = _plan(directory, expected_sha256)
    return dict(
        schema=SCHEMA, stream_plan_sha256=expected_sha256,
        start_ms=body["start_ms"], end_ms=body["end_ms"],
        finalization_ms=FINALIZATION_MS, rights_review_required=True,
        qualified=False, external_entry_enabled=False,
    )


def _child(plan_dir, transcript, pin, timeout):
    # The installed acquisition environment is inherited by the same Python
    # executable. Isolated mode ignores user-site and PYTHONPATH overrides.
    return subprocess.run(
        [sys.executable, "-I", "-m", "grog.v2.biquote_stream", "capture",
         str(plan_dir), str(transcript), "--plan-sha256", pin, "--rights-reviewed"],
        stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=timeout,
    )


def supervise(directory: Path, output: Path, *, expected_sha256: str, rights_reviewed=False):
    """Create one private acquisition attempt with a monotonic child deadline.

    The parent performs no network I/O. A timed-out child is killed and reaped
    by subprocess.run; retained transcript files must not be changed or resumed.
    The timeout bounds a running child, not an uninterruptible kernel call or
    loss of the supervisor itself. Only independently rechecked successful
    child output gets COMPLETED, which never implies market qualification.
    """
    _require(rights_reviewed is True, "explicit original rights review required")
    root = _directory(directory)
    body, raw, _, evidence = _plan(root, expected_sha256)
    parent = _directory(output.parent)
    output = parent / output.name
    _require(not output.exists() and not output.is_symlink(), "new supervision directory")
    _require(not output.is_relative_to(root) and not root.is_relative_to(output),
             "separate supervision directory")
    clock = SystemClock()
    wall, mono = clock.now_ms(), _system_elapsed_ms()
    _require(body["start_ms"] <= wall < body["end_ms"], "supervisor launch window")
    deadline = mono + body["end_ms"] - wall + FINALIZATION_MS

    output.mkdir(mode=0o700)
    _sync_directory(parent)
    plan_dir = output / "plan"
    plan_dir.mkdir(mode=0o700)
    _sync_directory(output)
    _write_record(plan_dir / "stream-plan.json", raw)
    for name, data in evidence.items():
        _write_record(plan_dir / (name + ".evidence"), data)
    launch = dict(
        schema=SCHEMA, stream_plan_sha256=expected_sha256,
        launch_utc_ms=wall, launch_mono_ms=mono, deadline_mono_ms=deadline,
        finalization_ms=FINALIZATION_MS, rights_acknowledged=True,
        qualified=False, external_entry_enabled=False,
    )
    launch_pin = _write_record(output / "launch.json", _bytes(launch))

    transcript = output / "transcript"
    status, reason, code, seal = "FAILED", "child not launched", None, None
    try:
        now, elapsed = clock.now_ms(), _system_elapsed_ms()
        _require(mono <= elapsed < deadline and wall <= now < body["end_ms"]
                 and abs((now - wall) - (elapsed - mono)) <= body["max_clock_drift_ms"],
                 "supervisor launch clock or window")
        child = _child(plan_dir, transcript, expected_sha256, (deadline - elapsed) / 1000)
        code = child.returncode
        if code:
            reason = "acquisition child failed"
        elif _system_elapsed_ms() > deadline:
            status, reason = "TIMED_OUT", "child deadline exceeded"
        else:
            _require(not child.stderr and 1 <= len(child.stdout) <= MAX_REPORT_BYTES,
                     "invalid child report")
            claimed = json.loads(child.stdout)
            _require(type(claimed) is dict and _bytes(claimed) == child.stdout,
                     "invalid child report")
            checked = inspect_stream(
                transcript, expected_sha256=expected_sha256, seal_sha256=claimed["seal_sha256"],
            )
            _require(checked == claimed and checked["transport_linkage_pass"] is True
                     and checked["qualified"] is False
                     and checked["external_entry_enabled"] is False, "child transcript mismatch")
            seal = checked["seal_sha256"]
            status, reason = "COMPLETED", "reference transcript verified"
    except subprocess.TimeoutExpired:
        status, reason = "TIMED_OUT", "acquisition child deadline"
    except KeyboardInterrupt:
        status, reason = "INTERRUPTED", "operator interrupted acquisition"
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError):
        reason = "launch or transcript verification failed"
    end_wall, end_mono = clock.now_ms(), _system_elapsed_ms()
    if end_mono < mono or end_wall < wall or (
        abs((end_wall - wall) - (end_mono - mono)) > body["max_clock_drift_ms"]
    ):
        status, reason, seal = "FAILED", "supervisor clock divergence", None
    result = dict(
        schema=SCHEMA, launch_sha256=launch_pin, stream_plan_sha256=expected_sha256,
        status=status, reason=reason, child_returncode=code, stream_seal_sha256=seal,
        finished_utc_ms=end_wall, finished_mono_ms=end_mono,
        qualified=False, external_entry_enabled=False,
    )
    result_pin = _write_record(output / "outcome.json", _bytes(result))
    return dict(result, outcome_sha256=result_pin)


def inspect_attempt(directory: Path, *, expected_sha256: str, outcome_sha256: str):
    """Recheck a completed attempt against independently retained pins, read-only.

    Failed, interrupted, incomplete and tampered attempts are not certificates.
    A verified transcript still has no source-rights or execution authority.
    """
    root = _directory(directory)
    _require({p.name for p in root.iterdir()} == {
        "plan", "launch.json", "outcome.json", "transcript",
    }, "unexpected or incomplete supervision files")
    body, _, _, _ = _plan(root / "plan", expected_sha256)
    outcome, _ = _read_record(root / "outcome.json", outcome_sha256, MAX_REPORT_BYTES)
    _require(set(outcome) == {
        "schema", "launch_sha256", "stream_plan_sha256", "status", "reason",
        "child_returncode", "stream_seal_sha256", "finished_utc_ms", "finished_mono_ms",
        "qualified", "external_entry_enabled",
    } and outcome["schema"] == SCHEMA
        and outcome["stream_plan_sha256"] == expected_sha256
        and outcome["status"] == "COMPLETED"
        and outcome["reason"] == "reference transcript verified"
        and type(outcome["child_returncode"]) is int and outcome["child_returncode"] == 0
        and outcome["qualified"] is False and outcome["external_entry_enabled"] is False,
        "supervision outcome not completed")
    launch, _ = _read_record(
        root / "launch.json", outcome["launch_sha256"], MAX_REPORT_BYTES,
    )
    _require(set(launch) == {
        "schema", "stream_plan_sha256", "launch_utc_ms", "launch_mono_ms",
        "deadline_mono_ms", "finalization_ms", "rights_acknowledged",
        "qualified", "external_entry_enabled",
    } and launch["schema"] == SCHEMA and launch["stream_plan_sha256"] == expected_sha256
        and type(launch["finalization_ms"]) is int
        and launch["finalization_ms"] == FINALIZATION_MS
        and launch["rights_acknowledged"] is True
        and launch["qualified"] is False and launch["external_entry_enabled"] is False,
        "supervision launch schema")
    wall, mono, deadline = (
        launch["launch_utc_ms"], launch["launch_mono_ms"], launch["deadline_mono_ms"],
    )
    end_wall, end_mono = outcome["finished_utc_ms"], outcome["finished_mono_ms"]
    _require(all(type(t) is int and t >= 0 for t in (
        wall, mono, deadline, end_wall, end_mono,
    )), "supervision clock type")
    # The parent reinspection may finish after the child's deadline.
    _require(body["start_ms"] <= wall < body["end_ms"]
             and deadline == mono + body["end_ms"] - wall + FINALIZATION_MS
             and end_wall >= wall and end_mono >= mono
             and abs((end_wall - wall) - (end_mono - mono)) <= body["max_clock_drift_ms"],
             "supervision clock linkage")
    checked = inspect_stream(
        root / "transcript", expected_sha256=expected_sha256,
        seal_sha256=outcome["stream_seal_sha256"],
    )
    _require(checked["transport_linkage_pass"] is True and checked["qualified"] is False
             and checked["external_entry_enabled"] is False, "supervision transcript linkage")
    return dict(outcome, outcome_sha256=outcome_sha256, attempt_linkage_pass=True,
                transcript=checked)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("preflight", "capture", "inspect"):
        p = commands.add_parser(name, allow_abbrev=False)
        p.add_argument("directory", type=Path)
        p.add_argument("--plan-sha256", required=True)
        if name == "capture":
            p.add_argument("output", type=Path)
            p.add_argument("--rights-reviewed", action="store_true")
        if name == "inspect":
            p.add_argument("--outcome-sha256", required=True)
    args = parser.parse_args()
    try:
        if args.command == "preflight":
            result = preflight(args.directory, expected_sha256=args.plan_sha256)
        elif args.command == "inspect":
            result = inspect_attempt(args.directory, expected_sha256=args.plan_sha256,
                                     outcome_sha256=args.outcome_sha256)
        else:
            result = supervise(args.directory, args.output, expected_sha256=args.plan_sha256,
                               rights_reviewed=args.rights_reviewed)
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError) as exc:
        print(f"Reference supervision blocked: {type(exc).__name__}", file=sys.stderr)
        return 1
    print(canonical_json(result))
    return 0 if result.get("status", "COMPLETED") == "COMPLETED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
