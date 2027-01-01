"""Autonomous offline execution of one frozen, matched S1/H1 forward roster."""

from dataclasses import dataclass, replace
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from grog.v2.account_chain import ChainLog, make_template
from grog.v2.continuous_performance import WindowEvidence, continuous_report
from grog.v2.domain import exact_units
from grog.v2.ingest import MAX_LINE, _decode
from grog.v2.ledger import create_empty
from grog.v2.linked_scoring import linked_scored_report, paired_roster, scoring_cell_pin
from grog.v2.path_exercise import window_capacity
from grog.v2.research import (
    Evidence,
    Manifest,
    Outcome,
    Phase,
    Registry,
    _pin,
    copy_verified,
    input_pin,
    require_study_capacity,
)
from grog.v2.research_input import (
    _schedule,
    _segment_sources,
    calendar_pin,
    contract_pin,
    scope_pin,
)
from grog.v2.risk import Gate, Policy, _require
from grog.v2.s1_comparison import S1ComparisonDesign
from grog.v2.s1_replay import _closures, strategy_pin
from grog.v2.strategy import Rule, Strategy
from grog.v2.trial_entry import simulator_pin
from grog.v2.trial_run import (
    authenticate_opening,
    record_linked_incident,
    recover_linked_terminal,
    recover_trial,
    run_linked_forward,
)

_ROLES = ("H1", "S1")
_PRIMARY = Strategy(Rule.S2)


@dataclass(frozen=True, slots=True)
class PairedForwardEpoch:
    """Static forward cell at genesis; the controller alone resolves actual cash."""

    name: str
    design: S1ComparisonDesign
    manifest: Manifest
    policy: Policy
    source: object
    sessions: tuple
    root: Path
    max_bytes: int
    capacity: dict
    event_calendar: object = None
    segments: tuple | None = None


def _money(cash, quantum):
    # Bounded Book/Decimal inputs have at most 38 significant digits.
    # Avoid ambient Decimal precision and reject off-grid amounts instead of rounding.
    cash = Fraction(cash)
    with localcontext() as ctx:
        ctx.prec = 100
        result = Decimal(cash.numerator) / Decimal(cash.denominator)
    _require(Fraction(result) == cash, "unrepresentable opening cash")
    exact_units(result, quantum)
    return result


def _resolve(epoch, balances):
    """Rebind only realized opening balances and the resulting exact profile identities."""
    template = epoch.design
    manifests, policies = {}, {}
    for role in _ROLES:
        book = epoch.policy.book
        policy = replace(epoch.policy, book=replace(book, initial=_money(
            balances[role], book.quantum)))
        s1 = role == "S1"
        pins = dict(epoch.manifest.pins)
        pins.update(policy=policy.key, strategy=strategy_pin(template.delay_ms) if s1
                    else _PRIMARY.key, simulator=simulator_pin(
                        template.friction, template.short_allowed, checked=True, s1=s1,
                        repeat=s1, event_bound=template.event_bound, common_scored=True))
        manifests[role] = replace(epoch.manifest, attempt=role, pins=tuple(pins.items()))
        policies[role] = policy
    base = replace(template.base, profiles=(manifests["H1"].profile,))
    design = replace(template, base=base, s1_profile=manifests["S1"].profile)
    for role in _ROLES:
        plan = design.plan(role)
        manifests[role] = replace(manifests[role], plan=plan.key)
        manifests[role].check(plan)
    return design, manifests, policies


