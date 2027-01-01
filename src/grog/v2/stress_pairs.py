"""Precommitted, synthetic-only matched stress diagnostics; no execution authority."""

from dataclasses import asdict, dataclass
from fractions import Fraction

from grog.domain.ids import canonical_json, sha256_hex
from grog.v2.evaluation import Friction, Stress


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _pin(value):
    _require(type(value) is str and len(value) == 64
             and not set(value) - set("0123456789abcdef"), "stress design pin")


def _hash(value):
    return sha256_hex(canonical_json(value).encode("ascii"))


def shock_dimensions(reference, stressed):
    """Exact named dimensions; refuse an improvement masked by a different shock."""
    _require(type(reference) is Friction and type(stressed) is Friction,
             "stress friction")
    severity = {Stress.BASE: 0, Stress.ADVERSE: 1, Stress.SEVERE: 2}
    before = Fraction(reference.depth_num, reference.depth_den)
    after = Fraction(stressed.depth_num, stressed.depth_den)
    axes = (
        ("spread", severity[reference.case], severity[stressed.case]),
        ("latency", reference.latency_ms, stressed.latency_ms),
        ("quote-age", -reference.max_age_ms, -stressed.max_age_ms),
        ("residual", reference.residual_ticks, stressed.residual_ticks),
        ("depth", -before, -after),
    )
    _require(all(left <= right for _, left, right in axes), "nonadverse stress change")
    _require(before != after or (reference.depth_num, reference.depth_den)
             == (stressed.depth_num, stressed.depth_den), "equivalent depth configuration")
    changed = tuple(name for name, left, right in axes if left != right)
    _require(changed, "unchanged stress")
    return changed


@dataclass(frozen=True, slots=True)
class StressDesign:
    """Bind the ordered pair and full friction values as a new synthetic protocol pin."""

    parent_protocol: str
    reference_profile: str
    stressed_profile: str
    reference: Friction
    stressed: Friction

    def __post_init__(self):
        for pin in (self.parent_protocol, self.reference_profile, self.stressed_profile):
            _pin(pin)
        _require(self.reference_profile != self.stressed_profile, "stress profiles")
        shock_dimensions(self.reference, self.stressed)
        _require(self.reference.case is Stress.BASE, "reference must be BASE")

    @property
    def dimensions(self):
        return shock_dimensions(self.reference, self.stressed)

    @property
    def key(self):
        return _hash(["matched-stress-v1", asdict(self)])

    def check_plan(self, plan):
        _require(plan.protocol == self.key and plan.profiles == tuple(sorted((
            self.reference_profile, self.stressed_profile))), "uncommitted stress design")


def _money(value):
    _require(type(value) is str and 0 < len(value) <= 128, "stress money")
    try:
        amount = Fraction(value)
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError("stress money") from exc
    _require(str(amount) == value, "stress money")
    return amount


def _path(body, terminal_class):
    """Summarize a previously validated terminal, including failed economic evidence."""
    complete = body["outcome"] == "COMPLETE"
    if complete and terminal_class == "no_signal":
        observed = Fraction(0)
    elif "economics" in body and (complete or (terminal_class == "protective_halt"
            and body.get("position") == 0
            and not any(body.get(k) for k in ("pending", "unknown", "unresolved")))):
        observed = _money(body["economics"]["net"])
    else:
        observed = None
    _require(not complete or observed is not None, "missing complete stress economics")
    missed = body.get("missed_execution")
    return dict(outcome=body["outcome"], terminal_class=terminal_class,
                net=None if observed is None else str(observed),
                submitted=None if missed is None else missed["submitted"],
                filled_steps=None if missed is None else missed["filled_steps"],
                missed_steps=None if missed is None else missed["missed_steps"])


