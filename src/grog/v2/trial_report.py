"""Exact, synthetic-only development reports. Never rank or authorize a trial."""

from collections import defaultdict
from fractions import Fraction
from re import fullmatch

from grog.v2.comparisons import classify_stored
from grog.v2.domain import _digest
from grog.v2.evaluation import RoundTrip, SessionNet, bootstrap, loss_excess, summarize
from grog.v2.research import Outcome, Phase
from grog.v2.research_input import _schedule, calendar_pin, scope_pin
from grog.v2.risk import _require
from grog.v2.trial_run import _validate_terminal, _verify_artifact, _verify_claim
from grog.v2.trial_study import _matrix


def _money(value):
    _require(type(value) is str and len(value) <= 128
             and fullmatch(r"-?[0-9]+(?:/[0-9]+)?", value), "exact money required")
    try:
        number = Fraction(value)
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError("invalid report money") from exc
    _require(str(number) == value, "noncanonical money")
    return number


def _trips(body, window):
    trips = []
    last = window.start
    for item in body["trips"]:
        trip = RoundTrip(*(_money(item[k]) for k in ("gross", "costs", "initial_risk", "turnover")),
                         item["side"], item["entry_ms"], item["exit_ms"])
        window.check_label(trip.entry_ms, trip.exit_ms)
        _require(trip.entry_ms >= last, "overlapping trips")
        last = trip.exit_ms
        trips.append(trip)
    return tuple(trips)


def _financials(body, trips):
    metrics = summarize(trips, unresolved=0, hard_violations=0)
    econ = body["economics"]
    for key, value in (
        ("gross", metrics.gross), ("fees", metrics.costs), ("net", metrics.net),
        ("turnover", metrics.turnover), ("mean_r", metrics.mean_r),
        ("hit_rate", metrics.hit_rate), ("profit_factor", metrics.profit_factor),
        ("expectancy", metrics.expectancy),
        ("break_even_cost_per_turnover", metrics.gross / metrics.turnover
         if metrics.turnover else None),
    ):
        _require(econ[key] == (None if value is None else str(value)), "trip economics mismatch")
    _require(_money(econ["opening"]) + metrics.net == _money(econ["closing"])
             == _money(body["cash"]) == _money(body["marks"]["last"]), "cash mismatch")
    execution = body["execution"]
    _require(all(type(n) is int and n >= 0 for n in execution.values())
             and execution["long"] == sum(t.side == 1 for t in trips)
             and execution["short"] == sum(t.side == -1 for t in trips)
             and execution["full"] + execution["partial"] == execution["closed"] == len(trips)
             and execution["submitted"] == len(trips) + execution["unfilled"]
             and execution["unfilled"] == body["unfilled"], "execution counts")
    return metrics


def _sessions(window, calendar, trips):
    eligible, _ = _schedule(window, calendar)
    i = 0
    rows = []
    for session in eligible:
        total = Fraction(0)
        start = i
        while i < len(trips) and trips[i].exit_ms < session.end:
            _require(trips[i].exit_ms >= session.start, "exit outside session")
            total += trips[i].net
            i += 1
        rows.append(SessionNet(session.start, total, i - start))
    _require(i == len(trips), "unassigned trade")
    return tuple(rows)


def _estimates(folds):
    estimates = []
    for block in (5, 10, 20):
        value = bootstrap(folds, block, draws=10000, seed=4201)
        estimates.append(dict(block=block, draws=value.draws, undefined=value.undefined,
                              lower=None if value.lower is None else str(value.lower),
                              upper=None if value.upper is None else str(value.upper)))
    return estimates


def _report_cell(row, body, window, calendar):
    failed = body["outcome"] == Outcome.FAILED
    if failed:
        row.update(error_digest=body.get("error_digest"), unresolved=body.get("unresolved"),
                   halted=body.get("halted"), position=body.get("position"))
        if "economics" not in body:
            return None
        _require(body.get("halted") is True and body.get("position") == 0
                 and not any(body.get(k) for k in ("pending", "unknown", "unresolved")),
                 "unreconciled failed economics")
    trips = _trips(body, window)
    if body["reason"] != "no signal":
        _financials(body, trips)
        excess = loss_excess(trips)
        _require(body.get("loss_over_initial_risk", excess) == excess, "loss excess mismatch")
        row.update(economics=body["economics"], marks=body["marks"], execution=body["execution"],
                   breaches=body["breached_mark_counts"], loss_over_initial_risk=excess)
    if "missed_execution" in body:
        row["missed_execution"] = body["missed_execution"]
    sessions = _sessions(window, calendar, trips)
    row["sessions"] = [dict(start=s.session_start, trips=s.trips, net=str(s.net))
                       for s in sessions]
    row["holding_ms"] = [t.exit_ms - t.entry_ms for t in trips]
    return sessions


