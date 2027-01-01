"""Verified development-only B1 input to G01 H1 features; no fill or scoring authority."""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory

from grog.v2.boundary import Manifest as B1Manifest
from grog.v2.domain import QuoteEvent, _digest, _wire_decimal
from grog.v2.event_calendar import EventCalendar
from grog.v2.ingest import MAX_LINE, _decode, ingest, open_verified_replay, verify_bars
from grog.v2.research import (
    Evidence,
    Registry,
    Window,
    copy_verified,
    input_pin,
    open_development,
)
from grog.v2.strategy import HOUR, MAX_BARS, Bar, DecisionFeatures, DecisionFrame, SessionWindow


def scope_pin(source: B1Manifest) -> str:
    """Same normalized policy fingerprint as B1, independent of segment bytes."""
    if type(source) is not B1Manifest:
        raise ValueError("B1 synthetic manifest required")
    return replace(source, input_sha256="0" * 64).fingerprint


def contract_pin(source: B1Manifest) -> str:
    """Pin the whole synthetic contract, not just its price grid or symbol."""
    if type(source) is not B1Manifest:
        raise ValueError("B1 synthetic manifest required")
    c = source.contract
    data = asdict(c)
    data["grid"] = c.grid.record()
    data["multiplier"] = _wire_decimal(c.multiplier)
    return _digest(["g01-b1-contract-v1", data])


def _event_pin(session_pin, event_calendar):
    if event_calendar is None:
        return session_pin
    if type(event_calendar) is not EventCalendar:
        raise ValueError("versioned event calendar required")
    return _digest(["g01-b1-event-calendar-v1", session_pin, event_calendar.key])


def calendar_pin(source: B1Manifest, sessions: tuple[SessionWindow, ...], *,
                 event_calendar: EventCalendar | None = None,
                 segments: tuple[B1Manifest, ...] | None = None) -> str:
    """Preserve session identity and optionally bind a complete event calendar."""
    if (type(source) is not B1Manifest or type(sessions) is not tuple
            or any(type(s) is not SessionWindow for s in sessions)):
        raise ValueError("calendar differs from B1 contract")
    manifests, rewarm = _segment_sources(source, segments)
    if rewarm is None:
        expected = tuple((s.start, s.end) for s in source.contract.sessions)
        schema = "g01-b1-calendar-v1"
    else:
        expected = tuple((s.start, s.end) for m in manifests for s in m.contract.sessions)
        schema = "g01-b1-calendar-v2"
    if tuple((s.start, s.end) for s in sessions) != expected:
        raise ValueError("calendar differs from B1 contract")
    return _event_pin(_digest([schema, [asdict(s) for s in sessions]]), event_calendar)


