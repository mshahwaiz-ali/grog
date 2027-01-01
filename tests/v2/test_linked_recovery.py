"""Recover an exact committed linked terminal, never an uncertain order."""

from decimal import Decimal
from fractions import Fraction

import pytest
from test_continuous_report import _run, _window
from test_linked_forward import _one_chain, _prepare, _spec
from test_research_input import H

from grog.v2 import trial_run
from grog.v2.continuous_performance import WindowEvidence, continuous_report
from grog.v2.research import Outcome
from grog.v2.risk import Gate


def _recovery_args(args, terminal_tip):
    return {k: args[k] for k in (
        "registry", "attempt", "artifacts", "gate", "source", "sessions"
    )} | {"expected_tip": terminal_tip}


def _interrupt_finish(chain, spec, prepared, monkeypatch):
    quote, args, book, _, _ = prepared
    observed = {}

    def interrupt(_chain, _spec, trial, _book, bound):
        observed.update(terminal_tip=trial["result_tip"], chain_tip=bound)
        raise InterruptedError

    with monkeypatch.context() as patch:
        patch.setattr(trial_run, "_finish_link", interrupt)
        with pytest.raises(InterruptedError):
            trial_run.run_linked_forward(chain, spec, book=book, quote=quote,
                                         now=quote.stamp.received_time_ms, chain_tip=chain.tip(),
                                         **args)
    assert chain.tip() == observed["chain_tip"]
    return observed["chain_tip"], _recovery_args(args, observed["terminal_tip"])


@pytest.mark.parametrize("idle", [False, True])
def test_recover_committed_terminal_then_fill_after_gap_and_roll(tmp_path, monkeypatch, idle):
    first = _prepare(tmp_path, "first", closeout=True, breakout=not idle, origin=3 * H,
                     contract_id="C1", contract_until=104 * H)
    _, args, book, manifest, part = first
    spec = _spec(args, book, manifest, part, window="first")
    start, end = 105 * H, 206 * H
    shape = _prepare(tmp_path, "shape", closeout=True, origin=start,
                     contract_id="C2", contract_until=end)
    chain = _one_chain(tmp_path / "chain.sqlite", spec, _window("first", part, "C1"),
                       extra_windows=(_window("roll", shape[4], "C2"),))
    genesis = chain.tip()
    pinned, options = _interrupt_finish(chain, spec, first, monkeypatch)
    assert pinned != genesis
    recover = trial_run.recover_linked_terminal
    with pytest.raises(ValueError, match="stale chain tip"):
        recover(chain, spec, chain_tip=genesis, **options)
    with pytest.raises(ValueError, match="terminal recovery binding"):
        recover(chain, dict(spec, predecessor="0" * 64), chain_tip=pinned, **options)
    substitute = Gate.create(tmp_path / "substitute.grogrisk", args["gate"].policy)
    with pytest.raises(ValueError, match="original store identity"):
        recover(chain, spec, chain_tip=pinned, **(options | {"gate": substitute}))
    assert chain.tip() == pinned and substitute.status().attempts == 0
    store = args["gate"].path.read_bytes()
    registry = args["registry"].path.read_bytes()
    with monkeypatch.context() as patch:
        def forbidden(*_args, **_kwargs):
            raise AssertionError("recovery must not replay")
        patch.setattr(trial_run, "run_trial", forbidden)
        receipt, link = recover(chain, spec, chain_tip=pinned, **options)
    assert receipt.outcome is Outcome.COMPLETE and chain.tip() == link
    assert args["gate"].path.read_bytes() == store
    assert args["registry"].path.read_bytes() == registry
    assert args["gate"].status().attempts == int(not idle)
    with pytest.raises(ValueError, match="missing binding"):
        recover(chain, spec, chain_tip=link, **options)
    carry = {k: args[k] for k in ("registry", "attempt", "artifacts", "gate")}
    carry.update(receipt=receipt, now=start)
    cash = Decimal("100000") if idle else Decimal("99992.2")
    following = _prepare(tmp_path, "roll", closeout=True, origin=start,
                         contract_id="C2", contract_until=end, initial=cash, carried_from=carry)
    assert following[1]["gate"].carried().rewarm
    original = WindowEvidence(args["registry"], args["attempt"], receipt.tip,
                              args["artifacts"], args["gate"], args["source"], args["sessions"],
                              root=args["root"], max_bytes=args["max_bytes"])
    body, tip, later, _ = _run(chain, following, "roll", predecessor=link,
                               previous=book.contract, previous_evidence=original)
    assert body["outcome"] == "COMPLETE"
    assert Fraction(body["cash"]) == Fraction(cash) - Fraction(39, 5)
    report = continuous_report(chain, expected_tip=tip, strategy=spec["strategy"],
                               scenario="BASE", evidence={"first": original, "roll": later})
    assert report["continuity_verified"] and not report["incident"]
    assert report["unscored_gap_ms"] == H
    assert Fraction(report["performance"]["closing"]) == Fraction(body["cash"])
    assert report["performance"]["drawdown"]["peak"] == "100000"
    assert report["performance"]["risk_ratios"]["sharpe"] is None


