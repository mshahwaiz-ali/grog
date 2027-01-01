"""Causal common-readiness diagnostics, not a scored replay or execution gate."""


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _counts():
    return dict(observations=0, h1_frames=0, h1_eligible=0, h1_signals=0,
                s1_ready=0, s1_timing_candidates=0, s1_not_warm=0,
                joint_h1_frames=0, s1_irregular=0)


def _add_counts(target, row):
    _, _, frame, eligible, signal, warm, ready, admissible, irregular = row
    for key, value in zip(target, (1, frame, eligible, signal, ready, admissible, not warm,
                                   eligible and warm, irregular), strict=True):
        target[key] += value


class AlignmentTracker:
    """Bounded streaming counters shared by the diagnostic and scored replay."""

    def __init__(self):
        self.before, self.after = _counts(), _counts()
        self.boundary = self.last_seq = self.last_at = None

    def observe(self, row):
        seq, at, frame, eligible, signal, warm, ready, admissible, irregular = row
        _require(type(seq) is int and seq > 0 and type(at) is int and at >= 0
                 and (self.last_seq is None or seq > self.last_seq and at >= self.last_at),
                 "alignment observation order")
        _require(all(type(v) is bool for v in (frame, eligible, signal, warm, irregular))
                 and (not eligible or frame) and (not signal or eligible)
                 and type(ready) is int and type(admissible) is int
                 and 0 <= admissible <= min(ready, 1)
                 and (not admissible or warm), "alignment observation")
        self.last_seq, self.last_at = seq, at
        if self.boundary is None and eligible and warm:
            self.boundary = dict(sequence=seq, available_ms=at)
        target = self.before if self.boundary is None else self.after
        _add_counts(target, row)
        return self.boundary is not None

    def report(self):
        return dict(status="observed common readiness" if self.boundary else "insufficient warmup",
                    boundary=None if self.boundary is None else self.boundary.copy(),
                    before=self.before.copy(), after=self.after.copy(),
                    last_observation_ms=self.last_at, common_scored_start=None,
                    paired_net_difference=None, qualified=False)


def summarize_alignment(observations):
    """First joint frame starts the diagnostic interval without revising earlier rows."""
    tracker = AlignmentTracker()
    for row in observations:
        tracker.observe(row)
    return tracker.report()


def _annotated_steps(epoch, quotes, source, policy, design):
    from grog.domain.enums import H1Bias, IndicatorStatus, Side, Timeframe
    from grog.domain.models import FinalizedBar
    from grog.v2.decision_stream import _steps
    from grog.v2.s1_replay import _FrozenS1
    from grog.v2.strategy import Action, Rule, Strategy, decide
    from grog.v2.trial_run import _s1_ready

    adapter = _FrozenS1(source, epoch.scope, epoch.window,
                        epoch.sessions, design.delay_ms, epoch.event_calendar)
    stream = (adapter.step(q) for q in quotes)
    strategy = Strategy(Rule.S2)
    context = None
    for step in _steps(epoch, stream, True):
        quote = step.observation
        at = quote.stamp.available_at_ms
        s1 = step.comparator
        if context is None or any(isinstance(b, FinalizedBar) and b.timeframe in (
                Timeframe.H1, Timeframe.M15, Timeframe.M5) for b in s1.legacy.bar_events):
            context = adapter._pipe.detector.engine.context(at)
        values = (*context.ema_values, context.atr_values[0])
        warm = (context.h1_bias is not H1Bias.UNKNOWN and len(values) == 4
                and all(v.status is IndicatorStatus.VALID and v.value > 0 for v in values)
                and s1.legacy.health.allows_new_signals
                and at - quote.stamp.event_time_ms <= min(source.max_age_ms, policy.max_age,
                                                         design.friction.max_age_ms))
        irregular = any(flag.endswith("_HISTORY_IRREGULAR") for flag in context.quality_flags)
        frame = step.frame
        cutoff = step.entry_cutoff
        eligible = (frame is not None and frame.ready and cutoff is not None
                    and at + design.friction.latency_ms < min(frame.expires, cutoff))
        signal = eligible and decide(strategy, frame, occupied=False,
                                     short_allowed=design.short_allowed,
                                     entries_allowed=True).action is Action.ENTER
        ready = _s1_ready(step)
        admissible = int(bool(ready) and warm
                         and (ready.signal.side is Side.BUY or design.short_allowed)
                         and at + design.friction.latency_ms < min(
                             ready.cutoff_ms, ready.signal.expiry_ms))
        yield step, (quote.stamp.arrival_sequence, at, frame is not None, eligible, signal,
                     warm, len(s1.ready), admissible, irregular)


def _observations(epoch, quotes, source, policy, design):
    for _, row in _annotated_steps(epoch, quotes, source, policy, design):
        yield row


def _matched_warmup(design, options):
    from grog.v2.s1_comparison import S1ComparisonDesign, s1_comparison_report

    _require(type(design) is S1ComparisonDesign and design.alignment,
             "uncommitted common warmup design")
    comparison = s1_comparison_report(design, **options)
    result = dict(schema="synthetic-s1-common-warmup-v1", design=design.key,
                  comparison=comparison, alignment=None, common_scored_start=None,
                  paired_net_difference=None, qualified=False, ranking=None,
                  holdout_access_authorized=False)
    if comparison["status"] != "incomparable":
        return result | dict(status="insufficient",
                             reason="missing complete matched terminals"), None
    item = options["evidence"]["H1"]
    if item.root is None or type(item.max_bytes) is not int or item.max_bytes <= 0:
        return result | dict(status="insufficient",
                             reason="missing bounded development input"), None
    return result, item


def _read_alignment(item, design, *, observe=None):
    """One bounded, original-input pass shared by warmup and scored coverage."""
    from grog.v2.research_input import _open_epoch

    with _open_epoch(item.registry, item.attempt, expected_tip=item.expected_tip,
                     root=item.root, max_bytes=item.max_bytes, source=item.source,
                     sessions=item.sessions, replay=True, segments=item.segments,
                     event_calendar=item.event_calendar,
                     _terminal_artifacts=item.artifacts) as (epoch, quotes):
        _require(epoch.rewarm_at is None, "unsupported common warmup rewarm")
        tracker = AlignmentTracker()
        for step, row in _annotated_steps(epoch, quotes, item.source, item.gate.policy, design):
            scored = tracker.observe(row)
            if observe is not None:
                observe(step, row, scored)
        alignment = tracker.report()
        _require(alignment["before"]["h1_frames"] + alignment["after"]["h1_frames"]
                 == len(epoch.bars), "common warmup frame coverage")
        alignment.update(input=epoch.input_digest, unfinalized_start=epoch.unfinalized_start,
                         expected_bars=epoch.expected_bars)
    return alignment


def _finish_warmup(result, design, options, alignment):
    from grog.v2.s1_comparison import s1_comparison_report

    _require(result["comparison"] == s1_comparison_report(design, **options),
             "changed common warmup terminal")
    return result | dict(status=alignment["status"], alignment=alignment,
                         reason="readiness diagnostic only; no common-boundary scored replay")


def common_warmup_report(design, *, registries, expected_tips, evidence):
    """Read original matched terminals and replay only their pinned development input."""
    options = dict(registries=registries, expected_tips=expected_tips, evidence=evidence)
    result, item = _matched_warmup(design, options)
    if item is None:
        return result
    return _finish_warmup(result, design, options, _read_alignment(item, design))
