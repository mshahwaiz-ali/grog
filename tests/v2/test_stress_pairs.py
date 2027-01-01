"""Synthetic stress design and signed comparison arithmetic, not a qualification test."""

from dataclasses import asdict, replace
from types import SimpleNamespace as NS

import pytest

from grog.v2.evaluation import Friction, Stress
from grog.v2.stress_pairs import (
    StressDesign,
    _hash,
    _paired_result,
    _path,
    _same_controls,
    shock_dimensions,
)

BASE = Friction(Stress.BASE, 2, 10, 1, 1, 1)


@pytest.mark.parametrize("changes, axes", [
    (dict(case=Stress.ADVERSE), ("spread",)),
    (dict(latency_ms=5), ("latency",)),
    (dict(max_age_ms=5), ("quote-age",)),
    (dict(residual_ticks=2), ("residual",)),
    (dict(depth_num=0), ("depth",)),
    (dict(case=Stress.SEVERE, latency_ms=8, max_age_ms=3, residual_ticks=4, depth_den=2),
     ("spread", "latency", "quote-age", "residual", "depth")),
])
def test_frozen_shock_axes(changes, axes):
    stressed = replace(BASE, **changes)
    design = StressDesign("a" * 64, "b" * 64, "c" * 64, BASE, stressed)
    assert design.dimensions == axes
    assert replace(design).key == design.key
    design.check_plan(NS(protocol=design.key, profiles=("b" * 64, "c" * 64)))
    with pytest.raises(ValueError, match="uncommitted"):
        design.check_plan(NS(protocol="a" * 64, profiles=("b" * 64, "c" * 64)))
    with pytest.raises(ValueError, match="uncommitted"):
        design.check_plan(NS(protocol=design.key, profiles=("b" * 64, "c" * 64, "d" * 64)))


@pytest.mark.parametrize("changes", [dict(), dict(latency_ms=1), dict(max_age_ms=11),
                                     dict(residual_ticks=0, latency_ms=5),
                                     dict(depth_num=2, depth_den=2)])
def test_reject_unchanged_or_favorably_confounded_shock(changes):
    with pytest.raises(ValueError):
        shock_dimensions(BASE, replace(BASE, **changes))


def _body(net, outcome="COMPLETE", submitted=1, filled=2, missed=0):
    result = dict(outcome=outcome)
    if net is not None:
        result.update(economics=dict(net=net), missed_execution=dict(
            submitted=submitted, filled_steps=filled, missed_steps=missed))
    return result


@pytest.mark.parametrize("net", ["49/5", "-39/5", "0"])
def test_signed_counterfactual_path_not_cash_or_opportunity(net):
    base = _path(_body(net), "reconciled")
    shocked = _path(_body("0", filled=0, missed=2), "reconciled")
    result = _paired_result(base, shocked)
    assert result["reference_minus_stressed"] == net
    assert result["equal_observed_net"] == (net == "0")
    assert result["stressed"]["missed_steps"] == 2
    assert result["opportunity_net"] is None and not result["opportunity_in_cash"]
    assert not result["qualified"]


@pytest.mark.parametrize("kind,net", [("expected_veto", None), ("unresolved_exposure", None),
                                      ("protective_halt", "-12"), ("capacity_stop", None)])
def test_failure_remains_visible_and_unpaired(kind, net):
    base = _path(_body("1"), "reconciled")
    failed = _path(_body(net, outcome="FAILED") | {"position": 0}, kind)
    result = _paired_result(base, failed)
    assert result["stressed"]["net"] == net
    assert result["reference_minus_stressed"] is None
    assert result["status"] == "insufficient evidence"


def test_idle_is_not_a_missing_observation():
    idle = _path(dict(outcome="COMPLETE", missed_execution=dict(
        submitted=0, filled_steps=0, missed_steps=0)), "no_signal")
    assert idle["net"] == "0" and idle["submitted"] == 0
    assert _paired_result(idle, idle)["reference_minus_stressed"] == "0"
    with pytest.raises(ValueError, match="missing complete"):
        _path(dict(outcome="COMPLETE"), "reconciled")


def test_rounding_coincidence_does_not_imply_identical_paths():
    adverse = replace(BASE, case=Stress.ADVERSE)
    severe = replace(BASE, case=Stress.SEVERE)
    assert adverse.spread(100, 101) == severe.spread(100, 101)
    assert adverse.spread(100, 104) != severe.spread(100, 104)
    assert asdict(adverse) != asdict(severe)


def test_failed_nonflat_and_multicycle_are_not_comparable():
    failed = _path(_body("-12", outcome="FAILED") | {"position": 1}, "protective_halt")
    assert failed["net"] is None
    multiple = _path(_body("4", submitted=2), "reconciled")
    result = _paired_result(multiple, _path(_body("3"), "reconciled"))
    assert result["reason"] == "multi-cycle path" and result["reference_minus_stressed"] is None


def _controls():
    design = StressDesign("a" * 64, "b" * 64, "c" * 64, BASE, replace(BASE, latency_ms=5))
    fields = dict(plan="p", phase="TRAIN", fold=0, input_digest="d", code_tree="e", seed=4201,
                  evidence="SYNTHETIC", parent=None)
    left = NS(**fields, profile=design.reference_profile,
              pins=(("policy", "p"), ("simulator", "x"), ("strategy", "s")))
    right = NS(**fields, profile=design.stressed_profile,
               pins=(("policy", "p"), ("simulator", "y"), ("strategy", "s")))
    common = dict(schema="checked-h1-result-v1", short_allowed=False, window={"start": 0},
                  opening_carry=_hash(["trial-carry-v1", None]), cost_schema="cost-attribution-v4",
                  mark_schema="mark-v2")
    first = common | {"friction": asdict(design.reference)}
    second = common | {"friction": asdict(design.stressed)}
    a = dict(schema="trial-claim-v2", fixtures="z", gate=[1, 1])
    b = dict(schema="trial-claim-v2", fixtures="z", gate=[1, 2])
    return left, right, first, second, a, b, design


def test_same_registered_controls():
    _same_controls(*_controls())


@pytest.mark.parametrize("index,key,value", [
    (1, "seed", 9), (1, "input_digest", "wrong"), (1, "parent", "retry"),
    (1, "pins", (("policy", "q"), ("simulator", "y"), ("strategy", "s"))),
    (3, "short_allowed", True), (3, "opening_carry", "carried"),
    (3, "friction", asdict(BASE)), (3, "cost_schema", "cost-attribution-v3"),
    (5, "schema", "trial-claim-v1"), (5, "fixtures", "different"), (5, "gate", [1, 1]),
])
def test_reject_confounded_controls(index, key, value):
    values = list(_controls())
    if index == 1:
        setattr(values[index], key, value)
    else:
        values[index] = values[index] | {key: value}
    with pytest.raises(ValueError, match="stress"):
        _same_controls(*values)
