import json
from dataclasses import replace

import pytest
from test_trial_entry import H, setup

from grog.v2.research import Outcome
from grog.v2.trial_run import read_receipt, run_trial


def args_for(tmp_path, **changes):
    _, args = setup(tmp_path, checked=True, **changes)
    del args["checked"]
    folder = tmp_path / "artifacts"
    folder.mkdir()
    return dict(**args, artifacts=folder)


@pytest.mark.parametrize(("changes", "reason", "ok"), [
    ({"closeout": True}, "reconciled synthetic replay", True),
    ({"breakout": False}, "no signal", True),
    ({}, "unresolved exposure", False),
    ({"silence": True}, "halted", False),
    ({"repeated": True}, "replay validation failed", False),
])
def test_terminal_result_and_lost_reply(tmp_path, changes, reason, ok):
    args = args_for(tmp_path, **changes)
    result = run_trial(**args)
    assert result.reason == reason and (result.outcome is Outcome.COMPLETE) == ok
    assert read_receipt(args["registry"], args["attempt"], expected_tip=result.tip,
                        artifacts=args["artifacts"]) == result
    data = json.loads((args["artifacts"] / result.artifact).read_bytes())
    assert data["qualified"] is False
    if not ok:
        assert args["gate"].status().halted and data["halted"]
    if changes.get("closeout"):
        assert data["cash"] == "499961/5" and len(data["trips"]) == 1
    elif not changes:
        assert data["position"] == 2 and args["gate"].status().attempts == 1
    with pytest.raises(ValueError, match="terminal"):
        run_trial(**(args | {"expected_tip": result.tip}))


def test_two_cycles_open_suffix_and_modified_artifact(tmp_path):
    args = args_for(tmp_path, repeated=True)
    account = replace(args["snapshot"], revision=2, bid=120, ask=121,
                      observed=101 * H + 1, quote_observed=101 * H,
                      available_margin=9998980, equity=9998980)
    result = run_trial(**args, accounts=(account,))
    assert result.reason == "unresolved exposure" and args["gate"].status().attempts == 2
    (args["artifacts"] / result.artifact).write_bytes(b"{}")
    with pytest.raises(ValueError, match="artifact mismatch"):
        read_receipt(args["registry"], args["attempt"], expected_tip=result.tip,
                     artifacts=args["artifacts"])