def _static_windows(epochs):
    """Validate the entire pair before creating stores or reading development bytes."""
    _require(type(epochs) is tuple and epochs
             and all(type(e) is PairedForwardEpoch for e in epochs), "paired epochs")
    require_study_capacity(len(epochs) * 2)
    first = epochs[0]
    windows = []
    signature = None
    previous = None
    names = set()
    for epoch in epochs:
        design, manifest, policy = epoch.design, epoch.manifest, epoch.policy
        _require(type(epoch.name) is str and epoch.name and epoch.name not in names,
                 "duplicate paired window")
        names.add(epoch.name)
        _require(type(design) is S1ComparisonDesign and design.path_protocol is not None
                 and design.scored and design.phase is Phase.FORWARD
                 and design.base.holdout == first.design.base.holdout
                 and type(manifest) is Manifest and manifest.evidence is Evidence.SYNTHETIC
                 and manifest.parent is None and manifest.phase is Phase.FORWARD
                 and manifest.fold == design.fold and type(policy) is Policy,
                 "paired forward configuration or common holdout seal")
        pins = dict(manifest.pins)
        book = policy.book
        part = design.base.partition(design.phase, design.fold)
        window = part.window
        sources, rewarm = _segment_sources(epoch.source, epoch.segments)
        _require(rewarm is None and all(m.contract == book.contract for m in sources)
                 and design.base.scope == scope_pin(epoch.source)
                 and all(scope_pin(m) == design.base.scope for m in sources)
                 and part.digest == manifest.input_digest
                 == input_pin(tuple(m.input_sha256 for m in sources))
                 and design.base.holdout.digest not in {m.input_sha256 for m in sources}
                 and pins["contract"] == contract_pin(epoch.source)
                 and pins["calendar"] == design.base.calendar == calendar_pin(
                     epoch.source, epoch.sessions, segments=epoch.segments,
                     event_calendar=epoch.event_calendar)
                 and design.event_bound == (epoch.event_calendar is not None)
                 and max(book.contract.valid_from, book.contract.known_at) <= window.start
                 < window.end <= book.contract.valid_until, "paired input binding")
        _require(isinstance(epoch.root, Path) and epoch.root.is_dir()
                 and not epoch.root.is_symlink()
                 and type(epoch.max_bytes) is int and epoch.max_bytes > 0,
                 "paired development directory")
        _closures(epoch.source, window)
        budget = window_capacity(epoch.capacity)
        _, bars = _schedule(window, epoch.sessions)
        _require(len(bars) <= budget["bars"], "explicit capacity stop")
        resolved, manifests, policies = _resolve(epoch, dict.fromkeys(_ROLES, book.initial))
        _require(resolved == design and pins == dict(manifests["H1"].pins),
                 "paired genesis profile")
        cell = scoring_cell_pin(resolved, manifests["H1"], policies["H1"])
        _require(cell == scoring_cell_pin(resolved, manifests["S1"], policies["S1"]),
                 "paired cell commitment")
        controls = (design.path_protocol, design.friction, design.delay_ms,
                    design.short_allowed, design.event_bound, manifest.code_tree, manifest.seed,
                    book.contract.account, book.contract.account_currency, book.initial,
                    book.quantum, policy.max_age, policy.gap_ticks, policy.round_trip_fee,
                    policy.buffer, policy.max_spread, policy.risk_periods,
                    tuple(p for p in manifest.pins if p[0] not in (
                        "calendar", "contract", "policy")))
        if signature is None:
            signature = controls
        _require(controls == signature, "changed paired experiment controls")
        if previous is not None:
            from grog.v2.research_input import contract_boundary

            _require(window.start >= previous["end"], "overlapping paired windows")
            old = epochs[len(windows) - 1].policy.book.contract
            if old.grid.identity.contract_id != book.contract.grid.identity.contract_id:
                contract_boundary(old, book.contract)
            else:
                _require(old == book.contract and window.start > previous["end"],
                         "adjacent or changed same-contract epoch")
        row = dict(id=epoch.name, phase="FORWARD", start=window.start, end=window.end,
                   contract=book.contract.grid.identity.contract_id, capacity=budget,
                   scoring_cell=cell)
        windows.append(row)
        previous = row
    return first, tuple(windows)


def paired_template(epochs, *, header):
    """Validate and derive both frozen paths without reading development bytes."""
    first, windows = _static_windows(epochs)
    policy, design = first.policy, first.design
    account = policy.book.contract.account
    _require(type(header) is dict and "chains" not in header
             and header.get("protocol") == design.path_protocol
             and header.get("account") == account
             and Fraction(header["genesis_equity"]) == Fraction(policy.book.initial)
             and header.get("seed") == first.manifest.seed
             and header.get("lock") == dict(first.manifest.pins)["lock"],
             "paired template header")
    chains = tuple(dict(strategy=strategy, scenario=design.friction.case.value,
                        account=account, profile=profile, windows=windows)
                   for strategy, profile in ((_PRIMARY.key, design.base.profiles[0]),
                                             (strategy_pin(design.delay_ms), design.s1_profile)))
    # Reject a repeated contract before persisting the frozen template.
    ids = [w["contract"] for i, w in enumerate(windows)
           if not i or w["contract"] != windows[i - 1]["contract"]]
    _require(len(ids) == len(set(ids)), "reused scored contract")
    return make_template(header | {"chains": chains})[0]


