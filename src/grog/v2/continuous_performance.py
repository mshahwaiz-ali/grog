"""Authenticated synthetic forward-account reporting; no study promotion."""

from dataclasses import dataclass
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

_DAY_MS = 86_400_000
_ANNUAL_DAYS = 252
_MIN_DAYS = 20


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _ratio(mean, variance):
    if not variance:
        return None
    squared = _ANNUAL_DAYS * mean * mean / variance
    with localcontext() as ctx:
        ctx.prec = 34
        value = (Decimal(squared.numerator) / Decimal(squared.denominator)).sqrt()
        return str(-value if mean < 0 else value)


def daily_risk_ratios(returns, *, unavailable=None):
    """Descriptive zero-cash-rate ratios; not a frozen G01 acceptance rule."""
    _require(type(returns) is tuple and all(type(r) is Fraction for r in returns),
             "exact daily returns")
    n = len(returns)
    result = dict(days=n, annualization_days=_ANNUAL_DAYS, daily_risk_free="0",
                  daily_target="0", minimum_days=_MIN_DAYS, mean_daily=None,
                  sample_variance=None, downside_second_moment=None, sharpe=None, sortino=None,
                  sharpe_reason=None, sortino_reason=None, qualified=False)
    reason = unavailable or ("fewer than 20 complete risk days" if n < _MIN_DAYS else None)
    if reason:
        return result | dict(sharpe_reason=reason, sortino_reason=reason)
    mean = sum(returns, Fraction(0)) / n
    variance = sum((r - mean) ** 2 for r in returns) / (n - 1)
    downside = sum(min(Fraction(0), r) ** 2 for r in returns) / n
    return result | dict(mean_daily=str(mean), sample_variance=str(variance),
                         downside_second_moment=str(downside), sharpe=_ratio(mean, variance),
                         sortino=_ratio(mean, downside),
                         sharpe_reason=None if variance else "zero sample variance",
                         sortino_reason=None if downside else "zero downside deviation")


def _daily_returns(reports):
    """Use complete pinned risk days only; never renumber days at a roll."""
    result = []
    last_date = -1
    last_cash = None
    for report in reports:
        days = report["days"]
        if not days:
            return (), "missing risk-day calendar or boundary equity"
        for day in days:
            if not day["complete_scheduled_period"]:
                return (), "incomplete scheduled risk day"
            # The close-date convention is only for duplicate/overlap detection.
            # The policy, not UTC midnight, defines the actual risk-day grouping.
            date = (day["end"] - 1) // _DAY_MS
            if date <= last_date or day["end"] - day["start"] > _DAY_MS:
                return (), "ambiguous risk-day calendar across windows"
            opening, closing = Fraction(day["opening"]), Fraction(day["closing"])
            if last_cash is not None:
                _require(opening == last_cash, "daily cash continuity")
            if opening <= 0:
                return (), "nonpositive opening equity"
            value = (closing - opening) / opening
            _require(day["return_fraction"] == str(value), "daily return reconciliation")
            result.append(value)
            last_date, last_cash = date, closing
    return tuple(result), None


@dataclass(frozen=True, slots=True)
class WindowEvidence:
    registry: object
    attempt: str
    expected_tip: str
    artifacts: Path
    gate: object
    source: object
    sessions: tuple
    event_calendar: object = None
    segments: tuple | None = None
    root: Path | None = None
    max_bytes: int | None = None


def _join_eligibility(eligibility, performance):
    if "sessions" not in eligibility:
        return eligibility
    actual = {(r["start"], r["end"]): r for r in performance["sessions"] or []}
    sessions = []
    for row in eligibility["sessions"]:
        financial = actual.get((row["start"], row["end"]))
        sessions.append(row | dict(idle=None if financial is None else financial["idle"]))
    count = sum(r["eligible_bars"] > 0 and r["idle"] is True for r in sessions)
    return eligibility | dict(sessions=sessions, observed_eligible_idle_sessions=count,
                              idle_coverage_complete=all(r["idle"] is not None
                                                         for r in sessions))


def _events(trace, key):
    events = {}
    for tip, event in trace:
        if tuple(event["chain"]) != key:
            continue
        row = events.setdefault(event["window"], {})
        schema = event["schema"]
        _require(schema not in row, "duplicate chain evidence")
        row[schema] = (tip, event)
    return events


