"""One-factor synthetic comparisons. They do not rank, qualify or authorize a trial."""

from hashlib import sha256

from grog.v2.domain import _digest
from grog.v2.research import PIN_NAMES, Manifest
from grog.v2.risk import _require
from grog.v2.strategy import CHANNELS, Rule, Strategy

PREDISPATCH_VETO = frozenset({
    "S1 request mismatch",
    "account_stale",
    "aggregate_risk",
    "ambiguous or blocked READY",
    "daily_floor",
    "decision clock",
    "drawdown_floor",
    "entry",
    "halt",
    "insufficient S1 capacity",
    "insufficient capacity",
    "liquidity",
    "margin_available",
    "margin_cap",
    "no eligible interval",
    "notional",
    "per_entry_risk",
    "profile depth",
    "profile freshness",
    "profile spread",
    "profile stop",
    "quantity",
    "quote_stale",
    "session",
    "spread",
    "stop_direction",
    "unreserved slippage",
    "unverified decision depth",
    "weekly_floor",
})
PROFILE_STOP = sha256(b"profile stop").hexdigest()
_CELL = ("plan", "phase", "fold", "input_digest", "code_tree", "seed")
_REPORT_SAME = ("stress", "friction", "policy", "window", "input_digest", "profile")
CONFIRMATORY = Strategy(Rule.S2, 20, 4)
SCAN_AFTER_VETO = "scan-after-veto-v1"
_ZERO_EFFECTS = {
    "position": 0, "pending": 0, "unknown": False, "reservations": 0, "sent": 0,
}


def _pins(manifest):
    return dict(manifest.pins)


def _same_cell(left, right):
    _require(type(left) is Manifest and type(right) is Manifest, "comparison manifests")
    _require(all(getattr(left, name) == getattr(right, name) for name in _CELL),
             "comparison cell")


def _body_factor(body, names):
    if body is None:
        return None
    _require(type(body) is dict, "comparison report")
    return tuple(body.get(name) for name in names)


def strategy_comparison(left, right, left_body=None, right_body=None):
    """Same assumptions and simulator. Only the strategy pin may differ."""
    _same_cell(left, right)
    left_pins, right_pins = _pins(left), _pins(right)
    _require(left_pins["strategy"] != right_pins["strategy"], "strategy identity")
    _require(all(left_pins[name] == right_pins[name] for name in PIN_NAMES if name != "strategy"),
             "strategy confound")
    _require(left.profile == right.profile, "strategy profile")
    if left_body is not None or right_body is not None:
        _require(_body_factor(left_body, _REPORT_SAME) == _body_factor(right_body, _REPORT_SAME),
                 "strategy report confound")
        _require(left_body.get("strategy") != right_body.get("strategy"), "strategy report")
    return {"kind": "strategy", "left": left.key, "right": right.key, "ranking": None}


def stress_comparison(left, right, left_body=None, right_body=None):
    """Same strategy and controls. Only the declared simulator stress may differ."""
    _same_cell(left, right)
    left_pins, right_pins = _pins(left), _pins(right)
    changed = [name for name in PIN_NAMES if left_pins[name] != right_pins[name]]
    _require(changed == ["simulator"], "stress confound")
    if left_body is not None or right_body is not None:
        _require(left_body.get("strategy") == right_body.get("strategy")
                 == left_pins["strategy"], "stress strategy")
        _require(left_body.get("stress") != right_body.get("stress"), "stress identity")
        _require(left_body.get("policy") == right_body.get("policy"), "stress policy")
        _require(left_body.get("window") == right_body.get("window"), "stress window")
    return {"kind": "stress", "left": left.key, "right": right.key, "ranking": None}


def comparison_authority(kind, left, right, left_body=None, right_body=None):
    """A successful isolation still grants no qualification, continuity or rank."""
    if kind == "strategy":
        found = strategy_comparison(left, right, left_body, right_body)
    elif kind == "stress":
        found = stress_comparison(left, right, left_body, right_body)
    else:
        raise ValueError("comparison kind")
    found["qualified"] = False
    found["continuity_verified"] = False
    return found


