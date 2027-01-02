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
from grog.v2.paired_operator import (
    _bytes,
    _control,
    _directory,
    _halt_present,
    _read_record,
    _sync_directory,
    _write_record,
)
from grog.v2.risk import Gate, _require
from grog.v2.session import lease, release_identity
from grog.v2.strategy import HOUR, SessionWindow
from grog.v2.trial_run import (
    authenticate_opening,
    read_receipt,
    record_linked_incident,
    recover_linked_terminal,
    recover_trial,
    run_linked_forward,
)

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


def _control_plan(path, expected_sha256):
    _directory(path)
    body, _ = _read_record(path / "plan.json", expected_sha256, 65536)
    _require(body.get("schema") == SCHEMA and body.get("mode") == "OFFLINE"
             and body.get("qualified") is False
             and body.get("external_entry_enabled") is False, "offline series plan")
    return body


def halt(path, *, expected_sha256):
    """Latch a stop for subsequent window admissions; never change a child store."""
    _control_plan(path, expected_sha256)
    body = dict(schema="local-paper-halt-v1", plan_sha256=expected_sha256,
                reason="operator halt")
    with _control(path) as control:
        marker = control / "halt.json"
        if _halt_present(control):
            _read_record(marker, paper._pin(body), 4096)
        else:
            _write_record(marker, _bytes(body))
    return dict(schema=SCHEMA, mode="OFFLINE", qualified=False,
                external_entry_enabled=False, halt_requested=True,
                scope="subsequent window admissions", exposure_verified=False)


def _emergency_present(control):
    marker = control / "emergency.json"
    return marker.exists() or marker.is_symlink()


def _emergency_poll(path):
    with _control(path) as control:
        # A torn or malformed marker is a veto, never a reason to keep trading.
        return _emergency_present(control)


def emergency_halt(path, *, expected_sha256):
    """Durably veto entries at verified receipt boundaries; never claim a fill."""
    _control_plan(path, expected_sha256)
    body = dict(schema="local-paper-emergency-v1", plan_sha256=expected_sha256,
                reason="operator emergency halt")
    with _control(path) as control:
        marker = control / "emergency.json"
        if _emergency_present(control):
            _read_record(marker, paper._pin(body), 4096)
        else:
            _write_record(marker, _bytes(body))
    return dict(schema=SCHEMA, mode="OFFLINE", qualified=False,
                external_entry_enabled=False, halt_requested=True, emergency_requested=True,
                scope="verified receipt boundaries and subsequent admissions",
                exposure_verified=False)


def status(path, *, expected_sha256):
    """Observe only writer/admission metadata; never infer current exposure."""
    body = _control_plan(path, expected_sha256)
    try:
        with lease(path):
            active = False
    except BlockingIOError:
        active = True
    with _control(path) as control:
        emergency = _emergency_present(control)
        stopped = _halt_present(control) or emergency
        admitted = sum((control / f'admitted-{w["window"]}.json').exists()
                       for w in body["roster"])
    return dict(schema=SCHEMA, mode="OFFLINE", qualified=False,
                external_entry_enabled=False, writer_active=active, halt_requested=stopped,
                emergency_requested=emergency,
                observed_admissions=admitted, planned_windows=len(body["roster"]),
                integrity_verified=False, exposure_verified=False)


def _admission(expected_sha256, prior_tip, name):
    return dict(schema="local-paper-admission-v1", plan_sha256=expected_sha256,
                prior_tip=prior_tip, window=name)


def _admit(path, expected_sha256, tip, name):
    # Serialize the stop/admission boundary, not the active protective reconciliation.
    with _control(path) as control:
        if _halt_present(control) or _emergency_present(control):
            return False
        body = _admission(expected_sha256, tip, name)
        _write_record(control / f"admitted-{name}.json", _bytes(body))
        return True


def _verify_admission(path, expected_sha256, tip, name):
    body = _admission(expected_sha256, tip, name)
    with _control(path) as control:
        _read_record(control / f"admitted-{name}.json", paper._pin(body), 4096)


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
        (path / "control").mkdir(mode=0o700)
        _sync_directory(path)
        announce(dict(event="series-start", plan_sha256=expected_sha256, chain_tip=tip))
        model = body["template"]["chains"][0]
        key = (model["strategy"], model["scenario"], model["account"])
        evidence, receipts = {}, []
        previous = predecessor = None
        stopped = False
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
            if not _admit(path, expected_sha256, tip, window["id"]):
                stopped = True
                break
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
                ledger=ledger, _operator_stop=lambda: _emergency_poll(path))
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
        state = "COMPLETE" if complete else "STOPPED_AT_BOUNDARY" if stopped else "BLOCKED"
        with _control(path) as control:
            emergency_requested = _emergency_present(control)
            halt_requested = _halt_present(control) or emergency_requested
        return dict(schema=SCHEMA, mode="OFFLINE", qualified=False,
                    external_entry_enabled=False, chain_tip=tip, state=state,
                    halt_requested=halt_requested, emergency_requested=emergency_requested,
                    receipts=receipts, report=report)


