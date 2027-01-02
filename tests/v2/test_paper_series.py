"""Finite single-account continuity and fail-closed series admission."""

from fractions import Fraction

import pytest

from grog.v2 import paper_series, research, trial_run


def _start(path, announce=lambda _: None):
    pin = paper_series.preflight(path)["plan_sha256"]
    return paper_series.start(path, expected_sha256=pin, announce=announce)


def test_series_preflight_is_create_only(tmp_path):
    path = tmp_path / "series"
    before = set(tmp_path.rglob("*"))
    first = paper_series.preflight(path)
    assert first == paper_series.preflight(path)
    assert len(first["roster"]) == 3 and not first["qualified"]
    assert not first["external_entry_enabled"]
    with pytest.raises(ValueError, match="series plan digest mismatch"):
        paper_series.start(path, expected_sha256="0" * 64, announce=lambda _: None)
    assert set(tmp_path.rglob("*")) == before


def test_series_two_fills_and_idle_carry_cash(tmp_path):
    path = tmp_path / "series"
    events = []
    result = _start(path, events.append)
    assert result["state"] == "COMPLETE" and not result["qualified"]
    assert not result["external_entry_enabled"]
    assert [r["reason"] for r in result["receipts"]] == [
        "reconciled synthetic replay", "no signal", "reconciled synthetic replay"]
    report = result["report"]
    assert report["continuity_verified"] and not report["incident"]
    assert report["linked_windows"] == report["authenticated_windows"] == 3
    assert [w["status"] for w in report["windows"]] == ["linked flat terminal"] * 3
    assert report["performance"]["opening"] == "100000"
    assert Fraction(report["performance"]["closing"]) == Fraction(499922, 5)
    assert Fraction(report["performance"]["net"]) == Fraction(-78, 5)
    assert report["performance"]["totals"]["trips"] == 2
    assert [w["report"]["carried"] for w in report["windows"]] == [False, True, True]
    assert [event["event"] for event in events] == [
        "series-start", "bound", "receipt", "linked", "bound", "receipt", "linked",
        "bound", "receipt", "linked"]
    assert events[-1]["chain_tip"] == result["chain_tip"]
    with pytest.raises(ValueError, match="new paper series directory"):
        _start(path)


def test_damaged_prior_receipt_blocks_next_window(tmp_path):
    path = tmp_path / "series"

    def corrupt(event):
        if event["event"] == "linked":
            artifact = path / event["window"] / "artifacts" / event["receipt"]["artifact"]
            artifact.write_bytes(b"damaged")

    with pytest.raises(ValueError):
        _start(path, corrupt)
    assert not (path / "epoch-02").exists()
    assert not (path / "epoch-03").exists()


def test_failed_middle_window_never_opens_suffix(tmp_path, monkeypatch):
    path = tmp_path / "series"
    original = trial_run._replay

    def failure(registry, *args, **kwargs):
        if registry.path.parent.name == "epoch-02":
            raise ValueError("injected replay fault")
        return original(registry, *args, **kwargs)

    monkeypatch.setattr(trial_run, "_replay", failure)
    result = _start(path)
    assert result["state"] == "BLOCKED" and result["report"]["incident"]
    assert not result["report"]["continuity_verified"]
    assert result["receipts"][-1]["outcome"] == research.Outcome.FAILED
    assert result["report"]["windows"][-1]["status"] == "blocked"
    assert not (path / "epoch-03").exists()


def test_interrupted_series_is_never_replayed(tmp_path, monkeypatch):
    path = tmp_path / "series"
    original = trial_run._replay

    def failure(registry, *args, **kwargs):
        if registry.path.parent.name == "epoch-02":
            raise RuntimeError("injected process interruption")
        return original(registry, *args, **kwargs)

    monkeypatch.setattr(trial_run, "_replay", failure)
    events = []
    with pytest.raises(RuntimeError, match="process interruption"):
        _start(path, events.append)
    assert events[-1]["event"] == "bound" and events[-1]["window"] == "epoch-02"
    assert not (path / "epoch-03").exists()
    with pytest.raises(ValueError, match="new paper series directory"):
        _start(path)
