"""Matched continuous H1 scenario and risk-day diagnostics; never a release gate."""

from dataclasses import asdict, dataclass
from fractions import Fraction

from grog.v2.evaluation import Friction, SessionNet, Stress
from grog.v2.fold_inference import InferenceDesign, _hash, _paired, _require, _score


@dataclass(frozen=True, slots=True)
class ScenarioDesign:
    """Extend the preregistered BASE design with two worsening primary paths."""

    base: InferenceDesign
    reference: Friction
    adverse: Friction
    severe: Friction
    short_allowed: bool = False

    def __post_init__(self):
        from grog.v2.research import require_study_capacity
        from grog.v2.stress_pairs import shock_dimensions

        _require(type(self.base) is InferenceDesign and type(self.short_allowed) is bool,
                 "scenario design")
        _require(all(type(f) is Friction for f in self.frictions)
                 and tuple(f.case for f in self.frictions) == tuple(Stress), "scenario roster")
        shock_dimensions(self.reference, self.adverse)
        shock_dimensions(self.adverse, self.severe)
        require_study_capacity(len(self.base.folds) * len(self.paths))

    @property
    def frictions(self):
        return self.reference, self.adverse, self.severe

    @property
    def paths(self):
        return tuple((s, Stress.BASE.value) for s in self.base.strategies) + (
            (self.base.primary, Stress.ADVERSE.value), (self.base.primary, Stress.SEVERE.value))

    @property
    def key(self):
        return _hash(["continuous-scenario-inference-v1", asdict(self)])


def _series(path, folds):
    if not path["continuity_verified"] or path["incident"]:
        return None, "incomplete or incident account path"
    result = []
    for window, fold in zip(path["windows"], folds, strict=True):
        rows, reason, _ = _score(window, fold)
        if reason:
            return None, reason
        result.append(rows)
    return tuple(result), None


def _daily_series(path, folds):
    """Use only whole scored risk days; grouping comes from the pinned policy."""
    from grog.v2.continuous_performance import _daily_returns

    scored, reason = _series(path, folds)
    if reason:
        return None, None, reason
    reports = [w["report"]["performance"] for w in path["windows"]]
    _, reason = _daily_returns(reports)
    if reason:
        return None, None, reason
    dates, values = [], []
    for perf, fold, sessions in zip(reports, folds, scored, strict=True):
        expected = set(fold.sessions)
        keys, rows = [], []
        for day in perf["days"]:
            members = {s["start"] for s in perf["sessions"] if s["day"] == day["period"]}
            _require(len(members) == day["sessions"], "risk-day membership")
            included = members & expected
            if not included:
                continue
            if included != members:
                return None, None, "partially scored risk day"
            keys.append((day["start"], day["end"]))
            rows.append(SessionNet(day["start"], Fraction(day["net"]), day["trips"]))
        if not rows:
            return None, None, "no scored risk days"
        _require(sum((r.net for r in rows), Fraction(0)) == sum(
            (r.net for r in sessions), Fraction(0))
            and sum(r.trips for r in rows) == sum(r.trips for r in sessions),
            "risk-day net or trip reconciliation")
        dates.append(tuple(keys))
        values.append(tuple(rows))
    return tuple(dates), tuple(values), None


def _compare(left, right, folds):
    """Left-minus-right whole-path differences, not per-order opportunity values."""
    a, why = _series(left, folds)
    b, other = _series(right, folds)
    result = dict(net_difference=None, exit_session_intervals=None, risk_day_intervals=None,
                  reason=why or other, risk_day_reason=why or other,
                  opportunity_net=None, opportunity_in_cash=False)
    if a is None or b is None:
        return result
    expected = tuple(f.sessions for f in folds)
    delta = Fraction(left["performance"]["net"]) - Fraction(right["performance"]["net"])
    _require(delta == sum((r.net for f in a for r in f), Fraction(0))
             - sum((r.net for f in b for r in f), Fraction(0)), "scenario net reconciliation")
    result.update(net_difference=str(delta), exit_session_intervals=_paired(expected, a, b))
    dates, daily, reason = _daily_series(left, folds)
    other_dates, other_daily, other_reason = _daily_series(right, folds)
    reason = reason or other_reason
    if reason is None and dates != other_dates:
        reason = "different scored risk-day boundaries"
    result["risk_day_reason"] = reason
    if reason is None:
        starts = tuple(tuple(start for start, _ in fold) for fold in dates)
        result["risk_day_intervals"] = _paired(starts, daily, other_daily)
    return result


def _zero_daily(path, folds):
    dates, rows, reason = _daily_series(path, folds)
    if reason:
        return dict(intervals=None, reason=reason)
    starts = tuple(tuple(start for start, _ in fold) for fold in dates)
    zero = tuple(tuple(SessionNet(start, 0, 0) for start in fold) for fold in starts)
    return dict(intervals=_paired(starts, rows, zero), reason=None)


def _matching_openings(trace, evidence, account):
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
        _require(found.setdefault(name, key) == key, "scenario opening quote confound")
        identity = strategy, case, name
        _require(identity not in seen, "duplicate scenario opening")
        seen.add(identity)
    _require(seen == {(strategy, case, name) for (strategy, case), items in evidence.items()
                      for name in items}, "missing scenario opening")