def _original_item(path, setup, cash, registry_tip):
    _, _, source, sessions, policy, _, _, plan, manifest = _resolve(setup, cash)
    _directory(path)
    registry_path, gate_path, artifacts = paper._paths(path)
    _directory(artifacts)
    _require(gate_path.is_file() and not gate_path.is_symlink(), "original risk store")
    registry = research.Registry(registry_path, plan)
    view = registry.view(registry_tip)
    _require(len(view.attempts) == 1 and view.attempts[0].manifest == manifest,
             "original series attempt")
    return WindowEvidence(registry, manifest.key, registry_tip, artifacts,
                          Gate(gate_path, policy), source, sessions), manifest


def _recovery_context(path, *, expected_sha256, prior_tip, chain_tip, receipt_tips,
                      registry_tip):
    """Reconstruct only the original verified prefix and its one open binding."""
    saved = _control_plan(path, expected_sha256)
    body, setups = _configuration()
    _require(_bytes(saved) == _bytes(body), "paper series release or plan drift")
    chain_path = path / "account.grogchain"
    _require(chain_path.is_file() and not chain_path.is_symlink(), "original chain store")
    chain = ChainLog(chain_path)
    _require(_bytes(chain.template()) == _bytes(body["template"]), "series template drift")
    state, trace = chain.verified_trace(chain_tip)
    model = body["template"]["chains"][0]
    key = (model["strategy"], model["scenario"], model["account"])
    row = state["chains"][key]
    binding = row["open"]
    _require(binding is not None and trace and trace[-1] == (chain_tip, binding)
             and not row["halted"] and not row["blocked"], "missing current recovery binding")
    before = trace[-2][0] if len(trace) > 1 else body["genesis_tip"]
    _require(before == prior_tip, "recovery predecessor checkpoint")
    index = row["index"]
    windows = model["windows"]
    prefix = windows[:index]
    _require(type(receipt_tips) is dict and set(receipt_tips) == {w["id"] for w in prefix}
             and len(row["slots"]) == index, "exact receipt prefix required")
    # Latch the stop before any recovery mutation. Never clear it.
    halt(path, expected_sha256=expected_sha256)
    evidence = {}
    cash, predecessor = state["genesis"], body["genesis_tip"]
    for i, (window, slot) in enumerate(zip(prefix, row["slots"], strict=True)):
        name = window["id"]
        _require(slot["window"] == name and slot["status"] == "finished"
                 and not slot["halted"], "unverified recovery prefix")
        _verify_admission(path, expected_sha256, predecessor, name)
        item, _ = _original_item(path / name, setups[i], cash, receipt_tips[name])
        evidence[name] = item
        cash, predecessor = Fraction(slot["cash"]), slot["tip"]
    report = continuous_report(chain, expected_tip=chain_tip, strategy=key[0],
                               scenario=key[1], evidence=evidence)
    _require(report["linked_windows"] == index and not report["incident"]
             and cash == row["cash"] and predecessor == prior_tip, "recovery prefix mismatch")
    window = windows[index]
    name = window["id"]
    _verify_admission(path, expected_sha256, prior_tip, name)
    item, manifest = _original_item(path / name, setups[index], cash, registry_tip)
    policy = item.gate.policy
    spec = dict(strategy=key[0], scenario=key[1], account=key[2], window=name,
                phase="FORWARD", start=window["start"], end=window["end"],
                contract=window["contract"], book_scope=policy.book.scope,
                policy_key=policy.key, predecessor=row["last_forward"], profile=manifest.profile)
    quote = setups[index][2]
    _require(binding["window"] == name and binding["book_scope"] == policy.book.scope
             and binding["policy_key"] == policy.key
             and binding["predecessor"] == row["last_forward"]
             and binding["opening_quote"] == _digest(["BUY", quote.canonical_record()])
             and binding["observed"] == quote.stamp.received_time_ms, "recovery opening binding")
    previous = evidence[prefix[-1]["id"]] if prefix else None
    carry = None if previous is None else authenticate_opening(
        previous.registry, previous.attempt, expected_tip=previous.expected_tip,
        artifacts=previous.artifacts, prior_gate=previous.gate, book=policy.book,
        now=window["start"])
    _require(item.gate.carried() == carry and (carry is None or not carry.halted),
             "recovery carry mismatch")
    return chain, key, binding, spec, item, evidence


def resolve_claim(path, *, expected_sha256, prior_tip, chain_tip, receipt_tips,
                  registry_tip, claim_sha256):
    """Resolve one original unfinished claim without linking or entering replay."""
    _directory(path)
    with lease(path):
        chain, _, binding, _, item, _ = _recovery_context(
            path, expected_sha256=expected_sha256, prior_tip=prior_tip, chain_tip=chain_tip,
            receipt_tips=receipt_tips, registry_tip=registry_tip)
        _require(claim_sha256 == binding["trial_claim"], "recovery claim pin")
        receipt = recover_trial(
            item.registry, item.attempt, expected_tip=registry_tip, artifacts=item.artifacts,
            gate=item.gate, expected_claim=claim_sha256)
        chain.verified_trace(chain_tip)
        return dict(schema=SCHEMA, mode="OFFLINE", qualified=False,
                    external_entry_enabled=False, state="RECEIPT_READY_STOPPED",
                    chain_tip=chain_tip, receipt=asdict(receipt), window=binding["window"])


