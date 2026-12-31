"""Signed execution components and missing evidence, not profitability evidence."""

from copy import deepcopy
from fractions import Fraction

import pytest

from grog.v2.execution_cost import attribute_execution


def _row(identity, action, seq, sign, quantity, fill, *, arrival=(100, 104)):
    at = 10 + seq
    return dict(token="cycle", identity=identity, action=action, report_seq=seq,
                report_at=at, fill_at=at, side=sign, quantity=quantity, fill=fill,
                multiplier="1/2", conversion="1", decision_at=10 if action == "ENTRY" else None,
                decision_quote_at=9 if action == "ENTRY" else None,
                decision_bid=98 if action == "ENTRY" else None,
                decision_ask=102 if action == "ENTRY" else None,
                arrival_seq=seq if arrival else None, arrival_at=at if arrival else None,
                arrival_bid=arrival[0] if arrival else None,
                arrival_ask=arrival[1] if arrival else None)


def test_partial_fills_and_unknown_exit_benchmark():
    rows = (_row("a", "ENTRY", 1, 1, 2, 105), _row("b", "ENTRY", 2, 1, 1, 103),
            _row("c", "STOP", 3, -1, 1, 98), _row("d", "STOP", 4, -1, 2, 99))
    found = attribute_execution(rows)
    assert found["gross"] == "-17/2" and found["turnover"] == "609/2"
    assert found["shortfall"] == "unknown" and not found["qualified"]
    assert found["coverage"] == dict(spread=2, delay=2, execution=4, complete=2, fills=4)
    assert found["known_components"] == dict(spread="3", delay="3", execution="5/2")
    assert found["rows"][0]["shortfall"] == "5"
    assert found["rows"][1]["execution"] == "-1/2"
    assert found["rows"][2]["spread"] is None and found["rows"][2]["delay"] is None
    assert found["rows"][2]["execution"] == "1"
    assert found == attribute_execution(found["rows"])


def test_sell_and_missing_arrival():
    rows = (_row("a", "ENTRY", 1, -1, 2, 101),
            _row("b", "EXIT", 2, 1, 2, 103, arrival=None))
    found = attribute_execution(rows)
    assert found["gross"] == "-2" and found["turnover"] == "204"
    assert found["rows"][0]["spread"] == "2"
    assert found["rows"][0]["delay"] == "-2"
    assert found["rows"][0]["shortfall"] == "-1"
    assert found["rows"][1]["execution"] is None
    assert found["coverage"]["execution"] == 1


def test_missing_entry_arrival_keeps_spread_only():
    rows = (_row("a", "ENTRY", 1, 1, 1, 105, arrival=None),
            _row("b", "EXIT", 2, -1, 1, 100))
    found = attribute_execution(rows)
    assert found["rows"][0]["spread"] == "1"
    assert found["rows"][0]["delay"] is None and found["rows"][0]["execution"] is None
    assert found["known_components"]["delay"] is None
    assert attribute_execution(())["coverage"]["fills"] == 0


@pytest.mark.parametrize("index,patch", [
    (0, {"side": True}), (0, {"quantity": 0}), (0, {"multiplier": "2/4"}),
    (0, {"conversion": "2"}), (0, {"decision_at": 11}), (0, {"decision_quote_at": 12}),
    (0, {"arrival_at": 12}), (0, {"arrival_ask": None}), (0, {"arrival_bid": 105}),
    (1, {"decision_bid": 99}), (1, {"identity": "a"}), (1, {"quantity": 3}),
    (1, {"report_seq": 1}), (1, {"side": 1}), (1, {"quantity": 1}),
])
def test_invalid_provenance(index, patch):
    rows = [_row("a", "ENTRY", 1, 1, 2, 105), _row("b", "EXIT", 2, -1, 2, 100)]
    rows[index].update(patch)
    with pytest.raises(ValueError):
        attribute_execution(rows)


def test_altered_component_is_recomputed():
    rows = (_row("a", "ENTRY", 1, 1, 2, 105), _row("b", "EXIT", 2, -1, 2, 100))
    result = attribute_execution(rows)
    altered = deepcopy(result["rows"])
    altered[0]["delay"] = "100"
    assert attribute_execution(altered) == result
    assert Fraction(result["gross"]) == -5


def test_collect_archive_uses_fill_identity_and_stressed_entry_quote():
    import json
    import sqlite3
    from contextlib import closing
    from types import SimpleNamespace as NS

    from grog.v2.execution_cost import collect_execution

    entry = NS(identity="sim-entry", kind="FILL", at=11, steps=2, ticks=105, fx=None)
    exit_fill = NS(identity="sim-exit", kind="FILL", at=12, steps=-2, ticks=100, fx=None)
    fee = NS(identity="fee", kind="REVISE_FEE")
    reports = {
        "a": NS(token="t", seq=1, action="ENTRY", deal=entry, at=11),
        "b": NS(token="t", seq=2, action="ENTRY", deal=entry, at=11),
        "c": NS(token="t", seq=3, action="EXIT", deal=exit_fill, at=12),
        "d": NS(token="t", seq=4, action="CORRECTION", deal=fee, at=13),
    }
    cycle = NS(closed=NS(proof=NS(token="t"), facts=(entry, exit_fill, fee), attempted_at=10,
                         snapshot=NS(bid=99, ask=101, quote_observed=9)),
               reports=tuple(enumerate(reports, 1)))
    history = NS(cycles=(cycle,))
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE quotes(seq, digest, at)")
        db.executemany("INSERT INTO quotes VALUES(?,?,?)", [(1, "entry", 11), (2, "exit", 12)])
        db.execute("CREATE TABLE audit(seq, at, reason)")
        for seq, at, bid, ask in ((1, 11, 100, 104), (2, 12, 101, 105)):
            row = ["mark-v1", "t", seq, "before", 0, 0, bid, ask, "100", 100, []]
            db.execute("INSERT INTO audit VALUES(?,?,?)", (seq, at, json.dumps(row,
                                                                           separators=(",", ":"))))
        rows = collect_execution(db, history, Fraction(1, 2), lambda b, a: (b - 1, a + 1),
                                 reports.__getitem__)
        found = attribute_execution(rows)
        assert len(rows) == 2 and found["gross"] == "-5"
        assert rows[0]["decision_bid"] == 98 and rows[0]["decision_ask"] == 102
        assert rows[1]["decision_bid"] is None and rows[1]["arrival_bid"] == 101
        assert found["rows"][0]["delay"] == "2" and found["rows"][1]["execution"] == "1"
        db.execute("UPDATE audit SET at=13 WHERE seq=2")
        with pytest.raises(ValueError, match="arrival binding"):
            collect_execution(db, history, Fraction(1, 2), lambda b, a: (b - 1, a + 1),
                              reports.__getitem__)
