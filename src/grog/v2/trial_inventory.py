"""Development-only trial inventory. Registry outcomes are not verified returns."""

import os
from collections import defaultdict
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

from grog.domain.ids import canonical_json
from grog.v2.research import Evidence, Outcome, Phase, Registry
from grog.v2.trial_run import _validate_terminal, _verify_artifact, _verify_claim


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


def _result(registry, attempt, artifacts, predecessors):
    if attempt.outcome is None:
        return {"state": "ACTIVE"}
    if attempt.outcome is Outcome.ABORTED:
        return {"state": "ABORTED", "verified": False}
    m = attempt.manifest
    body = _verify_artifact(artifacts, m.key, attempt, registry.plan)
    part = registry.plan.partition(m.phase, m.fold)
    required = dict(evidence="SYNTHETIC", input_digest=part.digest, window=asdict(part.window),
                    phase=m.phase, fold=m.fold, profile=m.profile,
                    strategy=dict(m.pins)["strategy"])
    if any(body.get(k) != value for k, value in required.items()) or "claim" not in body:
        raise ValueError("trial result outside registered cell")
    _verify_claim(registry, m.key, body)
    if predecessors[m.key] != body["registry"]:
        raise ValueError("terminal predecessor")
    _validate_terminal(body, m, registry.plan)
    if attempt.outcome is Outcome.COMPLETE and body.get("policy") != dict(m.pins)["policy"]:
        raise ValueError("completed result policy mismatch")
    fields = ("verdict", "criterion", "decisions", "execution", "economics", "marks",
              "halted", "position", "pending", "unknown", "unresolved", "breached_mark_counts",
              "simulator", "cycles", "stress", "error_digest", "expiry_state",
              "contract_expiry_ms", "loss_over_initial_risk", "calendar", "event_calendar",
              "missed_execution")
    return {"state": attempt.outcome, "verified": True,
            **{k: body[k] for k in fields if k in body}}


def export_inventory(registry: Registry, expected_tip: str, path: Path, *,
                     artifacts: Path | None = None) -> Inventory:
    """Stream a full fold matrix from one checked snapshot, never selecting a winner."""
    if path.suffix != ".jsonl":
        raise ValueError("inventory JSONL required")
    plan = registry.plan
    view = registry.view(expected_tip)
    predecessors = registry.finish_predecessors(expected_tip) if artifacts else {}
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
        row = dict(ordinal=ordinal, key=m.key, cross_cell_parent=different, **asdict(attempt))
        if artifacts is not None:
            row["result"] = _result(registry, attempt, artifacts, predecessors)
        groups[key].append(row)
    digest = sha256()
    cells = missing = repeated = 0
    with NamedTemporaryFile(dir=path.parent) as out:
        def emit(data):
            line = canonical_json(data).encode("ascii") + b"\n"
            digest.update(line)
            out.write(line)

        schema = "synthetic-inventory-v1" if artifacts is None else "checked-inventory-v1"
        emit(dict(schema=schema, plan=plan.key, tip=view.tip,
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
