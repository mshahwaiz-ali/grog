"""Original-store paper statements and pinned checkpoint reconstruction."""

import sqlite3
from contextlib import closing
from fractions import Fraction
from hashlib import sha256

import pytest

from grog.v2 import paper_report, paper_series, trial_run


def _run(path, pin, events, observer=None):
    def announce(event):
        events.append(event)
        if observer is not None:
            observer(event)

    return paper_series.start(path, expected_sha256=pin, announce=announce)


def _pins(events):
    return {e["window"]: e["receipt"]["tip"] for e in events if e["event"] == "linked"}


def _snapshot(path):
    return {str(p.relative_to(path)): sha256(p.read_bytes()).hexdigest()
            for p in path.rglob("*") if p.is_file()}


def _inspect(path, pin, events, chain_tip=None):
    return paper_report.inspect_series(
        path, expected_sha256=pin, chain_tip=chain_tip or events[-1]["chain_tip"],
        receipt_tips=_pins(events))


def test_complete_statement_matches_original_without_writes(tmp_path, monkeypatch):
    path = tmp_path / "series"
    pin = paper_series.preflight(path)["plan_sha256"]
    events = []

    def observer(event):
        if event["event"] == "series-start":
            with pytest.raises(BlockingIOError):
                _inspect(path, pin, events)

    result = _run(path, pin, events, observer)
    before = _snapshot(path)

    def forbidden(*args, **kwargs):
        pytest.fail("inspection entered order replay")

    monkeypatch.setattr(trial_run, "_replay", forbidden)
    inspected = _inspect(path, pin, events)
    assert inspected["state"] == "VERIFIED_COMPLETE" and not inspected["qualified"]
    assert not inspected["exposure_verified"] and not inspected["reconciliation_required"]
    assert inspected["verified_receipts"] == 3
    assert _snapshot(path) == before
    rows = inspected["statement"]
    assert [Fraction(r["closing"]) for r in rows] == [
        Fraction(499961, 5), Fraction(499961, 5), Fraction(499922, 5)]
    assert [r["trips"] for r in rows] == [1, 0, 1]
    assert [Fraction(r["fees"]) for r in rows] == [8, 0, 8]
    assert sum(Fraction(r["net"]) for r in rows) == Fraction(-78, 5)
    assert inspected["report"]["performance"] == result["report"]["performance"]
    for window in inspected["report"]["windows"]:
        assert window["eligibility"]["expected_bars"] == 101
        assert window["eligibility"]["observed_bars"] == 100
        assert window["eligibility"]["missing_bars"] == 1
        assert window["eligibility"]["qualified"] is False


@pytest.mark.parametrize("damage", ["receipt-tip", "input", "risk", "missing-admission"])
def test_inspection_refuses_original_evidence_drift(tmp_path, damage):
    path = tmp_path / "series"
    pin = paper_series.preflight(path)["plan_sha256"]
    events = []
    _run(path, pin, events)
    options = dict(expected_sha256=pin, chain_tip=events[-1]["chain_tip"],
                   receipt_tips=_pins(events))
    cell = path / "epoch-01"
    if damage == "receipt-tip":
        options["receipt_tips"]["epoch-01"] = "0" * 64
    elif damage == "input":
        source = next((cell / "development").iterdir())
        source.write_bytes(b"damaged")
    elif damage == "risk":
        with closing(sqlite3.connect(cell / "account.grogrisk")) as db, db:
            db.execute("INSERT INTO audit(reason,at) VALUES('tamper',0)")
    else:
        (path / "control" / "admitted-epoch-01.json").unlink()
    before = _snapshot(path)
    with pytest.raises((ValueError, OSError)):
        paper_report.inspect_series(path, **options)
    assert _snapshot(path) == before


