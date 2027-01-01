"""Synthetic headless acceptance from a new private directory, no external orders."""

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from grog.v2 import session


@pytest.mark.parametrize(
    ("scenario", "gross", "net"), [("trail", 6000, 5200), ("gap", -22000, -22800)]
)
def test_complete(tmp_path, scenario, gross, net):
    path = tmp_path / "session"
    result = session.run(path, scenario)
    assert result["mode"] == "OFFLINE"
    assert result["gross_cents"] == gross and result["fees_cents"] == 800
    assert result["net_cents"] == net and result["cash_cents"] == 10000000 + net
    assert not result["position"] and not result["reserved_cents"]
    assert result["halted"] and result["attempts"] == 1 and result["restored"]
    assert result == json.loads((path / "report.json").read_text())
    assert result == session.run(tmp_path / "second", scenario)
    before = {p.name: p.read_bytes() for p in path.iterdir()}
    status = session.status(path)
    assert status["attempts"] == 1 and status["halted"]
    assert before == {p.name: p.read_bytes() for p in path.iterdir()}
    assert session.recover(path)["attempts"] == 1
    assert session.recover(path)["reserved_cents"] == 0
    assert session.halt(path)["halted"]
    with pytest.raises(FileExistsError):
        session.run(path, scenario)


def test_scenario_causality(tmp_path):
    positive = session.run(tmp_path / "a", "trail")
    negative = session.run(tmp_path / "b", "gap")
    assert positive["token"] == negative["token"]
    assert positive["entry_tip"] == negative["entry_tip"]
    assert positive["tip"] != negative["tip"]
    assert [r["position"] for r in negative["statement"]] == [1, 2, 0]
    assert [r["cash_cents"] for r in negative["statement"]] == [9999800, 9999600, 9977200]


@pytest.mark.parametrize("mode", ["LIVE", "DEMO", "../", "", None])
def test_no_other_modes(tmp_path, mode):
    path = tmp_path / "session"
    with pytest.raises(ValueError):
        session.run(path, mode)
    assert not path.exists()


def test_changed_history_blocks_recovery(tmp_path):
    path = tmp_path / "case"
    session.run(path, "gap")
    with sqlite3.connect(path / "orders.grogrisk") as db:
        db.execute("DELETE FROM reports WHERE seq=4")
    with pytest.raises(ValueError):
        session.recover(path)
    assert session.status(path)["halted"]
    assert session.status(path)["state"] == "UNKNOWN"


def test_no_recovery_with_wrong_input(tmp_path):
    path = tmp_path / "case"
    session.run(path, "trail")
    with sqlite3.connect(path / "market.grog2") as db:
        db.execute("UPDATE deliveries SET raw=X'00' WHERE seq=1")
    with pytest.raises(ValueError):
        session.recover(path)
    assert session.status(path)["state"] == "UNKNOWN"


def test_directory_lease(tmp_path):
    path = tmp_path / "case"
    session.run(path, "trail")
    with session.lease(path), pytest.raises(BlockingIOError):
        session.recover(path)


