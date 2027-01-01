"""Preregistered synthetic BASE H1 inference over authenticated forward accounts."""

from dataclasses import asdict, dataclass, replace
from fractions import Fraction

from grog.domain.ids import canonical_json, sha256_hex
from grog.v2.evaluation import SessionNet, bootstrap
from grog.v2.paired_inference import paired_session_bootstrap

_BLOCKS = (5, 10, 20)
_DRAWS = 10_000
_SEED = 4201


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _pin(value):
    _require(type(value) is str and len(value) == 64
             and set(value) <= set("0123456789abcdef"), "inference pin")


def _hash(value):
    return sha256_hex(canonical_json(value).encode("ascii"))


@dataclass(frozen=True, slots=True)
class ScoredFold:
    window: str
    start: int
    end: int
    contract: str
    input_digest: str
    configuration: str
    sessions: tuple[int, ...]

    def __post_init__(self):
        for value in (self.input_digest, self.configuration):
            _pin(value)
        _require(type(self.window) is str and self.window
                 and type(self.contract) is str and self.contract, "inference window")
        _require(type(self.start) is int and type(self.end) is int
                 and 0 <= self.start < self.end <= (1 << 63) - 1, "inference window")
        _require(type(self.sessions) is tuple and self.sessions and all(
            type(s) is int and self.start <= s < self.end for s in self.sessions)
            and tuple(sorted(set(self.sessions))) == self.sessions, "scored session roster")

    @property
    def identity(self):
        return self.window, self.start, self.end, self.contract


@dataclass(frozen=True, slots=True)
class InferenceDesign:
    """Pin in the chain template protocol before any forward binding is made."""

    parent_protocol: str
    primary: str
    controls: tuple[str, ...]
    folds: tuple[ScoredFold, ...]

    def __post_init__(self):
        from grog.v2.research import require_study_capacity
        from grog.v2.strategy import CHANNELS, Rule, Strategy

        _pin(self.parent_protocol)
        _require(self.primary == Strategy(Rule.S2).key, "G01 primary")
        allowed = {Strategy(Rule.S2, c, a).key for c in CHANNELS for a in (3, 4, 5)}
        allowed.update(Strategy(rule).key for rule in (Rule.FLAT, Rule.EMA, Rule.MOMENTUM))
        _require(type(self.controls) is tuple and all(type(s) is str for s in self.controls)
                 and tuple(sorted(set(self.controls))) == self.controls
                 and self.primary not in self.controls
                 and set(self.controls) <= allowed, "inference controls")
        _require(type(self.folds) is tuple and len(self.folds) >= 2
                 and all(type(f) is ScoredFold for f in self.folds), "multi-fold design")
        require_study_capacity(len(self.folds) * len(self.strategies))
        _require(len({f.window for f in self.folds}) == len(self.folds)
                 and len({f.input_digest for f in self.folds}) == len(self.folds)
                 and all(a.end <= b.start for a, b in zip(
                     self.folds[:-1], self.folds[1:], strict=True)),
                 "overlapping or reused folds")

    @property
    def strategies(self):
        return (self.primary, *self.controls)

    @property
    def key(self):
        return _hash(["g01-synthetic-base-fold-inference-v1", asdict(self)])


def configuration_pin(manifest, plan, policy):
    """Match code, input, calendar, simulator and economics, not carried balance/run ID."""
    from grog.v2.accounting import _wire

    data = asdict(policy)
    data["book"].pop("initial")
    data["book"].pop("run")
    return _hash(["fold-inference-controls-v1", plan.protocol, plan.scope,
                  manifest.code_tree, manifest.seed, manifest.input_digest,
                  tuple(p for p in manifest.pins if p[0] not in ("policy", "strategy")),
                  _wire(data)])


def _registered_cell(item, fold, strategy, design, *, simulator=None, reference_simulator=None):
    from grog.v2.research import Evidence, Phase

    plan = item.registry.plan
    matches = [r.manifest for r in item.registry.view(item.expected_tip).attempts
               if r.manifest.phase is Phase.FORWARD
               and r.manifest.input_digest == fold.input_digest
               and dict(r.manifest.pins)["strategy"] == strategy]
    _require(len(matches) == 1 and matches[0].key == item.attempt, "inference unique cell")
    manifest = matches[0]
    part = plan.partition(manifest.phase, manifest.fold)
    normalized = manifest
    if simulator is not None:
        _require(dict(manifest.pins)["simulator"] == simulator, "inference simulator")
        normalized = replace(manifest, pins=tuple(
            (k, reference_simulator if k == "simulator" else v) for k, v in manifest.pins))
    _require(plan.protocol == design.parent_protocol and manifest.parent is None
             and manifest.evidence is Evidence.SYNTHETIC and part.digest == fold.input_digest
             and (part.window.start, part.window.end) == (fold.start, fold.end)
             and configuration_pin(normalized, plan, item.gate.policy) == fold.configuration,
             "uncommitted fold configuration")


