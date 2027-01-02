"""Active synthetic operator stop: no fabricated cancellation or reduction fill."""

import json
import sqlite3
from contextlib import closing

import pytest

from grog.v2 import paper_series, research
from grog.v2.lifecycle import Lifecycle, Report
from grog.v2.risk import Gate


def _run(path, pin, observer=lambda _: None):
    return paper_series.start(path, expected_sha256=pin, announce=observer)


def _audit(path):
    with closing(sqlite3.connect(path / "epoch-01" / "account.grogrisk")) as db:
        rows = db.execute("SELECT halted FROM control").fetchone()
        reports = [Report.decode(raw) for (raw,) in db.execute(
            "SELECT body FROM reports ORDER BY seq")]
        return rows[0], reports, db.execute(
            "SELECT at FROM audit WHERE reason='paper operator emergency halt'"
        ).fetchall()


def test_emergency_before_dispatch_contains_without_entry(tmp_path):
    path = tmp_path / "series"
    pin = paper_series.preflight(path)["plan_sha256"]

    def observer(event):
        if event["event"] == "bound":
            with pytest.raises(ValueError, match="record digest mismatch"):
                paper_series.emergency_halt(path, expected_sha256="0" * 64)
            requested = paper_series.emergency_halt(path, expected_sha256=pin)
            assert requested == paper_series.emergency_halt(path, expected_sha256=pin)
            assert requested["emergency_requested"] and not requested["exposure_verified"]

    result = _run(path, pin, observer)
    assert result["state"] == "BLOCKED" and result["emergency_requested"]
    assert result["receipts"][0]["outcome"] == research.Outcome.FAILED
    assert result["report"]["incident"] and result["report"]["performance"] is None
    assert not (path / "epoch-02").exists()
    with closing(sqlite3.connect(path / "epoch-01" / "account.grogrisk")) as db:
        assert db.execute("SELECT halted FROM control").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM attempts").fetchone() == (0,)
    assert paper_series.status(path, expected_sha256=pin)["emergency_requested"]


def test_emergency_after_dispatch_waits_for_ack_and_cancels(tmp_path, monkeypatch):
    path = tmp_path / "series"
    pin = paper_series.preflight(path)["plan_sha256"]
    original = Gate.dispatch

    def dispatch(gate, *args, **kwargs):
        result = original(gate, *args, **kwargs)
        paper_series.emergency_halt(path, expected_sha256=pin)
        return result

    monkeypatch.setattr(Gate, "dispatch", dispatch)
    result = _run(path, pin)
    assert result["state"] == "BLOCKED" and result["emergency_requested"]
    assert result["receipts"][0]["reason"] == "halted"
    assert result["report"]["incident"] and not result["report"]["continuity_verified"]
    assert result["report"]["performance"]["closing"] == "100000"
    assert not (path / "epoch-02").exists()
    halted, reports, stops = _audit(path)
    assert halted and len(stops) == 1
    assert [str(r.action) for r in reports] == ["ACK", "CANCEL_REQUEST", "CANCELLED"]
    assert all(r.deal is None for r in reports)


def test_emergency_held_position_reduces_on_later_quote(tmp_path, monkeypatch):
    path = tmp_path / "series"
    pin = paper_series.preflight(path)["plan_sha256"]
    original = Lifecycle.quote
    requested = []

    def quote(life, source, event, **kwargs):
        result = original(life, source, event, **kwargs)
        if result.position and not requested:
            requested.append(event.stamp.received_time_ms)
            paper_series.emergency_halt(path, expected_sha256=pin)
        return result

    monkeypatch.setattr(Lifecycle, "quote", quote)
    result = _run(path, pin)
    assert result["state"] == "BLOCKED" and result["emergency_requested"]
    assert result["receipts"][0]["reason"] == "halted"
    assert result["report"]["incident"]
    assert result["report"]["performance"]["totals"]["trips"] == 1
    assert not (path / "epoch-02").exists()
    halted, reports, stops = _audit(path)
    assert halted and stops == [(requested[0],)]
    entries = [r for r in reports if str(r.action) == "ENTRY"]
    reductions = [r for r in reports if str(r.action) == "REDUCE"]
    exits = [r for r in reports if str(r.action) in ("STOP", "EXIT")]
    assert len(entries) == len(reductions) == len(exits) == 1
    assert entries[0].at == reductions[0].at == requested[0] < exits[0].at
    assert reductions[0].deal is None and exits[0].deal is not None
    receipt = result["receipts"][0]
    body = json.loads((path / "epoch-01" / "artifacts" / receipt["artifact"]).read_bytes())
    assert body["position"] == body["pending"] == 0 and not body["unknown"]
    assert body["operator_control"] == "paper-emergency-v1"
