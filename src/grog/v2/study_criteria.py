"""G01 draft criterion diagnostics; synthetic evidence cannot authorize qualification."""

from fractions import Fraction

from grog.v2.trip_diagnostics import pool_trip_diagnostics


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _row(name, condition, observed, requirement):
    return dict(criterion=name, status=("insufficient" if condition is None else
                                        "met" if condition else "not_met"),
                observed=observed, requirement=requirement)


def _positive(value):
    return None if value is None else Fraction(value) > 0


def _complete(path):
    return path["continuity_verified"] and not path["incident"]


def _observed(path):
    """Even a failed or incomplete prefix can contain authenticated economic losses."""
    perf = path["performance"]
    if perf is None:
        return None
    rows = tuple(w["report"]["performance"]["trip_diagnostics"] for w in path["windows"]
                 if w["report"] is not None and w["report"]["performance"] is not None)
    metrics = pool_trip_diagnostics(rows)
    _require(metrics["net"] == perf["net"] and metrics["trips"] == perf["totals"]["trips"],
             "study trip reconciliation")
    return metrics | dict(scope="complete" if path["continuity_verified"] else "verified prefix",
                          incident=path["incident"], currency=path["currency"],
                          drawdown=perf["drawdown"]["fraction"])


def _intervals_positive(intervals):
    if not intervals:
        return None
    lowers = [None if r["lower"] is None else Fraction(r["lower"]) for r in intervals]
    if any(v is not None and v <= 0 for v in lowers):
        return False
    return True if all(v is not None for v in lowers) else None


def _intervals_defined(intervals):
    return bool(intervals) and all(
        row["lower"] is not None and row["upper"] is not None and row["undefined"] == 0
        for row in intervals)


def _roster(base, stress):
    from grog.v2.strategy import CHANNELS, Rule, Strategy

    expected = [Strategy(Rule.S2, c, a) for c in CHANNELS for a in (3, 4, 5)]
    expected.extend(Strategy(rule) for rule in (Rule.EMA, Rule.MOMENTUM, Rule.FLAT))
    primary = base["primary"]
    observed = {(r["strategy"], "BASE"): r["inference"] is not None for r in base["paths"]}
    observed.update({(primary, r["scenario"]): r["comparison"]["net_difference"] is not None
                     for r in stress})
    cells = []
    for strategy in expected:
        for scenario in ("BASE", "ADVERSE", "SEVERE"):
            key = strategy.key, scenario
            cells.append(dict(strategy=key[0], rule=strategy.rule.value,
                              channel=strategy.channel, atr_half_units=strategy.atr_half_units,
                              scenario=scenario, registered=key in observed,
                              scored=observed.get(key, False)))
    return cells


def _simple_controls(base, comparisons):
    """A comparable simpler path weakly dominates on both axes, strictly on at least one."""
    from grog.v2.strategy import Rule, Strategy

    primary = base["paths"][0]["path"]
    controls = {r["strategy"]: r["path"] for r in base["paths"][1:]}
    comparable = {r["strategy"] for r in comparisons if r["net_difference"] is not None}
    rows = []
    for rule in (Rule.FLAT, Rule.EMA, Rule.MOMENTUM):
        key = Strategy(rule).key
        row = dict(rule=rule.value, dominates=None)
        if key in comparable:
            a, b = primary["performance"], controls[key]["performance"]
            left_net, right_net = Fraction(a["net"]), Fraction(b["net"])
            left_dd, right_dd = (Fraction(p["drawdown"]["fraction"]) for p in (a, b))
            row.update(primary_net=str(left_net), control_net=str(right_net),
                       primary_drawdown=str(left_dd), control_drawdown=str(right_dd),
                       dominates=right_net >= left_net and right_dd <= left_dd
                       and (right_net > left_net or right_dd < left_dd))
        rows.append(row)
    return rows


