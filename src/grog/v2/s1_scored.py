"""Opt-in common-boundary execution over the frozen synthetic comparison cells."""

from bisect import bisect_right
from collections import Counter
from contextlib import contextmanager
from dataclasses import replace
from fractions import Fraction

from grog.v2.s1_warmup import AlignmentTracker, _add_counts, _annotated_steps, _counts


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def checked_design(design, registry, tip, attempt, gate, *, strategy, friction,
                   short_allowed, delay_ms, event_bound, linked=None, preflight=False):
    """Validate the precommitted design before a claim or raw checked entry."""
    from grog.v2.s1_comparison import S1ComparisonDesign, _record
    from grog.v2.strategy import Rule, Strategy

    s1 = strategy is None
    _require(type(design) is S1ComparisonDesign and design.scored
             and (s1 or strategy == Strategy(Rule.S2))
             and design.friction == friction and design.short_allowed is short_allowed
             and design.event_bound is event_bound
             and delay_ms == (design.delay_ms if s1 else None),
             "uncommitted common scoring design")
    record = _record(registry, tip, design, "S1" if s1 else "H1")
    _require(record.outcome is None and record.manifest.key == attempt
             and dict(record.manifest.pins)["policy"] == gate.policy.key,
             "common scoring attempt")
    if design.path_protocol is None:
        _require(linked is None and gate.carried() is None, "uncommitted common scoring design")
        return None
    from grog.v2.linked_scoring import validate_link

    return validate_link(design, record.manifest, gate, linked, bound=not preflight)


def _scored_steps(annotated, tracker, *, s1):
    """Warm both feature engines; withhold all early execution proposals."""
    for step, row in annotated:
        if tracker.observe(row):
            # The H1 order controller must not acquire S1 management semantics.
            yield step if s1 else replace(step, comparator=None)


@contextmanager
def open_scored_decisions(registry, attempt, *, expected_tip, root, max_bytes, source,
                          sessions, strategy, first_postclose_delay_ms, on_duplicate,
                          segments, event_calendar, design, tracker, policy, linked=None):
    """Internal alternative to open_decisions for the checked scored profile."""
    from grog.v2.research_input import _open_epoch

    _require(first_postclose_delay_ms == (design.delay_ms if strategy is None else None),
             "common scoring delay")
    with _open_epoch(registry, attempt, expected_tip=expected_tip, root=root,
                     max_bytes=max_bytes, source=source, sessions=sessions, replay=True,
                     on_duplicate=on_duplicate, segments=segments,
                     event_calendar=event_calendar) as (epoch, quotes):
        _require(epoch.rewarm_at is None, "unsupported scored rewarm")
        if linked is not None:
            from grog.v2.linked_scoring import bound_quotes

            quotes = bound_quotes(quotes, linked)
        stream = _scored_steps(_annotated_steps(epoch, quotes, source, policy, design),
                               tracker, s1=strategy is None)
        try:
            yield stream
        finally:
            stream.close()


def validate_scored_terminal(body, window, *, complete):
    """Validate the claimed summary; the report separately reconstructs it."""
    alignment = body.get("scored_alignment")
    if alignment is None:
        _require(not complete, "missing scored alignment")
        return
    _require(type(alignment) is dict and set(alignment) == set(AlignmentTracker().report())
             and alignment["qualified"] is False and alignment["common_scored_start"] is None
             and alignment["paired_net_difference"] is None, "scored alignment")
    before, after = alignment["before"], alignment["after"]
    for counts in (before, after):
        _require(type(counts) is dict and set(counts) == set(_counts())
                 and all(type(v) is int and v >= 0 for v in counts.values())
                 and counts["h1_signals"] <= counts["h1_eligible"] <= counts["h1_frames"]
                 <= counts["observations"] and counts["joint_h1_frames"] <= counts["h1_eligible"]
                 and counts["s1_not_warm"] <= counts["observations"]
                 and counts["s1_irregular"] <= counts["observations"]
                 and counts["s1_timing_candidates"] <= counts["s1_ready"],
                 "scored alignment counts")
    last = alignment["last_observation_ms"]
    _require(type(last) is int and window.start <= last < window.end
             and before["joint_h1_frames"] == 0, "scored alignment clock")
    boundary = alignment["boundary"]
    if boundary is None:
        _require(alignment["status"] == "insufficient warmup" and not any(after.values())
                 and (not complete or body["reason"] == "no signal")
                 and not body["trips"], "scored alignment boundary")
        return
    _require(type(boundary) is dict and set(boundary) == {"sequence", "available_ms"}
             and type(boundary["sequence"]) is int and boundary["sequence"] > 0
             and type(boundary["available_ms"]) is int
             and window.start <= boundary["available_ms"] <= last
             and after["joint_h1_frames"] > 0
             and alignment["status"] == "observed common readiness"
             and all(t["entry_ms"] >= boundary["available_ms"] for t in body["trips"]),
             "scored alignment boundary")