def test_linked_recovery_refuses_changed_original_store(tmp_path, monkeypatch):
    first = _prepare(tmp_path, "first", closeout=True, origin=3 * H)
    _, args, book, manifest, part = first
    spec = _spec(args, book, manifest, part)
    chain = _one_chain(tmp_path / "chain.sqlite", spec, _window(
        "forward", part, spec["contract"]))
    pinned, options = _interrupt_finish(chain, spec, first, monkeypatch)
    with args["gate"]._transaction() as db:
        db.execute("UPDATE control SET peak=peak+1")
    with pytest.raises(ValueError, match="performance store mismatch"):
        trial_run.recover_linked_terminal(chain, spec, chain_tip=pinned, **options)
    assert chain.tip() == pinned and args["gate"].status().attempts == 1


def test_interrupted_open_trade_cannot_finish_or_open_next_contract(tmp_path, monkeypatch):
    first = _prepare(tmp_path, "first", origin=3 * H, contract_id="C1", contract_until=104 * H)
    quote, args, book, manifest, part = first
    spec = _spec(args, book, manifest, part, window="first")
    following = _prepare(tmp_path, "roll", origin=105 * H, contract_id="C2",
                         contract_until=206 * H, closeout=True)
    chain = _one_chain(tmp_path / "chain.sqlite", spec, _window("first", part, "C1"),
                       extra_windows=(_window("roll", following[4], "C2"),))
    publish = trial_run._publish

    def interrupt(root, body, **kwargs):
        if root == args["artifacts"]:
            raise InterruptedError
        return publish(root, body, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(trial_run, "_publish", interrupt)
        with pytest.raises(InterruptedError):
            trial_run.run_linked_forward(chain, spec, book=book, quote=quote,
                                         now=quote.stamp.received_time_ms, chain_tip=chain.tip(),
                                         **args)
    pinned = chain.tip()
    receipt = trial_run.recover_trial(
        args["registry"], args["attempt"], expected_tip=args["expected_tip"],
        artifacts=args["artifacts"], gate=args["gate"])
    assert receipt.outcome is Outcome.FAILED
    status = args["gate"].status()
    assert status.halted and status.state == "UNKNOWN" and status.attempts == 1
    assert status.reserved > 0
    with pytest.raises(ValueError, match="complete linked terminal required"):
        trial_run.recover_linked_terminal(chain, spec, chain_tip=pinned,
                                          **_recovery_args(args, receipt.tip))
    q, later, next_book, next_manifest, next_part = following
    next_spec = _spec(later, next_book, next_manifest, next_part, window="roll")
    next_spec["previous"] = book.contract
    with pytest.raises(ValueError, match="open binding"):
        trial_run.run_linked_forward(chain, next_spec, book=next_book, quote=q,
                                     now=q.stamp.received_time_ms, chain_tip=pinned, **later)
    assert chain.tip() == pinned and later["gate"].status().attempts == 0
    assert args["gate"].status() == status
    with pytest.raises(ValueError, match="partial path"):
        chain.performance_curve(spec["strategy"], "BASE")