def _bind_window(window, binding, proof, evidence, key, previous_tip):
    from grog.v2.trial_run import _identity, _linked_body

    body, claim, manifest = (proof[k] for k in ("body", "claim", "manifest"))
    book = evidence.gate.policy.book
    strategy, scenario, account = key
    part = evidence.registry.plan.partition(manifest.phase, manifest.fold)
    _require(manifest.phase.value == "FORWARD" and body["strategy"] == strategy
             and body["stress"] == scenario and book.contract.account == account
             and (part.window.start, part.window.end) == (window["start"], window["end"])
             and book.contract.grid.identity.contract_id == window["contract"],
             "registered forward identity")
    _require(binding["predecessor"] == previous_tip and binding["phase"] == "FORWARD"
             and binding["start"] == window["start"] and binding["contract"] == window["contract"]
             and binding["book_scope"] == book.scope
             and binding["policy_key"] == evidence.gate.policy.key
             and binding.get("capacity") == body.get("capacity")
             and _linked_body(body, binding, window)
             and binding.get("trial_claim") == body["claim"]
             and claim.get("schema") == "trial-claim-v2"
             and not evidence.artifacts.is_symlink() and not evidence.gate.path.is_symlink()
             and claim["folder"] == _identity(evidence.artifacts)
             and claim["gate"] == _identity(evidence.gate.path), "registered chain binding")
    snap = binding["snapshot"]
    _require(Fraction(snap["cash"]) == Fraction(book.initial) and snap["position"] == 0
             and snap["reserved"] == 0 and snap["currency"] == book.contract.account_currency
             and snap["policy"] == evidence.gate.policy.key, "chain opening snapshot")


def _verify_carry(evidence, proof, previous, opening, window):
    from grog.v2.trial_run import authenticate_opening

    _require(proof["opening"] == opening, "continuous cash")
    carry = proof["carry"]
    if previous is None:
        _require(carry is None, "continuous genesis")
        return
    _require(carry is not None and carry.prior_attempt == previous.attempt
             and carry.prior_tip == previous.expected_tip, "continuous predecessor")
    _require(carry.risk_anchor_ms in (None, window["start"]), "continuous risk anchor")
    expected = authenticate_opening(
        previous.registry, previous.attempt, expected_tip=previous.expected_tip,
        artifacts=previous.artifacts, prior_gate=previous.gate, book=evidence.gate.policy.book,
        now=window["start"])
    _require(carry == expected and not carry.halted, "continuous risk carry")
    policy = evidence.gate.policy
    _require(all(getattr(policy, field) == getattr(carry, field) for field in (
        "max_age", "gap_ticks", "round_trip_fee", "buffer", "max_spread", "risk_periods",
    )), "continuous risk policy")


def _signature(manifest, plan, *, linked=None):
    # Linked scored cells resolve a fresh profile and plan after prior cash is known.
    protocol = ("linked-scoring", linked["path"]) if linked else plan.protocol
    return (protocol, manifest.code_tree, manifest.seed, tuple(
        pair for pair in manifest.pins if pair[0] not in ("calendar", "contract", "policy")
    ))


