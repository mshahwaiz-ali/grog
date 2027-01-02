"""Bounded three-window synthetic paper path; no external connection or resume."""

import argparse
import os
import sqlite3
import sys
from dataclasses import asdict, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from grog.domain.ids import canonical_json
from grog.v2 import paper, research
from grog.v2.account_chain import ChainLog, make_template
from grog.v2.continuous_performance import WindowEvidence, continuous_report
from grog.v2.domain import _digest
from grog.v2.ledger import create_empty
from grog.v2.paired_operator import _bytes, _directory, _write_record
from grog.v2.risk import Gate, _require
from grog.v2.session import lease, release_identity
from grog.v2.strategy import HOUR, SessionWindow
from grog.v2.trial_run import authenticate_opening, run_linked_forward

SCHEMA = "local-paper-series-v1"
SCENARIOS = ("breakout", "quiet", "breakout")


def _configuration():
    """Pin the entire fixed roster before results; never predict later opening cash."""
    research.require_study_capacity(len(SCENARIOS))
    sessions = tuple(
        SessionWindow((2 + 102 * i) * HOUR, (103 + 102 * i) * HOUR,
                      (102 + 102 * i) * HOUR + 10)
        for i in range(len(SCENARIOS))
    )
    setups = tuple(paper._configuration(name, series_sessions=sessions, index=i)
                   for i, name in enumerate(SCENARIOS))
    first, _, _, source, _, policy, strategy, friction, plan, manifest = setups[0]
    release = first["release"]
    _require(all(item[0]["release"] == release for item in setups), "series release drift")
    account = source.contract.account
    windows = tuple(
        dict(id=f"epoch-{i + 1:02d}", phase="FORWARD", start=s.start, end=s.end,
             contract=source.contract.grid.identity.contract_id, capacity=dict(paper.CAPACITY))
        for i, s in enumerate(sessions)
    )
    roster = tuple(
        dict(window=w["id"], scenario=name, input_sha256=setup[0]["input_sha256"])
        for w, name, setup in zip(windows, SCENARIOS, setups, strict=True)
    )
    template, genesis_tip = make_template(dict(
        schema="study-template-v1", protocol=plan.protocol,
        source_tree=manifest.code_tree, lock=release["lock"], calendar=plan.calendar,
        seed=manifest.seed, genesis_equity=str(Fraction(policy.book.initial)), account=account,
        evidence="SYNTHETIC", qualified=False,
        predecessor_rule="immediate-prior-forward-v1",
        pins={"data": {"class": "verified-content", "label": "synthetic-fixture",
                       "value": _digest(roster)}},
        chains=(dict(strategy=strategy.key, scenario=friction.case.value, account=account,
                     profile=manifest.profile, windows=windows),),
    ))
    body = dict(schema=SCHEMA, mode="OFFLINE", evidence="SYNTHETIC", qualified=False,
                external_entry_enabled=False, release=release, roster=roster,
                template=template, genesis_tip=genesis_tip)
    return body, setups


def preflight(path):
    body, setups = _configuration()
    _require(not path.exists() and not path.is_symlink(), "new paper series directory required")
    parent = _directory(path.parent)
    _require(os.access(parent, os.W_OK | os.X_OK), "paper parent not writable")
    space = os.statvfs(parent)
    per_window = sum(paper.CAPACITY[k] for k in (
        "archive_bytes", "terminal_bytes", "claim_bytes")) + 8 * 2**20
    size = sum(len(item[1]) for item in setups)
    _require(space.f_bavail * space.f_frsize >= per_window * len(setups) + size
             and space.f_favail >= 32 * len(setups), "storage preflight")
    return dict(body, plan_sha256=paper._pin(body), input_bytes=size,
                quota_verified=False, state="PREFLIGHT_ONLY")


def _resolve(setup, cash):
    """Bind the actual predecessor cash to a fresh policy/manifest, not a cash flow."""
    _, data, quote, source, sessions, policy, strategy, friction, plan, manifest = setup
    initial = Decimal(cash.numerator) / Decimal(cash.denominator)
    _require(Fraction(initial) == cash, "inexact opening cash")
    book = replace(policy.book, initial=initial)
    policy = replace(policy, book=book)
    pins = dict(manifest.pins)
    pins["policy"] = policy.key
    manifest = replace(manifest, pins=tuple((k, pins[k]) for k in research.PIN_NAMES))
    plan = replace(plan, profiles=(manifest.profile,))
    return (data, quote, source, sessions, policy, strategy, friction, plan,
            replace(manifest, plan=plan.key))


