"""Draft G01 logical roster and capacity accounting; no execution authority."""

from dataclasses import asdict, dataclass


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def h1_strategies():
    from grog.v2.strategy import CHANNELS, Rule, Strategy

    return tuple(Strategy(Rule.S2, c, a) for c in CHANNELS for a in (3, 4, 5)) + tuple(
        Strategy(rule) for rule in (Rule.EMA, Rule.MOMENTUM, Rule.FLAT))


@dataclass(frozen=True, slots=True)
class RosterDesign:
    """Commit the logical schedule before resolving per-account execution manifests."""

    schedule: object
    frictions: tuple
    short_allowed: bool
    s1_delay_ms: int
    event_bound: bool = False

    def __post_init__(self):
        from grog.v2.evaluation import Friction, Stress
        from grog.v2.research import Plan
        from grog.v2.s1_replay import strategy_pin
        from grog.v2.strategy import Rule, Strategy
        from grog.v2.stress_pairs import shock_dimensions

        _require(type(self.schedule) is Plan and len(self.schedule.folds) <= 8
                 and self.schedule.primary == Strategy(Rule.S2).key
                 and self.schedule.trials == tuple(sorted(s.key for s in h1_strategies())),
                 "G01 logical H1 roster")
        _require(type(self.frictions) is tuple and all(type(f) is Friction for f in self.frictions)
                 and tuple(f.case for f in self.frictions) == tuple(Stress), "G01 scenario roster")
        shock_dimensions(self.frictions[0], self.frictions[1])
        shock_dimensions(self.frictions[1], self.frictions[2])
        _require(type(self.short_allowed) is bool and type(self.event_bound) is bool,
                 "G01 execution assumptions")
        strategy_pin(self.s1_delay_ms)

    @property
    def key(self):
        from grog.v2.domain import _digest

        return _digest(["g01-logical-roster-v1", self.schedule.key,
                        [asdict(f) for f in self.frictions], self.short_allowed,
                        self.s1_delay_ms, self.event_bound])


def _cell_id(group, model, strategy):
    from grog.v2.domain import _digest

    return _digest(["g01-logical-cell-v1", group, model, strategy])


def _cell(common, design, friction, model, strategy, *, primary=False, reference=None,
          reason=None):
    from grog.v2.trial_entry import simulator_pin

    s1 = model == "S1-common-scored"
    pin = simulator_pin(friction, design.short_allowed, checked=True, s1=s1, repeat=s1,
                        event_bound=design.event_bound, common_scored=model != "H1")
    return common | dict(cell=_cell_id(common["group"], model, strategy), strategy=strategy,
                         model=model, simulator=pin, primary=primary,
                         reference=reference, unsupported=reason)


def logical_roster(design):
    """Enumerate every nominal development cell, plus distinct aligned H1 companions.

    The schedule pins dates, data and strategy identities, not resolved future account
    profiles. A row is not a registry attempt or a claim that it can be replayed.
    """
    from grog.v2.domain import _digest
    from grog.v2.research import MAX_UNQUALIFIED_STUDY_CELLS, development_cells
    from grog.v2.s1_replay import strategy_pin
    from grog.v2.strategy import HOUR

    _require(type(design) is RosterDesign, "logical roster design")
    plan, key = design.schedule, design.key
    frozen_s1 = strategy_pin(design.s1_delay_ms)
    cells, companions = [], []
    strategies = h1_strategies()
    for fold, phase, part in development_cells(plan):
        for friction in design.frictions:
            case = friction.case.value
            group = _digest(["g01-logical-group-v1", key, fold, phase, case])
            common = dict(group=group, fold=fold, phase=phase.value, scenario=case,
                          input_digest=part.digest, window=asdict(part.window), registered=False)

            primary_id = _cell_id(group, "H1", plan.primary)
            for strategy in strategies:
                primary = strategy.key == plan.primary
                cells.append(_cell(common, design, friction, "H1", strategy.key,
                                   primary=primary, reference=None if primary else primary_id))
            # Existing scored S1/H1 code requires UTC-hour-aligned partitions.
            # Session alignment, data coverage and joint warmup still need native evidence.
            reason = None if part.window.start % HOUR == part.window.end % HOUR == 0 else (
                "unaligned S1 partition")
            companion = _cell(common, design, friction, "H1-common-scored", plan.primary,
                              reason=reason)
            companions.append(companion)
            cells.append(_cell(common, design, friction, "S1-common-scored", frozen_s1,
                               reference=companion["cell"], reason=reason))
    expanded = cells + companions
    groups = len(plan.folds) * 2 * len(design.frictions)
    _require(len(cells) == 13 * groups and len(companions) == groups
             and len({r["cell"] for r in expanded}) == len(expanded)
             and sum(r["primary"] for r in cells) == groups, "logical roster collision")
    cap = MAX_UNQUALIFIED_STUDY_CELLS
    return dict(schema="synthetic-g01-logical-roster-v1", design=key, schedule=plan.key,
                groups=groups, h1_cells=12 * groups, s1_cells=groups,
                nominal_cells=len(cells), aligned_h1_companion_cells=len(companions),
                expanded_cells=len(expanded), cells=cells, aligned_h1_companions=companions,
                unsupported_cells=[r["cell"] for r in expanded if r["unsupported"] is not None],
                capacity=dict(existing_cell_limit=cap, nominal_within_limit=len(cells) <= cap,
                              expanded_within_limit=len(expanded) <= cap, chunking=False),
                unresolved=("resolved contract, policy and carried account profiles",
                            "session alignment, common warmup and scored coverage",
                            "per-window resource budgets and full matrix verification"),
                event_bound=design.event_bound, planning_only=True, execution_authorized=False,
                ranking=None, qualified=False, holdout_access_authorized=False)


