"""Unknown suffixes cannot contribute financial results or disappear from a roster."""

from decimal import Decimal
from fractions import Fraction

import pytest
from test_continuous_report import _run, _window
from test_linked_forward import _one_chain, _prepare, _spec
from test_research_input import H

from grog.v2 import trial_run
from grog.v2.continuous_performance import continuous_report


def test_unresolved_roll_retains_loss_prefix_and_blocks_every_descendant(tmp_path):
    first = _prepare(tmp_path, "first", closeout=True, origin=3 * H,
                     contract_id="C1", contract_until=104 * H)
    _, args, book, manifest, part = first
    spec = _spec(args, book, manifest, part, window="first")
    start, end = 105 * H, 206 * H
    shape = _prepare(tmp_path, "shape", origin=start, contract_id="C2", contract_until=end)
    rollover = _window("roll", shape[4], "C2")
    chain = _one_chain(tmp_path / "chain.sqlite", spec, _window("first", part, "C1"),
                       extra_windows=(rollover, dict(rollover, id="later", contract="C3",
                                                     start=207 * H, end=308 * H),
                                      dict(rollover, id="last", contract="C4",
                                           start=309 * H, end=410 * H)))
    body, parent, original, carry = _run(chain, first, "first")
    assert Fraction(body["cash"]) == Fraction("99992.2")
    carry["now"] = start
    quote, later, next_book, next_manifest, next_part = _prepare(
        tmp_path, "roll", origin=start, contract_id="C2", contract_until=end,
        initial=Decimal("99992.2"), carried_from=carry)
    next_spec = _spec(later, next_book, next_manifest, next_part, window="roll")
    next_spec.update(predecessor=parent, previous=book.contract)
    with pytest.raises(ValueError, match="unresolved link"):
        trial_run.run_linked_forward(
            chain, next_spec, book=next_book, quote=quote, now=quote.stamp.received_time_ms,
            chain_tip=parent, previous_evidence=original, **later)
    state = chain.verify()["chains"][spec["strategy"], "BASE", spec["account"]]
    assert state["cash"] == Fraction("99992.2") and state["peak"] == Fraction(100000)
    assert state["last_forward"] == parent and state["halted"] and state["blocked"]
    assert [s["status"] for s in state["slots"]] == ["finished", "incident", "blocked", "blocked"]
    assert all("cash" not in s for s in state["slots"][1:])
    report = continuous_report(chain, expected_tip=chain.tip(), strategy=spec["strategy"],
                               scenario="BASE", evidence={"first": original})
    assert report["incident"] and not report["continuity_verified"] and not report["qualified"]
    assert report["linked_windows"] == report["authenticated_windows"] == 1
    assert report["performance"]["scope"] == "authenticated-forward-prefix"
    assert Fraction(report["performance"]["net"]) == -Fraction(39, 5)
    assert Fraction(report["performance"]["closing"]) == Fraction("99992.2")
    assert report["performance"]["risk_ratios"]["sharpe"] is None
    assert [r["status"] for r in report["windows"]] == [
        "linked flat terminal", "recorded unresolved incident", "blocked", "blocked",
    ]
    assert not chain.confirmed_series()
