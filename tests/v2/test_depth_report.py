"""Original checked synthetic inputs and original terminal stores only."""

from dataclasses import replace

import pytest
from test_trial_run import args_for

from grog.v2.depth_evidence import depth_report
from grog.v2.trial_run import run_trial


def _report(args, receipt, **overrides):
    options = {key: args[key] for key in ("artifacts", "gate", "root", "max_bytes", "source",
                                         "sessions")}
    options.update(overrides)
    return depth_report(args["registry"], args["attempt"], expected_tip=receipt.tip, **options)


@pytest.mark.parametrize("fault", ["gap", "stale", "liquidity"])
def test_depth_report_joins_actual_open_position_faults(tmp_path, fault):
    args = args_for(tmp_path, time_stop=True, open_fault=fault)
    receipt = run_trial(**args)
    before = args["gate"].path.read_bytes()
    registry_before = args["registry"].path.read_bytes()
    report = _report(args, receipt)
    assert report == _report(args, receipt)
    assert args["gate"].path.read_bytes() == before
    assert args["registry"].path.read_bytes() == registry_before
    assert report["coverage"] == "matched marked observations" and not report["qualified"]
    found = report["observations"]
    cycle, = found["cycles"]
    assert found["input_deliveries"] >= found["stored_receipts"] >= found["marked_receipts"] > 0
    assert found["marked_receipts"] == cycle["marks"]
    assert found["unmarked_receipts"] >= 1  # Entry decision is not a pre-fill mark.
    assert not found["fill_inference"]
    exposure = cycle["open_side"]
    assert exposure["observations"] > 0 and exposure["missing_depth"] == 0
    if fault == "liquidity":
        assert exposure["raw_zero"] > 0 and exposure["min_raw_steps"] == 0
        assert exposure["raw_zero"] == exposure["modeled_zero"]
        assert exposure["modeled_zero_from_positive"] == 0
    else:
        assert exposure["raw_zero"] == 0 and exposure["min_raw_steps"] == 2
        if fault == "gap":
            assert cycle["confirmed_stop_touch"]["observations"] > 0
        else:
            # A rejected stale delivery is not silently admitted as a mark.
            assert found["unrecorded_input_deliveries"] > 0


def test_depth_report_rejects_wrong_partition_and_changed_input(tmp_path):
    args = args_for(tmp_path, closeout=True)
    receipt = run_trial(**args)
    wrong = replace(args["source"], input_sha256=args["registry"].plan.holdout.digest)
    with pytest.raises(ValueError, match="development input binding"):
        _report(args, receipt, source=wrong)
    wrong = replace(args["source"], adapter_version="other")
    with pytest.raises(ValueError, match="development scope"):
        _report(args, receipt, source=wrong)
    with pytest.raises(ValueError, match="invalid development partition file"):
        _report(args, receipt, max_bytes=1)
    path = args["root"] / args["source"].input_sha256
    original = path.read_bytes()
    path.write_bytes(b"x" + original[1:])
    with pytest.raises(ValueError, match="development partition digest mismatch"):
        _report(args, receipt)
    path.write_bytes(original)
    with args["gate"]._transaction() as db:
        db.execute("UPDATE control SET clock=clock+1")
    with pytest.raises(ValueError, match="depth store mismatch"):
        _report(args, receipt)


def test_idle_does_not_imply_observed_exposure_depth(tmp_path):
    args = args_for(tmp_path, breakout=False)
    receipt = run_trial(**args)
    report = _report(args, receipt)
    assert report["coverage"] == "verified idle" and report["observations"] is None
