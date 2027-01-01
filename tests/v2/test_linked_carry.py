"""A linked gate must carry authenticated prior risk before any dispatch."""

from dataclasses import replace
from decimal import Decimal

import pytest
from test_continuous_report import _run, _window
from test_linked_forward import _one_chain, _prepare, _spec
from test_research_input import H

from grog.v2 import trial_run
from grog.v2.risk import Gate


@pytest.mark.parametrize("restart", [False, True])
def test_linked_roll_requires_original_carry_before_binding(tmp_path, monkeypatch, restart):
    first = _prepare(tmp_path, "first", closeout=True, origin=3 * H,
                     contract_id="C1", contract_until=104 * H)
    _, first_args, prior_book, first_manifest, first_part = first
    first_spec = _spec(first_args, prior_book, first_manifest, first_part, window="first")
    start, end = 105 * H, 206 * H
    shape = _prepare(tmp_path, "shape", closeout=True, origin=start,
                     contract_id="C2", contract_until=end)
    chain = _one_chain(tmp_path / "chain.sqlite", first_spec, _window("first", first_part, "C1"),
                       extra_windows=(_window("roll", shape[4], "C2"),))
    body, parent, original, carry = _run(chain, first, "first")
    assert body["cash"] == "499961/5"
    carry["now"] = start
    following = _prepare(tmp_path, "roll", closeout=True, origin=start, contract_id="C2",
                         contract_until=end, initial=Decimal("99992.2"), carried_from=carry)
    quote, args, book, manifest, part = following
    spec = _spec(args, book, manifest, part, window="roll")
    spec.update(predecessor=parent, previous=prior_book.contract)
    gate = args["gate"]
    actual = gate.carried()
    assert actual.cash < actual.peak
    fresh = Gate.create(tmp_path / "fresh.grogrisk", gate.policy)
    forged = Gate.create(tmp_path / "forged.grogrisk", gate.policy,
                         carried=replace(actual, peak=actual.cash))
    copied = Gate.create(tmp_path / "copied.grogrisk", first_args["gate"].policy)
    original_bytes = first_args["gate"].path.read_bytes()
    options = dict(book=book, quote=quote, now=quote.stamp.received_time_ms)

    def run(**changes):
        return trial_run.run_linked_forward(
            chain, spec, chain_tip=parent, **options, **(args | changes))

    for changes, reason in (
        ({}, "original predecessor evidence required"),
        ({"gate": fresh, "previous_evidence": original}, "missing linked carry"),
        ({"gate": forged, "previous_evidence": original}, "linked carry mismatch"),
        ({"previous_evidence": replace(original, gate=copied)}, "original store identity"),
    ):
        with pytest.raises(ValueError, match=reason):
            run(**changes)
        assert chain.tip() == parent
    for candidate in (gate, fresh, forged, copied):
        assert candidate.status().attempts == 0
    assert not list(args["artifacts"].iterdir())
    assert not list(args["root"].parent.glob(".*.claim"))
    if restart:
        def interrupt(**_kwargs):
            raise InterruptedError
        with monkeypatch.context() as patch:
            patch.setattr(trial_run, "run_trial", interrupt)
            with pytest.raises(InterruptedError):
                run(previous_evidence=original)
        pinned = chain.tip()
        assert pinned != parent and gate.status().attempts == 0
        with pytest.raises(ValueError, match="original predecessor evidence required"):
            trial_run.recover_linked_forward(chain, spec, **options, **args)
        assert chain.tip() == pinned
        receipt, tip = trial_run.recover_linked_forward(
            chain, spec, **options, previous_evidence=original, **args)
    else:
        receipt, tip = run(previous_evidence=original)
    assert receipt.outcome.value == "COMPLETE" and chain.tip() == tip
    assert gate.status().attempts == 1
    assert gate.carried() == actual and first_args["gate"].path.read_bytes() == original_bytes
    curve = chain.performance_curve(spec["strategy"], "BASE")
    assert curve["cash"] == "499922/5" and curve["peak"] == "100000"
