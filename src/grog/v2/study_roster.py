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
