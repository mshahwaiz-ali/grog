"""Single-account paper launcher: bounded synthetic receipts and fail-closed recovery."""

import pytest

from grog.v2 import paper, research, trial_run


def _start(path, scenario="breakout"):
    pin = paper.preflight(path, scenario)["plan_sha256"]
    events = []
    result = paper.start(path, scenario, expected_sha256=pin, announce=events.append)
    return pin, events, result


def test_preflight_no_writes_and_wrong_pin_refused(tmp_path):
    path = tmp_path / "paper"
    # The autouse isolated_home fixture has already created tmp_path/home.
    before = set(tmp_path.rglob("*"))
    first = paper.preflight(path, "breakout")
    assert first == paper.preflight(path, "breakout")
    assert not first["qualified"] and not first["external_entry_enabled"]
    assert set(tmp_path.rglob("*")) == before
    with pytest.raises(ValueError, match="plan digest mismatch"):
        paper.start(path, "breakout", expected_sha256="0" * 64, announce=lambda _: None)
    assert not path.exists()
    with pytest.raises(ValueError, match="synthetic scenario"):
        paper.preflight(path, "live")
    assert set(tmp_path.rglob("*")) == before


def test_breakout_fill_receipt_and_duplicate_refusal(tmp_path):
    path = tmp_path / "paper"
    pin, events, result = _start(path)
    report = result["report"]
    assert result["receipt"]["outcome"] == research.Outcome.COMPLETE
    assert result["receipt"]["reason"] == "reconciled synthetic replay"
    assert report["cash"] == "499961/5" and len(report["trips"]) == 1
    assert report["position"] == report["pending"] == 0 and not report["unknown"]
    assert not report["qualified"]
    assert [event["event"] for event in events] == ["before-replay", "prepared"]
    assert events[1]["receipt"] == result["receipt"]
    assert paper.status(path, expected_sha256=pin,
                        registry_tip=result["receipt"]["tip"]) == result
    with pytest.raises(ValueError, match="new paper directory"):
        paper.start(path, "breakout", expected_sha256=pin, announce=lambda _: None)
    with pytest.raises(ValueError, match="independent tip mismatch"):
        paper.status(path, expected_sha256=pin, registry_tip=events[0]["registry_tip"])


def test_quiet_no_invented_fills(tmp_path):
    _, _, result = _start(tmp_path / "paper", "quiet")
    assert result["receipt"]["outcome"] == research.Outcome.COMPLETE
    assert result["receipt"]["reason"] == "no signal"
    assert not result["report"]["trips"] and not result["qualified"]


def test_exact_prepared_recovery_never_replays(tmp_path, monkeypatch):
    path = tmp_path / "paper"
    pin = paper.preflight(path, "breakout")["plan_sha256"]
    events = []

    def lost_finish(*args, **kwargs):
        raise RuntimeError("injected before FINISH")

    with monkeypatch.context() as patch:
        patch.setattr(paper, "commit_trial", lost_finish)
        with pytest.raises(RuntimeError, match="before FINISH"):
            paper.start(path, "breakout", expected_sha256=pin, announce=events.append)
    before, prepared = events
    options = dict(expected_sha256=pin, registry_tip=before["registry_tip"])
    assert paper.status(path, **options)["state"] == "UNFINISHED"
    with pytest.raises(ValueError, match="recovery claim pin"):
        paper.recover(path, **options, claim_sha256="0" * 64)

    def forbidden(*args, **kwargs):
        pytest.fail("recovery must never enter replay")

    monkeypatch.setattr(trial_run, "_replay", forbidden)
    found = paper.recover(path, **options, claim_sha256=before["claim_sha256"])
    assert found["receipt"] == prepared["receipt"]
    assert paper.status(path, expected_sha256=pin,
                        registry_tip=found["receipt"]["tip"]) == found


def test_interrupted_unprepared_claim_contained(tmp_path, monkeypatch):
    path = tmp_path / "paper"
    pin = paper.preflight(path, "breakout")["plan_sha256"]
    events = []

    def interrupted(*args, **kwargs):
        raise RuntimeError("injected before replay")

    monkeypatch.setattr(trial_run, "_replay", interrupted)
    with pytest.raises(RuntimeError, match="before replay"):
        paper.start(path, "breakout", expected_sha256=pin, announce=events.append)
    assert len(events) == 1
    result = paper.recover(path, expected_sha256=pin, registry_tip=events[0]["registry_tip"],
                           claim_sha256=events[0]["claim_sha256"])
    assert result["receipt"]["outcome"] == research.Outcome.FAILED
    assert result["report"]["halted"] and result["report"]["unresolved"]
    assert not result["qualified"]
