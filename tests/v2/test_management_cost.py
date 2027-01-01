"""Management reduction benchmarks retain the originating verified observation."""

import json
import sqlite3
from contextlib import closing
from fractions import Fraction
from types import SimpleNamespace as NS

import pytest

from grog.v2.execution_cost import (
    COST_SCHEMA,
    EXIT_COST_SCHEMA,
    MANAGEMENT_COST_SCHEMA,
    attribute_execution,
    collect_execution,
)


def _fixture(db, *, sign=1, bound=True, stop=False):
    db.execute("CREATE TABLE quotes(seq, digest, at)")
    db.execute("CREATE TABLE audit(seq, at, reason)")
    reports, facts = [], []
    prices = [(100, 104), (110, 114), (112, 116), (90, 94) if stop else (108, 112)]
    for seq, (bid, ask) in enumerate(prices, 1):
        at = 10 + seq
        db.execute("INSERT INTO quotes VALUES(?,?,?)", (seq, f"q{seq}", at))
        mark = ["mark-v1", "t", seq, "before", 0, 0, bid, ask, "100", 100, []]
        db.execute("INSERT INTO audit VALUES(?,?,?)", (seq * 2, at, json.dumps(
            mark, separators=(",", ":"))))
        if seq == 1:
            action, steps = "ENTRY", 2 * sign
        elif seq == 2:
            action, steps = "REDUCE", 0
        elif seq == 4 and stop:
            action, steps = "STOP", -sign
        else:
            action, steps = "EXIT", -sign
        if (seq == 2 and bound) or (seq == 4 and stop):
            marker = ["exit-benchmark-v1", "t", seq, "management" if seq == 2 else "stop",
                      seq, at - 1, at, bid, ask]
            db.execute("INSERT INTO audit VALUES(?,?,?)", (seq * 2 + 1, at, json.dumps(
                marker, separators=(",", ":"))))
        fact = None
        if steps:
            fact = NS(identity=f"sim-q{seq}", kind="FILL", at=at, steps=steps,
                      ticks=ask if steps > 0 else bid, fx=None)
            facts.append(fact)
        reports.append(NS(token="t", seq=seq, action=action, deal=fact, at=at))
    cycle = NS(closed=NS(proof=NS(token="t"), facts=tuple(facts), attempted_at=10,
                         snapshot=NS(bid=99, ask=101, quote_observed=9)),
               reports=tuple((i, i) for i in range(1, len(reports) + 1)))
    return NS(cycles=(cycle,)), lambda i: reports[i - 1]


def _collect(db, *, schema=MANAGEMENT_COST_SCHEMA, **kwargs):
    history, decode = _fixture(db, **kwargs)

    def collect():
        return collect_execution(db, history, Fraction(1, 2), lambda b, a: (b - 1, a + 1),
                                 decode, schema=schema)
    return collect


@pytest.mark.parametrize("sign", [1, -1])
def test_management_partial_exit_and_signed_movement(sign):
    with closing(sqlite3.connect(":memory:")) as db:
        rows = _collect(db, sign=sign)()
    result = attribute_execution(rows, schema=MANAGEMENT_COST_SCHEMA)
    exits = result["rows"][1:]
    assert result["coverage"]["complete"] == 3
    assert all(r["decision_kind"] == "management" and r["decision_seq"] == 2
               and r["decision_at"] == 12 and r["decision_quote_at"] == 11 for r in exits)
    assert [r["delay"] for r in exits] == [str(-sign), str(sign)]
    assert [r["spread"] for r in exits] == ["1", "1"]
    assert [r["execution"] for r in exits] == ["0", "0"]
    assert result == attribute_execution(result["rows"], schema=MANAGEMENT_COST_SCHEMA)


def test_stop_overrides_management_benchmark():
    with closing(sqlite3.connect(":memory:")) as db:
        rows = _collect(db, stop=True)()
    result = attribute_execution(rows, schema=MANAGEMENT_COST_SCHEMA)
    assert [r["decision_kind"] for r in rows] == ["entry", "management", "stop"]
    assert rows[-1]["decision_seq"] == 4 and result["rows"][-1]["delay"] == "0"


@pytest.mark.parametrize("schema", [COST_SCHEMA, EXIT_COST_SCHEMA, MANAGEMENT_COST_SCHEMA])
def test_unbound_reduction_remains_unknown(schema):
    with closing(sqlite3.connect(":memory:")) as db:
        rows = _collect(db, schema=schema, bound=False)()
    result = attribute_execution(rows, schema=schema)
    assert result["shortfall"] == "unknown" and result["coverage"]["complete"] == 1
    assert all(r["decision_at"] is None for r in rows[1:])


@pytest.mark.parametrize("field,value", [(1, "other"), (2, 3), (4, 3), (5, 13), (7, 109)])
def test_reject_mismatched_management_marker(field, value):
    with closing(sqlite3.connect(":memory:")) as db:
        collect = _collect(db)
        seq, raw = db.execute(
            """SELECT seq,reason FROM audit WHERE reason LIKE '["exit-benchmark-v1",%'"""
        ).fetchone()
        marker = json.loads(raw)
        marker[field] = value
        db.execute("UPDATE audit SET reason=? WHERE seq=?",
                   (json.dumps(marker, separators=(",", ":")), seq))
        with pytest.raises(ValueError, match="exit benchmark"):
            collect()


def test_reject_retroactive_or_changed_reduction():
    with closing(sqlite3.connect(":memory:")) as db:
        rows = _collect(db)()
    altered = [dict(r) for r in rows]
    altered[-1]["decision_bid"] -= 1
    with pytest.raises(ValueError, match="changed reduction benchmark"):
        attribute_execution(altered, schema=MANAGEMENT_COST_SCHEMA)
    altered = [dict(r) for r in rows]
    for row in altered[1:]:
        row["decision_at"] = 13
    with pytest.raises(ValueError, match="decision chronology"):
        attribute_execution(altered, schema=MANAGEMENT_COST_SCHEMA)
    altered = [dict(r) for r in rows]
    for row in altered[1:]:
        row["decision_seq"] = 3
    with pytest.raises(ValueError, match="decision sequence"):
        attribute_execution(altered, schema=MANAGEMENT_COST_SCHEMA)


def test_v3_does_not_interpret_management_evidence():
    with closing(sqlite3.connect(":memory:")) as db:
        collect = _collect(db, schema=EXIT_COST_SCHEMA)
        with pytest.raises(ValueError, match="exit benchmark identity"):
            collect()