def _schedule(window, sessions):
    """Derive full session-anchored bars without shifting the anchor at a purge boundary."""
    selected, starts = [], []
    for s in sessions:
        end = min(s.end, window.end)
        first = s.start + ((max(s.start, window.start) - s.start + HOUR - 1) // HOUR) * HOUR
        count = (end - first) // HOUR
        if count <= 0:
            continue
        if len(starts) + count > MAX_BARS:
            raise ValueError("partition exceeds feature epoch cap")
        # Preserve the preregistered lead at an earlier partition cutoff.
        flatten = end - (s.end - s.flatten_at)
        if flatten <= s.start:
            raise ValueError("partition cannot preserve flatten lead")
        selected.append(SessionWindow(s.start, end, flatten))
        starts.extend(range(first, first + count * HOUR, HOUR))
    if not starts:
        raise ValueError("no scheduled full bars in partition")
    return tuple(selected), tuple(starts)


@dataclass(frozen=True, slots=True)
class Epoch:
    """Bounded projection with independent input/attempt provenance and explicit EOF status.

    This is a synthetic research result, not an authentication token or execution
    approval. The frame prefix does not depend on future delivery chain or file hash.
    """

    attempt: str
    registry_tip: str
    input_digest: str
    manifest: str
    delivery_chain: str
    scope: str
    window: Window
    sessions: tuple[SessionWindow, ...]
    start_at: int
    expected_bars: int
    unfinalized_start: int | None
    last_event_ms: int
    last_receipt_ms: int
    bars: tuple[Bar, ...]
    cash: str = "continuous"
    rewarm_at: int | None = None
    event_calendar: EventCalendar | None = None

    def frames(self) -> Iterator[DecisionFrame]:
        features = DecisionFeatures(self.scope, self.sessions, start_at=self.start_at)
        for bar in self.bars:
            yield features.push(bar)

    def check_label(self, decision_ms: int, resolved_ms: int):
        """Boundary check only; the future controller must prove actual decision and resolution."""
        self.window.check_label(decision_ms, resolved_ms)


def read_epoch(registry: Registry, attempt: str, *, expected_tip: str, root: Path,
               max_bytes: int, source: B1Manifest,
               sessions: tuple[SessionWindow, ...],
               segments: tuple[B1Manifest, ...] | None = None,
               event_calendar: EventCalendar | None = None) -> Epoch:
    """Read one bounded, registered synthetic development segment; no holdout route.

    This deliberately supports one B1 segment/dated contract per partition. The
    trusted local controller serializes registry operations. No user-supplied SQL
    store is accepted: rebuild from the pinned development file on private disk.
    """
    with _open_epoch(registry, attempt, expected_tip=expected_tip, root=root,
                     max_bytes=max_bytes, source=source, sessions=sessions,
                     replay=False, segments=segments,
                     event_calendar=event_calendar) as (epoch, _):
        return epoch


@contextmanager
def open_epoch_replay(
    registry: Registry, attempt: str, *, expected_tip: str, root: Path,
    max_bytes: int, source: B1Manifest, sessions: tuple[SessionWindow, ...],
    on_duplicate=None, segments: tuple[B1Manifest, ...] | None = None,
    event_calendar: EventCalendar | None = None,
) -> Iterator[tuple[Epoch, Iterator[QuoteEvent]]]:
    """Verified epoch plus its accepted bid/ask observations, in B1 arrival order.

    Intended for the future S1 comparator and execution simulator. This grants
    no fill or scoring authority; consume the single-pass stream within context.
    The full input and bar coverage must pass before any observation is exposed.
    """
    with _open_epoch(registry, attempt, expected_tip=expected_tip, root=root,
                     max_bytes=max_bytes, source=source, sessions=sessions,
                     replay=True, on_duplicate=on_duplicate, segments=segments,
                     event_calendar=event_calendar) as (
        epoch, quotes,
    ):
        yield epoch, quotes


def contract_boundary(previous, current):
    """A later contract starts flat and rewarms. Cash is not reset here."""
    from grog.v2.boundary import Contract

    if type(previous) is not Contract or type(current) is not Contract:
        raise ValueError("contract boundary")
    if previous.grid.identity.symbol != current.grid.identity.symbol:
        raise ValueError("instrument changed")
    if current.valid_from < previous.valid_until:
        raise ValueError("overlapping contract")
    if current.known_at > current.valid_from:
        raise ValueError("future contract")
    return {"flat": True, "rewarm": True, "cash": "continuous",
            "gap_ms": current.valid_from - previous.valid_until}


def session_rewarm(previous, current):
    """A later session continues only when it starts at the previous end."""
    if type(previous) is not SessionWindow or type(current) is not SessionWindow:
        raise ValueError("session boundary")
    if current.start < previous.end:
        raise ValueError("overlapping session")
    return current.start > previous.end


def _segment_sources(source, segments):
    """One manifest keeps the historical call. A later contract must pass the boundary."""
    if segments is None:
        return (source,), None
    if (type(segments) is not tuple or len(segments) < 2 or segments[0] != source
            or any(type(item) is not B1Manifest for item in segments)):
        raise ValueError("segment set")
    rewarm = None
    for previous, current in zip(segments, segments[1:], strict=False):
        if contract_pin(current) == contract_pin(previous):
            continue
        boundary = contract_boundary(previous.contract, current.contract)
        if boundary["cash"] != "continuous" or not boundary["rewarm"]:
            raise ValueError("contract transition")
        rewarm = current.contract.valid_from
    return segments, rewarm


@contextmanager
def _open_epoch(registry, attempt, *, expected_tip, root, max_bytes, source, sessions,
                replay, on_duplicate=None, segments=None, event_calendar=None,
                _terminal_artifacts=None):
    policy = scope_pin(source)
    plan = registry.plan
    if _terminal_artifacts is not None:
        from grog.v2.trial_run import read_receipt

        receipt = read_receipt(registry, attempt, expected_tip=expected_tip,
                               artifacts=_terminal_artifacts)
        if receipt.outcome != "COMPLETE" or not replay or on_duplicate is not None:
            raise ValueError("completed terminal observation replay required")
    matches = [a.manifest for a in registry.view(expected_tip).attempts
               if a.manifest.key == attempt
               and ((a.outcome is None) == (_terminal_artifacts is None))]
    if len(matches) != 1:
        raise ValueError("active registered attempt required" if _terminal_artifacts is None
                         else "registered terminal attempt required")
    registered = matches[0]
    registered.check(plan)
    partition = plan.partition(registered.phase, registered.fold)
    window = partition.window
    manifests, rewarm_at = _segment_sources(source, segments)
    if any(item.input_sha256 == plan.holdout.digest for item in manifests):
        raise ValueError("holdout segment")
    session_pin = calendar_pin(source, sessions, segments=segments)
    calendar = _event_pin(session_pin, event_calendar)
    c = source.contract
    if (registered.evidence is not Evidence.SYNTHETIC
            or policy != plan.scope or calendar != plan.calendar
            or dict(registered.pins)["contract"] != contract_pin(source)
            or input_pin(tuple(item.input_sha256 for item in manifests)) != partition.digest):
        raise ValueError("B1 input differs from registered synthetic scope")
    covered = manifests[-1].contract.valid_until
    if not max(c.valid_from, c.known_at) <= window.start < window.end <= covered:
        raise ValueError("partition crosses contract validity or known-at boundary")
    selected, expected = _schedule(window, sessions)
    with TemporaryDirectory() as temp, ExitStack() as stack:
        if len(manifests) == 1 and _terminal_artifacts is None:
            files = [stack.enter_context(open_development(
                registry, attempt, expected_tip=expected_tip, root=root, max_bytes=max_bytes))]
        else:
            files, used = [], 0
            for item in manifests:
                dest = Path(temp) / item.input_sha256
                used += copy_verified(root, item.input_sha256, max_bytes - used, dest)
                files.append(stack.enter_context(dest.open("rb")))
        # Check EVERY delivered observation, including duplicates and quarantines.
        # A canonical file with a valid hash is not necessarily in the allowed window.
        for handle in files:
            while line := handle.readline(MAX_LINE + 1):
                if len(line) > MAX_LINE:
                    raise ValueError("invalid frame size")
                quote, _, _ = _decode(line)
                stamp = quote.stamp
                window.check_observation(stamp.event_time_ms, stamp.available_at_ms)
            handle.seek(0)
        path = Path(temp) / "epoch.grog2"
        initial = None
        for item, handle in zip(manifests, files, strict=True):
            initial = ingest(path, item, handle)
        quotes = None
        if replay:
            state, rows, quotes = stack.enter_context(open_verified_replay(
                path, manifests, max_bars=MAX_BARS, max_bytes=max_bytes,
                on_duplicate=on_duplicate))
        else:
            state, rows = verify_bars(path, manifests, max_bars=MAX_BARS)
        if state != initial or state["blocked"]:
            raise ValueError("blocked or changed B1 epoch")
        # Row materialization above is from the verified transaction, not a later SELECT.
        # The full calendar is registered above, not part of the causal feature identity.
        scope = _digest(["g01-b1-epoch-v1", policy, session_pin, asdict(window)])
        bars = tuple(Bar(scope, *row) for row in rows)
        for bar in bars:
            window.check_observation(bar.start, bar.available)
        if tuple(b.start for b in bars) != expected[:len(bars)]:
            raise ValueError("missing or unexpected scheduled full bar")
        remaining = expected[len(bars):]
        if remaining and (len(remaining) != 1 or state["bar"] is None
                          or state["bar"][0] != remaining[0]):
            raise ValueError("missing unobserved scheduled tail")
        fingerprint = (source.fingerprint if len(manifests) == 1 else _digest([
            "segment-manifests-v1", [item.fingerprint for item in manifests]]))
        epoch = Epoch(attempt, expected_tip, partition.digest, fingerprint, state["chain"],
                     scope, window, selected, expected[0], len(expected),
                     remaining[0] if remaining else None, state["time"], state["receipt"], bars,
                     "continuous", rewarm_at, event_calendar)
        yield epoch, quotes
