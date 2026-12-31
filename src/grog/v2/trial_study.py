"""Complete, preregistered synthetic development matrices. No ranking or holdout."""

from dataclasses import asdict
from pathlib import Path

from grog.domain.ids import canonical_json
from grog.v2.domain import _digest
from grog.v2.research import (
    MAX_ATTEMPTS,
    Evidence,
    Outcome,
    Registry,
    development_cells,
    require_study_capacity,
)
from grog.v2.risk import _require
from grog.v2.trial_inventory import _key, _result, export_inventory
from grog.v2.trial_run import _claim_path, read_receipt


def _matrix(registry, tip, artifacts):
    """Verify a complete roster and an ordered prefix before allowing more work."""
    plan = registry.plan
    size = len(plan.folds) * 2 * len(plan.trials) * len(plan.profiles)
    _require(size <= MAX_ATTEMPTS, "study too large")
    require_study_capacity(size)
    view = registry.view(tip)
    _require(len(view.attempts) == size, "incomplete study roster")
    cells = {_key(row.manifest): row for row in view.attempts}
    _require(len(cells) == size, "duplicate study cell")
    ordered = tuple(cells[fold, phase, profile, strategy]
                    for fold, phase, _ in development_cells(plan)
                    for profile in plan.profiles for strategy in plan.trials)
    chain = plan.key
    for seq, row in enumerate(view.attempts, 1):
        m = row.manifest
        _require(m.evidence is Evidence.SYNTHETIC and m.parent is None, "study provenance")
        chain = _digest([chain, seq, canonical_json(["BEGIN", asdict(m)])])
    predecessors = {}
    for seq, row in enumerate(ordered, size + 1):
        if row.outcome is None:
            break
        _require(row.outcome in (Outcome.COMPLETE, Outcome.FAILED), "aborted study cell")
        key = row.manifest.key
        predecessors[key] = chain
        payload = [key, row.outcome.value, row.artifact, row.reason]
        chain = _digest([chain, seq, canonical_json(["FINISH", payload])])
    _require(chain == tip, "out-of-order study history")
    for row in ordered[:len(predecessors)]:
        _result(registry, row, artifacts, predecessors)
    return ordered[len(predecessors):]


def run_study(registry, tip, execute, *, artifacts, inventory):
    """Resume only after verified FINISH events. Never retry a claimed cell here."""
    _require(type(registry) is Registry and callable(execute), "study configuration")
    _require(isinstance(artifacts, Path) and artifacts.is_dir() and not artifacts.is_symlink(),
             "study artifacts")
    _require(isinstance(inventory, Path) and inventory.suffix == ".jsonl"
             and not inventory.exists() and not inventory.is_symlink(), "new inventory required")
    remaining = _matrix(registry, tip, artifacts)
    size = 2 * len(registry.plan.folds) * len(registry.plan.trials) * len(registry.plan.profiles)
    for seq, row in enumerate(remaining, 2 * size - len(remaining) + 1):
        m = row.manifest
        claim = _claim_path(registry, m.key)
        _require(not claim.exists() and not claim.is_symlink(), "recover claimed study cell")
        after = execute(registry, m, tip)
        receipt = read_receipt(registry, m.key, expected_tip=after, artifacts=artifacts)
        _require(receipt.outcome in (Outcome.COMPLETE, Outcome.FAILED), "aborted study cell")
        event = [m.key, receipt.outcome.value, receipt.artifact, receipt.reason]
        _require(after == _digest([tip, seq, canonical_json(["FINISH", event])]),
                 "unexpected study writes")
        tip = after
    report = export_inventory(registry, tip, inventory, artifacts=artifacts)
    return tip, report