def _fees(path):
    if not path["continuity_verified"] or path["incident"] or path["performance"] is None:
        return None
    totals = path["performance"]["totals"]
    gross, fees, net = (Fraction(totals[k]) for k in ("gross", "fees", "net"))
    _require(fees >= 0 and gross - fees == net, "fee sensitivity reconciliation")
    return dict(scope="fixed observed fills; not a replay", replaces_primary=False,
                rows=[dict(multiplier=str(factor), fees=str(fees * factor),
                           net=str(gross - fees * factor))
                      for factor in (Fraction(1), Fraction(3, 2), Fraction(2))])


def _neighbors(base):
    from grog.v2.strategy import Rule, Strategy

    results = {r["strategy"]: r["inference"] for r in base["paths"]}
    rows = []
    for channel, atr in ((12, 4), (36, 4), (20, 3), (20, 5)):
        key = Strategy(Rule.S2, channel, atr).key
        metrics = results.get(key)
        net = None if metrics is None else metrics["net"]
        rows.append(dict(strategy=key, channel=channel, atr_half_units=atr, net=net,
                         positive=None if net is None else Fraction(net) > 0))
    complete = all(r["net"] is not None for r in rows)
    positive = sum(r["positive"] is True for r in rows)
    return dict(rows=rows, complete=complete, positive_count=positive,
                three_of_four=None if not complete else positive >= 3)


def scenario_report(chain, *, expected_tip, design, evidence):
    """Require the complete frozen roster; never pool independent or missing paths."""
    from grog.v2.account_chain import ChainLog
    from grog.v2.continuous_performance import WindowEvidence, continuous_report
    from grog.v2.fold_inference import _base_report, _registered_cell
    from grog.v2.research import require_study_capacity
    from grog.v2.stress_pairs import shock_dimensions
    from grog.v2.trial_entry import simulator_pin

    _require(type(chain) is ChainLog and type(design) is ScenarioDesign
             and type(evidence) is dict and set(evidence) <= set(design.paths),
             "scenario evidence")
    state, trace = chain.verified_trace(expected_tip)
    _require(chain.template()["protocol"] == design.key and not state["placeholders"],
             "uncommitted scenario design")
    require_study_capacity(sum(len(p["windows"]) for p in state["chains"].values()))
    roster = {(s, case): p for (s, case, _), p in state["chains"].items()}
    _require(set(roster) == set(design.paths), "scenario chain roster")
    folds = design.base.folds
    by_window = {f.window: f for f in folds}
    reference = roster[design.base.primary, Stress.BASE.value]["windows"]
    original_gates = set()
    for strategy, case in design.paths:
        windows = roster[strategy, case]["windows"]
        _require(windows == reference and all(w["phase"] == "FORWARD" for w in windows)
                 and tuple((w["id"], w["start"], w["end"], w["contract"]) for w in windows)
                 == tuple(f.identity for f in folds), "scenario fold or capacity roster")
        items = evidence.get((strategy, case), {})
        _require(type(items) is dict and set(items) <= set(by_window)
                 and all(type(i) is WindowEvidence for i in items.values()), "scenario cells")
        friction = next(f for f in design.frictions if f.case == case)
        for name, item in items.items():
            flags = dict(checked=True, event_bound=item.event_calendar is not None)
            _registered_cell(item, by_window[name], strategy, design.base,
                             simulator=simulator_pin(friction, design.short_allowed, **flags),
                             reference_simulator=simulator_pin(
                                 design.reference, design.short_allowed, **flags))
            stat = item.gate.path.stat()
            identity = stat.st_dev, stat.st_ino
            _require(identity not in original_gates, "reused scenario store")
            original_gates.add(identity)
    _matching_openings(trace, evidence, state["account"])
    base = _base_report(chain, expected_tip=expected_tip, design=design.base,
                        protocol=design.key, evidence={s: evidence.get((s, "BASE"), {})
                                                       for s in design.base.strategies})
    primary = base["paths"][0]["path"]
    comparisons = []
    for friction in (design.adverse, design.severe):
        case = friction.case.value
        path = continuous_report(chain, expected_tip=expected_tip, strategy=design.base.primary,
                                 scenario=case,
                                 evidence=evidence.get((design.base.primary, case), {}))
        comparisons.append(dict(scenario=case, dimensions=list(shock_dimensions(
            design.reference, friction)), path=path, comparison=_compare(primary, path, folds),
                                fee_sensitivity=_fees(path)))
    _require(chain.tip() == expected_tip, "stale chain tip")
    return dict(schema="continuous-scenario-inference-v1", design=design.key, chain=expected_tip,
                qualified=False, evidence="SYNTHETIC", ranking=None, base=base,
                stress=comparisons, base_fee_sensitivity=_fees(primary),
                adjacent_grid=_neighbors(base), base_zero_risk_day=_zero_daily(primary, folds),
                base_control_comparisons=[dict(strategy=row["strategy"],
                                               **_compare(primary, row["path"], folds))
                                          for row in base["paths"][1:]],
                verdict="REJECT" if base["verdict"] == "REJECT" or any(
                    r["path"]["incident"] for r in comparisons) else "INSUFFICIENT")
