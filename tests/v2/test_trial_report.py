import json
from dataclasses import replace
from fractions import Fraction

import pytest
from test_research_input import H, source_for
from test_trial_study import roster

from grog.v2.evaluation import RoundTrip
from grog.v2.research import Window
from grog.v2.strategy import Rule, SessionWindow, Strategy
from grog.v2.trial_report import _estimates, _financials, _money, _sessions, _trips, study_report
from grog.v2.trial_study import run_study


def test_two_fold_financial_report(tmp_path):
    registry, tip, execute, options = roster(tmp_path, folds=2)
    calendar = tuple(SessionWindow(start, start + 101 * H, start + 100 * H + 10)
                     for start in range(0, 408 * H, 102 * H))
    source = source_for(b"", calendar, fees="aggregate-half-up-v1", tax="zero-v1",
                        settlement="variation-v1", margin="fixed-v1")
    args = dict(artifacts=options["artifacts"], source=source, calendar=calendar)
    with pytest.raises(ValueError, match="unfinished"):
        study_report(registry, tip, **args)
    tip, inventory = run_study(registry, tip, execute, **options)
    assert inventory.complete == 8
    report = study_report(registry, tip, **args)
    assert not report["qualified"] and report["verdict"] == "INSUFFICIENT"
    assert len(report["cells"]) == 8 and len(report["forward"]) == 2
    for series in report["forward"]:
        assert series["complete"] and not series["missing_folds"]
        assert not series["continuity_verified"] and series["intervals"] is None
        assert len(series["fold_estimates"]) == 2
        for fold in series["fold_estimates"]:
            assert [i["block"] for i in fold["intervals"]] == [5, 10, 20]
            assert all(i["lower"] is None and i["undefined"] == 10000 for i in fold["intervals"])
    for row in report["cells"]:
        missed = row["missed_execution"]
        assert missed["missed_steps"] == 0 and missed["opportunity_net"] == "0"
        assert missed["opportunity_in_cash"] is False
        if row["strategy"] == Strategy(Rule.FLAT).key:
            assert "economics" not in row and row["sessions"][0]["trips"] == 0
            assert missed["submitted"] == 0
        else:
            assert row["sessions"][0]["net"] == row["economics"]["net"] == "-39/5"
            assert row["holding_ms"] == [9]
            assert missed["submitted"] == missed["full"] == 1
            assert missed["filled_steps"] == missed["requested_steps"]
    cells = [json.loads(line) for line in options["inventory"].read_text().splitlines()[1:]]
    stored = {attempt["key"]: attempt["result"]["missed_execution"]
              for cell in cells for attempt in cell["attempts"]}
    assert stored == {row["attempt"]: row["missed_execution"] for row in report["cells"]}
    changed = replace(calendar[0], flatten_at=calendar[0].flatten_at - 1)
    with pytest.raises(ValueError, match="calendar mismatch"):
        study_report(registry, tip, **(args | {"calendar": (changed, *calendar[1:])}))
    row = next(c for c in report["cells"] if c["primary"])
    body = json.loads((options["artifacts"] / row["artifact"]).read_bytes())
    window = Window(row["start"], row["end"])
    trips = _trips(body, window)
    body["execution"]["full"] = 0
    with pytest.raises(ValueError, match="execution counts"):
        _financials(body, trips)
    body["economics"]["fees"] = "0"
    with pytest.raises(ValueError, match="economics mismatch"):
        _financials(body, trips)
    body["trips"][0]["exit_ms"] = window.end
    with pytest.raises(ValueError, match="partition boundary"):
        _trips(body, window)


def test_idle_sessions_and_gaps():
    calendar = tuple(SessionWindow(i * H, (i + 1) * H, (i + 1) * H - 1)
                     for i in (0, 1, 3, 4, 5))
    window = Window(0, 6 * H)
    trip = RoundTrip(5, 2, 10, 100, 1, H, H + 1)
    sessions = _sessions(window, calendar, (trip,))
    assert [s.net for s in sessions] == [0, 3, 0, 0, 0]
    assert _estimates((sessions,))[0]["lower"] == "3"
    with pytest.raises(ValueError, match="outside session"):
        _sessions(window, calendar, (replace(trip, exit_ms=2 * H),))


def test_exact_report_money():
    assert _money("-1/3") == Fraction(-1, 3)
    for value in ("2/6", "1/0", "1e100", 0.1, True):
        with pytest.raises(ValueError):
            _money(value)


def test_execution_digest_across_isolated_registries(tmp_path):
    from grog.v2.trial_report import _execution_digest

    calendar = tuple(SessionWindow(start, start + 101 * H, start + 100 * H + 10)
                     for start in (0, 102 * H))
    source = source_for(b"", calendar, fees="aggregate-half-up-v1", tax="zero-v1",
                        settlement="variation-v1", margin="fixed-v1")
    reports = []
    for name in ("original", "repeat"):
        registry, before, execute, options = roster(tmp_path / name)
        tip, _ = run_study(registry, before, execute, **options)
        reports.append(study_report(registry, tip, artifacts=options["artifacts"],
                                    source=source, calendar=calendar))
    first, second = reports
    assert first["tip"] != second["tip"]
    assert first["execution_digest"] == second["execution_digest"]
    assert [r["execution_digest"] for r in first["cells"]] == [
        r["execution_digest"] for r in second["cells"]]
    body = {"registry": "a", "claim": "b", "marks": {"tip": "c"}}
    expected = _execution_digest(body, "fixture")
    assert _execution_digest(body | {"claim": "x", "registry": "y"}, "fixture") == expected
    assert _execution_digest(body | {"marks": {"tip": "d"}}, "fixture") != expected
    assert _execution_digest(body, "changed fixture") != expected