def freeze_paired_forward(path, epochs, *, header):
    """Persist exactly both ordered forward paths before any observed outcome."""
    return ChainLog.create(path, paired_template(epochs, header=header))


def _first_quote(epoch):
    """Read only the original first delivered quote after hash verification."""
    with TemporaryDirectory() as temp:
        verified = Path(temp) / "first"
        copy_verified(epoch.root, epoch.source.input_sha256, epoch.max_bytes, verified)
        with verified.open("rb") as stream:
            line = stream.readline(MAX_LINE + 1)
    _require(0 < len(line) <= MAX_LINE, "paired first observation")
    quote, _, _ = _decode(line)
    epoch.source.check(quote)
    stamp = quote.stamp
    part = epoch.design.base.partition(epoch.design.phase, epoch.design.fold)
    part.window.check_observation(stamp.event_time_ms, stamp.available_at_ms)
    _require(stamp.available_at_ms == stamp.received_time_ms, "paired opening clock")
    side = "BUY" if quote.ask_size_steps else "SELL"
    depth = quote.ask_size_steps if side == "BUY" else quote.bid_size_steps
    _require(type(depth) is int and depth > 0, "missing depth")
    return quote, side


def _cell_path(root, index, role):
    return root / f"{index:03d}-{role}"


def _existing_prefix(chain, tip, state, keys, windows, root, evidence, *, recovering=None):
    """Resume only from original completed or contained receipts, never an open claim."""
    allowed = {_cell_path(root, index, role).name
               for index in range(len(windows)) for role in keys}
    _require(all(path.name in allowed for path in root.iterdir()
                 if "-" in path.name and path.name.partition("-")[0].isdigit()),
             "unexpected paired cell")
    for role, key in keys.items():
        row = state["chains"][key]
        if recovering is not None and role == recovering[0]:
            _require(row["open"] is not None and row["open"]["window"] == recovering[1],
                     "missing recovery binding")
        else:
            _require(row["open"] is None, "explicit linked recovery required")
        recorded = {s["window"]: s for s in row["slots"]}
        originals = {name for name, slot in recorded.items()
                     if slot["status"] in ("finished", "incident")}
        _require(set(evidence[role]) == originals, "original paired prefix required")
        for index, window in enumerate(windows):
            name = window["id"]
            path = _cell_path(root, index, role)
            if name in originals:
                item = evidence[role][name]
                _require(path.is_dir() and not path.is_symlink()
                         and type(item) is WindowEvidence and item.registry.path == (
                    path / "cell.grogresearch") and item.gate.path == path / "cell.grogrisk"
                    and item.artifacts == path / "artifacts", "original paired cell location")
            elif recovering == (role, name):
                _require(path.is_dir() and not path.is_symlink(), "original recovery cell")
            else:
                _require(not path.exists() and not path.is_symlink(),
                         "abandoned paired cell; explicit recovery required")
        if originals:
            found = continuous_report(chain, expected_tip=tip, strategy=key[0],
                                      scenario=key[1], evidence=evidence[role])
            for item in found["windows"]:
                if item["window"] in originals:
                    _require(item["status"] == "linked flat terminal"
                             or (item["status"] == "recorded unresolved incident"
                                 and item["original_receipt_verified"]),
                             "unverified paired prefix")

    # All previously executed cells must be an ordered prefix, ignoring only
    # descendants explicitly blocked by the original chain. Check before new exposure.
    unstarted = False
    first_missing = None
    for window in windows:
        for role, key in keys.items():
            name = window["id"]
            if name in evidence[role]:
                _require(not unstarted, "noncontiguous paired execution prefix")
            elif not any(s["window"] == name and s["status"] == "blocked"
                         for s in state["chains"][key]["slots"]):
                if first_missing is None:
                    first_missing = (role, name)
                unstarted = True
    _require(recovering is None or first_missing == recovering, "recovery prefix order")
    _require(chain.tip() == tip, "stale chain tip")