def shadow_attribution(signals, quantity):
    """Common-size diagnostic. It is not either deployed ledger."""
    _require(type(signals) is tuple and type(quantity) is int and quantity > 0,
             "shadow attribution")
    return {"kind": "common-size-shadow", "deployed": False, "quantity": quantity,
            "signals": len(signals), "qualified": False}


def classify_terminal(body):
    """Machine-readable class. It does not rewrite the stored reason."""
    _require(type(body) is dict, "terminal")
    reason = body.get("reason")
    if reason == "no signal":
        return "no_signal"
    if reason == "reconciled synthetic replay":
        return "reconciled"
    if reason == "halted":
        return "protective_halt"
    if reason in ("unresolved exposure", "unresolved contract expiry"):
        return "unresolved_exposure"
    if reason == "explicit capacity stop":
        return "capacity_stop"
    if reason == "replay timeout":
        return "integrity_failure"
    if reason == "replay validation failed":
        veto = body.get("veto")
        clean = veto in PREDISPATCH_VETO and not body.get("trips")
        return "expected_veto" if clean else "integrity_failure"
    raise ValueError("unclassified terminal")


def classify_stored(body):
    """Read a current or legacy artifact without changing its bytes."""
    if "terminal_class" in body:
        found = classify_terminal(body)
        _require(body["terminal_class"] == found, "terminal class")
        return found
    if (body.get("reason") == "replay validation failed" and not body.get("trips")
            and body.get("error_digest") == PROFILE_STOP):
        return "expected_veto"
    return classify_terminal(body)


def allow_scan_after_veto(*, policy, body, effects):
    """Continue only under the versioned policy after a proven empty book.

    The result is not zero P&L. A failed artifact stays failed.
    """
    _require(policy == SCAN_AFTER_VETO, "unversioned continuation")
    _require(classify_stored(body) == "expected_veto", "not a pre-dispatch veto")
    _require(effects == _ZERO_EFFECTS, "outstanding effects")
    return {"continue": True, "fresh_decision": True, "pnl": None, "qualified": False}


def _h1_strategies():
    found = [Strategy(Rule.S2, channel, atr) for channel in CHANNELS for atr in (3, 4, 5)]
    found.extend(Strategy(rule) for rule in (Rule.EMA, Rule.MOMENTUM, Rule.FLAT))
    _require(len(found) == 12 and found.count(CONFIRMATORY) == 1, "H1 roster")
    return tuple(found)


def planning_cells(*, folds=8):
    """Logical manifest only. This does not replay, register or drop a cell."""
    _require(type(folds) is int and 1 <= folds <= 128, "roster folds")
    cells = []
    for fold in range(folds):
        for phase in ("TRAIN", "FORWARD"):
            for scenario in ("BASE", "ADVERSE", "SEVERE"):
                group = (fold, phase, scenario)
                for strategy in _h1_strategies():
                    cells.append({
                        "fold": fold, "phase": phase, "scenario": scenario,
                        "strategy": strategy.key, "rule": strategy.rule.value,
                        "model": "checked-h1-v4", "group": group,
                        "role": "primary" if strategy == CONFIRMATORY else "registered",
                        "confirmatory": strategy == CONFIRMATORY,
                    })
                cells.append({
                    "fold": fold, "phase": phase, "scenario": scenario,
                    "strategy": "S1", "rule": "S1", "model": "checked-s1-repeat-v1",
                    "group": group, "role": "diagnostic", "confirmatory": False,
                    "references": group,
                })
    return tuple(cells)