def test_no_network_or_optional_packages(tmp_path):
    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ, PYTHONPATH=str(root / "src"))
    probe = """
import sys,runpy
def guard(event,args):
    if event.startswith(('socket.', 'subprocess.', 'os.system')):
        raise AssertionError(event)
sys.addaudithook(guard)
sys.argv=['session','run','test-run','--scenario','gap']
try:
    runpy.run_module('grog.v2.session',run_name='__main__')
except SystemExit as exc:
    assert exc.code==0
assert not set(sys.modules).intersection({'textual','PySide6','nautilus_trader','grog.cli'})
"""
    result = subprocess.run(
        [sys.executable, "-B", "-S", "-c", probe],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["net_cents"] == -22800


def test_unknown_cli_flags_rejected(tmp_path):
    result = subprocess.run(
        [sys.executable, "-m", "grog.v2.session", "run", str(tmp_path / "case"), "--live"],
        capture_output=True,
        timeout=10,
    )
    assert result.returncode == 2 and not (tmp_path / "case").exists()


def test_halt_during_lease_prevents_dispatch(tmp_path, monkeypatch):
    path = tmp_path / "race"
    original = session.Gate.dispatch

    def interrupt(self, *args, **kwargs):
        assert session.halt(path)["halted"]
        return original(self, *args, **kwargs)

    monkeypatch.setattr(session.Gate, "dispatch", interrupt)
    with pytest.raises(ValueError, match="halted"):
        session.run(path, "gap")
    status = session.status(path)
    assert status["halted"] and status["attempts"] == 0 and status["reserved_cents"] == 3000
    assert not (path / "report.json").exists()


def test_opening_cannot_fabricate_cash(tmp_path):
    from dataclasses import replace

    from grog.v2.risk import reconcile

    path = tmp_path / "source.grogledger"
    session.create_empty(path, session.BOOK)
    pin, q, _ = next(session._frames("gap"))
    state = session.Snapshot(
        session.BOOK.scope,
        1,
        995,
        997,
        True,
        True,
        True,
        True,
        False,
        False,
        10000000,
        10000000,
        10000000,
        10000000,
        0,
        0,
        10000000,
        2,
        10099,
        10100,
    )
    for s in [
        replace(state, equity=9999990),
        replace(state, other_risk=1),
        replace(state, margin_used=1),
        replace(state, available_margin=10000001),
    ]:
        with pytest.raises(ValueError):
            reconcile(
                session.POLICY,
                session.ORDER,
                s,
                pin,
                q,
                path,
                session.BOOK.scope,
                1000,
                opening=True,
            )
    with pytest.raises(ValueError):
        reconcile(session.POLICY, session.ORDER, state, pin, q, path, session.BOOK.scope, 1000)
    with pytest.raises(FileExistsError):
        session.create_empty(path, session.BOOK)


def test_status_projection(tmp_path):
    path = tmp_path / "read"
    r = session.run(path, "gap")
    state = session.status(path)
    assert state["position"] == 0 and state["protected"] == 0 and state["tip"] == r["tip"]
    assert state["cash_cents"] == 9977200


def test_simulated_process_exit(tmp_path):
    path = tmp_path / "interrupted"
    code = """
import os,sys
from pathlib import Path
from grog.v2 import session
old=session.Lifecycle.quote
def crash(self,*args):
    result=old(self,*args)
    if result.position==1: os._exit(71)
    return result
session.Lifecycle.quote=crash
session.run(Path(sys.argv[1]),"trail")
"""
    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ, PYTHONPATH=str(root / "src"))
    proc = subprocess.run(
        [sys.executable, "-B", "-S", "-c", code, str(path)], cwd=tmp_path, env=env, timeout=15
    )
    assert proc.returncode == 71
    with pytest.raises(ValueError):
        session.recover(path)
    result = session.status(path)
    assert result["state"] == "UNKNOWN" and result["halted"]
    assert result["attempts"] == 1 and result["position"] == result["protected"] == 1
    assert result["reserved_cents"] == 3000
    assert not (path / "report.json").exists()


def test_changed_evidence_while_reserved(tmp_path, monkeypatch):
    path = tmp_path / "mismatch"
    original = session.Gate.reserve

    def mutate(self, *args):
        token = original(self, *args)
        with sqlite3.connect(path / "market.grog2") as db:
            db.execute("UPDATE deliveries SET raw=X'00'")
        return token

    monkeypatch.setattr(session.Gate, "reserve", mutate)
    with pytest.raises(ValueError):
        session.run(path, "gap")
    assert session.status(path)["attempts"] == 0