@dataclass(frozen=True, slots=True)
class PartitionInput:
    """Declared B1 metadata for feasibility only; not proof of input bytes."""

    source: object
    sessions: tuple
    segments: tuple | None = None
    event_calendar: object = None


def _partition_feasibility(design, partition, item):
    from grog.v2.boundary import Manifest
    from grog.v2.research import input_pin
    from grog.v2.research_input import _schedule, _segment_sources, calendar_pin, scope_pin
    from grog.v2.s1_replay import CANONICAL_SYMBOL, _closures

    if item is None:
        return dict(bars=None, reason="missing partition metadata", comparison_reason=None)
    _require(type(item) is PartitionInput and type(item.source) is Manifest,
             "roster partition metadata")
    source = item.source
    manifests, rewarm = _segment_sources(source, item.segments)
    plan = design.schedule
    digests = tuple(m.input_sha256 for m in manifests)
    _require(plan.holdout.digest not in digests, "holdout segment")
    _require(input_pin(digests) == partition.digest and scope_pin(source) == plan.scope
             and calendar_pin(source, item.sessions, segments=item.segments,
                              event_calendar=item.event_calendar) == plan.calendar
             and (item.event_calendar is not None) == design.event_bound,
             "roster partition binding")
    window, contract = partition.window, source.contract
    reason = comparison_reason = None
    bars = None
    if not max(contract.valid_from, contract.known_at) <= window.start < window.end <= (
            manifests[-1].contract.valid_until):
        reason = "partition crosses contract validity or known-at boundary"
    elif rewarm is not None:
        reason = "separate contract epoch required"
    else:
        _require(all(scope_pin(m) == plan.scope for m in manifests), "roster segment scope")
        try:
            _, starts = _schedule(window, item.sessions)
            bars = len(starts)
        except ValueError as exc:
            reason = str(exc)
    if reason is None:
        if contract.grid.identity.symbol != CANONICAL_SYMBOL:
            comparison_reason = "S1 requires explicit synthetic XAUUSD identity"
        else:
            try:
                _closures(source, window)
            except ValueError as exc:
                comparison_reason = str(exc)
    return dict(bars=bars, reason=reason, comparison_reason=comparison_reason)