def _execute_cell(chain, tip, epoch, window, key, role, design, manifest, policy,
                  previous, predecessor, path, opening, *, on_boundary=None):
    book = policy.book
    quote, side = opening
    carry = None
    if previous is not None:
        carry = authenticate_opening(
            previous.registry, previous.attempt, expected_tip=previous.expected_tip,
            artifacts=previous.artifacts, prior_gate=previous.gate, book=book,
            now=window["start"])
    path.mkdir()
    artifacts = path / "artifacts"
    artifacts.mkdir()
    plan = design.plan(role)
    registry = Registry.create(path / "cell.grogresearch", plan)
    registered = registry.begin(manifest, expected_tip=plan.key)
    gate = Gate.create(path / "cell.grogrisk", policy, carried=carry)
    ledger = path / "cell.grogledger"
    create_empty(ledger, book)
    spec = dict(strategy=key[0], scenario=key[1], account=key[2], window=window["id"],
                phase="FORWARD", start=window["start"], end=window["end"],
                contract=window["contract"], book_scope=book.scope, policy_key=policy.key,
                predecessor=predecessor, profile=manifest.profile,
                scoring_cell=window["scoring_cell"])
    if previous is not None:
        spec["previous"] = previous.gate.policy.book.contract

    def boundary(event):
        on_boundary(dict(event, role=role, window=window["id"]))

    receipt, after = run_linked_forward(
        chain, spec, book=book, quote=quote, now=quote.stamp.received_time_ms, side=side,
        chain_tip=tip, previous_evidence=previous, retain_incident=True,
        on_boundary=boundary if on_boundary is not None else None,
        registry=registry, attempt=manifest.key, expected_tip=registered, artifacts=artifacts,
        root=epoch.root, max_bytes=epoch.max_bytes, source=epoch.source, sessions=epoch.sessions,
        segments=epoch.segments, event_calendar=epoch.event_calendar, ledger=ledger, gate=gate,
        friction=design.friction, short_allowed=design.short_allowed, scoring_design=design,
        strategy=_PRIMARY if role == "H1" else None,
        first_postclose_delay_ms=design.delay_ms if role == "S1" else None)
    _require(receipt.outcome in (Outcome.COMPLETE, Outcome.FAILED), "paired terminal receipt")
    item = WindowEvidence(registry, manifest.key, receipt.tip, artifacts, gate, epoch.source,
                          epoch.sessions, event_calendar=epoch.event_calendar,
                          segments=epoch.segments, root=epoch.root, max_bytes=epoch.max_bytes)
    return item, after


def _verified_roster(chain, expected_tip, epochs, work_root):
    first, frozen = _static_windows(epochs)
    _require(type(chain) is ChainLog and isinstance(work_root, Path)
             and work_root.is_dir() and not work_root.is_symlink(), "paired work directory")
    state, _ = chain.verified_trace(expected_tip)
    keys, windows = paired_roster(chain, state, first.design)
    _require(windows == frozen and set(keys.values()) == set(state["chains"])
             and state["genesis"] == Fraction(first.policy.book.initial),
             "changed frozen paired roster")
    for epoch in epochs:
        a, b = work_root.resolve(), epoch.root.resolve()
        _require(not a.is_relative_to(b) and not b.is_relative_to(a),
                 "separate development and paired work directories")
    return state, keys, windows


def restore_paired_prefix(chain, *, expected_tip, epochs, work_root, receipt_tips):
    """Reconstruct original evidence from independently retained terminal registry tips.

    The caller supplies the exact frozen epochs and pinned chain/receipt tips, never
    balances. Missing pins, orphan stores and open bindings require explicit recovery.
    Do not derive a trusted receipt tip from the registry being verified, create a
    replacement store, replay a trial, or automatically repair a possibly sent order.
    """
    return _restore_original_prefix(
        chain, expected_tip=expected_tip, epochs=epochs, work_root=work_root,
        receipt_tips=receipt_tips)


