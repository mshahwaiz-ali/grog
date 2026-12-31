"""Causal quote-triggered exits; unknown timer decisions are not reconstructed."""

import json
import sqlite3
from contextlib import closing
from fractions import Fraction
from types import SimpleNamespace as NS

import pytest

from grog.v2.execution_cost import (
    COST_SCHEMA,
    EXIT_COST_SCHEMA,
    attribute_execution,
    collect_execution,
)


def _trace(db, *, trigger=True, target=False, sign=1, bound=True):
    # A two-unit entry, then either a zero-depth stop trigger followed by
    # two one-unit fills, an immediate partial stop, or two S1 target fills.
    quotes = [(1, 11, 100, 104), (2, 12, 90, 94), (3, 13, 88, 92), (4, 14, 89, 93)]
    if sign == -1:
        quotes = [(1, 11, 100, 104), (2, 12, 110, 114), (3, 13, 112, 116), (4, 14, 111, 115)]
    if target:
        quotes = quotes[:2] + ([(3, 13, 120, 124), (4, 14, 121, 125)] if sign == 1
                              else [(3, 13, 76, 80), (4, 14, 75, 79)])
    db.execute("CREATE TABLE quotes(seq, digest, at)")
    db.execute("CREATE TABLE audit(seq, at, reason)")
    audit_seq = 0

    def audit(at, row):
        nonlocal audit_seq
        audit_seq += 1
        body = json.dumps(row, separators=(",", ":"))
        db.execute("INSERT INTO audit VALUES(?,?,?)", (audit_seq, at, body))

    reports, facts = [], []
    for seq, at, bid, ask in quotes:
        db.execute("INSERT INTO quotes VALUES(?,?,?)", (seq, f"q{seq}", at))
        audit(at, ["mark-v1", "t", seq, "before", 0, 0, bid, ask, "100", 100, []])
        if seq == 1:
            action, steps = "ENTRY", 2 * sign
        elif seq == 2 and trigger and not target:
            action, steps = "TRIGGER", 0
        elif seq == 2 and target:
            continue
        elif seq == 4 and not trigger and not target:
            continue
        else:
            action, steps = ("EXIT" if target else "STOP"), -sign
        report_seq = len(reports) + 1
        if bound and ((action in ("TRIGGER", "STOP") and seq == 2) or action == "EXIT"):
            audit(at, ["exit-benchmark-v1", "t", report_seq, "target" if target else "stop",
                       seq, at - 1, at, bid, ask])
        fact = None
        if steps:
            fill = ask if steps > 0 else bid
            if target and action == "EXIT":
                fill = 118 if sign == 1 else 82
            fact = NS(identity=f"sim-q{seq}", kind="FILL", at=at, steps=steps, ticks=fill, fx=None)
            facts.append(fact)
        reports.append(NS(token="t", seq=report_seq, action=action, deal=fact, at=at))
    cycle = NS(closed=NS(proof=NS(token="t"), facts=tuple(facts), attempted_at=10,
                         snapshot=NS(bid=99, ask=101, quote_observed=9)),
               reports=tuple((i, i) for i in range(1, len(reports) + 1)))
    return NS(cycles=(cycle,)), lambda n: reports[n - 1]


def _collect(db, *, schema=EXIT_COST_SCHEMA, **options):
    history, decode = _trace(db, **options)

    def collect():
        return collect_execution(db, history, Fraction(1, 2), lambda b, a: (b - 1, a + 1),
                                 decode, schema=schema)
    return collect


@pytest.mark.parametrize("trigger", [True, False])
@pytest.mark.parametrize("sign", [1, -1])
def test_partial_stop_keeps_original_trigger(trigger, sign):
    with closing(sqlite3.connect(":memory:")) as db:
        rows = _collect(db, trigger=trigger, sign=sign)()
    result = attribute_execution(rows, schema=EXIT_COST_SCHEMA)
    exits = result["rows"][1:]
    assert len(exits) == 2 and result["coverage"]["complete"] == 3
    assert [row["decision_kind"] for row in exits] == ["stop", "stop"]
    assert [row["decision_seq"] for row in exits] == [2, 2]
    assert [row["decision_at"] for row in exits] == [12, 12]
    assert [row["decision_quote_at"] for row in exits] == [11, 11]
    assert result["shortfall"] != "unknown"
    assert result == attribute_execution(result["rows"], schema=EXIT_COST_SCHEMA)
    for row in exits:
        assert row["spread"] == "1" and row["execution"] == "0"
    assert Fraction(exits[1]["delay"]) > 0


@pytest.mark.parametrize("sign", [1, -1])
def test_target_benchmarks_are_per_executable_observation(sign):
    with closing(sqlite3.connect(":memory:")) as db:
        rows = _collect(db, target=True, sign=sign)()
    found = attribute_execution(rows, schema=EXIT_COST_SCHEMA)
    assert found["coverage"]["complete"] == 3
    assert [r["decision_seq"] for r in rows[1:]] == [3, 4]
    assert [r["decision_kind"] for r in rows[1:]] == ["target", "target"]
    assert [r["delay"] for r in found["rows"][1:]] == ["0", "0"]
    assert [r["execution"] for r in found["rows"][1:]] == ["1", "3/2"]


def test_unbound_and_legacy_exits_stay_unknown():
    for schema, bound in ((EXIT_COST_SCHEMA, False), (COST_SCHEMA, True)):
        with closing(sqlite3.connect(":memory:")) as db:
            rows = _collect(db, schema=schema, bound=bound)()
        found = attribute_execution(rows, schema=schema)
        assert found["shortfall"] == "unknown" and found["coverage"]["complete"] == 1
        assert all(row["decision_at"] is None for row in rows[1:])


@pytest.mark.parametrize("patch", [
    (1, "other-token"), (2, 90), (3, "target"), (4, 3), (5, 13), (7, 91),
])
def test_reject_mismatched_audit_binding(patch):
    with closing(sqlite3.connect(":memory:")) as db:
        collect = _collect(db)
        seq, raw = db.execute(
            """SELECT seq,reason FROM audit WHERE reason LIKE '["exit-benchmark-v1",%'"""
        ).fetchone()
        event = json.loads(raw)
        event[patch[0]] = patch[1]
        # JSON whitespace would change the LIKE prefix, so use canonical serialization.
        db.execute("UPDATE audit SET reason=? WHERE seq=?",
                   (json.dumps(event, separators=(",", ":")), seq))
        with pytest.raises(ValueError, match="exit benchmark"):
            collect()


def test_reject_duplicate_or_changed_benchmark():
    with closing(sqlite3.connect(":memory:")) as db:
        collect = _collect(db)
        rows = list(collect())
        rows[-1]["decision_bid"] -= 1
        with pytest.raises(ValueError, match="changed stop benchmark"):
            attribute_execution(rows, schema=EXIT_COST_SCHEMA)
        db.execute("""INSERT INTO audit SELECT seq+100,at,reason FROM audit
                      WHERE reason LIKE '["exit-benchmark-v1",%'""")
        with pytest.raises(ValueError, match="duplicate exit benchmark"):
            collect()
