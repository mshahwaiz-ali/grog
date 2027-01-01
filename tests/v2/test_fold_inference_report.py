"""Actual linked accounts with preregistered S2 and flat control across two rolls."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest
from test_continuous_report import _run, _window
from test_linked_forward import _prepare, _template
from test_research_input import H

from grog.v2.account_chain import ChainLog
from grog.v2.fold_inference import (
    InferenceDesign,
    ScoredFold,
    configuration_pin,
    multi_fold_report,
)
from grog.v2.research import Registry
from grog.v2.strategy import Rule, Strategy


def _flat(prepared):
    quote, args, book, manifest, part = prepared
    strategy = Strategy(Rule.FLAT)
    plan = replace(args["registry"].plan, trials=(strategy.key,), primary=strategy.key)
    pins = dict(manifest.pins)
    pins["strategy"] = strategy.key
    manifest = replace(manifest, plan=plan.key, pins=tuple(pins.items()))
    registry = Registry.create(args["root"].parent / "flat.grogresearch", plan)
    args.update(registry=registry, attempt=manifest.key,
                expected_tip=registry.begin(manifest, expected_tip=plan.key), strategy=strategy)
    return quote, args, book, manifest, part


def _design_fold(name, prepared):
    _, args, book, manifest, part = prepared
    return ScoredFold(name, part.window.start, part.window.end,
                      book.contract.grid.identity.contract_id, part.digest,
                      configuration_pin(manifest, args["registry"].plan, args["gate"].policy),
                      (part.window.start,))


def test_authenticated_two_fold_report_preserves_losses_and_flat_control(tmp_path):
    first = dict(closeout=True, origin=3 * H, contract_id="C1", contract_until=104 * H)
    second = dict(closeout=True, origin=104 * H, contract_id="C2", contract_until=205 * H)
    initial = _prepare(tmp_path, "primary-first", **first)
    shape = _prepare(tmp_path, "second-shape", **second)
    _, args, book, manifest, part = initial
    primary, control = args["strategy"].key, Strategy(Rule.FLAT).key
    design = InferenceDesign(args["registry"].plan.protocol, primary, (control,),
                             (_design_fold("first", initial), _design_fold("second", shape)))
    windows = (_window("first", part, "C1"), _window("second", shape[4], "C2"))
    template = _template(book.contract.account, primary, manifest.profile, windows)
    base = template["chains"][0]
    template.update(protocol=design.key, chains=(base, dict(base, strategy=control)))
    chain = ChainLog.create(tmp_path / "inference.sqlite", template)
    evidence = {}
    for strategy, prepared in ((primary, initial),
                               (control, _flat(_prepare(tmp_path, "flat-first", **first)))):
        body, tip, original, carry = _run(chain, prepared, "first")
        balance = Fraction(body.get("cash", "100000"))
        following = _prepare(tmp_path, f"{strategy[:8]}-second", **second,
                             initial=Decimal(balance.numerator) / Decimal(balance.denominator),
                             carried_from=carry)
        if strategy == control:
            following = _flat(following)
        _, _, later, _ = _run(chain, following, "second", predecessor=tip,
                              previous=prepared[2].contract,
                              previous_evidence=original)
        evidence[strategy] = {"first": original, "second": later}
    options = dict(expected_tip=chain.tip(), design=design)
    result = multi_fold_report(chain, **options, evidence=evidence)
    main, flat = result["paths"]
    assert result["primary"] == primary and result["verdict"] == "INSUFFICIENT"
    assert not result["qualified"] and result["ranking"] is None
    assert main["path"]["continuity_verified"] and flat["path"]["continuity_verified"]
    metrics = main["inference"]
    assert metrics["trips"] == 2 and metrics["sessions"] == 2
    assert Fraction(metrics["net"]) < 0
    assert metrics["net"] == main["path"]["performance"]["net"]
    assert flat["inference"]["net"] == "0" and flat["inference"]["zero_trip_sessions"] == 2
    assert flat["inference"]["expectancy"] is None
    expected_difference = str(Fraction(metrics["net"]) / 2)
    for comparison in result["comparisons"]:
        assert all(i["mean_difference"] == expected_difference and i["reason"] == "short fold"
                   and i["lower"] is None for i in comparison["intervals"])
    missing = multi_fold_report(chain, **options, evidence={primary: evidence[primary]})
    assert missing["paths"][1]["inference"] is None
    assert missing["comparisons"][1]["intervals"] is None
    assert missing["comparisons"][0]["intervals"] is not None
    with pytest.raises(ValueError, match="uncommitted inference design"):
        multi_fold_report(chain, expected_tip=chain.tip(), design=replace(design, controls=()),
                          evidence={primary: evidence[primary]})