def start(path, *, expected_sha256, announce):
    """Create once; authenticate each predecessor before admitting a new window."""
    _require(callable(announce), "independent pin announcer required")
    checked = preflight(path)
    _require(checked["plan_sha256"] == expected_sha256, "paper series plan digest mismatch")
    body, setups = _configuration()
    _require(paper._pin(body) == expected_sha256, "paper series release drift")
    path.mkdir(mode=0o700)
    with lease(path):
        _write_record(path / "plan.json", _bytes(body))
        chain = ChainLog.create(path / "account.grogchain", body["template"])
        tip = body["genesis_tip"]
        chain.verified_trace(tip)
        announce(dict(event="series-start", plan_sha256=expected_sha256, chain_tip=tip))
        model = body["template"]["chains"][0]
        key = (model["strategy"], model["scenario"], model["account"])
        evidence, receipts = {}, []
        previous = predecessor = None
        for setup, window in zip(setups, model["windows"], strict=True):
            _require(release_identity() == body["release"], "paper series release drift")
            state, _ = chain.verified_trace(tip)
            row = state["chains"][key]
            _require(not row["halted"] and not row["blocked"] and row["open"] is None,
                     "paper series halted or unfinished")
            data, quote, source, sessions, policy, strategy, friction, plan, manifest = (
                _resolve(setup, row["cash"]))
            book = policy.book
            carry = None
            if previous is not None:
                carry = authenticate_opening(
                    previous.registry, previous.attempt, expected_tip=previous.expected_tip,
                    artifacts=previous.artifacts, book=book, prior_gate=previous.gate,
                    now=window["start"])
                _require(not carry.halted, "paper series halted predecessor")
            cell = path / window["id"]
            cell.mkdir(mode=0o700)
            root = cell / "development"
            root.mkdir(mode=0o700)
            _write_record(root / source.input_sha256, data)
            registry_path, gate_path, artifacts = paper._paths(cell)
            artifacts.mkdir(mode=0o700)
            registry = research.Registry.create(registry_path, plan)
            registered = registry.begin(manifest, expected_tip=plan.key)
            gate = Gate.create(gate_path, policy, carried=carry)
            ledger = cell / "opening.grogledger"
            create_empty(ledger, book)
            spec = dict(strategy=key[0], scenario=key[1], account=key[2],
                        window=window["id"], phase="FORWARD", start=window["start"],
                        end=window["end"], contract=window["contract"], book_scope=book.scope,
                        policy_key=policy.key, predecessor=predecessor)

            def boundary(event, name=window["id"]):
                announce(dict(event, window=name, plan_sha256=expected_sha256))

            receipt, tip = run_linked_forward(
                chain, spec, book=book, quote=quote, now=quote.stamp.received_time_ms,
                chain_tip=tip, previous_evidence=previous, retain_incident=True,
                on_boundary=boundary, registry=registry, attempt=manifest.key,
                expected_tip=registered, artifacts=artifacts, root=root,
                max_bytes=len(data) + 1, source=source, sessions=sessions,
                strategy=strategy, friction=friction, short_allowed=False, gate=gate,
                ledger=ledger)
            previous = WindowEvidence(registry, manifest.key, receipt.tip, artifacts,
                                      gate, source, sessions)
            evidence[window["id"]] = previous
            receipts.append(dict(window=window["id"], **asdict(receipt)))
            predecessor = tip
            announce(dict(event="linked", window=window["id"], chain_tip=tip,
                          plan_sha256=expected_sha256, receipt=asdict(receipt)))
            if receipt.outcome != research.Outcome.COMPLETE:
                break
        report = continuous_report(chain, expected_tip=tip, strategy=key[0],
                                   scenario=key[1], evidence=evidence)
        complete = (report["continuity_verified"] and not report["incident"]
                    and len(receipts) == len(SCENARIOS))
        return dict(schema=SCHEMA, mode="OFFLINE", qualified=False,
                    external_entry_enabled=False, chain_tip=tip,
                    state="COMPLETE" if complete else "BLOCKED", receipts=receipts,
                    report=report)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("preflight", "start"):
        command = sub.add_parser(action, allow_abbrev=False)
        command.add_argument("path", type=Path)
        if action == "start":
            command.add_argument("--sha256", required=True)
    args = parser.parse_args()
    try:
        if args.action == "preflight":
            result = preflight(args.path)
        else:
            result = start(args.path, expected_sha256=args.sha256,
                           announce=lambda row: print(canonical_json(row), file=sys.stderr,
                                                      flush=True))
    except (ValueError, OSError, sqlite3.Error, TypeError, KeyError, ArithmeticError) as exc:
        print(f"Local paper series blocked: {exc}", file=sys.stderr)
        return 1
    print(canonical_json(result))
    return int(result["state"] == "BLOCKED")


if __name__ == "__main__":
    raise SystemExit(main())
