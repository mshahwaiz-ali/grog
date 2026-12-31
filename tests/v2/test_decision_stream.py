from dataclasses import replace

import pytest
from test_research_input import Case, full
from test_s1_replay import T10, H, registered, tick

from grog.v2.decision_stream import _steps, open_decisions
from grog.v2.research import Window
from grog.v2.strategy import Rule, SessionWindow, Strategy


def replay(case, rule=Rule.S2):
    return open_decisions(case.registry, case.manifest.key, expected_tip=case.tip,
                          root=case.root, source=case.source, sessions=case.sessions,
                          max_bytes=case.max_bytes, strategy=Strategy(rule))


def test_h1_sequence_and_no_future_frame(tmp_path):
    case = Case(tmp_path, full())
    with replay(case) as stream:
        steps = tuple(stream)
    assert [s.frame.bar.close if s.frame else None for s in steps] == [None, None, 12, 15, 20]
    assert tuple(s.frame for s in steps if s.frame) == tuple(case.read().frames())
    assert all(s.comparator is None and s.before_cutoff for s in steps)
    with replay(case) as stream:
        next(stream)
    assert not tuple(stream)
    with pytest.raises(ValueError, match="registered H1"):
        with replay(case, Rule.EMA):
            pytest.fail()


def test_missing_trigger_or_truncation_rejected(tmp_path):
    case = Case(tmp_path, full())
    epoch = case.read()
    with pytest.raises(ValueError, match="unmatched"):
        tuple(_steps(epoch, full()[3:], False))
    with pytest.raises(ValueError, match="incomplete"):
        tuple(_steps(epoch, full()[:-1], False))


def test_frozen_path_preserves_arrival_holes_and_open_tail(tmp_path):
    q = tick(1, T10)
    duplicate = replace(q, stamp=replace(q.stamp, arrival_sequence=2))
    events = [q, duplicate, tick(3, T10 + H, source_seq=2), tick(4, T10 + 2 * H, source_seq=3)]
    registry, attempt, options = registered(
        tmp_path, events, sessions=(SessionWindow(T10, T10 + 3 * H, T10 + 2 * H),),
        window=Window(T10, T10 + 3 * H))
    with open_decisions(registry, attempt, **options) as stream:
        steps = tuple(stream)
    assert [s.observation.stamp.arrival_sequence for s in steps] == [1, 3, 4]
    assert [s.before_cutoff for s in steps] == [True, True, False]
    assert [s.frame.count for s in steps if s.frame] == [1, 2]
    assert all(s.comparator.observation == s.observation and not s.comparator.ready for s in steps)