def enumerate_roster(cells):
    """Detect collisions, multiple primaries and unsupported execution pairs."""
    _require(type(cells) is tuple and cells, "roster")
    seen = {}
    primaries = {}
    unsupported = []
    for cell in cells:
        key = (cell["fold"], cell["phase"], cell["strategy"], cell["model"], cell["scenario"])
        _require(key not in seen, "roster collision")
        seen[key] = cell
        s1 = str(cell["model"]).startswith("checked-s1")
        if s1 == (cell["rule"] != "S1") or (cell["role"] == "primary" and s1):
            unsupported.append(key)
        if cell["role"] == "diagnostic" and cell.get("references") != cell["group"]:
            unsupported.append(key)
        if cell["role"] == "primary":
            primaries.setdefault(cell["group"], []).append(key)
    groups = {cell["group"] for cell in cells}
    missing = [group for group in groups if len(primaries.get(group, ())) != 1]
    _require(not missing and not unsupported, "unsupported roster")
    h1 = sum(cell["model"] == "checked-h1-v4" for cell in cells)
    return {"schema": "study-roster-v1", "cells": len(cells), "h1": h1,
            "s1": len(cells) - h1, "groups": len(groups), "primary": "S2(20,2)",
            "replayed": False, "qualified": False}


def evidence_authority(body, manifest, plan):
    """Recompute the shared terminal contract. Inconsistency grants nothing."""
    from grog.v2.trial_run import _validate_terminal

    _validate_terminal(body, manifest, plan)
    return {"qualified": False, "continuity_verified": False, "ranking": None,
            "terminal_class": classify_stored(body)}


def legacy_matrix_size(folds, profiles, trials):
    """Cartesian coverage used by an already registered legacy study."""
    _require(type(folds) is int and folds > 0, "legacy folds")
    _require(type(profiles) is tuple and type(trials) is tuple and profiles and trials,
             "legacy roster")
    return folds * 2 * len(profiles) * len(trials)


def adjacent_grid(center, neighbors):
    """Keep the confirmatory center fixed. A neighbor is not promoted."""
    _require(type(center) is Strategy and type(neighbors) is tuple and neighbors,
             "adjacent grid")
    _require(all(type(item) is Strategy and item != center for item in neighbors),
             "adjacent grid")
    return {"center": center.key, "neighbors": tuple(item.key for item in neighbors),
            "selected": None, "qualified": False}


def measure_cell(execute):
    """Time one cell in this process. The roster is not replayed and the figure is not isolated."""
    import resource
    import time

    _require(callable(execute), "cell measurement")
    started = time.perf_counter()
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    execute()
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    after = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {"schema": "cell-resource-v1", "elapsed_ms": elapsed_ms,
            "max_rss_kb": max(before, after), "isolated": False,
            "roster_replayed": False, "qualified": False}


def roster_budget(cells, *, available_bytes, per_cell_bytes):
    """Admit no cell whose cost was not measured, and no cell past the memory budget.

    Admission is not replay. Chunking stays off and the caps are not raised.
    """
    found = enumerate_roster(cells)
    _require(type(available_bytes) is int and available_bytes >= 0, "roster budget")
    if per_cell_bytes is None:
        return {"schema": "roster-budget-v1", "status": "explicit capacity stop",
                "reason": "unmeasured cell", "admitted": 0, "cells": found["cells"],
                "replayed": False, "chunking": False, "qualified": False}
    _require(type(per_cell_bytes) is int and per_cell_bytes > 0, "roster budget")
    admitted = min(available_bytes // per_cell_bytes, len(cells))
    status = "within_limits" if admitted == len(cells) else "explicit capacity stop"
    return {"schema": "roster-budget-v1", "status": status,
            "reason": None if status == "within_limits" else "memory", "admitted": admitted,
            "cells": found["cells"], "replayed": False, "chunking": False, "qualified": False}


def execution_identity(model, scenario):
    """Reject an H1 strategy paired with an S1 execution identity."""
    _require(model in ("checked-h1-v4", "checked-h1-event-v1", "checked-s1-first-v1",
                       "checked-s1-repeat-v1", "checked-s1-first-event-v1",
                       "checked-s1-repeat-event-v1"),
             "execution model")
    _require(scenario in ("BASE", "ADVERSE", "SEVERE"), "scenario")
    return _digest(["execution-roster-v1", model, scenario])