def _restore_original_prefix(chain, *, expected_tip, epochs, work_root, receipt_tips,
                             recovering=None):
    state, keys, windows = _verified_roster(chain, expected_tip, epochs, work_root)
    _require(type(receipt_tips) is dict and set(receipt_tips) == set(_ROLES)
             and all(type(v) is dict for v in receipt_tips.values()), "paired receipt tips")
    slots = {}
    for role, key in keys.items():
        row = state["chains"][key]
        if recovering is not None and role == recovering[0]:
            _require(row["open"] is not None and row["open"]["window"] == recovering[1],
                     "missing recovery binding")
        else:
            _require(row["open"] is None, "explicit linked recovery required")
        slots[role] = {slot["window"]: slot for slot in row["slots"]
                       if slot["status"] in ("finished", "incident")}
        _require(set(receipt_tips[role]) == set(slots[role]), "original paired receipt tips")
    balances = dict.fromkeys(_ROLES, state["genesis"])
    evidence = {role: {} for role in _ROLES}
    for index, (epoch, window) in enumerate(zip(epochs, windows, strict=True)):
        name = window["id"]
        if not any(name in slots[role] for role in _ROLES):
            continue
        design, manifests, policies = _resolve(epoch, balances)
        for role in _ROLES:
            slot = slots[role].get(name)
            if slot is None:
                continue
            path = _cell_path(work_root, index, role)
            _require(path.is_dir() and not path.is_symlink(), "original paired cell location")
            registry = Registry(path / "cell.grogresearch", design.plan(role))
            gate = Gate(path / "cell.grogrisk", policies[role])
            evidence[role][name] = WindowEvidence(
                registry, manifests[role].key, receipt_tips[role][name], path / "artifacts",
                gate, epoch.source, epoch.sessions, event_calendar=epoch.event_calendar,
                segments=epoch.segments, root=epoch.root, max_bytes=epoch.max_bytes)
            if slot["status"] == "finished":
                balances[role] = Fraction(slot["cash"])
    _existing_prefix(chain, expected_tip, state, keys, windows, work_root, evidence,
                     recovering=recovering)
    return evidence


def _paired_recovery_context(chain, *, expected_tip, prior_tip, epochs, work_root,
                             receipt_tips, role, window):
    _require(role in _ROLES, "paired recovery role")
    _pin(prior_tip)
    state, keys, windows = _verified_roster(chain, expected_tip, epochs, work_root)
    _, trace = chain.verified_trace(expected_tip)
    key = keys[role]
    row = state["chains"][key]
    binding = row["open"]
    _require(binding is not None and binding["window"] == window and trace
             and trace[-1] == (expected_tip, binding), "missing current recovery binding")
    before = trace[-2][0] if len(trace) > 1 else make_template(chain.template())[1]
    _require(before == prior_tip, "recovery predecessor checkpoint")
    evidence = _restore_original_prefix(
        chain, expected_tip=expected_tip, epochs=epochs, work_root=work_root,
        receipt_tips=receipt_tips, recovering=(role, window))
    index = row["index"]
    frozen = windows[index]
    epoch = epochs[index]
    _require(frozen["id"] == window, "recovery window")
    balances = {r: (evidence[r][window].gate.policy.book.initial
                    if window in evidence[r] else state["chains"][k]["cash"])
                for r, k in keys.items()}
    design, manifests, policies = _resolve(epoch, balances)
    manifest, policy = manifests[role], policies[role]
    path = _cell_path(work_root, index, role)
    _require(scoring_cell_pin(design, manifest, policy) == frozen["scoring_cell"],
             "recovery scoring cell")
    registry = Registry(path / "cell.grogresearch", design.plan(role))
    gate = Gate(path / "cell.grogrisk", policy)
    spec = dict(strategy=key[0], scenario=key[1], account=key[2], window=window,
                phase="FORWARD", start=frozen["start"], end=frozen["end"],
                contract=frozen["contract"], book_scope=policy.book.scope,
                policy_key=policy.key, predecessor=row["last_forward"],
                profile=manifest.profile, scoring_cell=frozen["scoring_cell"])
    options = dict(registry=registry, attempt=manifest.key,
                   artifacts=path / "artifacts", gate=gate)
    _require(binding["book_scope"] == policy.book.scope
             and binding["policy_key"] == policy.key
             and binding.get("scoring_cell") == frozen["scoring_cell"],
             "recovery original binding")
    return epoch, spec, binding, options