def _matching_openings(trace, evidence, account, *, label="scenario"):
    """Match pre-fill quote bindings without matching later realized account cash."""
    found, seen = {}, set()
    for _, event in trace:
        if event["schema"] != "study-child-v1":
            continue
        strategy, case, owner = event["chain"]
        name = event["window"]
        if owner != account or name not in evidence.get((strategy, case), {}):
            continue
        quote = event.get("opening_quote")
        _require(type(quote) is str and len(quote) == 64
                 and set(quote) <= set("0123456789abcdef"), "missing opening quote binding")
        snap = event["snapshot"]
        key = (quote, event["observed"], snap["at"], snap["bid"], snap["ask"])
        _require(found.setdefault(name, key) == key, f"{label} opening quote confound")
        identity = strategy, case, name
        _require(identity not in seen, f"duplicate {label} opening")
        seen.add(identity)
    _require(seen == {(strategy, case, name) for (strategy, case), items in evidence.items()
                      for name in items}, f"missing {label} opening")



def _score(window, fold):
    """No synthetic zero for a missing session; no deletion of a realized loss."""
    report = window["report"]
    if report is None or report["outcome"] != "COMPLETE":
        return None, "missing or noncomplete terminal", None
    perf = report["performance"]
    eligible = window.get("eligibility", {})
    if perf is None or perf["period_coverage"] != "flat boundaries":
        return None, "missing session boundary equity", None
    if (eligible.get("coverage") != "observed opportunity coverage"
            or not eligible.get("idle_coverage_complete")):
        return None, "missing eligibility observations", None
    rows, coverage = perf["sessions"], eligible["sessions"]
    _require([(r["start"], r["end"]) for r in rows]
             == [(r["start"], r["end"]) for r in coverage], "session coverage mismatch")
    scored = set(fold.sessions)
    found = []
    for row, opportunity in zip(rows, coverage, strict=True):
        start, net, trips = row["start"], Fraction(row["net"]), row["trips"]
        if start in scored:
            if not row["full"]:
                return None, "clipped scored session", None
            found.append(SessionNet(start, net, trips))
        else:
            _require(not opportunity["eligible_bars"] and not row["submitted"]
                     and not trips and not net, "excluded scored activity")
    if tuple(s.session_start for s in found) != fold.sessions:
        return None, "missing scored session", None
    _require(sum((s.net for s in found), Fraction(0)) == Fraction(perf["totals"]["net"])
             and sum(s.trips for s in found) == perf["totals"]["trips"],
             "scored economics mismatch")
    signature = _hash([{k: v for k, v in r.items() if k != "idle"} for r in coverage])
    return tuple(found), None, signature


def _interval(value):
    return dict(block=value.block, draws=value.draws, undefined=value.undefined,
                lower=None if value.lower is None else str(value.lower),
                upper=None if value.upper is None else str(value.upper))


def _expectancy(folds):
    nets = [sum((s.net for s in f), Fraction(0)) for f in folds]
    trips = sum(s.trips for f in folds for s in f)
    total = sum(nets, Fraction(0))
    intervals = [bootstrap(folds, block, draws=_DRAWS, seed=_SEED) for block in _BLOCKS]
    return dict(net=str(total), trips=trips, sessions=sum(map(len, folds)),
                zero_trip_sessions=sum(s.trips == 0 for f in folds for s in f),
                expectancy=str(total / trips) if trips else None,
                fold_net=[str(n) for n in nets],
                leave_one_fold_out=[str(total - n) for n in nets],
                intervals=[_interval(i) for i in intervals],
                positive_lower_all_blocks=all(i.lower is not None and i.lower > 0
                                              for i in intervals))


def _paired(expected, left, right):
    estimates = [paired_session_bootstrap(expected, left, right, b) for b in _BLOCKS]
    return [dict(**_interval(p.interval), expected_sessions=p.expected_sessions,
                 paired_sessions=p.paired_sessions,
                 mean_difference=None if p.mean_difference is None else str(p.mean_difference),
                 reason=p.reason) for p in estimates]


