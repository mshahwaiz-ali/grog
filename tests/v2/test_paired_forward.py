"""Native orchestration: precommit, execute, contain, and resume original receipts."""

from dataclasses import replace

import pytest
from test_linked_forward import _template
from test_linked_scoring import BUDGET, GENESIS, PRIMARY, ROLES, _epoch, _quiet, _registered_pair
from test_s1_replay import T10, H

from grog.v2.paired_forward import PairedForwardEpoch, freeze_paired_forward, run_paired_forward
from grog.v2.research import Partition, Window


def _configuration(tmp, *, incident=False):
    development, work = tmp / "development", tmp / "work"
    development.mkdir()
    work.mkdir()
    epochs = []
    start = T10
    for i in range(3):
        events = _quiet(start)
        if incident and i == 1:
            stamp = replace(events[1].stamp, source_sequence=events[1].stamp.source_sequence + 1)
            events[1] = replace(events[1], stamp=stamp)
        name, _, data, sessions, source, window = native = _epoch(events, f"C{i}")
        design, manifests, policies = _registered_pair(native, dict.fromkeys(ROLES, GENESIS))
        (development / source.input_sha256).write_bytes(data)
        epochs.append(PairedForwardEpoch(name, design, manifests["H1"], policies["H1"],
                                         source, sessions, development, len(data) + 1, BUDGET))
        start = window.end + H
    # All independently registered forward cells use one sealed future partition.
    seal = Partition(Window(start + H, start + 2 * H), "2" * 64)
    epochs = [replace(epoch, design=replace(
        epoch.design, base=replace(epoch.design.base, holdout=seal))) for epoch in epochs]
    first = epochs[0]
    header = _template(first.policy.book.contract.account, PRIMARY.key,
                       first.manifest.profile, ())
    header.pop("chains")
    header.update(seed=first.manifest.seed, lock=dict(first.manifest.pins)["lock"])
    return tuple(epochs), work, header


def test_paired_controller_executes_and_authenticates_three_epochs(tmp_path):
    epochs, work, header = _configuration(tmp_path)
    chain = freeze_paired_forward(work / "chain.sqlite", epochs, header=header)
    genesis = chain.tip()
    tip, evidence, report = run_paired_forward(
        chain, expected_tip=genesis, epochs=epochs, work_root=work)
    assert tip == chain.tip() and tip != genesis
    assert report["continuity_verified"] and report["common_coverage_verified"]
    assert report["observed_h1_minus_s1_net"] == "0"
    assert all(w["status"] == "insufficient warmup" for w in report["windows"])
    assert not report["qualified"]
    assert len(list(work.glob("???-*"))) == 6
    for role in ROLES:
        assert list(evidence[role]) == ["C0", "C1", "C2"]
        for i, item in enumerate(evidence[role].values()):
            assert item.gate.status().attempts == 0
            carry = item.gate.carried()
            assert (carry is None) == (i == 0)
            if carry is not None:
                assert carry.rewarm and carry.cash == 10_000_000
                assert carry.prior_attempt == evidence[role][f"C{i - 1}"].attempt
    # A complete original prefix is inspection-only on resume.
    before = chain.path.read_bytes()
    again, originals, found = run_paired_forward(
        chain, expected_tip=tip, epochs=epochs, work_root=work, evidence=evidence)
    assert again == tip and originals == evidence and found == report
    assert chain.path.read_bytes() == before
    with pytest.raises(ValueError, match="original paired prefix"):
        run_paired_forward(chain, expected_tip=tip, epochs=epochs, work_root=work,
                           evidence={"H1": {}, "S1": evidence["S1"]})


def test_paired_controller_contains_bad_input_and_keeps_suffix(tmp_path):
    epochs, work, header = _configuration(tmp_path, incident=True)
    chain = freeze_paired_forward(work / "chain.sqlite", epochs, header=header)
    tip, evidence, report = run_paired_forward(
        chain, expected_tip=chain.tip(), epochs=epochs, work_root=work)
    assert tip == chain.tip() and report["incident"]
    assert not report["continuity_verified"] and not report["qualified"]
    for role in ROLES:
        assert list(evidence[role]) == ["C0", "C1"]
        first, failed, blocked = report["paths"][role]["windows"]
        assert first["status"] == "linked flat terminal"
        assert failed["status"] == "recorded unresolved incident"
        assert failed["original_receipt_verified"] is True
        assert blocked["status"] == "blocked"
        assert evidence[role]["C1"].gate.status().halted
        assert evidence[role]["C1"].gate.status().attempts == 0
        assert report["paths"][role]["performance"]["closing"] == "100000"
    assert not (work / "002-H1").exists() and not (work / "002-S1").exists()
    assert report["observed_h1_minus_s1_net"] is None


def test_paired_controller_refuses_roster_changes_and_abandoned_cells(tmp_path):
    epochs, work, header = _configuration(tmp_path)
    with pytest.raises(ValueError, match="explicit capacity stop"):
        freeze_paired_forward(work / "too-large.sqlite", epochs * 13, header=header)
    assert not (work / "too-large.sqlite").exists()
    seal = epochs[1].design.base.holdout
    other = replace(epochs[1], design=replace(
        epochs[1].design, base=replace(epochs[1].design.base,
                                      holdout=replace(seal, digest="3" * 64))))
    with pytest.raises(ValueError, match="common holdout seal"):
        freeze_paired_forward(work / "changed-seal.sqlite", (epochs[0], other, epochs[2]),
                              header=header)
    assert not (work / "changed-seal.sqlite").exists()
    chain = freeze_paired_forward(work / "chain.sqlite", epochs, header=header)
    tip = chain.tip()
    revised = (replace(epochs[0], capacity=BUDGET | {"cycles": 3}), *epochs[1:])
    with pytest.raises(ValueError, match="changed frozen paired roster"):
        run_paired_forward(chain, expected_tip=tip, epochs=revised, work_root=work)
    (work / "001-S1").mkdir()
    with pytest.raises(ValueError, match="abandoned paired cell"):
        run_paired_forward(chain, expected_tip=tip, epochs=epochs, work_root=work)
    assert chain.tip() == tip and not (work / "000-H1").exists()