def check_first_entry(first, boundary):
    """Compare both arrival sequence and receipt clock; equal timestamps are not enough."""
    if first is None:
        return
    _require(boundary is not None and first["sequence"] >= boundary["sequence"]
             and first["available_ms"] >= boundary["available_ms"], "pre-boundary entry")


class _ScoredCoverage:
    """Bounded calendar inclusion and actual entry observations, not a new risk model."""

    def __init__(self, window, sessions, risk_periods, entries):
        from grog.v2.strategy import HOUR

        self.rows = []
        self.expected_days = Counter(day for day, _ in risk_periods)
        _require(not risk_periods or len(risk_periods) == len(sessions), "scored risk calendar")
        for i, session in enumerate(sessions):
            start, end = max(window.start, session.start), min(window.end, session.end)
            if start >= end:
                continue
            day, week = risk_periods[i] if risk_periods else (None, None)
            first = session.start + ((start - session.start + HOUR - 1) // HOUR) * HOUR
            self.rows.append(dict(start=start, end=end, day=day, week=week,
                                  full=(start, end) == (session.start, session.end),
                                  scheduled_bars=max(0, (end - first) // HOUR),
                                  finalized_bars=0, before=_counts(), after=_counts(),
                                  entries={"H1": 0, "S1": 0},
                                  matched_candidates={"H1": 0, "S1": 0}))
        self.starts = [r["start"] for r in self.rows]
        self.outside = {"before": _counts(), "after": _counts()}
        self.pending = {}
        for role, records in entries.items():
            previous = 0
            for entry in records:
                seq = entry["sequence"]
                _require(type(seq) is int and seq > previous, "scored entry order")
                self.pending.setdefault(seq, {})[role] = entry
                previous = seq

    def _row(self, at):
        index = bisect_right(self.starts, at) - 1
        if index >= 0 and at < self.rows[index]["end"]:
            return self.rows[index]
        return None

    def observe(self, step, observation, scored):
        from grog.v2.domain import _digest

        seq, at = observation[:2]
        row = self._row(at)
        bucket = "after" if scored else "before"
        _add_counts((self.outside if row is None else row)[bucket], observation)
        if step.frame is not None:
            bar = self._row(step.frame.bar.start)
            _require(bar is not None, "scored bar calendar")
            bar["finalized_bars"] += 1
        for role, entry in self.pending.pop(seq, {}).items():
            _require(scored and row is not None and entry["available_ms"] == at
                     and entry["quote_digest"] == _digest(step.observation.canonical_record()),
                     "scored entry observation mismatch")
            row["entries"][role] += 1
            # Match an actual archived submission to the candidate at its own observation.
            candidate = observation[4] if role == "H1" else observation[7]
            row["matched_candidates"][role] += int(candidate)

    def finish(self, alignment, comparison):
        _require(not self.pending, "missing scored entry observation")
        for bucket in ("before", "after"):
            for field in _counts():
                _require(sum(row[bucket][field] for row in self.rows)
                         + self.outside[bucket][field] == alignment[bucket][field],
                         "scored observation coverage")
        _require(sum(r["scheduled_bars"] for r in self.rows) == alignment["expected_bars"]
                 and sum(r["finalized_bars"] for r in self.rows)
                 == alignment["before"]["h1_frames"] + alignment["after"]["h1_frames"],
                 "scored bar coverage")
        finances = {}
        for role in ("H1", "S1"):
            perf = comparison["paths"][role]["performance"]
            _require(sum(r["entries"][role] for r in self.rows) == perf["totals"]["submitted"],
                     "scored submission coverage")
            sessions = perf["sessions"]
            finances[role] = None if sessions is None else {
                (r["start"], r["end"]): r for r in sessions}
            if sessions is not None:
                _require(list(finances[role]) == [(r["start"], r["end"]) for r in self.rows],
                         "scored financial calendar")
                _require(all(finances[role][r["start"], r["end"]]["submitted"]
                             == r["entries"][role] for r in self.rows),
                         "scored period submission coverage")
        boundary = alignment["boundary"]
        days = {}
        for row in self.rows:
            start, end = row["start"], row["end"]
            if boundary is None or end <= boundary["available_ms"]:
                status = "warmup"
            elif start < boundary["available_ms"] or row["before"]["observations"]:
                status = "partial warmup"
            elif not row["full"]:
                status = "partial scheduled session"
            elif (not row["scheduled_bars"] or row["finalized_bars"] != row["scheduled_bars"]
                  or not row["after"]["observations"]):
                status = "incomplete observation coverage"
            else:
                status = "complete scored calendar"
            row["status"] = status
            row["opportunities"] = {
                role: _opportunity_counts(row["after"][field], row["entries"][role],
                                          row["matched_candidates"][role])
                for role, field in (("H1", "h1_signals"), ("S1", "s1_timing_candidates"))
            }
            row["observed_net"] = {role: None if items is None else items[start, end]["net"]
                                   for role, items in finances.items()}
            row["observed_scored_net_difference"] = _period_difference(
                row["observed_net"], status == "complete scored calendar")
            if row["day"] is not None:
                days.setdefault(row["day"], []).append(row)
        grouped = None
        if self.expected_days:
            grouped = []
            for day, rows in days.items():
                complete = (len(rows) == self.expected_days[day]
                            and all(r["status"] == "complete scored calendar" for r in rows))
                available = complete and all(
                    r["observed_scored_net_difference"] is not None for r in rows)
                grouped.append(dict(day=day, start=rows[0]["start"], end=rows[-1]["end"],
                                    sessions=len(rows), complete_scored_calendar=complete,
                                    observed_scored_net_difference=(str(sum(Fraction(
                                        r["observed_scored_net_difference"]) for r in rows))
                                        if available else None)))
        return dict(sessions=self.rows, risk_days=grouped, outside=self.outside,
                    scheduled_gap_ms=sum(b["start"] - a["end"] for a, b in
                                         zip(self.rows, self.rows[1:], strict=False)),
                    complete_scored_sessions=sum(r["status"] == "complete scored calendar"
                                                 for r in self.rows),
                    complete_scored_risk_days=(None if grouped is None else sum(
                        r["complete_scored_calendar"] for r in grouped)),
                    basis="scheduled full-bar inclusion; readiness counts are not continuous time",
                    qualified=False)


def _opportunity_counts(candidates, submitted, matched):
    _require(0 <= matched <= min(candidates, submitted), "scored candidate coverage")
    return dict(candidate_observations=candidates, submitted=submitted,
                submitted_on_candidate=matched,
                unsubmitted_candidate_observations=candidates - matched,
                submitted_without_diagnostic_candidate=submitted - matched)


def scored_role_eligibility(coverage, role):
    """Use the reconstructed paired stream, never standalone pre-boundary H1 readiness."""
    _require(role in ("H1", "S1"), "scored role")
    field = "h1_signals" if role == "H1" else "s1_timing_candidates"
    rows = [dict(start=r["start"], end=r["end"], status=r["status"],
                 eligible_h1_frames=r["after"]["h1_eligible"] if role == "H1" else None,
                 **r["opportunities"][role]) for r in coverage["sessions"]]
    total = {key: sum(r[key] for r in rows) for key in _opportunity_counts(0, 0, 0)}
    return dict(schema="synthetic-common-scored-opportunity-v1",
                coverage="observed common-scored candidates", role=role, sessions=rows,
                outside_session_candidates=coverage["outside"]["after"][field],
                totals=total,
                sessions_with_unsubmitted_candidates=sum(
                    r["unsubmitted_candidate_observations"] > 0 for r in rows),
                scope="candidate observations before occupancy and risk; not missed fills",
                qualified=False)


def _period_difference(values, complete):
    if not complete or any(value is None for value in values.values()):
        return None
    return str(Fraction(values["H1"]) - Fraction(values["S1"]))


def common_scored_report(design, *, registries, expected_tips, evidence):
    """Read matched original stores and verify every archived entry in one input pass."""
    from grog.v2.s1_comparison import S1ComparisonDesign
    from grog.v2.s1_warmup import _finish_warmup, _matched_warmup, _read_alignment
    from grog.v2.window_performance import _performance_evidence

    _require(type(design) is S1ComparisonDesign and design.scored,
             "uncommitted common scoring design")
    options = dict(registries=registries, expected_tips=expected_tips, evidence=evidence)
    report, source = _matched_warmup(design, options)
    result = dict(schema="synthetic-common-boundary-replay-v1", design=design.key,
                  readiness=report, common_scored_start=None,
                  observed_scored_h1_minus_s1_net=None, first_entries=None,
                  scored_entries=None, scored_coverage=None, scored_opportunities=None,
                  paired_net_difference=None,
                  ranking=None, qualified=False, holdout_access_authorized=False)
    if source is None:
        return result | dict(status="insufficient", reason=report["reason"])
    comparison = report["comparison"]
    bodies, entries, first = {}, {}, {}
    for role in ("H1", "S1"):
        item = evidence[role]
        actual, proof = _performance_evidence(
            item.registry, item.attempt, expected_tip=item.expected_tip,
            artifacts=item.artifacts, gate=item.gate, source=item.source,
            sessions=item.sessions, segments=item.segments, event_calendar=item.event_calendar)
        _require(proof["body"]["common_scoring"] == design.key
                 and actual["performance"] == comparison["paths"][role]["performance"]
                 and (design.path_protocol is not None or proof["carry"] is None),
                 "scored replay evidence mismatch")
        bodies[role] = proof["body"]
        entries[role] = proof["scored_entries"]
        first[role] = proof["first_entry"]
    window = design.base.partition(design.phase, design.fold).window
    coverage = _ScoredCoverage(window, source.sessions, source.gate.policy.risk_periods, entries)
    alignment = _read_alignment(source, design, observe=coverage.observe)
    expected = {key: alignment[key] for key in AlignmentTracker().report()}
    boundary = alignment["boundary"]
    for role in ("H1", "S1"):
        _require(bodies[role]["scored_alignment"] == expected, "scored replay evidence mismatch")
        check_first_entry(first[role], boundary)
        registries[role].view(expected_tips[role])
    scored = coverage.finish(alignment, comparison)
    report = _finish_warmup(report, design, options, alignment)
    result.update(readiness=report, first_entries=first, scored_entries=entries,
                  scored_coverage=scored,
                  scored_opportunities={role: scored_role_eligibility(scored, role)
                                        for role in ("H1", "S1")})
    if boundary is None:
        return result | dict(status="insufficient warmup", reason="no joint ready observation")
    return result | dict(status="verified common-boundary replay", common_scored_start=boundary,
                         observed_scored_h1_minus_s1_net=comparison["observed_h1_minus_s1_net"],
                         reason="observed matched execution; cross-contract scored coverage open")
