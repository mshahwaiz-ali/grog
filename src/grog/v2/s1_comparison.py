"""Preregistered separate S1/H1 cells; descriptive evidence, never a ranking."""

from dataclasses import asdict, dataclass, replace
from fractions import Fraction


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


@dataclass(frozen=True, slots=True)
class S1ComparisonDesign:
    """Bind a single logical comparison cell without an invalid Cartesian roster."""

    base: object  # Original one-strategy H1 Plan, before either execution.
    phase: object
    fold: int
    s1_profile: str
    delay_ms: int
    friction: object
    short_allowed: bool
    event_bound: bool = False
    alignment: bool = False
    scored: bool = False
    path_protocol: str | None = None

    def __post_init__(self):
        from grog.v2.evaluation import Friction
        from grog.v2.research import Plan, require_study_capacity
        from grog.v2.s1_replay import strategy_pin
        from grog.v2.strategy import Rule, Strategy

        _require(type(self.base) is Plan and self.base.trials == (Strategy(Rule.S2).key,)
                 and len(self.base.profiles) == 1, "S1 comparison primary")
        self.base.partition(self.phase, self.fold)
        _require(type(self.s1_profile) is str and len(self.s1_profile) == 64
                 and set(self.s1_profile) <= set("0123456789abcdef")
                 and self.s1_profile != self.base.profiles[0], "S1 comparison profile")
        strategy_pin(self.delay_ms)
        _require(type(self.friction) is Friction and type(self.short_allowed) is bool
                 and type(self.event_bound) is bool and type(self.alignment) is bool
                 and type(self.scored) is bool and (not self.scored or self.alignment),
                 "S1 comparison execution")
        if self.path_protocol is not None:
            from grog.v2.research import Phase, _pin

            _pin(self.path_protocol)
            _require(self.scored and self.phase is Phase.FORWARD, "linked scoring design")
        require_study_capacity(2)

    @property
    def key(self):
        from grog.v2.domain import _digest

        schema = "separate-s1-h1-warmup-v1" if self.alignment else "separate-s1-h1-cell-v1"
        if self.scored:
            schema = "separate-s1-h1-scored-v1"
        payload = [schema, self.base.key, self.phase, self.fold,
                   self.s1_profile, self.delay_ms, asdict(self.friction),
                   self.short_allowed, self.event_bound]
        if self.path_protocol is not None:
            return _digest(["linked-scored-cell-v1", self.path_protocol, payload])
        return _digest(payload)

    def plan(self, role):
        from grog.v2.s1_replay import strategy_pin

        _require(role in ("H1", "S1"), "S1 comparison role")
        if role == "H1":
            return replace(self.base, protocol=self.key)
        strategy = strategy_pin(self.delay_ms)
        # Plan.primary is a required local registry field, not promotion of S1.
        return replace(self.base, protocol=self.key, trials=(strategy,), primary=strategy,
                       profiles=(self.s1_profile,))


def _original(path, stores):
    _require(path.is_file() and not path.is_symlink(), "S1 comparison original store")
    stat = path.stat()
    identity = stat.st_dev, stat.st_ino
    _require(identity not in stores, "reused S1 comparison store")
    stores.add(identity)


def _record(registry, tip, design, role):
    from grog.v2.research import Evidence, Registry
    from grog.v2.trial_entry import simulator_pin

    _require(type(registry) is Registry and registry.plan == design.plan(role),
             "uncommitted S1 comparison plan")
    records = registry.view(tip).attempts
    _require(len(records) == 1, "S1 comparison cell roster")
    record, = records
    m = record.manifest
    s1 = role == "S1"
    expected = simulator_pin(design.friction, design.short_allowed, checked=True,
                             s1=s1, repeat=s1, event_bound=design.event_bound,
                             common_scored=design.scored)
    _require(m.phase is design.phase and m.fold == design.fold and m.parent is None
             and m.evidence is Evidence.SYNTHETIC and dict(m.pins)["simulator"] == expected,
             "S1 comparison registered execution")
    m.check(registry.plan)
    return record


def _controls(left, right, *, linked=False):
    a, b = left.manifest, right.manifest
    _require(all(getattr(a, k) == getattr(b, k) for k in (
        "phase", "fold", "input_digest", "code_tree", "seed", "evidence")),
        "S1 comparison cell confound")
    differences = [k for k, value in a.pins if value != dict(b.pins)[k]]
    _require(differences == ["simulator", "strategy"]
             or (linked and differences == ["policy", "simulator", "strategy"]),
             "S1 comparison economic confound")


