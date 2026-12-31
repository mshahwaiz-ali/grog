"""Development-only trial inventory. Registry outcomes are not verified returns."""

import os
from collections import defaultdict
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

from grog.domain.ids import canonical_json
from grog.v2.research import Evidence, Outcome, Phase, Registry


@dataclass(frozen=True, slots=True)
class Inventory:
    digest: str
    cells: int
    missing: int
    attempts: int
    active: int
    failed: int
    aborted: int
    complete: int
    repeated_cells: int
    foreign_parents: int


def _key(manifest):
    return (manifest.fold, manifest.phase, manifest.profile, dict(manifest.pins)["strategy"])


def export_inventory(registry: Registry, expected_tip: str, path: Path) -> Inventory:
    """Stream a full fold matrix from one checked snapshot, never selecting a winner."""
    if path.suffix != ".jsonl":
        raise ValueError("inventory JSONL required")
    plan = registry.plan
    view = registry.view(expected_tip)
    groups = defaultdict(list)
    parents = {}
    foreign = 0
    for ordinal, attempt in enumerate(view.attempts, 1):
        m = attempt.manifest
        if m.evidence is not Evidence.SYNTHETIC:
            raise ValueError("synthetic inventory only")
        key = _key(m)
        different = m.parent is not None and parents[m.parent] != key
        foreign += int(different)
        parents[m.key] = key
        groups[key].append(dict(ordinal=ordinal, key=m.key, cross_cell_parent=different,
                                **asdict(attempt)))
    digest = sha256()
    cells = missing = repeated = 0
    with NamedTemporaryFile(dir=path.parent) as out:
        def emit(data):
            line = canonical_json(data).encode("ascii") + b"\n"
            digest.update(line)
            out.write(line)

        emit(dict(schema="synthetic-inventory-v1", plan=plan.key, tip=view.tip,
                  primary=plan.primary, attempts=len(view.attempts)))
        for fold in range(len(plan.folds)):
            for phase in Phase:
                part = plan.partition(phase, fold)
                for profile in plan.profiles:
                    for strategy in plan.trials:
                        rows = groups.get((fold, phase, profile, strategy), [])
                        cells += 1
                        missing += int(not rows)
                        repeated += int(len(rows) > 1)
                        emit(dict(fold=fold, phase=phase, profile=profile, strategy=strategy,
                                  partition=asdict(part), attempts=rows))
        out.flush()
        os.fsync(out.fileno())
        os.link(out.name, path)
    outcomes = [a.outcome for a in view.attempts]
    return Inventory(digest.hexdigest(), cells, missing, len(outcomes), outcomes.count(None),
                     outcomes.count(Outcome.FAILED), outcomes.count(Outcome.ABORTED),
                     outcomes.count(Outcome.COMPLETE), repeated, foreign)