def resolve_paired_claim(chain, *, expected_tip, prior_tip, epochs, work_root,
                         receipt_tips, role, window, registry_tip):
    """Resolve one pinned unfinished claim, but do not link or admit another cell."""
    _pin(registry_tip)
    _, _, binding, options = _paired_recovery_context(
        chain, expected_tip=expected_tip, prior_tip=prior_tip, epochs=epochs,
        work_root=work_root, receipt_tips=receipt_tips, role=role, window=window)
    return recover_trial(**options, expected_tip=registry_tip,
                         expected_claim=binding["trial_claim"])


def recover_paired_receipt(chain, *, expected_tip, prior_tip, epochs, work_root,
                           receipt_tips, role, window, terminal_tip, kind):
    """Link one original committed receipt; never replay, rearm or manufacture cash."""
    _require(kind in ("terminal", "incident"), "paired recovery kind")
    _pin(terminal_tip)
    epoch, spec, _, options = _paired_recovery_context(
        chain, expected_tip=expected_tip, prior_tip=prior_tip, epochs=epochs,
        work_root=work_root, receipt_tips=receipt_tips, role=role, window=window)
    options.update(chain_tip=expected_tip, expected_tip=terminal_tip)
    if kind == "terminal":
        _, after = recover_linked_terminal(
            chain, spec, **options, source=epoch.source, sessions=epoch.sessions,
            event_calendar=epoch.event_calendar, segments=epoch.segments)
    else:
        after = record_linked_incident(chain, spec, **options)
    pins = {r: items.copy() for r, items in receipt_tips.items()}
    pins[role][window] = terminal_tip
    return after, pins


def reconcile_paired_checkpoint(chain, *, expected_tip, prior_tip, epochs, work_root,
                                receipt_tips, role, window, terminal_tip):
    """Verify exactly one already linked cell beyond a retained prefix; write nothing."""
    _require(role in _ROLES, "paired recovery role")
    _pin(prior_tip)
    _pin(terminal_tip)
    state, keys, _ = _verified_roster(chain, expected_tip, epochs, work_root)
    _, trace = chain.verified_trace(expected_tip)
    _require(len(trace) >= 2, "missing checkpoint link")
    before = trace[-3][0] if len(trace) > 2 else make_template(chain.template())[1]
    binding, terminal = trace[-2][1], trace[-1][1]
    key = keys[role]
    _require(before == prior_tip and binding["schema"] == "study-child-v1"
             and terminal["schema"] in ("study-terminal-v1", "study-incident-v1")
             and binding["chain"] == terminal["chain"] == list(key)
             and binding["window"] == terminal["window"] == window
             and state["chains"][key]["open"] is None, "checkpoint link provenance")
    _require(type(receipt_tips) is dict and set(receipt_tips) == set(_ROLES)
             and all(type(v) is dict for v in receipt_tips.values())
             and window not in receipt_tips[role], "checkpoint receipt prefix")
    pins = {r: items.copy() for r, items in receipt_tips.items()}
    pins[role][window] = terminal_tip
    report = inspect_paired_forward(
        chain, expected_tip=expected_tip, epochs=epochs, work_root=work_root, receipt_tips=pins)
    return pins, report


