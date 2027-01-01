"""Balance-independent registration and authenticated common-scored forward links."""

from dataclasses import asdict, dataclass, replace

from grog.v2.domain import _digest
from grog.v2.research import require_study_capacity
from grog.v2.risk import _require


@dataclass(frozen=True, slots=True)
class ScoredLink:
    chain: object
    tip: str
    spec: dict
    previous_evidence: object
    quote: object
    side: str
    now: int


def scoring_cell_pin(design, manifest, policy):
    """Freeze the cell except for the balance/profile resolved by its predecessor."""
    from grog.v2.s1_comparison import S1ComparisonDesign

    _require(type(design) is S1ComparisonDesign and design.path_protocol is not None,
             "linked scoring design")
    pins = dict(manifest.pins)
    _require(pins["policy"] == policy.key and manifest.phase == design.phase
             and manifest.fold == design.fold, "linked scoring manifest")
    plan = asdict(design.base)
    del plan["profiles"]
    normalized = replace(policy, book=replace(policy.book, initial=policy.book.quantum))
    return _digest(["scored-forward-cell-v1", design.path_protocol, plan,
                    design.phase, design.fold, design.delay_ms, asdict(design.friction),
                    design.short_allowed, design.event_bound, manifest.code_tree,
                    manifest.seed, manifest.input_digest, normalized.key,
                    [p for p in manifest.pins if p[0] not in
                     ("policy", "simulator", "strategy")]])


def paired_roster(chain, state, design):
    """Require a single frozen matching roster; no division around the capacity limit."""
    from grog.v2.s1_replay import strategy_pin
    from grog.v2.strategy import Rule, Strategy

    _require(chain.template()["protocol"] == design.path_protocol
             and not state["placeholders"], "linked scoring protocol")
    require_study_capacity(sum(len(p["windows"]) for p in state["chains"].values()))
    keys = {"H1": (Strategy(Rule.S2).key, design.friction.case, state["account"]),
            "S1": (strategy_pin(design.delay_ms), design.friction.case, state["account"])}
    _require(all(k in state["chains"] for k in keys.values()), "paired scoring roster")
    windows = state["chains"][keys["H1"]]["windows"]
    _require(windows and windows == state["chains"][keys["S1"]]["windows"]
             and all(w["phase"] == "FORWARD" and "scoring_cell" in w for w in windows),
             "paired scoring windows")
    seen = set()
    previous = None
    for window in windows:
        if previous is not None:
            _require(window["start"] >= previous["end"], "overlapping scored epochs")
            # An adjacent same-contract split requires feature continuity, not a silent reset.
            _require(window["contract"] != previous["contract"]
                     or window["start"] > previous["end"], "adjacent scored epoch")
        if previous is None or window["contract"] != previous["contract"]:
            _require(window["contract"] not in seen, "reused scored contract")
            seen.add(window["contract"])
        previous = window
    return keys, windows


def validate_link(design, manifest, gate, linked, *, bound):
    """Before an exposure, bind the actual account to its original predecessor and cell."""
    from grog.v2.account_chain import ChainLog
    from grog.v2.domain import QuoteEvent
    from grog.v2.trial_run import _require_linked_carry

    _require(type(linked) is ScoredLink and type(linked.chain) is ChainLog,
             "authenticated scored link required")
    state, trace = linked.chain.verified_trace(linked.tip)
    keys, windows = paired_roster(linked.chain, state, design)
    spec = linked.spec
    key = (spec["strategy"], spec["scenario"], spec["account"])
    book = gate.policy.book
    _require(key in keys.values() and key[0] == dict(manifest.pins)["strategy"]
             and spec["profile"] == manifest.profile and spec["policy_key"] == gate.policy.key
             and spec["book_scope"] == book.scope and key[2] == book.contract.account,
             "linked scoring identity")
    row = state["chains"][key]
    _require(row["index"] < len(windows), "roster complete")
    window = windows[row["index"]]
    part = design.base.partition(design.phase, design.fold)
    cell = scoring_cell_pin(design, manifest, gate.policy)
    _require(spec["window"] == window["id"] and spec["phase"] == "FORWARD"
             and (spec["start"], spec["end"]) == (part.window.start, part.window.end)
             == (window["start"], window["end"])
             and spec["contract"] == window["contract"] == book.contract.grid.identity.contract_id
             and cell == spec.get("scoring_cell") == window["scoring_cell"],
             "uncommitted scored cell")
    quote = linked.quote
    _require(type(quote) is QuoteEvent and linked.side in ("BUY", "SELL")
             and linked.now == quote.stamp.available_at_ms == quote.stamp.received_time_ms
             and window["start"] <= linked.now < window["end"], "scored opening quote")
    binding = row["open"]
    _require(not bound or binding is not None, "missing scored binding")
    if binding is not None:
        _require(binding["window"] == window["id"] and binding["scoring_cell"] == cell
                 and binding["book_scope"] == book.scope
                 and binding["policy_key"] == gate.policy.key
                 and binding["observed"] == linked.now
                 and binding["opening_quote"] == _digest([linked.side, quote.canonical_record()])
                 and binding["predecessor"] == spec["predecessor"], "scored opening binding")
    _require_linked_carry(state, trace, spec, gate, linked.previous_evidence)
    return cell, binding