def test_manifest_recovery_refuses_drift(tmp_path):
    path = tmp_path / "case"
    r = session.run(path, "trail")
    manifest = json.loads((path / "manifest.json").read_text())
    assert manifest["policy"] == r["policy"]
    assert len(manifest["inputs"]) == 5
    assert "risk.py" in manifest["source"] and len(manifest["lock"]) == 64
    manifest["policy"] = "stale"
    (path / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        session.recover(path)
    assert session.status(path)["state"] == "UNKNOWN"


def test_result_file_is_not_a_reconciliation_source(tmp_path):
    path = tmp_path / "case"
    session.run(path, "trail")
    (path / "report.json").write_text('{"cash_cents":999}')
    assert session.recover(path)["cash_cents"] == 10005200


def test_forged_or_empty_paths_rejected(tmp_path):
    with pytest.raises(ValueError):
        session.status(tmp_path)
    original = tmp_path / "real"
    session.run(original, "gap")
    alias = tmp_path / "alias"
    alias.symlink_to(original, target_is_directory=True)
    with pytest.raises(ValueError):
        session.status(alias)
    with pytest.raises(ValueError):
        session.halt(alias)


def test_preflight_checks_storage_before_writes(tmp_path, monkeypatch):
    path = tmp_path / "new"
    report = session.preflight(path, "gap")
    assert report["mode"] == "OFFLINE" and report["account"] == session.CONTRACT.account
    assert report["policy"] == session.POLICY.key and len(report["manifest_sha256"]) == 64
    assert report["available_bytes"] > 0 and report["available_inodes"] > 0
    assert report["quota_verified"] is report["entry_enabled"] is False
    assert not path.exists()
    for blocks, inodes in ((0, 1), (1, 0)):
        with monkeypatch.context() as patch:
            storage = SimpleNamespace(f_bavail=blocks, f_frsize=4096, f_favail=inodes)
            patch.setattr(session.os, "statvfs", lambda _, storage=storage: storage)
            with pytest.raises(ValueError, match="storage exhausted"):
                session.run(path, "gap")
        assert not path.exists()
    with pytest.raises(ValueError, match="unknown fixture"):
        session.preflight(path, "LIVE")
    path.mkdir()
    with pytest.raises(FileExistsError):
        session.preflight(path, "gap")


@pytest.mark.parametrize("scenario", session.SCENARIOS)
def test_checked_export_rebuilds_from_original_and_restore(tmp_path, scenario):
    path = tmp_path / "run"
    original = session.run(path, scenario)
    (path / "report.json").write_text('{"cash_cents":999}')
    before = {p.name: p.read_bytes() for p in path.iterdir()}
    result = session.export_statement(path)
    for name in ("token", "market_chain", "tip", "gross_cents", "fees_cents",
                 "net_cents", "cash_cents", "position", "attempts", "reserved_cents",
                 "halted", "restored", "statement"):
        assert result[name] == original[name]
    assert result["entry_enabled"] is result["qualified"] is False
    assert before == {p.name: p.read_bytes() for p in path.iterdir()}
    with session.lease(path), pytest.raises(BlockingIOError):
        session.export_statement(path)
    with sqlite3.connect(path / "restore.grogrisk") as db:
        db.execute("DELETE FROM reports WHERE seq=1")
    with pytest.raises(ValueError, match="history mismatch"):
        session.export_statement(path)


def test_checked_export_refuses_incomplete_or_changed_evidence(tmp_path, monkeypatch):
    path = tmp_path / "interrupted"
    original = session.Lifecycle.quote

    def interrupt(self, *args):
        view = original(self, *args)
        if view.position:
            raise InterruptedError
        return view

    with monkeypatch.context() as patch:
        patch.setattr(session.Lifecycle, "quote", interrupt)
        with pytest.raises(InterruptedError):
            session.run(path, "gap")
    before = {p.name: p.read_bytes() for p in path.iterdir()}
    with pytest.raises(ValueError):
        session.export_statement(path)
    assert before == {p.name: p.read_bytes() for p in path.iterdir()}
    assert session.status(path)["attempts"] == 1
    complete = tmp_path / "complete"
    session.run(complete, "trail")
    with sqlite3.connect(complete / "market.grog2") as db:
        db.execute("UPDATE deliveries SET raw=X'00' WHERE seq=1")
    with pytest.raises(ValueError):
        session.export_statement(complete)


def test_preflight_and_checked_export_cli(tmp_path):
    path = tmp_path / "case"

    def command(action, *args):
        proc = subprocess.run(
            [sys.executable, "-m", "grog.v2.session", action, str(path), *args],
            capture_output=True, text=True, timeout=15,
        )
        assert proc.returncode == 0, proc.stderr
        return json.loads(proc.stdout)

    preflight = command("preflight", "--scenario", "gap")
    assert not path.exists()
    run = command("run", "--scenario", "gap")
    result = command("export")
    assert result["manifest_sha256"] == preflight["manifest_sha256"]
    assert result["tip"] == run["tip"] and result["net_cents"] == -22800
