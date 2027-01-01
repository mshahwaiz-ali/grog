"""Post-terminal displayed-depth evidence from pinned synthetic inputs and marks.

No fill inference, execution authority or external data access. Retain a distinction
between a missing observation, a displayed zero and modeled depth exhaustion.
"""

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _uint(value, minimum=0):
    _require(type(value) is int and minimum <= value <= (1 << 63) - 1, "depth integer")


def _bucket():
    return dict(observations=0, missing_depth=0, raw_zero=0, modeled_zero=0,
                modeled_zero_from_positive=0, raw_below_required=0,
                modeled_below_required=0, min_raw_steps=None, min_modeled_steps=None)


def _observe(bucket, raw, required, friction):
    _uint(required, 1)
    bucket["observations"] += 1
    if raw is None:
        bucket["missing_depth"] += 1
        return
    _uint(raw)
    depth = friction.depth(raw)
    _uint(depth)
    _require(depth <= raw, "modeled depth exceeds observation")
    bucket["raw_zero"] += raw == 0
    bucket["modeled_zero"] += depth == 0
    bucket["modeled_zero_from_positive"] += raw > 0 and depth == 0
    bucket["raw_below_required"] += raw < required
    bucket["modeled_below_required"] += depth < required
    for name, value in (("min_raw_steps", raw), ("min_modeled_steps", depth)):
        prior = bucket[name]
        bucket[name] = value if prior is None else min(prior, value)


def _before_marks(rows):
    last = 0
    for at, raw in rows:
        row = json.loads(raw)
        _require(type(row) is list and len(row) == 23 and row[0] == "mark-v2"
                 and row[3] in ("before", "after"), "depth mark format")
        if row[3] == "before":
            _uint(at)
            _uint(row[2], 1)
            _require(row[2] > last, "depth mark ordering")
            last = row[2]
            yield at, row


def summarize_depth(quotes, receipts, marks, friction):
    """Streaming merge of exact input deliveries, original receipts and pre-fill marks.

    Counts describe observations on the nominal owned/pending side, not opportunities
    to execute. A stop touch is measured against the confirmed pre-mark stop only.
    """
    receipts, marks = iter(receipts), iter(marks)
    receipt, mark = next(receipts, None), next(marks, None)
    cycles = {}
    input_count = stored = marked = last_receipt = 0
    for quote in quotes:
        seq, digest, at, stream, event, bid, ask, bid_steps, ask_steps = quote
        _uint(seq, 1)
        _uint(at)
        _uint(event)
        _require(seq == input_count + 1 and event <= at, "depth input chronology")
        input_count += 1
        if receipt is None or seq < receipt[0]:
            continue
        _require(receipt == (seq, digest, at, stream), "depth receipt mismatch")
        _require(not last_receipt or seq == last_receipt + 1, "depth receipt gap")
        last_receipt = seq
        stored += 1
        receipt = next(receipts, None)
        if mark is None or seq < mark[1][2]:
            continue
        observed, row = mark
        _require(row[2] == seq and observed == at
                 and (row[6], row[7]) == friction.spread(bid, ask), "depth mark binding")
        mark = next(marks, None)
        marked += 1
        token, position, pending, unknown, stop = row[1], row[5], row[12], row[13], row[14]
        _require(type(token) is str and token and type(position) is int
                 and abs(position) <= (1 << 63) - 1 and type(unknown) is bool,
                 "depth exposure state")
        _uint(pending)
        entry, request_stop = row[20], row[21]
        _uint(entry, 1)
        _uint(request_stop, 1)
        _require(entry != request_stop, "depth request side")
        long = entry > request_stop
        _require(not position or (position > 0) == long, "depth position side")
        if token not in cycles:
            cycles[token] = dict(token=token, marks=0, unknown_marks=0, max_age_ms=0,
                                 open_side=_bucket(), pending_side=_bucket(),
                                 confirmed_stop_touch=_bucket())
        found = cycles[token]
        found["marks"] += 1
        found["unknown_marks"] += unknown
        found["max_age_ms"] = max(found["max_age_ms"], at - event)
        if pending:
            _observe(found["pending_side"], ask_steps if long else bid_steps, pending, friction)
        if position:
            raw = bid_steps if long else ask_steps
            _observe(found["open_side"], raw, abs(position), friction)
            if stop is not None:
                _uint(stop, 1)
                if (long and row[6] <= stop) or (not long and row[7] >= stop):
                    _observe(found["confirmed_stop_touch"], raw, abs(position), friction)
    _require(receipt is None and mark is None, "unmatched depth evidence")
    return dict(input_deliveries=input_count, stored_receipts=stored, marked_receipts=marked,
                unmarked_receipts=stored - marked, unrecorded_input_deliveries=input_count - stored,
                cycles=list(cycles.values()), fill_inference=False, qualified=False)


