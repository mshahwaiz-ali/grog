"""Preregistered reference-fill valuation; not a hypothetical execution or cash flow."""

from dataclasses import dataclass, replace
from fractions import Fraction


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


@dataclass(frozen=True, slots=True)
class OpportunityDesign:
    """Commit the fixed valuation convention alongside the matched stress design."""

    stress: object

    def __post_init__(self):
        from grog.v2.stress_pairs import StressDesign

        _require(type(self.stress) is StressDesign, "opportunity design")

    @property
    def key(self):
        from grog.v2.stress_pairs import _hash

        return _hash(["matched-opportunity-reference-pro-rata-v1", self.stress.key])


def reference_allocation(quantity, missed, gross, fees):
    """Exact signed allocation of an observed reference trip, not marginal execution."""
    _require(type(quantity) is int and type(missed) is int
             and 0 <= missed <= quantity <= (1 << 63) - 1 and quantity > 0,
             "opportunity quantity")
    _require(type(gross) is Fraction and type(fees) is Fraction and fees >= 0,
             "opportunity money")
    share = Fraction(missed, quantity)
    return dict(opportunity_gross=str(gross * share), opportunity_fees=str(fees * share),
                opportunity_net=str((gross - fees) * share))


def _side(registry, tip, artifacts, record, item, stores):
    from grog.v2.continuous_performance import WindowEvidence
    from grog.v2.missed_execution import archived_missed_entries, missed_entries
    from grog.v2.window_performance import _performance_evidence

    row = dict(artifact=record.artifact, outcome=record.outcome, reason=record.reason,
               net=None, gross=None, fees=None, missed_steps=None, requested_steps=None,
               filled_steps=None, submitted=None, coverage="missing original evidence")
    if item is None:
        return row, None
    _require(type(item) is WindowEvidence and item.registry is registry
             and item.attempt == record.manifest.key and item.expected_tip == tip
             and item.artifacts == artifacts, "opportunity evidence binding")
    path = item.gate.path
    _require(path.is_file() and not path.is_symlink(), "opportunity original store")
    stat = path.stat()
    identity = stat.st_dev, stat.st_ino
    _require(identity not in stores, "reused opportunity store")
    stores.add(identity)
    report, proof = _performance_evidence(
        registry, item.attempt, expected_tip=tip, artifacts=artifacts, gate=item.gate,
        source=item.source, sessions=item.sessions, event_calendar=item.event_calendar,
        segments=item.segments)
    _require(proof["body"]["schema"] == "checked-h1-result-v1", "opportunity H1 evidence")
    row["coverage"] = report["coverage"]
    if report["performance"] is not None:
        history = proof["history"]
        missed = missed_entries(()) if history is None else archived_missed_entries(history)
        _require(missed == proof["body"].get("missed_execution"), "opportunity archive quantities")
        totals = report["performance"]["totals"]
        row.update({k: totals[k] for k in ("net", "gross", "fees")})
        row.update({k: missed[k] for k in ("missed_steps", "requested_steps", "filled_steps",
                                          "submitted")})
        row["currency"] = report["currency"]
    return row, proof


def _value(left, right, a, b, fee):
    result = dict(status="insufficient", reason=None, opportunity_gross=None,
                  opportunity_fees=None, opportunity_net=None, reference_steps=None,
                  opportunity_in_cash=False, qualified=False)
    if a is None or b is None:
        return result | dict(reason="missing original evidence")
    if (left["outcome"] != "COMPLETE" or right["outcome"] != "COMPLETE"
            or left["net"] is None or right["net"] is None):
        return result | dict(reason="noncomplete or unreconciled path")
    if right["missed_steps"] == 0:
        return result | dict(status="no miss", opportunity_gross="0", opportunity_fees="0",
                             opportunity_net="0")
    if left["submitted"] != 1 or right["submitted"] != 1:
        return result | dict(reason="not a matched single-cycle entry")
    reference, = a["history"].cycles
    stressed, = b["history"].cycles
    x, y = reference.closed, stressed.closed
    same = ((x.request.intent, x.request.side, x.request.expiry, reference.created_at,
             x.attempted_at, replace(x.snapshot, evidence=None)) ==
            (y.request.intent, y.request.side, y.request.expiry, stressed.created_at,
             y.attempted_at, replace(y.snapshot, evidence=None)))
    if not same:
        return result | dict(reason="different entry decision or opening account")
    qty = left["filled_steps"]
    if qty != left["requested_steps"] or right["requested_steps"] > qty:
        return result | dict(reason="insufficient fully filled reference quantity")
    fees = Fraction(left["fees"])
    if fees != qty * fee:
        return result | dict(reason="nonlinear or revised reference charges")
    allocation = reference_allocation(qty, right["missed_steps"], Fraction(left["gross"]), fees)
    return result | allocation | dict(status="priced reference allocation", reference_steps=qty)


def missed_opportunity_report(registry, tip, *, artifacts, design, evidence):
    """Read every registered pair; only original, reconciled single-cycle matches are priced.

    The reference execution is a benchmark, not a claim that its fills could have
    occurred on the stressed path. Missing quantities and actual cash stay distinct.
    """
    from grog.v2.research import Registry, development_cells
    from grog.v2.stress_pairs import _same_controls
    from grog.v2.trial_study import _matrix

    _require(type(registry) is Registry and type(design) is OpportunityDesign,
             "opportunity configuration")
    stress = design.stress
    plan = registry.plan
    _require(plan.protocol == design.key and plan.profiles == tuple(sorted((
        stress.reference_profile, stress.stressed_profile))), "uncommitted opportunity design")
    _require(not _matrix(registry, tip, artifacts), "unfinished opportunity matrix")
    records = registry.view(tip).attempts
    _require(type(evidence) is dict and set(evidence) <= {r.manifest.key for r in records},
             "opportunity evidence roster")
    cells = {(r.manifest.fold, r.manifest.phase, r.manifest.profile,
              dict(r.manifest.pins)["strategy"]): r for r in records}
    rows, stores = [], set()
    for fold, phase, part in development_cells(plan):
        for strategy in plan.trials:
            left = cells[fold, phase, stress.reference_profile, strategy]
            right = cells[fold, phase, stress.stressed_profile, strategy]
            l_item, r_item = (evidence.get(r.manifest.key) for r in (left, right))
            a, ap = _side(registry, tip, artifacts, left, l_item, stores)
            b, bp = _side(registry, tip, artifacts, right, r_item, stores)
            fee = None
            if ap is not None and bp is not None:
                _same_controls(ap["manifest"], bp["manifest"], ap["body"], bp["body"],
                               ap["claim"], bp["claim"], stress)
                policy = l_item.gate.policy
                fee = policy.round_trip_fee * Fraction(policy.book.quantum)
            rows.append(dict(fold=fold, phase=phase, strategy=strategy, input_digest=part.digest,
                             reference=a, stressed=b, **_value(a, b, ap, bp, fee)))
    registry.view(tip)
    return dict(schema="synthetic-missed-opportunity-v1", design=design.key, tip=tip,
                basis="pro-rata observed matched reference net; not marginal execution",
                scope="submitted missing quantity only; no unsubmitted signals or cash effect",
                pairs=rows, ranking=None, qualified=False, opportunity_in_cash=False,
                holdout_access_authorized=False,
                verdict="REJECT" if any(r.outcome != "COMPLETE" for r in records)
                else "INSUFFICIENT")
