"""Standalone local market launch: pinned input, explicit arm and operator recovery."""

import json
from dataclasses import replace

import pytest

from grog.v2 import market_cli, market_supervisor
from grog.v2.market_cli import LaunchConfig, operate, preflight, start
from grog.v2.market_supervisor import LocalInbox


class Pace:
    def __init__(self, monkeypatch):
        self.ns = 0
        monkeypatch.setattr(market_supervisor, "monotonic_ns", lambda: self.ns)
        monkeypatch.setattr(LocalInbox, "_wait", self.wait)

    def wait(self, snapshot, milliseconds):
        self.ns += milliseconds * 1_000_000


def launch(path, scenario, monkeypatch):
    config = LaunchConfig(scenario, 500)
    plan = preflight(path, config)
    pins = []
    Pace(monkeypatch)
    outcome = start(
        path, config, expected_sha256=plan["plan_sha256"], arm=True, announce=pins.append,
    )
    assert [row["event"] for row in pins] == ["local-plan", "before-local-arm"]
    assert all(row["plan_sha256"] == plan["plan_sha256"] for row in pins)
    assert pins[0]["input_sha256"] == plan["input_sha256"]
    return plan["plan_sha256"], outcome


def original_bytes(path):
    return {p.name: p.read_bytes() for p in path.iterdir() if p.is_file()}


def test_preflight_and_explicit_arm(tmp_path):
    path = tmp_path / "run"
    config = LaunchConfig("protective-stop", 500)
    plan = preflight(path, config)
    assert plan == preflight(path, config)
    assert plan["state"] == "PREFLIGHT_ONLY"
    assert plan["mode"] == "LOCAL_TEST" and not plan["qualified"]
    assert not plan["external_entry_enabled"] and not plan["quota_verified"]
    assert plan["input_count"] == 103 and plan["assumptions"]["opening_cash"] == "100000"
    assert not path.exists()
    assert preflight(path, replace(config, step_ms=1000))["plan_sha256"] != plan["plan_sha256"]
    with pytest.raises(ValueError, match="explicit local paper arm"):
        start(path, config, expected_sha256=plan["plan_sha256"], arm=False, announce=print)
    with pytest.raises(ValueError, match="plan digest mismatch"):
        start(path, config, expected_sha256="f" * 64, arm=True, announce=print)
    assert not path.exists()


@pytest.mark.parametrize("scenario,step", [("live", 500), ("protective-stop", True),
                                          ("open-eof", 499), ("open-eof", 5001)])
def test_invalid_config(scenario, step):
    with pytest.raises(ValueError):
        LaunchConfig(scenario, step)


def test_standalone_protected_stop_and_read_only_status(tmp_path, monkeypatch):
    path = tmp_path / "complete"
    pin, outcome = launch(path, "protective-stop", monkeypatch)
    assert outcome["mode"] == "LOCAL_TEST" and not outcome["qualified"]
    assert outcome["processed"] == 2 and outcome["remaining"] == 0
    terminal = outcome["result"]
    assert terminal is not None and terminal["proof"]["position"] == 0
    assert terminal["receipt_sequence"] == 103 and outcome["timer_ticks"] > 0
    before = original_bytes(path)
    status = operate(path, "status", expected_sha256=pin)
    assert status["publication"] == "COMPLETED" and status["attempts"] == 1
    assert status["position"] == 0 and status["reserved"] == 0
    assert status["ledger_tip"] == terminal["ledger_tip"]
    recovered = operate(path, "recover", expected_sha256=pin)
    assert recovered["publication"]["proof"] == terminal["proof"]
    assert recovered["publication"]["ledger_tip"] == terminal["ledger_tip"]
    assert original_bytes(path) == before
    with pytest.raises(ValueError, match="new local run directory"):
        start(path, LaunchConfig("protective-stop", 500), expected_sha256=pin,
              arm=True, announce=print)


def test_standalone_open_eof_preserves_exposure(tmp_path, monkeypatch):
    path = tmp_path / "open"
    pin, outcome = launch(path, "open-eof", monkeypatch)
    assert outcome["result"] is None and outcome["processed"] == 1
    assert outcome["reason"] == "local shutdown drain expired"
    status = operate(path, "status", expected_sha256=pin)
    assert status["halted"] and status["attempts"] == 1
    assert status["position"] == status["protected"] == 2
    assert status["reserved"] > 0 and status["publication"] == "RECONCILIATION_REQUIRED"
    contained = operate(path, "contain", expected_sha256=pin)
    assert contained["position"] == status["position"] and contained["attempts"] == 1
    with pytest.raises(ValueError, match="no independently prepared local terminal"):
        operate(path, "recover", expected_sha256=pin)


def test_standalone_original_input_and_plan_required(tmp_path, monkeypatch):
    path = tmp_path / "run"
    pin, _ = launch(path, "protective-stop", monkeypatch)
    with pytest.raises(ValueError, match="record digest mismatch"):
        operate(path, "status", expected_sha256="f" * 64)
    (path / "input.jsonl").write_bytes(b"changed")
    with pytest.raises(ValueError, match="original local input changed"):
        operate(path, "status", expected_sha256=pin)


def test_stop_during_warmup_never_arms(tmp_path):
    path = tmp_path / "stopped"
    config = LaunchConfig("protective-stop", 500)
    pin = preflight(path, config)["plan_sha256"]
    with pytest.raises(ValueError, match="stopped before arm"):
        start(path, config, expected_sha256=pin, arm=True, announce=print,
              stop_requested=lambda: True)
    assert (path / "input.jsonl").is_file()
    assert not (path / "account.grogrisk").exists()
    with pytest.raises(ValueError, match="new local run directory"):
        start(path, config, expected_sha256=pin, arm=True, announce=print)


def test_cli_preflight_and_unarmed_start(tmp_path, monkeypatch, capsys):
    path = tmp_path / "cli"
    monkeypatch.setattr("sys.argv", [
        "market_cli", "preflight", str(path), "--scenario", "protective-stop", "--step-ms", "500",
    ])
    assert market_cli.main() == 0
    plan = json.loads(capsys.readouterr().out)
    monkeypatch.setattr("sys.argv", [
        "market_cli", "start", str(path), "--scenario", "protective-stop", "--step-ms", "500",
        "--sha256", plan["plan_sha256"],
    ])
    assert market_cli.main() == 1
    assert "explicit local paper arm required" in capsys.readouterr().err
    assert not path.exists()
