"""Series stop/admission serialization and explicit original-claim recovery."""

from fractions import Fraction

import pytest

from grog.v2 import paper_series, research, trial_run


def _start(path, pin, events, observer=None):
    def announce(event):
        events.append(event)
        if observer is not None:
            observer(event)

    return paper_series.start(path, expected_sha256=pin, announce=announce)


def _options(pin, events):
    bound = [e for e in events if e["event"] == "bound"][-1]
    linked = [e for e in events if e["event"] == "linked"]
    previous = linked[-1]["chain_tip"] if linked else events[0]["chain_tip"]
    return dict(expected_sha256=pin, prior_tip=previous, chain_tip=bound["chain_tip"],
                receipt_tips={e["window"]: e["receipt"]["tip"] for e in linked},
                registry_tip=bound["registry_tip"])


@pytest.mark.parametrize("when", ["series-start", "bound", "linked"])
def test_persistent_halt_stops_next_admission(tmp_path, when):
    path = tmp_path / "series"
    pin = paper_series.preflight(path)["plan_sha256"]
    events = []

    def observer(event):
        if event["event"] == when:
            status = paper_series.status(path, expected_sha256=pin)
            assert status["writer_active"] and not status["exposure_verified"]
            with pytest.raises(ValueError, match="record digest mismatch"):
                paper_series.halt(path, expected_sha256="0" * 64)
            requested = paper_series.halt(path, expected_sha256=pin)
            assert requested == paper_series.halt(path, expected_sha256=pin)
            assert requested["halt_requested"] and not requested["exposure_verified"]

    result = _start(path, pin, events, observer)
    assert result["state"] == "STOPPED_AT_BOUNDARY" and result["halt_requested"]
    count = 0 if when == "series-start" else 1
    assert len(result["receipts"]) == count
    assert result["report"]["linked_windows"] == count
    assert not (path / "epoch-02").exists()
    assert (path / "epoch-01").exists() == bool(count)
    assert paper_series.status(path, expected_sha256=pin) == dict(
        schema=paper_series.SCHEMA, mode="OFFLINE", qualified=False,
        external_entry_enabled=False, writer_active=False, halt_requested=True,
        emergency_requested=False, observed_admissions=count, planned_windows=3,
        integrity_verified=False, exposure_verified=False)
    with pytest.raises(ValueError, match="new paper series directory"):
        _start(path, pin, [])


def test_interrupted_claim_recovered_without_suffix(tmp_path, monkeypatch):
    path = tmp_path / "series"
    pin = paper_series.preflight(path)["plan_sha256"]
    events = []
    original = trial_run._replay

    def interrupted(registry, *args, **kwargs):
        if registry.path.parent.name == "epoch-02":
            raise RuntimeError("injected interruption")
        return original(registry, *args, **kwargs)

    monkeypatch.setattr(trial_run, "_replay", interrupted)
    with pytest.raises(RuntimeError, match="injected interruption"):
        _start(path, pin, events)
    options = _options(pin, events)
    claim = events[-1]["claim"]

    def forbidden(*args, **kwargs):
        pytest.fail("recovery entered replay")

    monkeypatch.setattr(trial_run, "_replay", forbidden)
    with pytest.raises(ValueError, match="exact receipt prefix"):
        paper_series.resolve_claim(path, **(options | {"receipt_tips": {}}),
                                   claim_sha256=claim)
    with pytest.raises(ValueError, match="recovery claim pin"):
        paper_series.resolve_claim(path, **options, claim_sha256="0" * 64)
    result = paper_series.resolve_claim(path, **options, claim_sha256=claim)
    assert result["state"] == "RECEIPT_READY_STOPPED"
    assert result["receipt"]["outcome"] == research.Outcome.FAILED
    assert result["chain_tip"] == options["chain_tip"]
    linked = paper_series.recover_link(
        path, **(options | {"registry_tip": result["receipt"]["tip"]}), kind="incident")
    assert linked["state"] == "RECOVERED_STOPPED" and linked["report"]["incident"]
    assert linked["report"]["windows"][2]["status"] == "blocked"
    assert Fraction(linked["report"]["performance"]["closing"]) == Fraction(499961, 5)
    assert not (path / "epoch-03").exists()
    assert paper_series.status(path, expected_sha256=pin)["halt_requested"]


def test_committed_receipt_recovery_never_replays(tmp_path, monkeypatch):
    path = tmp_path / "series"
    pin = paper_series.preflight(path)["plan_sha256"]
    events = []

    def observer(event):
        if event["event"] == "receipt" and event["window"] == "epoch-02":
            raise RuntimeError("lost link")

    with pytest.raises(RuntimeError, match="lost link"):
        _start(path, pin, events, observer)
    options = _options(pin, events) | {"registry_tip": events[-1]["registry_tip"]}

    def forbidden(*args, **kwargs):
        pytest.fail("terminal recovery entered replay")

    monkeypatch.setattr(trial_run, "_replay", forbidden)
    with pytest.raises(ValueError, match="recovery predecessor checkpoint"):
        paper_series.recover_link(path, **(options | {"prior_tip": "0" * 64}), kind="terminal")
    result = paper_series.recover_link(path, **options, kind="terminal")
    assert result["state"] == "RECOVERED_STOPPED"
    assert result["receipt"]["reason"] == "no signal"
    assert result["report"]["linked_windows"] == 2
    assert not result["report"]["continuity_verified"]
    assert not result["report"]["incident"] and not result["qualified"]
    assert result["report"]["windows"][2]["status"] == "not started"
    assert Fraction(result["report"]["performance"]["closing"]) == Fraction(499961, 5)
    assert not (path / "epoch-03").exists()
    assert paper_series.status(path, expected_sha256=pin)["halt_requested"]


def test_prepared_claim_recovery_never_resends(tmp_path, monkeypatch):
    path = tmp_path / "series"
    pin = paper_series.preflight(path)["plan_sha256"]
    events = []
    original = trial_run.commit_trial

    def interrupted(registry, *args, **kwargs):
        if registry.path.parent.name == "epoch-02":
            raise RuntimeError("before finish")
        return original(registry, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(trial_run, "commit_trial", interrupted)
        with pytest.raises(RuntimeError, match="before finish"):
            _start(path, pin, events)
    options = _options(pin, events)

    def forbidden(*args, **kwargs):
        pytest.fail("prepared recovery entered replay")

    monkeypatch.setattr(trial_run, "_replay", forbidden)
    result = paper_series.resolve_claim(path, **options, claim_sha256=events[-1]["claim"])
    assert result["receipt"]["outcome"] == research.Outcome.COMPLETE
    linked = paper_series.recover_link(
        path, **(options | {"registry_tip": result["receipt"]["tip"]}), kind="terminal")
    assert linked["report"]["linked_windows"] == 2
    assert linked["report"]["windows"][2]["status"] == "not started"
    assert not (path / "epoch-03").exists()