def _execution_digest(body, fixtures):
    """Compare replay content independently of local file identities and FINISH hashes."""
    data = {key: value for key, value in body.items() if key not in ("claim", "registry")}
    return _digest(["synthetic-execution-v1", fixtures, data])


def study_report(registry, tip, *, artifacts, source, calendar, continuity=None,
                 event_calendar=None):
    """Recheck the registry and group forward exit sessions by profile and strategy."""
    if isinstance(continuity, bool):
        raise ValueError("continuity is derived")
    confirmed = frozenset()
    if continuity is not None:
        from grog.v2.account_chain import ChainLog

        _require(type(continuity) is ChainLog, "continuity is derived")
        confirmed = continuity.confirmed_series()
    plan = registry.plan
    _require(scope_pin(source) == plan.scope and calendar_pin(
        source, calendar, event_calendar=event_calendar) == plan.calendar,
        "study calendar mismatch")
    _require(not _matrix(registry, tip, artifacts), "unfinished study")
    cells = []
    executions = {}
    stresses = {}
    forward = defaultdict(dict)
    for record in registry.view(tip).attempts:
        m = record.manifest
        strategy = dict(m.pins)["strategy"]
        body = _verify_artifact(artifacts, m.key, record, plan)
        _validate_terminal(body, m, plan)
        if event_calendar is not None:
            _require(body.get("event_calendar") == event_calendar.key
                     and body.get("calendar") == plan.calendar, "study event calendar evidence")
        claim = _verify_claim(registry, m.key, body)
        key = (m.fold, m.phase, m.profile, strategy)
        executions[key] = _execution_digest(body, claim["fixtures"])
        part = plan.partition(m.phase, m.fold)
        row = dict(fold=m.fold, phase=m.phase, strategy=strategy, profile=m.profile,
                   primary=strategy == plan.primary, stress=body["stress"], attempt=m.key,
                   artifact=record.artifact, execution_digest=executions[key],
                   verdict=body["verdict"], reason=record.reason,
                   terminal_class=classify_stored(body),
                   outcome=record.outcome, start=part.window.start, end=part.window.end)
        if event_calendar is not None:
            row.update(calendar=body["calendar"], event_calendar=body["event_calendar"])
        cells.append(row)
        stresses[m.profile, strategy] = body["stress"]
        group = forward[m.profile, strategy]
        sessions = _report_cell(row, body, part.window, calendar)
        if m.phase is Phase.FORWARD and record.outcome is Outcome.COMPLETE:
            group[m.fold] = sessions
    series = []
    for (profile, strategy), groups in sorted(forward.items()):
        complete = len(groups) == len(plan.folds)
        # A full roster does not prove that independently created accounts
        # share risk history. Keep estimates separate until that chain is verified.
        individual = [dict(fold=i, intervals=_estimates((groups[i],))) for i in sorted(groups)]
        estimates = individual[0]["intervals"] if complete and len(individual) == 1 else None
        linked = complete and (profile, strategy, stresses[profile, strategy]) in confirmed
        series.append(dict(profile=profile, strategy=strategy, complete=complete,
                           intervals=estimates, seed=4201, fold_estimates=individual,
                           continuity_verified=linked,
                           missing_folds=sorted(set(range(len(plan.folds))) - groups.keys())))
    order = [(fold, phase, profile, strategy) for fold in range(len(plan.folds))
             for phase in (Phase.TRAIN, Phase.FORWARD)
             for profile in plan.profiles for strategy in plan.trials]
    comparison = _digest(["synthetic-replays-v1", plan.key, [executions[k] for k in order]])
    return dict(schema="synthetic-study-v1", plan=plan.key, tip=tip, qualified=False,
                execution_digest=comparison,
                evidence="SYNTHETIC", verdict="REJECT" if any(
                    row["outcome"] is Outcome.FAILED for row in cells) else "INSUFFICIENT",
                cells=cells, forward=series)