def test_open_binding_inspection_preserves_only_verified_prefix(tmp_path, monkeypatch):
    path = tmp_path / "series"
    pin = paper_series.preflight(path)["plan_sha256"]
    events = []
    original = trial_run._replay

    def fail(registry, *args, **kwargs):
        if registry.path.parent.name == "epoch-02":
            raise RuntimeError("interrupted")
        return original(registry, *args, **kwargs)

    monkeypatch.setattr(trial_run, "_replay", fail)
    with pytest.raises(RuntimeError, match="interrupted"):
        _run(path, pin, events)
    before = _snapshot(path)
    inspected = _inspect(path, pin, events)
    assert inspected["state"] == "RECOVERY_REQUIRED"
    assert inspected["open_bound_window"] == "epoch-02"
    assert inspected["reconciliation_required"] and not inspected["exposure_verified"]
    assert inspected["verified_receipts"] == 1 and len(inspected["statement"]) == 1
    assert inspected["report"]["performance"]["closing"] == "499961/5"
    assert not inspected["report"]["continuity_verified"]
    assert _snapshot(path) == before


def test_unbound_admission_is_not_reported_as_untouched(tmp_path):
    path = tmp_path / "series"
    pin = paper_series.preflight(path)["plan_sha256"]
    events = []

    def stop(event):
        if event["event"] == "series-start":
            assert paper_series._admit(path, pin, event["chain_tip"], "epoch-01")
            raise RuntimeError("lost admission")

    with pytest.raises(RuntimeError, match="lost admission"):
        _run(path, pin, events, stop)
    before = _snapshot(path)
    inspected = _inspect(path, pin, events)
    assert inspected["state"] == "RECOVERY_REQUIRED"
    assert inspected["unbound_admission"] == "epoch-01"
    assert inspected["open_bound_window"] is None
    assert inspected["statement"] == [] and inspected["report"]["performance"] is None
    assert _snapshot(path) == before


def test_incident_statement_never_invents_cash(tmp_path):
    path = tmp_path / "series"
    pin = paper_series.preflight(path)["plan_sha256"]
    events = []

    def stop(event):
        if event["event"] == "bound":
            paper_series.emergency_halt(path, expected_sha256=pin)

    _run(path, pin, events, stop)
    before = _snapshot(path)
    inspected = _inspect(path, pin, events)
    assert inspected["state"] == "INCIDENT_RETAINED"
    assert inspected["verified_receipts"] == inspected["incident_stores_verified"] == 1
    assert inspected["statement"] == [] and inspected["report"]["performance"] is None
    assert not inspected["exposure_verified"]
    assert _snapshot(path) == before
    with closing(sqlite3.connect(path / "epoch-01" / "account.grogrisk")) as db, db:
        db.execute("INSERT INTO audit(reason,at) VALUES('tamper',0)")
    with pytest.raises(ValueError, match="incident store mismatch"):
        _inspect(path, pin, events)


def test_reconcile_exact_already_linked_checkpoint(tmp_path, monkeypatch):
    path = tmp_path / "series"
    pin = paper_series.preflight(path)["plan_sha256"]
    events = []

    def lose_link(event):
        if event["event"] == "linked" and event["window"] == "epoch-02":
            raise RuntimeError("lost checkpoint")

    with pytest.raises(RuntimeError, match="lost checkpoint"):
        _run(path, pin, events, lose_link)
    linked = [e for e in events if e["event"] == "linked"]
    first, second = linked
    options = dict(expected_sha256=pin, prior_tip=first["chain_tip"],
                   chain_tip=second["chain_tip"],
                   receipt_tips={"epoch-01": first["receipt"]["tip"]},
                   terminal_tip=second["receipt"]["tip"])
    before = _snapshot(path)

    def forbidden(*args, **kwargs):
        pytest.fail("checkpoint inspection entered order replay")

    monkeypatch.setattr(trial_run, "_replay", forbidden)
    with pytest.raises(ValueError, match="checkpoint link provenance"):
        paper_report.reconcile_checkpoint(path, **(options | {"prior_tip": "0" * 64}))
    result = paper_report.reconcile_checkpoint(path, **options)
    assert result["state"] == "INCOMPLETE"
    assert result["reconciled_window"] == "epoch-02"
    assert result["receipt_tips"] == _pins(events)
    assert result["report"]["linked_windows"] == 2
    assert result["report"]["performance"]["closing"] == "499961/5"
    assert not (path / "epoch-03").exists()
    assert _snapshot(path) == before