def _side(registry, tip, record, item, design, role, stores):
    from grog.v2.continuous_performance import WindowEvidence
    from grog.v2.domain import _digest
    from grog.v2.trial_entry import s1_model
    from grog.v2.trial_run import _identity
    from grog.v2.window_performance import _performance_evidence

    row = dict(role="primary" if role == "H1" else "diagnostic", attempt=record.manifest.key,
               outcome=record.outcome, reason=record.reason, artifact=record.artifact,
               coverage="missing original evidence", performance=None,
               opening=None, closing=None, currency=None, decisions=None)
    if item is None:
        return row, None
    _require(type(item) is WindowEvidence and item.registry is registry
             and item.expected_tip == tip and item.attempt == record.manifest.key,
             "S1 comparison evidence binding")
    if record.outcome is None:
        return row | {"coverage": "unfinished"}, None
    _original(item.gate.path, stores)
    _require(item.gate.policy.key == dict(record.manifest.pins)["policy"],
             "S1 comparison original policy")
    report, proof = _performance_evidence(
        registry, item.attempt, expected_tip=tip, artifacts=item.artifacts, gate=item.gate,
        source=item.source, sessions=item.sessions, segments=item.segments,
        event_calendar=item.event_calendar)
    body, claim = proof["body"], proof["claim"]
    s1 = role == "S1"
    schema = "checked-s1-result-v1" if s1 else "checked-h1-result-v1"
    model = s1_model(repeat=True, event_bound=design.event_bound) if s1 else None
    _require(body["schema"] == schema and body.get("simulator") == model
             and body.get("friction") == asdict(design.friction)
             and body.get("short_allowed") is design.short_allowed
             and body.get("common_scoring") == (design.key if design.scored else None)
             and (design.path_protocol is not None
                  or body.get("opening_carry") == _digest(["trial-carry-v1", None]))
             and ("event_calendar" in body) == design.event_bound
             and claim.get("schema") == "trial-claim-v2"
             and claim["gate"] == _identity(item.gate.path), "S1 comparison original claim")
    if design.path_protocol is not None:
        from grog.v2.linked_scoring import scoring_cell_pin

        cell = scoring_cell_pin(design, record.manifest, item.gate.policy)
        _require(body.get("linked_scoring") == {"path": design.path_protocol, "cell": cell},
                 "linked comparison original cell")
    else:
        _require("linked_scoring" not in body, "unbound linked comparison")
    row.update(coverage=report["coverage"], performance=report["performance"],
               currency=report.get("currency"), decisions=body.get("decisions"),
               opening=None if "opening" not in proof else str(proof["opening"]),
               closing=None if "cash" not in proof else str(proof["cash"]))
    return row, body


def _describe(left, right, *, linked=False):
    """Keep realized results but never infer equal opportunity from equal dates."""
    complete = all(row["outcome"] == "COMPLETE" and row["performance"] is not None
                   for row in (left, right))
    net = exposure = None
    if complete:
        a, b = left["performance"], right["performance"]
        _require((linked or left["opening"] == right["opening"])
                 and left["currency"] == right["currency"],
                 "S1 comparison opening economics")
        net = str(Fraction(a["totals"]["net"]) - Fraction(b["totals"]["net"]))
        exposure = a["totals"]["exposure_ms"] - b["totals"]["exposure_ms"]
    return dict(status="incomparable" if complete else "insufficient",
                reason="common scored warm-up boundary unverified" if complete
                else "missing or noncomplete original terminal",
                observed_h1_minus_s1_net=net, observed_h1_minus_s1_exposure_ms=exposure,
                paired_net_difference=None, common_scored_start=None, ranking=None,
                qualified=False)


def s1_comparison_report(design, *, registries, expected_tips, evidence):
    """Authenticate independent original cells; preserve deviations and failed losses."""
    _require(type(design) is S1ComparisonDesign, "S1 comparison design")
    roles = ("H1", "S1")
    _require(all(type(x) is dict for x in (registries, expected_tips, evidence))
             and set(registries) == set(expected_tips) == set(roles)
             and set(evidence) <= set(roles), "S1 comparison roster")
    records, stores = {}, set()
    for role in roles:
        registry = registries[role]
        records[role] = _record(registry, expected_tips[role], design, role)
        _original(registry.path, stores)
    linked = design.path_protocol is not None
    _controls(records["H1"], records["S1"], linked=linked)
    rows, bodies = {}, {}
    for role in roles:
        rows[role], bodies[role] = _side(registries[role], expected_tips[role], records[role],
                                        evidence.get(role), design, role, stores)
    if all(bodies.values()):
        a, b = bodies["H1"], bodies["S1"]
        _require(a.get("linked_scoring") == b.get("linked_scoring"),
                 "paired scoring cell mismatch")
        _require(all(a.get(k) == b.get(k) for k in (
            "contract_expiry_ms", "event_calendar", "cost_schema", "mark_schema", "capacity")),
            "S1 comparison report confound")
    for role in roles:
        registries[role].view(expected_tips[role])
    incident = any(r.outcome not in (None, "COMPLETE") for r in records.values())
    part = design.base.partition(design.phase, design.fold)
    return dict(schema="synthetic-s1-h1-comparison-v1", design=design.key,
                phase=design.phase, fold=design.fold, input_digest=part.digest,
                window=asdict(part.window), evidence="SYNTHETIC", paths=rows,
                deviations=("different feature warm-up and entry clocks",
                            "S1 frozen entry band, M5 expiry, stop and target",
                            "H1 channel/ATR entry and trailing/time exits"),
                continuity_verified=False, holdout_access_authorized=False,
                verdict="REJECT" if incident else "INSUFFICIENT",
                **_describe(rows["H1"], rows["S1"], linked=linked))
