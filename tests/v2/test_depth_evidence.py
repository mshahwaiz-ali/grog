"""Observation joins retain zero, missing and modeled exhaustion separately."""

import json
from dataclasses import replace

import pytest

from grog.v2.depth_evidence import _before_marks, summarize_depth
from grog.v2.evaluation import Friction, Stress

BASE = Friction(Stress.BASE, 2, 10, 0, 1, 1)
SHOCK = replace(BASE, case=Stress.ADVERSE, depth_den=2)


def _quote(n, bid=100, ask=101, bid_size=2, ask_size=2):
    return (n, f"digest-{n}", n * 10, "stream", n * 10 - 1,
            bid, ask, bid_size, ask_size)


def _mark(q, *, friction=SHOCK, token="a", position=2, pending=0, unknown=False,
          stop=100, short=False, stage="before"):
    bid, ask = friction.spread(q[5], q[6])
    return q[2], ["mark-v2", token, q[0], stage, 1, position, bid, ask, "100", 100,
                  100, 100, pending, unknown, stop, abs(position), 3, "1", 0, 0,
                  95 if short else 105, 105 if short else 95, []]


def _run(quotes, *, receipts=None, marks=None, friction=SHOCK):
    if receipts is None:
        receipts = [q[:4] for q in quotes]
    if marks is None:
        marks = [_mark(q, friction=friction) for q in quotes]
    return summarize_depth(iter(quotes), iter(receipts), iter(marks), friction)


@pytest.mark.parametrize("short", [False, True])
def test_missing_zero_and_modeled_depth_are_distinct(short):
    sizes = (None, 0, 1, 2, 4)
    quotes = [_quote(i, bid_size=7 if short else size, ask_size=size if short else 7)
              for i, size in enumerate(sizes, 1)]
    marks = [_mark(q, position=-2 if short else 2, pending=1, short=short,
                   stop=101 if short else 100, unknown=i == 0) for i, q in enumerate(quotes)]
    found = _run(quotes, marks=marks)
    cycle, = found["cycles"]
    assert found["marked_receipts"] == 5 and cycle["unknown_marks"] == 1
    assert cycle["max_age_ms"] == 1
    assert cycle["open_side"] == cycle["confirmed_stop_touch"] == dict(
        observations=5, missing_depth=1, raw_zero=1, modeled_zero=2,
        modeled_zero_from_positive=1, raw_below_required=2, modeled_below_required=3,
        min_raw_steps=0, min_modeled_steps=0)
    assert cycle["pending_side"]["observations"] == 5
    assert cycle["pending_side"]["min_raw_steps"] == 7
    assert cycle["pending_side"]["min_modeled_steps"] == 3
    assert not found["fill_inference"] and not found["qualified"]


def test_receipt_coverage_and_rotated_tokens():
    quotes = [_quote(n) for n in range(1, 8)]
    receipts = [q[:4] for q in quotes[1:6]]
    marks = [_mark(quotes[2]), _mark(quotes[3]), _mark(quotes[5], token="b", position=0,
                                                     pending=1, stop=None)]
    found = _run(quotes, receipts=receipts, marks=marks)
    assert found["input_deliveries"] == 7 and found["stored_receipts"] == 5
    assert found["marked_receipts"] == 3 and found["unmarked_receipts"] == 2
    assert found["unrecorded_input_deliveries"] == 2
    assert [row["token"] for row in found["cycles"]] == ["a", "b"]
    assert found["cycles"][1]["open_side"]["observations"] == 0
    assert found["cycles"][1]["pending_side"]["observations"] == 1


def test_no_marks_is_not_complete_market_coverage():
    found = _run([_quote(1)], marks=[])
    assert found["stored_receipts"] == found["unmarked_receipts"] == 1
    assert found["marked_receipts"] == 0 and found["cycles"] == []


def test_no_stop_touch_on_unreached_confirmed_stop():
    q = _quote(1, bid=110, ask=111, bid_size=0)
    found = _run([q])
    cycle, = found["cycles"]
    assert cycle["open_side"]["raw_zero"] == 1
    assert cycle["confirmed_stop_touch"]["observations"] == 0


@pytest.mark.parametrize("field,value", [(1, "wrong"), (2, 9), (3, "different-stream")])
def test_substituted_receipt_rejected(field, value):
    q = _quote(1)
    receipt = list(q[:4])
    receipt[field] = value
    with pytest.raises(ValueError, match="depth receipt mismatch"):
        _run([q], receipts=[tuple(receipt)])


def test_gaps_missing_receipts_and_unmatched_mark_reject():
    q1, q2, q3 = (_quote(n) for n in (1, 2, 3))
    with pytest.raises(ValueError, match="input chronology"):
        _run([q1, q3])
    with pytest.raises(ValueError, match="receipt gap"):
        _run([q1, q2, q3], receipts=[q1[:4], q3[:4]], marks=[])
    with pytest.raises(ValueError, match="unmatched depth evidence"):
        _run([q1], receipts=[q1[:4], q2[:4]], marks=[])
    with pytest.raises(ValueError, match="unmatched depth evidence"):
        _run([q1], marks=[_mark(q1), _mark(q2)])


@pytest.mark.parametrize("field,value,reason", [(6, 99, "mark binding"),
                                                 (5, -2, "position side"),
                                                 (12, True, "depth integer"),
                                                 (13, 1, "exposure state"),
                                                 (21, 105, "request side")])
def test_altered_mark_rejected(field, value, reason):
    q = _quote(1)
    mark = _mark(q)
    mark[1][field] = value
    # A 1-tick raw spread at 100/101 rounds to 99/102; use a truly altered bid.
    if field == 6:
        mark[1][field] = 98
    with pytest.raises(ValueError, match=reason):
        _run([q], marks=[mark])


def test_pre_marks_exclude_after_and_reject_duplicate_before():
    q = _quote(1)
    first = _mark(q)
    after = _mark(q, stage="after")
    rows = [(at, json.dumps(row)) for at, row in (first, after)]
    assert list(_before_marks(rows)) == [first]
    with pytest.raises(ValueError, match="mark ordering"):
        list(_before_marks(rows + rows[:1]))
    with pytest.raises(ValueError, match="mark format"):
        list(_before_marks([(1, '["mark-v2"]')]))