def bound_quotes(quotes, linked):
    """Verify the bound opening is the first accepted original observation, not future data."""
    quotes = iter(quotes)
    first = next(quotes, None)
    _require(first is not None and first.canonical_record() == linked.quote.canonical_record(),
             "scored first observation mismatch")
    yield first
    yield from quotes


def validate_execution_claim(registry, attempt, tip, gate, validated):
    """A bound link alone is not permission to bypass the original durable claim."""
    import json
    from hashlib import sha256

    from grog.v2.research import CLAIM_BYTES
    from grog.v2.trial_run import _claim_path, _identity, _read_local

    cell, binding = validated
    data = _read_local(_claim_path(registry, attempt), CLAIM_BYTES, "scored claim binding")
    _require(sha256(data).hexdigest() == binding["trial_claim"], "scored claim binding")
    claim = json.loads(data)
    _require(claim["schema"] == "trial-claim-v2" and claim["before"] == tip
             and claim["attempt"] == attempt and claim["plan"] == registry.plan.key
             and claim["gate"] == _identity(gate.path) and claim["policy"] == gate.policy.key
             and claim["header"]["linked_scoring"]["cell"] == cell,
             "scored claim binding")


def linked_scored_report(chain, *, expected_tip, designs, evidence):
    """Reconcile matched, independently carried accounts without ranking or qualification."""
    from fractions import Fraction

    from grog.v2.account_chain import ChainLog
    from grog.v2.continuous_performance import WindowEvidence, continuous_report
    from grog.v2.s1_comparison import S1ComparisonDesign, _original
    from grog.v2.s1_scored import common_scored_report

    _require(type(chain) is ChainLog and type(designs) is dict and designs
             and type(evidence) is dict and set(evidence) == {"H1", "S1"}
             and all(type(items) is dict for items in evidence.values()),
             "linked scored report")
    state, _ = chain.verified_trace(expected_tip)
    first = next(iter(designs.values()))
    _require(all(type(d) is S1ComparisonDesign for d in designs.values()),
             "linked scored designs")
    keys, windows = paired_roster(chain, state, first)
    names = {w["id"] for w in windows}
    _require(set(designs) == names and all(set(items) <= names for items in evidence.values()),
             "linked scored evidence roster")
    stores = set()
    for items in evidence.values():
        for item in items.values():
            _require(type(item) is WindowEvidence, "linked scored evidence")
            _original(item.registry.path, stores)
            _original(item.gate.path, stores)
    paths = {}
    for role, (strategy, scenario, _) in keys.items():
        paths[role] = continuous_report(chain, expected_tip=expected_tip, strategy=strategy,
                                        scenario=scenario, evidence=evidence[role])
    cells = []
    for i, window in enumerate(windows):
        name = window["id"]
        design = designs[name]
        _require(paired_roster(chain, state, design) == (keys, windows),
                 "linked scored configuration")
        part = design.base.partition(design.phase, design.fold)
        _require((part.window.start, part.window.end) == (window["start"], window["end"]),
                 "linked scored window")
        row = dict(window=name, contract=window["contract"], report=None, status="unmatched",
                   gap_ms=0 if not i else window["start"] - windows[i - 1]["end"],
                   fresh_warmup=True)
        cells.append(row)
        if not all(paths[role]["windows"][i]["status"] == "linked flat terminal"
                   and paths[role]["windows"][i]["report"]["outcome"] == "COMPLETE"
                   for role in keys):
            continue
        items = {role: evidence[role][name] for role in keys}
        for item in items.values():
            manifest, = (a.manifest for a in item.registry.view(item.expected_tip).attempts)
            _require(scoring_cell_pin(design, manifest, item.gate.policy)
                     == window["scoring_cell"], "linked scored cell provenance")
        result = common_scored_report(
            design, registries={r: item.registry for r, item in items.items()},
            expected_tips={r: item.expected_tip for r, item in items.items()}, evidence=items)
        row.update(report=result, status=result["status"])
        if result["scored_opportunities"] is not None:
            for role in keys:
                paths[role]["windows"][i]["eligibility"] = result["scored_opportunities"][role]
    continuity = all(p["continuity_verified"] for p in paths.values())
    incident = any(p["incident"] for p in paths.values())
    covered = all(row["status"] in ("verified common-boundary replay", "insufficient warmup")
                  for row in cells)
    difference = None
    if continuity and covered and not incident:
        net = {role: Fraction(path["performance"]["net"]) for role, path in paths.items()}
        difference = str(net["H1"] - net["S1"])
    _require(chain.tip() == expected_tip, "stale chain tip")
    return dict(schema="synthetic-linked-common-scored-v1", chain=expected_tip, paths=paths,
                windows=cells, continuity_verified=continuity, common_coverage_verified=covered,
                incident=incident, observed_h1_minus_s1_net=difference,
                paired_net_difference=None, ranking=None, qualified=False,
                holdout_access_authorized=False)