def roster_feasibility(design, *, inputs, allocations):
    """Check all frozen cells without reading data, registering attempts or sharding a study.

    Inputs use (fold, phase.value) keys. Allocations use logical cell IDs and the
    existing window_capacity fields. Allocated bytes are not measured disk usage.
    """
    from grog.v2.path_exercise import forecast, window_capacity
    from grog.v2.research import development_cells
    from grog.v2.strategy import WARMUP

    roster = logical_roster(design)
    cells = roster["cells"] + roster["aligned_h1_companions"]
    partitions = {(fold, phase.value): part for fold, phase, part in
                  development_cells(design.schedule)}
    _require(type(inputs) is dict and all(
        type(key) is tuple and len(key) == 2 and type(key[0]) is int
        and type(key[1]) is str and key in partitions for key in inputs),
        "unexpected roster partition")
    _require(type(allocations) is dict and set(allocations) <= {c["cell"] for c in cells},
             "unexpected roster allocation")
    limits = forecast(attempts=0, cycles=0, bars=0, archive_bytes=0,
                      terminal_bytes=0, claim_bytes=0)["limits"]
    metadata = {key: _partition_feasibility(design, part, inputs.get(key))
                for key, part in partitions.items()}
    totals = dict.fromkeys(limits, 0)
    rows = []
    for cell in cells:
        found = metadata[cell["fold"], cell["phase"]]
        bars = found["bars"]
        reasons = []
        for reason in (cell["unsupported"], found["reason"],
                       found["comparison_reason"] if cell["model"] != "H1" else None):
            if reason is not None and reason not in reasons:
                reasons.append(reason)
        allocation = allocations.get(cell["cell"])
        exceeded = []
        if cell["cell"] not in allocations:
            reasons.append("missing cell allocation")
        else:
            _require(type(allocation) is dict and set(allocation) == set(limits)
                     and all(type(v) is int and v > 0 for v in allocation.values()),
                     "invalid roster allocation")
            exceeded = [name for name, limit in limits.items() if allocation[name] > limit]
            if exceeded:
                reasons.append("explicit capacity stop")
            else:
                window_capacity(allocation)
            if bars is not None and bars > allocation["bars"]:
                reasons.append("scheduled bars exceed cell allocation")
            for name, value in allocation.items():
                totals[name] += value
            allocation = dict(allocation)
        rows.append(dict(cell=cell["cell"], group=cell["group"], fold=cell["fold"],
                         phase=cell["phase"], scenario=cell["scenario"], model=cell["model"],
                         scheduled_bars=bars, allocation=allocation, exceeded=exceeded,
                         scheduled_bars_meet_h1_minimum=None if bars is None else bars >= WARMUP,
                         reasons=reasons,
                         status="blocked" if reasons else "declared within limits"))
    cap = roster["capacity"]["existing_cell_limit"]
    blockers = []
    if len(cells) > cap:
        blockers.append("explicit study capacity stop")
    if any(row["reasons"] for row in rows):
        blockers.append("unresolved or over-budget cells")
    return dict(schema="synthetic-g01-roster-feasibility-v1", design=design.key,
                cells=rows, expanded_cells=len(cells), existing_cell_limit=cap,
                minimum_cell_shortfall=max(0, len(cells) - cap),
                limits=limits, supplied_allocations=len(allocations),
                allocated_totals=totals, blockers=blockers,
                status="blocked" if blockers else "declared forecasts only",
                measured_resources=False, bytes_verified=False, chunking=False,
                execution_authorized=False, qualified=False, holdout_access_authorized=False)


# These are qualification requirements, not values inferred from a synthetic fixture.
_OPEN_FREEZE_FIELDS = (
    "experiment ID, actual code tree, lock, environment, report version and reviewer",
    "licensed instrument, account eligibility, currency, starting cash, external flows and steps",
    "raw historical data rights, hashes, cleaning decisions and point-in-time availability",
    "actual UTC training, purge, embargo, forward and independent sealed intervals",
    "contract switch schedule, warmup-only history, common eligibility and forward predecessors",
    "session, news revision source, blackouts, expiry, flatten lead and quote/gap rules",
    "venue tick value, FX, settlement, collateral, margin tiers and all fee minima",
    "empirical latency, slippage, spread, depth, outage and combined severe shock parameters",
    "clock resolution, simulator and bootstrap versions, rounding and conditional cost estimation",
    "paired comparison scope, missing observations, opportunity valuation and zero control",
    "complete cell capacity and verified resource budget without sharding",
    "independent safety review, freeze approval and separately authorized holdout release",
)


def synthetic_freeze_record(design, *, inputs, allocations):
    """Content-address a draft roster and its declared feasibility, not a qualified protocol.

    Uses metadata and allocations only. No file reader, registry, execution or holdout
    access. A changed declaration must produce a different record digest. Even a
    feasible smaller fixture cannot authorize the full study.
    """
    import json

    from grog.v2.domain import _digest

    feasibility = roster_feasibility(design, inputs=inputs, allocations=allocations)
    roster = logical_roster(design)
    metadata = []
    for (fold, phase), item in sorted(inputs.items()):
        row = None if item is None else dict(
            source=item.source.fingerprint,
            segments=None if item.segments is None else [m.fingerprint for m in item.segments],
            sessions=[asdict(s) for s in item.sessions],
            event_calendar=None if item.event_calendar is None else item.event_calendar.key,
        )
        metadata.append(dict(fold=fold, phase=phase, metadata=row))
    body = dict(schema="synthetic-g01-freeze-candidate-v1", evidence="SYNTHETIC",
                draft=True, design=design.key, schedule=json.loads(design.schedule.body),
                assumptions=dict(frictions=[asdict(f) for f in design.frictions],
                                 short_allowed=design.short_allowed,
                                 s1_delay_ms=design.s1_delay_ms, event_bound=design.event_bound),
                declared_metadata=metadata, roster=roster, feasibility=feasibility,
                unresolved_qualification_fields=list(_OPEN_FREEZE_FIELDS),
                historical_protocol_frozen=False, execution_authorized=False,
                qualified=False, holdout_access_authorized=False)
    return body | {"digest": _digest(body)}