def _input_quotes(root, manifests, window, max_bytes):
    from grog.v2.domain import _digest
    from grog.v2.ingest import MAX_LINE, _decode
    from grog.v2.research import copy_verified

    _uint(max_bytes, 1)
    used = 0
    with TemporaryDirectory() as directory:
        for source in manifests:
            path = Path(directory) / source.input_sha256
            used += copy_verified(root, source.input_sha256, max_bytes - used, path)
            with path.open("rb") as handle:
                while line := handle.readline(MAX_LINE + 1):
                    _require(len(line) <= MAX_LINE, "depth frame size")
                    q, _, _ = _decode(line)
                    source.check(q)
                    s = q.stamp
                    window.check_observation(s.event_time_ms, s.available_at_ms)
                    stream = _digest([s.stream.record(), source.adapter_version])
                    yield (s.arrival_sequence, _digest(q.canonical_record()), s.received_time_ms,
                           stream, s.event_time_ms, q.bid_ticks, q.ask_ticks,
                           q.bid_size_steps, q.ask_size_steps)


def depth_report(registry, attempt, *, expected_tip, artifacts, gate, root, max_bytes,
                 source, sessions, segments=None, event_calendar=None):
    """Read a terminal synthetic development partition and its unchanged original store.

    Never use the active-attempt reader to reopen a terminal. Do not accept a
    caller-provided alternative quote stream, a sealed partition or a new contract.
    """
    from grog.v2.execution_profile import base_profile
    from grog.v2.lifecycle import Lifecycle
    from grog.v2.recovery_pin import _checkpoint, idle_pin
    from grog.v2.research import input_pin
    from grog.v2.research_input import _segment_sources, calendar_pin, contract_pin, scope_pin
    from grog.v2.risk import Gate
    from grog.v2.trial_run import (
        _identity,
        _registered,
        _verify_artifact,
        _verify_claim,
        read_receipt,
    )

    receipt = read_receipt(registry, attempt, expected_tip=expected_tip, artifacts=artifacts)
    body = _verify_artifact(artifacts, attempt, receipt, registry.plan)
    claim = _verify_claim(registry, attempt, body)
    plan = registry.plan
    registered = _registered(registry, expected_tip, attempt).manifest
    registered.check(plan)
    part = plan.partition(registered.phase, registered.fold)
    manifests, rewarm = _segment_sources(source, segments)
    digests = tuple(item.input_sha256 for item in manifests)
    _require(plan.holdout.digest not in digests and input_pin(digests) == part.digest,
             "depth development input binding")
    _require(rewarm is None and all(scope_pin(item) == plan.scope
                                   and contract_pin(item) == dict(registered.pins)["contract"]
                                   for item in manifests)
             and calendar_pin(source, sessions, segments=segments, event_calendar=event_calendar)
             == plan.calendar, "depth development scope")
    result = dict(schema="synthetic-depth-report-v1", attempt=attempt, artifact=receipt.artifact,
                  registry=expected_tip, input_digest=part.digest, coverage="unavailable",
                  outcome=receipt.outcome, qualified=False, observations=None)
    if (body.get("store") is None or claim.get("schema") != "trial-claim-v2"
            or body.get("mark_schema") != "mark-v2"):
        return result
    _require(type(gate) is Gate and not gate.path.is_symlink()
             and claim["gate"] == _identity(gate.path) and claim["policy"] == gate.policy.key,
             "depth original store identity")
    uri = gate.path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db, db:
        db.execute("BEGIN")
        _require(claim["gate"] == _identity(gate.path)
                 and db.execute("PRAGMA application_id").fetchone() == (1196577585,)
                 and db.execute("PRAGMA user_version").fetchone() == (1,)
                 and db.execute("SELECT policy FROM control").fetchall() == [(gate.policy.key,)],
                 "depth original store identity")
        if body["reason"] == "no signal":
            _require(body["store"] == idle_pin(db, gate.policy.key), "depth store mismatch")
            return result | {"coverage": "verified idle"}
        rows = db.execute("SELECT token FROM outbox").fetchall()
        _require(len(rows) == 1, "depth active cycle")
        life = Lifecycle(gate, rows[0][0])
        _require(body["store"] == _checkpoint(life, db), "depth store mismatch")
        profile = base_profile(db)
        _require(profile is not None and profile.window == part.window
                 and asdict(profile.friction) == body["friction"], "depth friction binding")
        receipts = db.execute("SELECT seq,digest,at,source FROM quotes ORDER BY seq")
        marks = _before_marks(db.execute(
            """SELECT at,reason FROM audit WHERE reason LIKE '["mark-v2",%' ORDER BY seq"""))
        with closing(_input_quotes(root, manifests, part.window, max_bytes)) as quotes:
            observations = summarize_depth(quotes, receipts, marks, profile.friction)
        return result | dict(coverage=("matched marked observations" if observations[
            "marked_receipts"] else "no marked observations"), observations=observations)
