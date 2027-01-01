"""Synthetic changed-fee replay reports; no order authority or historical qualification."""

from dataclasses import asdict, dataclass, replace
from fractions import Fraction

from grog.v2.fold_inference import InferenceDesign, _hash, _require, _score, configuration_pin
from grog.v2.scenario_inference import _compare


@dataclass(frozen=True, slots=True)
class FeeReplayDesign:
    """Pin independent 1x, 1.5x and 2x paths with fees constant within each path."""

    base: InferenceDesign
    reference_fee: int  # Account quanta per round trip per step.
    genesis: str

    def __post_init__(self):
        from grog.v2.research import require_study_capacity

        _require(type(self.base) is InferenceDesign and not self.base.controls, "fee design")
        fee = self.reference_fee
        _require(type(fee) is int and 0 < fee <= ((1 << 63) - 1) // 2 and fee % 2 == 0,
                 "fee grid")
        _require(type(self.genesis) is str and len(self.genesis) <= 128, "fee genesis")
        value = Fraction(self.genesis)
        _require(value > 0 and str(value) == self.genesis, "fee genesis")
        require_study_capacity(len(self.base.folds) * len(self.levels))

    @property
    def levels(self):
        fee = self.reference_fee
        return fee, fee * 3 // 2, fee * 2

    @property
    def key(self):
        return _hash(["causal-fee-replay-v1", asdict(self)])


def _original(path, seen):
    _require(path.is_file() and not path.is_symlink(), "fee original store")
    stat = path.stat()
    identity = stat.st_dev, stat.st_ino
    _require(identity not in seen, "reused fee store")
    seen.add(identity)


def _cell(item, fold, design, fee):
    from grog.v2.research import Evidence, Phase

    plan = item.registry.plan
    matches = [r.manifest for r in item.registry.view(item.expected_tip).attempts
               if r.manifest.phase is Phase.FORWARD and r.manifest.input_digest == fold.input_digest
               and dict(r.manifest.pins)["strategy"] == design.base.primary]
    _require(len(matches) == 1 and matches[0].key == item.attempt, "fee unique cell")
    manifest = matches[0]
    policy = item.gate.policy
    part = plan.partition(manifest.phase, manifest.fold)
    _require(policy.round_trip_fee == fee and dict(manifest.pins)["policy"] == policy.key,
             "fee policy")
    normalized = replace(policy, round_trip_fee=design.reference_fee)
    _require(plan.protocol == design.base.parent_protocol and manifest.parent is None
             and manifest.evidence is Evidence.SYNTHETIC and part.digest == fold.input_digest
             and (part.window.start, part.window.end) == (fold.start, fold.end)
             and configuration_pin(manifest, plan, normalized) == fold.configuration,
             "fee configuration confound")
    return manifest


def _openings(trace, items, common):
    seen = set()
    for _, event in trace:
        name = event["window"]
        if event["schema"] != "study-child-v1" or name not in items:
            continue
        quote = event.get("opening_quote")
        _require(type(quote) is str and len(quote) == 64
                 and set(quote) <= set("0123456789abcdef"), "fee opening quote")
        snap = event["snapshot"]
        identity = (quote, event["observed"], snap["at"], snap["bid"], snap["ask"])
        _require(common.setdefault(name, identity) == identity and name not in seen,
                 "fee opening quote confound")
        seen.add(name)
    _require(seen == set(items), "fee missing opening binding")


def _check_fee_eligibility(path, folds, signatures):
    """Changing only fees must not change policy-independent scored eligibility."""
    for window, fold in zip(path["windows"], folds, strict=True):
        _, reason, signature = _score(window, fold)
        if reason is None:
            _require(signatures.setdefault(fold.window, signature) == signature,
                     "fee eligibility confound")


def fee_replay_report(design, *, chains, expected_tips, evidence):
    """Authenticate original independent paths; normalize only the declared fee for matching.

    The local controller must commit all three templates before execution. A
    digest is not an independent timestamp. No cross-path cash is carried.
    """
    from grog.v2.account_chain import ChainLog
    from grog.v2.continuous_performance import WindowEvidence, continuous_report

    _require(type(design) is FeeReplayDesign, "fee design")
    _require(all(type(x) is dict for x in (chains, expected_tips, evidence))
             and set(chains) == set(expected_tips) == set(design.levels)
             and set(evidence) <= set(design.levels), "fee roster")
    by_window = {f.window: f for f in design.base.folds}
    common = None
    openings, stores, paths, signatures = {}, set(), {}, {}
    for fee in design.levels:
        chain = chains[fee]
        _require(type(chain) is ChainLog, "fee chain")
        _original(chain.path, stores)
        state, trace = chain.verified_trace(expected_tips[fee])
        template = chain.template()
        _require(template["protocol"] == design.key and not state["placeholders"]
                 and template["genesis_equity"] == design.genesis, "uncommitted fee design")
        key = design.base.primary, "BASE", state["account"]
        _require(set(state["chains"]) == {key}, "fee chain roster")
        row, = template["chains"]
        windows = row["windows"]
        _require(all(w["phase"] == "FORWARD" for w in windows)
                 and tuple((w["id"], w["start"], w["end"], w["contract"]) for w in windows)
                 == tuple(f.identity for f in design.base.folds), "fee fold roster")
        normalized = template | {"chains": (row | {"profile": None},)}
        if common is None:
            common = normalized
        _require(normalized == common, "fee template confound")
        items = evidence.get(fee, {})
        _require(type(items) is dict and set(items) <= set(by_window)
                 and all(type(i) is WindowEvidence for i in items.values()), "fee cells")
        for name, item in items.items():
            manifest = _cell(item, by_window[name], design, fee)
            if name == design.base.folds[0].window:
                _require(manifest.profile == row["profile"], "fee genesis profile")
            _original(item.gate.path, stores)
        _openings(trace, items, openings)
        paths[fee] = continuous_report(chain, expected_tip=expected_tips[fee],
                                       strategy=key[0], scenario=key[1], evidence=items)
        _check_fee_eligibility(paths[fee], design.base.folds, signatures)
    primary = paths[design.reference_fee]
    totals = (primary["performance"]["totals"] if primary["continuity_verified"]
              and not primary["incident"] else None)
    rows = []
    for fee in design.levels:
        multiplier = Fraction(fee, design.reference_fee)
        fixed = None if totals is None else Fraction(totals["gross"]) - multiplier * Fraction(
            totals["fees"])
        path = paths[fee]
        comparison = _compare(primary, path, design.base.folds)
        causal = (None if comparison["net_difference"] is None
                  else Fraction(path["performance"]["net"]))
        rows.append(dict(fee_quanta=fee, multiplier=str(multiplier), path=path,
                         comparison=comparison,
                         fixed_fill_net=None if fixed is None else str(fixed),
                         causal_minus_fixed=None if causal is None or fixed is None
                         else str(causal - fixed)))
    _require(all(chains[f].tip() == expected_tips[f] for f in design.levels),
             "stale fee chain tip")
    return dict(schema="synthetic-causal-fee-replay-v1", design=design.key, evidence="SYNTHETIC",
                scope="constant fee per independent forward path; fixed-fill comparison separate",
                rows=rows, ranking=None, qualified=False, holdout_access_authorized=False,
                verdict="REJECT" if any(p["incident"] for p in paths.values()) else "INSUFFICIENT")