def recover_link(path, *, expected_sha256, prior_tip, chain_tip, receipt_tips,
                 registry_tip, kind):
    """Link exactly one retained terminal or incident. No subsequent admission."""
    _require(kind in ("terminal", "incident"), "recovery kind")
    _directory(path)
    with lease(path):
        chain, key, _, spec, item, evidence = _recovery_context(
            path, expected_sha256=expected_sha256, prior_tip=prior_tip, chain_tip=chain_tip,
            receipt_tips=receipt_tips, registry_tip=registry_tip)
        options = dict(chain_tip=chain_tip, registry=item.registry, attempt=item.attempt,
                       expected_tip=registry_tip, artifacts=item.artifacts, gate=item.gate)
        if kind == "terminal":
            receipt, after = recover_linked_terminal(
                chain, spec, **options, source=item.source, sessions=item.sessions)
        else:
            receipt = read_receipt(item.registry, item.attempt, expected_tip=registry_tip,
                                   artifacts=item.artifacts)
            after = record_linked_incident(chain, spec, **options)
        name = spec["window"]
        evidence[name] = item
        report = continuous_report(chain, expected_tip=after, strategy=key[0],
                                   scenario=key[1], evidence=evidence)
        return dict(schema=SCHEMA, mode="OFFLINE", qualified=False,
                    external_entry_enabled=False, state="RECOVERED_STOPPED", chain_tip=after,
                    receipt=asdict(receipt), receipt_tips=receipt_tips | {name: registry_tip},
                    report=report)


def _receipt_pins(values):
    result = {}
    for value in values:
        name, separator, pin = value.partition("=")
        _require(separator == "=" and name and name not in result, "receipt pin format")
        research._pin(pin)
        result[name] = pin
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("preflight", "start", "status", "halt", "emergency-halt",
                   "resolve-claim", "recover-link", "inspect", "reconcile-checkpoint"):
        command = sub.add_parser(action, allow_abbrev=False)
        command.add_argument("path", type=Path)
        if action != "preflight":
            command.add_argument("--sha256", required=True)
        if action in ("resolve-claim", "recover-link", "reconcile-checkpoint"):
            command.add_argument("--prior-tip", required=True)
        if action in ("resolve-claim", "recover-link", "inspect", "reconcile-checkpoint"):
            command.add_argument("--chain-tip", required=True)
            command.add_argument("--receipt-tip", action="append", default=[])
        if action in ("resolve-claim", "recover-link"):
            command.add_argument("--registry-tip", required=True)
        if action == "reconcile-checkpoint":
            command.add_argument("--terminal-tip", required=True)
        if action == "resolve-claim":
            command.add_argument("--claim-sha256", required=True)
        if action == "recover-link":
            command.add_argument("--kind", choices=("terminal", "incident"), required=True)
    args = parser.parse_args()
    try:
        if args.action == "preflight":
            result = preflight(args.path)
        elif args.action == "start":
            result = start(args.path, expected_sha256=args.sha256,
                           announce=lambda row: print(canonical_json(row), file=sys.stderr,
                                                      flush=True))
        elif args.action == "status":
            result = status(args.path, expected_sha256=args.sha256)
        elif args.action == "halt":
            result = halt(args.path, expected_sha256=args.sha256)
        elif args.action == "emergency-halt":
            result = emergency_halt(args.path, expected_sha256=args.sha256)
        elif args.action in ("inspect", "reconcile-checkpoint"):
            from grog.v2.paper_report import inspect_series, reconcile_checkpoint

            options = dict(expected_sha256=args.sha256, chain_tip=args.chain_tip,
                           receipt_tips=_receipt_pins(args.receipt_tip))
            if args.action == "inspect":
                result = inspect_series(args.path, **options)
            else:
                result = reconcile_checkpoint(args.path, **options, prior_tip=args.prior_tip,
                                              terminal_tip=args.terminal_tip)
        else:
            options = dict(expected_sha256=args.sha256, prior_tip=args.prior_tip,
                           chain_tip=args.chain_tip, registry_tip=args.registry_tip,
                           receipt_tips=_receipt_pins(args.receipt_tip))
            if args.action == "resolve-claim":
                result = resolve_claim(args.path, **options, claim_sha256=args.claim_sha256)
            else:
                result = recover_link(args.path, **options, kind=args.kind)
    except (ValueError, OSError, sqlite3.Error, TypeError, KeyError, ArithmeticError) as exc:
        print(f"Local paper series blocked: {exc}", file=sys.stderr)
        return 1
    print(canonical_json(result))
    return int(result.get("state") == "BLOCKED")


if __name__ == "__main__":
    raise SystemExit(main())
