"""Causal H1 opportunity coverage from original registered synthetic development bytes."""

from bisect import bisect_right


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _coverage(window, sessions, expected, observations, *, hour, latency):
    """Count actual finalized frames; a missing possible decision is never an idle zero.

    Observations: (bar start, available time, ready, frame expiry, entry cutoff).
    The policy-independent opportunity is before side, occupancy, depth and risk vetoes.
    """
    starts = [s.start for s in sessions]
    rows = {s.start: dict(start=max(s.start, window.start), end=min(s.end, window.end),
                          scheduled_bars=0, finalized_bars=0, eligible_bars=0,
                          warmup_or_zero_atr=0, cutoff_or_latency_veto=0,
                          first_eligible_ms=None, missing_bars=0, missing_possible=False)
            for s in sessions if s.start < window.end and s.end > window.start}

    def locate(at):
        i = bisect_right(starts, at) - 1
        _require(i >= 0 and at < sessions[i].end and starts[i] in rows,
                 "eligibility outside schedule")
        return sessions[i], rows[starts[i]]

    for at in expected:
        _, row = locate(at)
        row["scheduled_bars"] += 1
    observed = 0
    for at, available, ready, expiry, cutoff in observations:
        _require(observed < len(expected) and at == expected[observed],
                 "eligibility bar sequence")
        observed += 1
        _, row = locate(at)
        row["finalized_bars"] += 1
        if not ready:
            row["warmup_or_zero_atr"] += 1
        elif cutoff is None or available + latency >= min(expiry, cutoff, window.end):
            row["cutoff_or_latency_veto"] += 1
        else:
            row["eligible_bars"] += 1
            if row["first_eligible_ms"] is None:
                row["first_eligible_ms"] = available
    for at in expected[observed:]:
        session, row = locate(at)
        row["missing_bars"] += 1
        end = min(session.end, window.end)
        flatten = end - (session.end - session.flatten_at)
        if at + hour + latency < flatten:
            row["missing_possible"] = True
    for row in rows.values():
        row["status"] = ("incomplete possible eligibility" if row["missing_possible"] else
                         "observed eligible" if row["eligible_bars"] else
                         "no eligible decision")
    return dict(sessions=list(rows.values()), expected_bars=len(expected), observed_bars=observed,
                missing_bars=len(expected) - observed,
                observed_eligible_sessions=sum(r["eligible_bars"] > 0 for r in rows.values()),
                incomplete_sessions=sum(r["missing_possible"] for r in rows.values()),
                coverage="incomplete" if any(r["missing_possible"] for r in rows.values())
                else "observed opportunity coverage", qualified=False)


def terminal_eligibility(evidence):
    """No replay of orders, no holdout access and no inference about post-halt permission."""
    from grog.v2.decision_stream import _steps
    from grog.v2.research_input import _open_epoch, _schedule
    from grog.v2.strategy import HOUR
    from grog.v2.trial_run import _verify_artifact, read_receipt

    receipt = read_receipt(evidence.registry, evidence.attempt,
                           expected_tip=evidence.expected_tip, artifacts=evidence.artifacts)
    body = _verify_artifact(evidence.artifacts, evidence.attempt, receipt, evidence.registry.plan)
    if "common_scoring" in body:
        return dict(coverage="unavailable", reason="matched common-scored evidence required",
                    qualified=False)
    if body["schema"] != "checked-h1-result-v1":
        return dict(coverage="unavailable", reason="H1 eligibility only", qualified=False)
    if body["outcome"] != "COMPLETE":
        return dict(coverage="unavailable", reason="incident account path", qualified=False)
    _require(type(evidence.max_bytes) is int and evidence.max_bytes > 0, "eligibility byte cap")
    with _open_epoch(evidence.registry, evidence.attempt, expected_tip=evidence.expected_tip,
                     root=evidence.root, max_bytes=evidence.max_bytes, source=evidence.source,
                     sessions=evidence.sessions, replay=True, segments=evidence.segments,
                     event_calendar=evidence.event_calendar,
                     _terminal_artifacts=evidence.artifacts) as (epoch, quotes):
        _, expected = _schedule(epoch.window, evidence.sessions)

        def observations():
            for step in _steps(epoch, quotes, False):
                frame = step.frame
                if frame is not None:
                    yield (frame.bar.start, frame.bar.available, frame.ready, frame.expires,
                           step.entry_cutoff)

        result = _coverage(epoch.window, evidence.sessions, expected, observations(), hour=HOUR,
                           latency=body["friction"]["latency_ms"])
        _require(result["observed_bars"] == len(epoch.bars)
                 and result["missing_bars"] == int(epoch.unfinalized_start is not None),
                 "eligibility epoch coverage")
    return result | dict(schema="synthetic-h1-eligibility-v1", input=epoch.input_digest,
                         scope="feature-calendar-latency; before side, occupancy and risk",
                         unfinalized_start=epoch.unfinalized_start)