def _assessment(report):
    """Private consumer of a fresh authenticated scenario report, not an input API."""
    base, stress = report["base"], report["stress"]
    primary = base["paths"][0]
    paths = [(r["strategy"], "BASE", r["path"]) for r in base["paths"]]
    paths.extend((base["primary"], r["scenario"], r["path"]) for r in stress)
    metrics = [{"strategy": strategy, "scenario": case, "metrics": _observed(path)}
               for strategy, case, path in paths]
    main = metrics[0]["metrics"]
    inference = primary["inference"]
    complete = _complete(primary["path"])
    criteria = []

    def add(name, condition, observed, requirement):
        criteria.append(_row(name, condition, observed, requirement))

    incident = any(path["incident"] for _, _, path in paths)
    all_complete = all(_complete(path) for _, _, path in paths)
    add("declared_path_completion", False if incident else True if all_complete else None,
        dict(incident=incident, complete_paths=sum(_complete(p) for _, _, p in paths),
             declared_paths=len(paths)), "all declared paths complete and nonincident")
    trips = None if main is None else main["trips"]
    add("minimum_trips", True if complete and trips is not None and trips >= 200 else None,
        trips, "at least 200 completed OOS trips; synthetic count only")
    add("historical_oos_duration", None, dict(folds=len(base["folds"]),
        registered_window_ms=sum(f["end"] - f["start"] for f in base["folds"])),
        "at least 12 months of qualifying OOS history; synthetic windows do not establish it")
    expectancy = None if inference is None else inference["expectancy"]
    add("positive_expectancy", _positive(expectancy), expectancy, "net per trip > 0")
    intervals = None if inference is None else inference["intervals"]
    add("positive_lower_bounds", _intervals_positive(intervals), intervals,
        "95% lower expectancy bound > 0 for each 5/10/20-session block")
    pf = None if main is None else main["profit_factor"]
    add("net_profit_factor", Fraction(pf) > 1 if complete and pf is not None else None,
        pf, "net winning P&L / absolute net losing P&L > 1; undefined without losses")
    removed = None if inference is None else inference["leave_one_fold_out"]
    add("leave_one_fold_out", None if removed is None else all(Fraction(n) > 0 for n in removed),
        removed, "all remaining fold nets > 0; actual quarter identity still requires freeze")
    for (_, case, path), row in zip(paths, metrics, strict=True):
        observed = row["metrics"]
        prefix = f"{case}:{row['strategy']}"
        dd = None if observed is None else observed["drawdown"]
        safe = None if dd is None else Fraction(dd) < Fraction(1, 20)
        add(f"{prefix}:drawdown", False if safe is False else
            True if safe and _complete(path) else None, dd, "observed marked drawdown < 5%")
        counts = None if observed is None else observed["observed_breaches"]
        breach = counts is not None and any(counts.values())
        add(f"{prefix}:mark_latches", False if breach else
            True if counts is not None and _complete(path) else None,
            None if observed is None else dict(marks=observed["observed_marks"], reasons=counts),
            "no observed floor, protection or stressed-floor latch reasons; not full safety proof")
    adverse = next(r for r in stress if r["scenario"] == "ADVERSE")
    adverse_net = (adverse["path"]["performance"]["net"]
                   if adverse["comparison"]["net_difference"] is not None else None)
    add("positive_adverse_net", _positive(adverse_net), adverse_net,
        "positive matched adverse net; actual venue cost realism still unverified")
    add("adjacent_grid", report["adjacent_grid"]["three_of_four"], report["adjacent_grid"],
        "at least three of four immediate BASE neighbors positive, all four observed")
    simple = _simple_controls(base, report["base_control_comparisons"])
    dominates = any(r["dominates"] is True for r in simple)
    add("simpler_control_dominance", False if dominates else
        True if all(r["dominates"] is False for r in simple) else None,
        simple, "no comparable simpler control dominates net and drawdown")
    daily = [report["base_zero_risk_day"]["intervals"]]
    daily.extend(r["risk_day_intervals"] for r in report["base_control_comparisons"])
    daily.extend(r["comparison"]["risk_day_intervals"] for r in stress)
    defined = sum(_intervals_defined(intervals) for intervals in daily)
    add("paired_risk_day_coverage", True if defined == len(daily) else None,
        dict(defined_comparisons=defined, declared_comparisons=len(daily)),
        "paired complete risk-day intervals against zero and declared paths")
    roster = _roster(base, stress)
    for name, cases in (("base_h1_roster", ("BASE",)),
                        ("h1_stress_roster", ("BASE", "ADVERSE", "SEVERE"))):
        cells = [r for r in roster if r["scenario"] in cases]
        scored = sum(r["scored"] for r in cells)
        add(name, True if scored == len(cells) else None,
            dict(scored=scored, expected=len(cells), missing=[r for r in cells if not r["scored"]]),
            "all corresponding H1 cells scored; reporting requirement, not capacity authorization")
    for name, requirement in (
        ("s1_comparability", "comparable frozen S1 path or documented exclusion"),
        ("fee_replay", "causal changed-fee replay; fixed-fill sensitivity is not replay"),
        ("venue_cost_calibration",
         "empirical latency, slippage, liquidity, margin and fee evidence"),
        ("combined_faults", "independent and combined severe fault coverage"),
        ("monetary_opportunity", "preregistered counterfactual opportunity valuation"),
        ("economic_feasibility",
         "independent FX, settlement, collateral and minimum capital oracle"),
        ("operational_safety_review",
         "independent lifecycle, recovery and protection qualification"),
        ("frozen_protocol", "frozen G01 protocol and adequate independent development sample"),
        ("sealed_sample", "separately authorized independent holdout; no access here"),
    ):
        add(name, None, None, requirement)
    first_failed = next((r["criterion"] for r in criteria if r["status"] == "not_met"), None)
    first_missing = next((r["criterion"] for r in criteria if r["status"] == "insufficient"), None)
    return dict(verdict="REJECT" if first_failed else "INSUFFICIENT", first_failed=first_failed,
                first_insufficient=first_missing, criteria=criteria, observed_paths=metrics,
                qualified=False, holdout_access_authorized=False)


def study_criteria_report(chain, *, expected_tip, design, evidence):
    """Only original local synthetic account evidence; no caller-supplied scores."""
    from grog.v2.scenario_inference import scenario_report

    report = scenario_report(chain, expected_tip=expected_tip, design=design, evidence=evidence)
    return dict(schema="synthetic-study-criteria-v1", design=report["design"],
                chain=report["chain"], evidence="SYNTHETIC", scenario=report,
                **_assessment(report))