def inspect_paired_forward(chain, *, expected_tip, epochs, work_root, receipt_tips):
    """Rebuild an authenticated prefix report without starting an unexecuted cell.

    Pending slots remain visible; an open binding or abandoned directory requires
    explicit recovery. The caller must supply independently retained tips.
    """
    evidence = restore_paired_prefix(
        chain, expected_tip=expected_tip, epochs=epochs, work_root=work_root,
        receipt_tips=receipt_tips)
    state, keys, windows = _verified_roster(chain, expected_tip, epochs, work_root)
    balances = dict.fromkeys(_ROLES, state["genesis"])
    slots = {role: {slot["window"]: slot for slot in state["chains"][key]["slots"]}
             for role, key in keys.items()}
    designs = {}
    for epoch, window in zip(epochs, windows, strict=True):
        name = window["id"]
        design, manifests, policies = _resolve(epoch, balances)
        designs[name] = design
        for role in _ROLES:
            item = evidence[role].get(name)
            if item is None:
                continue
            _require(item.registry.plan == design.plan(role) and item.attempt == manifests[role].key
                     and item.gate.policy == policies[role], "changed original paired cell")
            slot = slots[role][name]
            if slot["status"] == "finished":
                balances[role] = Fraction(slot["cash"])
    return linked_scored_report(
        chain, expected_tip=expected_tip, designs=designs, evidence=evidence)


def run_paired_forward(chain, *, expected_tip, epochs, work_root, evidence=None,
                       on_commit=None, before_cell=None, on_boundary=None):
    """Execute or resume a fixed pair; no supplied balances, snapshots or automatic retries.

    Return the retained chain tip, original evidence and independently reconstructed report.
    A durable incident blocks only its own suffix; a failed write or open claim must be
    handled by the explicit recovery APIs before this controller may resume.
    An optional receipt-only observer runs after each verified committed link.
    Failure to retain a checkpoint stops before another cell, without retrying.
    The optional before-cell control can veto admission before any new cell work.
    """
    _require(on_commit is None or callable(on_commit), "paired checkpoint observer")
    _require(before_cell is None or callable(before_cell), "paired admission control")
    _require(on_boundary is None or callable(on_boundary), "paired boundary observer")
    state, keys, windows = _verified_roster(chain, expected_tip, epochs, work_root)
    if evidence is None:
        evidence = {role: {} for role in _ROLES}
    _require(type(evidence) is dict and set(evidence) == set(_ROLES)
             and all(type(v) is dict for v in evidence.values()), "paired evidence")
    evidence = {role: items.copy() for role, items in evidence.items()}
    _existing_prefix(chain, expected_tip, state, keys, windows, work_root, evidence)
    designs = {}
    tip = expected_tip
    for index, (epoch, window) in enumerate(zip(epochs, windows, strict=True)):
        name = window["id"]
        state, _ = chain.verified_trace(tip)
        balances = {role: (Fraction(evidence[role][name].gate.policy.book.initial)
                           if name in evidence[role] else state["chains"][key]["cash"])
                    for role, key in keys.items()}
        design, manifests, policies = _resolve(epoch, balances)
        designs[name] = design
        opening = None
        for role, key in keys.items():
            row = state["chains"][key]
            manifest, policy = manifests[role], policies[role]
            _require(scoring_cell_pin(design, manifest, policy) == window["scoring_cell"],
                     "resolved paired cell")
            if name in evidence[role]:
                item = evidence[role][name]
                _require(item.registry.plan == design.plan(role) and item.attempt == manifest.key
                         and item.gate.policy == policy and item.source == epoch.source
                         and item.sessions == epoch.sessions and item.segments == epoch.segments
                         and item.event_calendar == epoch.event_calendar,
                         "changed original paired cell")
                continue
            if row["halted"] or row["blocked"]:
                _require(any(s["window"] == name and s["status"] == "blocked"
                             for s in row["slots"]), "unrecorded blocked paired slot")
                continue
            _require(row["index"] == index, "paired forward order")
            previous = evidence[role].get(windows[index - 1]["id"]) if index else None
            _require((previous is None) == (row["last_forward"] is None),
                     "missing paired predecessor")
            if before_cell is not None:
                before_cell(tip, role, name)
            if opening is None:
                opening = _first_quote(epoch)
            item, tip = _execute_cell(
                chain, tip, epoch, window, key, role, design, manifest, policy, previous,
                row["last_forward"], _cell_path(work_root, index, role), opening,
                on_boundary=on_boundary)
            evidence[role][name] = item
            state, _ = chain.verified_trace(tip)
            if on_commit is not None:
                on_commit(tip, {r: {n: v.expected_tip for n, v in items.items()}
                                for r, items in evidence.items()})
    report = linked_scored_report(chain, expected_tip=tip, designs=designs, evidence=evidence)
    return tip, evidence, report