def continuous_report(chain, *, expected_tip, strategy, scenario, evidence):
    """Require every original bound forward window; keep missing suffixes explicit.

    Only a contiguous authenticated prefix can contribute cash or marked equity.
    A flat failed terminal is financial evidence, not a successful research fold.
    """
    from grog.v2.account_chain import ChainLog, _marks
    from grog.v2.research import require_study_capacity
    from grog.v2.window_performance import (
        _MONEY,
        _drawdown,
        _performance_evidence,
        _total,
        _wire,
    )

    _require(type(chain) is ChainLog and type(evidence) is dict, "continuous evidence")
    state, trace = chain.verified_trace(expected_tip)
    require_study_capacity(sum(len(p["windows"]) for p in state["chains"].values()))
    key = (strategy, scenario, state["account"])
    _require(key in state["chains"] and not state["placeholders"], "continuous chain")
    path = state["chains"][key]
    windows = tuple(w for w in path["windows"] if w["phase"] == "FORWARD")
    _require(windows and set(evidence) <= {w["id"] for w in windows}
             and all(type(v) is WindowEvidence for v in evidence.values()), "forward evidence")
    events = _events(trace, key)
    recorded_slots = {slot["window"]: slot for slot in path["slots"]}
    initial = cash = peak = state["genesis"]
    peak_at, underwater = None, 0
    previous = previous_tip = None
    rows, marks, reports = [], [], []
    seen_contracts = set()
    last_contract = currency = signature = None
    linked = gaps = 0
    observed_end = None
    stopped = incident = False
    for window in windows:
        name = window["id"]
        slot = events.get(name, {})
        binding = slot.get("study-child-v1")
        terminal = slot.get("study-terminal-v1")
        recorded = recorded_slots.get(name, {})
        unresolved = slot.get("study-incident-v1")
        blocked = recorded.get("status") == "blocked"
        row = dict(window=name, start=window["start"], end=window["end"],
                   contract=window["contract"], status="not started", report=None)
        rows.append(row)
        if unresolved:
            from grog.v2.trial_run import _incident_receipt

            saved = unresolved[1]
            row.update(status="recorded unresolved incident", reason=saved["receipt"]["reason"],
                       incident_receipt=saved["receipt"], risk_at_record=saved["risk_at_record"],
                       original_receipt_verified=False)
            if name in evidence:
                item = evidence[name]
                received = _incident_receipt(
                    item.registry, item.attempt, item.expected_tip, item.artifacts, item.gate,
                    binding=binding[1], key=key, window=window)
                _require(received == saved["receipt"], "recorded incident receipt mismatch")
                row["original_receipt_verified"] = True
            stopped = incident = True
            continue
        if blocked:
            row.update(status="blocked", reason=recorded["cause"])
            stopped = incident = True
        elif binding:
            row["status"] = "missing original evidence"
        if name not in evidence:
            if terminal is not None and terminal[1]["halted"] is True:
                row.update(status="recorded halt; missing original evidence",
                           reason=terminal[1]["reason"])
                incident = True
            stopped = True
            continue
        _require(not stopped and binding is not None and not blocked,
                 "noncontiguous forward evidence")
        item = evidence[name]
        report, proof = _performance_evidence(
            item.registry, item.attempt, expected_tip=item.expected_tip, artifacts=item.artifacts,
            gate=item.gate, source=item.source, sessions=item.sessions,
            event_calendar=item.event_calendar, segments=item.segments)
        _bind_window(window, binding[1], proof, item, key, previous_tip)
        linked_scoring = proof["body"].get("linked_scoring")
        if linked_scoring is not None:
            _require(linked_scoring["path"] == chain.template()["protocol"],
                     "continuous scoring protocol")
        current_signature = _signature(proof["manifest"], item.registry.plan,
                                       linked=linked_scoring)
        if signature is None:
            signature = current_signature
        _require(current_signature == signature, "continuous experiment configuration")
        row.update(report=report, status=report["coverage"])
        if report["performance"] is None:
            incident = True
            stopped = True
            continue
        _verify_carry(item, proof, previous, cash, window)
        _require((item.root is None) == (item.max_bytes is None), "eligibility source")
        if item.root is None:
            row["eligibility"] = {"coverage": "unavailable",
                                  "reason": "original development bytes not supplied"}
        else:
            from grog.v2.eligibility_report import terminal_eligibility

            row["eligibility"] = _join_eligibility(terminal_eligibility(item),
                                                   report["performance"])
        contract = window["contract"]
        if contract != last_contract:
            _require(contract not in seen_contracts, "reused contract")
            seen_contracts.add(contract)
            last_contract = contract
        if currency is None:
            currency = report["currency"]
        _require(report["currency"] == currency, "continuous currency")
        start, end = window["start"], window["end"]
        if observed_end is not None:
            _require(start >= observed_end, "overlapping forward evidence")
            gaps += start - observed_end
        cash = proof["cash"]
        timed = ((start, proof["opening"]), *proof["marks"], (end - 1, cash))
        peak, peak_at, underwater = _marks(peak, peak_at, underwater, start, timed, cash,
                                           opening=proof["opening"])
        marks.extend(timed)
        reports.append(report["performance"])
        observed_end = end
        failed = report["outcome"] != "COMPLETE"
        incident |= failed
        if terminal is None:
            row["status"] = "bound flat terminal; chain finish absent"
            stopped = True
            continue
        tip, final = terminal
        if linked_scoring is not None:
            carry = proof["carry"]
            expected = None if carry is None else {
                "source": "gate-carry", "cash": str(carry.cash), "peak": str(carry.peak),
                "daily_base": str(carry.daily_base), "weekly_base": str(carry.weekly_base),
                "halted": carry.halted, "rewarm": carry.rewarm,
            }
            _require(final.get("authenticated_risk") == expected
                     and final.get("risk_basis") == ("template" if carry is None
                                                     else "authenticated"),
                     "continuous scored carry record")
        _require(final["phase"] == "FORWARD" and final["cash"] == str(cash)
                 and final["peak"] == str(peak) and final["peak_at"] == peak_at
                 and final["underwater_ms"] == underwater and final["mark_clock"] == "longest-v2"
                 and final["external_flow"] == "0" and final["halted"] is failed
                 and final["reason"] == report["reason"] and final["contract"] == contract,
                 "continuous terminal mismatch")
        row["status"] = "linked flat terminal"
        linked += 1
        previous, previous_tip = item, tip
        stopped = failed
    _require(chain.tip() == expected_tip, "stale chain tip")
    complete = linked == len(windows) and observed_end is not None
    result = dict(schema="synthetic-continuous-performance-v1", chain=expected_tip,
                  strategy=strategy, scenario=scenario, account=key[2], currency=currency,
                  qualified=False, continuity_verified=complete, incident=incident,
                  windows=rows, linked_windows=linked, authenticated_windows=len(reports),
                  unscored_gap_ms=gaps, performance=None)
    if not reports:
        return result
    dd = _drawdown(windows[0]["start"], observed_end, initial, cash, marks)
    _require(Fraction(dd["peak"]) == peak and dd["longest_underwater_ms"] == underwater,
             "continuous drawdown reconciliation")
    returns, reason = _daily_returns(reports)
    if gaps:
        reason = "unscored gaps between forward windows"
    if not complete or incident:
        reason = "incomplete or incident account path"
    totals = _wire(_total([{k: Fraction(v) if k in _MONEY else v
                            for k, v in r["totals"].items()} for r in reports]))
    _require(Fraction(totals["net"]) == cash - initial, "continuous net reconciliation")
    performance = dict(scope="continuous-forward" if complete else "authenticated-forward-prefix",
                       opening=str(initial), closing=str(cash), net=str(cash - initial),
                       totals=totals, drawdown=dd | {"scope": "continuous-observed"},
                       risk_ratios=daily_risk_ratios(returns, unavailable=reason))
    return result | {"performance": performance}
