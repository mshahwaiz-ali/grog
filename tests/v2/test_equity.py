"""Independent cash-unit vectors for continuous synthetic quote supervision."""

import json
import sqlite3
from dataclasses import replace

import pytest
from test_lifecycle import MANIFEST, quote, report, start
from test_risk import ORDER, P, snapshot

from grog.v2.lifecycle import Action, Lifecycle
from grog.v2.risk import Gate


def opened(path, order=ORDER, qty=2):
    life = start(path, order=order, s=snapshot(order))
    life.apply(report(life, 1, Action.ACK))
    life.quote(MANIFEST, quote(1, 1002, qty=qty))
    return life


def marks(life):
    with sqlite3.connect(life.gate.path) as db:
        return [json.loads(row[0]) for row in db.execute(
            "SELECT reason FROM audit WHERE reason LIKE '%mark-v1%' ORDER BY seq"
        )]


@pytest.mark.parametrize("short", [False, True])
def test_bid_ask_and_duplicate_restart(tmp_path, short):
    order = replace(ORDER, side="SELL", adverse_entry=10099, stop=10200) if short else ORDER
    life = opened(tmp_path, order)
    assert marks(life)[-1][8:] == ["9999580", 10000000, []]
    q = quote(2, 1003, 9797, 9799) if short else quote(2, 1003, 10400, 10402)
    life.quote(MANIFEST, q)
    reopened = Lifecycle(Gate(life.gate.path, P), life.token)
    reopened.quote(MANIFEST, q)
    assert len(marks(life)) == 3
    assert marks(life)[-1][8:] == ["10005600", 10005600, []]


def test_intracycle_drawdown_persists_and_stop_survives(tmp_path):
    life = opened(tmp_path)
    life.quote(MANIFEST, quote(2, 1003, 40100, 40101))
    assert life.quote(MANIFEST, quote(3, 1004, qty=0)).position == 2
    assert marks(life)[-1][8:] == ["9999580", 10599600, ["hard"]]
    assert life.gate.status().halted
    assert life.quote(MANIFEST, quote(4, 1005, 9999, 10000, 2)).position == 0
    assert life.gate.status().halted


def test_gap_without_depth_then_partial_stop(tmp_path):
    life = opened(tmp_path)
    q = quote(2, 1003, 100, 101, None)
    assert life.quote(MANIFEST, q).triggered
    assert marks(life)[-1][-1] == ["daily", "weekly"]
    assert life.gate.status().halted
    assert life.quote(MANIFEST, quote(3, 1004, 100, 101)).position == 1
    assert marks(life)[-1][8] == "9799400"


def test_new_peak_vetoes_remainder_before_realized_drawdown(tmp_path):
    life = opened(tmp_path, qty=1)
    v = life.quote(MANIFEST, quote(2, 1003, 70100, 70101))
    assert marks(life)[-1][-1] == ["stressed-floor"]
    assert v.pending == 1 and v.phase == "CANCEL_PENDING" and v.reduce_at == 1003
    assert life.gate.status().halted
    assert life.quote(MANIFEST, quote(3, 1004, qty=2)).filled == 1
