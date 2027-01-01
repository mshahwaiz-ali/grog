"""Opt-in common-boundary execution over the frozen synthetic comparison cells."""

from contextlib import contextmanager
from dataclasses import replace

from grog.v2.s1_warmup import AlignmentTracker, _annotated_steps, _counts


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def checked_design(design, registry, tip, attempt, gate, *, strategy, friction,
                   short_allowed, delay_ms, event_bound):
    """Validate the precommitted design before a claim or raw checked entry."""
    from grog.v2.s1_comparison import S1ComparisonDesign, _record
    from grog.v2.strategy import Rule, Strategy

    s1 = strategy is None
    _require(type(design) is S1ComparisonDesign and design.scored
             and (s1 or strategy == Strategy(Rule.S2))
             and design.friction == friction and design.short_allowed is short_allowed
             and design.event_bound is event_bound
             and delay_ms == (design.delay_ms if s1 else None)
             and gate.carried() is None, "uncommitted common scoring design")
    record = _record(registry, tip, design, "S1" if s1 else "H1")
    _require(record.outcome is None and record.manifest.key == attempt
             and dict(record.manifest.pins)["policy"] == gate.policy.key,
             "common scoring attempt")


def _scored_steps(annotated, tracker, *, s1):
    """Warm both feature engines; withhold all early execution proposals."""
    for step, row in annotated:
        if tracker.observe(row):
            # The H1 order controller must not acquire S1 management semantics.
            yield step if s1 else replace(step, comparator=None)


@contextmanager
def open_scored_decisions(registry, attempt, *, expected_tip, root, max_bytes, source,
                          sessions, strategy, first_postclose_delay_ms, on_duplicate,
                          segments, event_calendar, design, tracker, policy):
    """Internal alternative to open_decisions for the checked scored profile."""
    from grog.v2.research_input import _open_epoch

    _require(first_postclose_delay_ms == (design.delay_ms if strategy is None else None),
             "common scoring delay")
    with _open_epoch(registry, attempt, expected_tip=expected_tip, root=root,
                     max_bytes=max_bytes, source=source, sessions=sessions, replay=True,
                     on_duplicate=on_duplicate, segments=segments,
                     event_calendar=event_calendar) as (epoch, quotes):
        _require(epoch.rewarm_at is None, "unsupported scored rewarm")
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


def common_scored_report(design, *, registries, expected_tips, evidence):
    """Read independently replayed readiness and the original two account stores."""
    from grog.v2.s1_comparison import S1ComparisonDesign
    from grog.v2.s1_warmup import common_warmup_report
    from grog.v2.window_performance import _performance_evidence

    _require(type(design) is S1ComparisonDesign and design.scored,
             "uncommitted common scoring design")
    options = dict(registries=registries, expected_tips=expected_tips, evidence=evidence)
    report = common_warmup_report(design, **options)
    result = dict(schema="synthetic-common-boundary-replay-v1", design=design.key,
                  readiness=report, common_scored_start=None,
                  observed_scored_h1_minus_s1_net=None, first_entries=None,
                  paired_net_difference=None, ranking=None, qualified=False,
                  holdout_access_authorized=False)
    alignment = report["alignment"]
    if alignment is None:
        return result | dict(status="insufficient", reason=report["reason"])
    expected = {key: alignment[key] for key in AlignmentTracker().report()}
    boundary, entries = alignment["boundary"], {}
    for role in ("H1", "S1"):
        item = evidence[role]
        actual, proof = _performance_evidence(
            item.registry, item.attempt, expected_tip=item.expected_tip,
            artifacts=item.artifacts, gate=item.gate, source=item.source,
            sessions=item.sessions, segments=item.segments, event_calendar=item.event_calendar)
        _require(proof["body"]["common_scoring"] == design.key
                 and proof["body"]["scored_alignment"] == expected
                 and actual["performance"] == report["comparison"]["paths"][role]["performance"]
                 and proof["carry"] is None, "scored replay evidence mismatch")
        entries[role] = proof["first_entry"]
        check_first_entry(entries[role], boundary)
        item.registry.view(item.expected_tip)
    if boundary is None:
        return result | dict(status="insufficient warmup", first_entries=entries,
                             reason="no joint ready observation")
    return result | dict(status="verified common-boundary replay", first_entries=entries,
                         common_scored_start=boundary,
                         observed_scored_h1_minus_s1_net=report["comparison"][
                             "observed_h1_minus_s1_net"],
                         reason="observed matched execution; full scored coverage open")