def multi_fold_report(chain, *, expected_tip, design, evidence):
    """Report all predeclared BASE paths; never accept arbitrary summary dictionaries."""
    _require(type(design) is InferenceDesign, "inference evidence")
    return _base_report(chain, expected_tip=expected_tip, design=design, evidence=evidence,
                        protocol=design.key)


def _base_report(chain, *, expected_tip, design, evidence, protocol):
    from grog.v2.account_chain import ChainLog
    from grog.v2.continuous_performance import WindowEvidence, continuous_report
    from grog.v2.research import require_study_capacity

    _require(type(chain) is ChainLog and type(design) is InferenceDesign
             and type(evidence) is dict and set(evidence) <= set(design.strategies),
             "inference evidence")
    state, trace = chain.verified_trace(expected_tip)
    template = chain.template()
    _require(template["protocol"] == protocol and not state["placeholders"],
             "uncommitted inference design")
    require_study_capacity(sum(len(row["windows"]) for row in state["chains"].values()))
    roster = {s: row for (s, scenario, _), row in state["chains"].items() if scenario == "BASE"}
    _require(set(roster) == set(design.strategies), "inference BASE roster")
    expected = tuple(f.sessions for f in design.folds)
    by_window = {f.window: f for f in design.folds}
    _require(all(type(items) is dict and set(items) <= set(by_window)
                 and all(type(i) is WindowEvidence for i in items.values())
                 for items in evidence.values()), "inference cells")
    _matching_openings(trace, {(s, "BASE"): items for s, items in evidence.items()},
                       state["account"], label="inference")
    all_rows, paths, signatures = {}, [], {}
    original_gates = set()
    common_capacity = None
    for strategy in design.strategies:
        windows = roster[strategy]["windows"]
        _require(all(w["phase"] == "FORWARD" for w in windows),
                 "training cannot enter forward inference")
        _require(tuple((w["id"], w["start"], w["end"], w["contract"]) for w in windows)
                 == tuple(f.identity for f in design.folds), "inference fold roster")
        capacity = tuple(w.get("capacity") for w in windows)
        if common_capacity is None:
            common_capacity = capacity
        _require(capacity == common_capacity, "inference capacity confound")
        items = evidence.get(strategy, {})
        for name, item in items.items():
            _registered_cell(item, by_window[name], strategy, design)
            stat = item.gate.path.stat()
            identity = stat.st_dev, stat.st_ino
            _require(identity not in original_gates, "reused inference store")
            original_gates.add(identity)
        path = continuous_report(chain, expected_tip=expected_tip, strategy=strategy,
                                 scenario="BASE", evidence=items)
        scored, reasons = [], []
        for window, fold in zip(path["windows"], design.folds, strict=True):
            rows, reason, signature = _score(window, fold)
            if reason:
                reasons.append(dict(window=fold.window, reason=reason))
            else:
                _require(signatures.setdefault(fold.window, signature) == signature,
                         "inference eligibility confound")
                scored.append(rows)
        if not path["continuity_verified"] or path["incident"]:
            reasons.append(dict(window=None, reason="incomplete or incident account path"))
        complete = not reasons
        if complete:
            all_rows[strategy] = tuple(scored)
        paths.append(dict(strategy=strategy, path=path, unavailable=reasons,
                          inference=_expectancy(tuple(scored)) if complete else None))
    comparisons = []
    left = all_rows.get(design.primary)
    for control in (None, *design.controls):
        right = (tuple(tuple(SessionNet(day, 0, 0) for day in fold) for fold in expected)
                 if control is None else all_rows.get(control))
        comparisons.append(dict(control=control, reference="zero" if control is None else "path",
                                intervals=_paired(expected, left, right)
                                if left is not None and right is not None else None,
                                reason=None if left is not None and right is not None
                                else "incomplete comparison path"))
    _require(chain.tip() == expected_tip, "stale chain tip")
    return dict(schema="synthetic-base-fold-inference-v1", design=design.key, chain=expected_tip,
                primary=design.primary, folds=[asdict(f) for f in design.folds],
                seed=_SEED, blocks=list(_BLOCKS), draws=_DRAWS,
                unit="exit-session net", evidence="SYNTHETIC", qualified=False,
                verdict="REJECT" if any(p["path"]["incident"] for p in paths) else "INSUFFICIENT",
                paths=paths, comparisons=comparisons, ranking=None,
                uncompared_scenarios=sorted({scenario for _, scenario, _ in state["chains"]
                                             if scenario != "BASE"}))