def _paired_result(reference, stressed):
    """A signed whole-path difference, never a per-order opportunity estimate."""
    complete = reference["outcome"] == stressed["outcome"] == "COMPLETE"
    single = all(type(path["submitted"]) is int and 0 <= path["submitted"] <= 1
                 for path in (reference, stressed))
    comparable = complete and single
    delta = (_money(reference["net"]) - _money(stressed["net"])) if comparable else None
    reason = None if comparable else "noncomplete path" if not complete else "multi-cycle path"
    return dict(status="compared" if comparable else "insufficient evidence", reason=reason,
                reference=reference, stressed=stressed,
                reference_minus_stressed=None if delta is None else str(delta),
                equal_observed_net=None if delta is None else delta == 0,
                opportunity_net=None, opportunity_in_cash=False, qualified=False)


def _same_controls(left, right, first, second, first_claim, second_claim, design):
    """The manifests and original claim fixtures must isolate only the friction pin."""
    a, b = dict(left.pins), dict(right.pins)
    for name in ("plan", "phase", "fold", "input_digest", "code_tree", "seed", "evidence"):
        _require(getattr(left, name) == getattr(right, name), "stress cell mismatch")
    _require(left.profile == design.reference_profile and right.profile == design.stressed_profile
             and left.parent is None and right.parent is None, "stress registered profiles")
    _require(a.keys() == b.keys() and [k for k in a if a[k] != b[k]] == ["simulator"],
             "stress manifest confound")
    for claim, body, friction in ((first_claim, first, design.reference),
                                  (second_claim, second, design.stressed)):
        _require(claim.get("schema") == "trial-claim-v2"
                 and body.get("friction") == asdict(friction)
                 and body.get("opening_carry") == _hash(["trial-carry-v1", None]),
                 "stress original claim or friction")
    _require(first_claim["fixtures"] == second_claim["fixtures"], "stress opening fixtures")
    _require(first_claim["gate"] != second_claim["gate"], "stress independent stores")
    for key in ("schema", "short_allowed", "simulator", "window", "input_digest", "policy",
                "strategy", "calendar", "event_calendar", "contract_expiry_ms", "capacity",
                "mark_schema", "cost_schema"):
        _require(first.get(key) == second.get(key), "stress report confound")
    _require(first.get("cost_schema") == "cost-attribution-v4", "stress missed entry evidence")


def matched_stress_report(registry, tip, *, artifacts, design):
    """Read all cells of a predeclared independent-account pair, never select a winner.

    The complete registered matrix must precede any FINISH. This is not a
    continuous-account estimate, historical evaluation or sealed-sample reader.
    """
    from grog.v2.comparisons import classify_stored
    from grog.v2.research import Registry, development_cells
    from grog.v2.trial_run import _verify_artifact, _verify_claim
    from grog.v2.trial_study import _matrix

    _require(type(design) is StressDesign and type(registry) is Registry, "stress design")
    plan = registry.plan
    design.check_plan(plan)
    _require(not _matrix(registry, tip, artifacts), "unfinished stress matrix")
    # _matrix has verified unique preregistration, every artifact/claim and predecessor.
    records = {(r.manifest.fold, r.manifest.phase, r.manifest.profile,
                dict(r.manifest.pins)["strategy"]): r for r in registry.view(tip).attempts}
    pairs = []
    for fold, phase, part in development_cells(plan):
        for strategy in plan.trials:
            left = records[fold, phase, design.reference_profile, strategy]
            right = records[fold, phase, design.stressed_profile, strategy]
            first = _verify_artifact(artifacts, left.manifest.key, left, plan)
            second = _verify_artifact(artifacts, right.manifest.key, right, plan)
            a = _verify_claim(registry, left.manifest.key, first)
            b = _verify_claim(registry, right.manifest.key, second)
            _same_controls(left.manifest, right.manifest, first, second, a, b, design)
            found = _paired_result(_path(first, classify_stored(first)),
                                   _path(second, classify_stored(second)))
            pairs.append(dict(fold=fold, phase=phase, strategy=strategy,
                              input_digest=part.digest, reference_artifact=left.artifact,
                              stressed_artifact=right.artifact, **found))
    return dict(schema="matched-stress-v1", plan=plan.key, tip=tip, design=design.key,
                dimensions=list(design.dimensions), pairs=pairs,
                scope="independent-single-cycle", qualified=False, continuity_verified=False,
                ranking=None)
