"""One-factor comparisons and the mark-reason gap. No replay of the study matrix."""

from dataclasses import replace

import pytest
from test_research import BASE, FLAT, PLAN

from grog.v2.comparisons import (
    adjacent_grid,
    allow_scan_after_veto,
    classify_stored,
    comparison_authority,
    enumerate_roster,
    legacy_matrix_size,
    planning_cells,
    roster_budget,
    strategy_comparison,
    stress_comparison,
)
from grog.v2.domain import _digest
from grog.v2.marked_statement import audit_mark_reasons, independent_breaches, mark_payload
from grog.v2.research import control_comparison
from grog.v2.strategy import Rule, Strategy
from grog.v2.trial_report import study_report


def _pins(manifest, **changes):
    return tuple((name, changes.get(name, value)) for name, value in manifest.pins)


def test_strategy_and_stress_are_separate_from_the_two_factor_helper():
    flat = replace(BASE, attempt="flat", pins=_pins(BASE, strategy=FLAT))
    stressed = replace(BASE, attempt="stress", pins=_pins(BASE, simulator="b" * 64))
    mixed = replace(BASE, attempt="mixed", pins=_pins(BASE, strategy=FLAT, simulator="b" * 64))
    assert strategy_comparison(BASE, flat)["ranking"] is None
    assert stress_comparison(BASE, stressed)["kind"] == "stress"
    with pytest.raises(ValueError, match="strategy confound"):
        strategy_comparison(BASE, mixed)
    with pytest.raises(ValueError, match="stress confound"):
        stress_comparison(BASE, mixed)
    assert control_comparison(BASE, mixed) == (BASE.key, mixed.key)
    body = {"strategy": dict(BASE.pins)["strategy"], "stress": "BASE", "friction": {"case": "BASE"},
            "policy": "p", "window": {"start": 0}, "input_digest": BASE.input_digest,
            "profile": BASE.profile, "cash": "10"}
    other = {**body, "strategy": FLAT, "cash": "10", "friction": {"case": "BASE", "fee": "1"}}
    with pytest.raises(ValueError, match="strategy report confound"):
        strategy_comparison(BASE, flat, body, other)
    found = comparison_authority("strategy", BASE, flat)
    assert found["qualified"] is False and found["continuity_verified"] is False


def test_roster_enumeration_does_not_replay_or_drop_cells():
    cells = planning_cells()
    report = enumerate_roster(cells)
    assert report == {"schema": "study-roster-v1", "cells": 624, "h1": 576, "s1": 48,
                      "groups": 48, "primary": "S2(20,2)", "replayed": False,
                      "qualified": False}
    assert legacy_matrix_size(8, ("p",) * 3, ("s",) * 12) == 576
    with pytest.raises(ValueError, match="roster collision"):
        enumerate_roster((cells[0], cells[0]))
    extra = {**cells[-1], "role": "primary", "strategy": "S1-extra"}
    with pytest.raises(ValueError, match="unsupported roster"):
        enumerate_roster(cells + (extra,))
    unmeasured = roster_budget(cells, available_bytes=2 * 1024**3, per_cell_bytes=None)
    assert unmeasured["status"] == "explicit capacity stop" and unmeasured["admitted"] == 0
    assert unmeasured["reason"] == "unmeasured cell" and unmeasured["replayed"] is False
    assert unmeasured["chunking"] is False and unmeasured["cells"] == 624
    partial = roster_budget(cells, available_bytes=1000, per_cell_bytes=100)
    assert partial["admitted"] == 10 and partial["status"] == "explicit capacity stop"
    assert partial["replayed"] is False and partial["chunking"] is False
    center = Strategy(Rule.S2, 20, 4)
    grid = adjacent_grid(center, (Strategy(Rule.S2, 20, 3), Strategy(Rule.S2, 20, 5)))
    assert grid["selected"] is None and grid["center"] == center.key
    assert len(grid["neighbors"]) == 2 and center.key not in grid["neighbors"]


def test_expected_veto_is_not_zero_pnl_and_legacy_profile_stop_stays_failed():
    body = {"reason": "replay validation failed", "trips": [], "veto": "profile stop",
            "terminal_class": "expected_veto"}
    assert classify_stored(body) == "expected_veto"
    legacy = {"reason": "replay validation failed", "trips": [],
              "error_digest": __import__("hashlib").sha256(b"profile stop").hexdigest()}
    assert classify_stored(legacy) == "expected_veto"
    decision = allow_scan_after_veto(
        policy="scan-after-veto-v1", body=body,
        effects={"position": 0, "pending": 0, "unknown": False, "reservations": 0, "sent": 0})
    assert decision["pnl"] is None and decision["qualified"] is False
    with pytest.raises(ValueError, match="outstanding effects"):
        allow_scan_after_veto(policy="scan-after-veto-v1", body=body,
                              effects={"position": 1, "pending": 0, "unknown": False,
                                       "reservations": 0, "sent": 0})
    with pytest.raises(ValueError, match="unversioned continuation"):
        allow_scan_after_veto(policy="continue", body=body, effects=decision and {
            "position": 0, "pending": 0, "unknown": False, "reservations": 0, "sent": 0})


def test_mark_v1_digest_ignores_reasons_and_the_auditor_does_not(PLAN=PLAN):
    del PLAN
    state = dict(units=9689, daily_base=9700, weekly_base=9700, peak=10200)
    expected = independent_breaches(**state)
    assert expected == ["hard"]
    assert independent_breaches(units=9690, daily_base=9700, weekly_base=9700, peak=10200) == [
        "hard"]
    row = ["mark-v1", "token", 1, "after", 1, 0, 100, 101, "9689", 10200, expected]
    altered = row[:-1] + [["daily"]]
    assert mark_payload(row, bind_reasons=False) == mark_payload(altered, bind_reasons=False)
    assert _digest(["tip", 5, mark_payload(row, bind_reasons=False)]) == _digest(
        ["tip", 5, mark_payload(altered, bind_reasons=False)])
    assert _digest(["tip", 5, mark_payload(row, bind_reasons=True)]) != _digest(
        ["tip", 5, mark_payload(altered, bind_reasons=True)])
    audit_mark_reasons(row, expected)
    with pytest.raises(ValueError, match="mark reasons"):
        audit_mark_reasons(altered, expected)
    with pytest.raises(ValueError, match="mark reasons"):
        audit_mark_reasons(row[:-1] + [[]], expected)


def test_caller_cannot_set_the_continuity_flag():
    with pytest.raises(ValueError, match="continuity is derived"):
        study_report(None, None, artifacts=None, source=None, calendar=None, continuity=True)
