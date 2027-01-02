"""Pinned offline series inspection; original account stores are never replayed."""

from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from grog.v2 import paper, paper_series, research
from grog.v2.account_chain import ChainLog
from grog.v2.continuous_performance import continuous_report
from grog.v2.domain import _digest
from grog.v2.paired_operator import _bytes, _control, _directory, _halt_present
from grog.v2.recovery_pin import _store_digest
from grog.v2.risk import _require
from grog.v2.session import lease
from grog.v2.trial_run import read_receipt


def _safe_store(path):
    """Do not open a missing/aliased store or trigger SQLite crash recovery."""
    _require(path.is_file() and not path.is_symlink() and path.stat().st_nlink == 1,
             "missing or unsafe original store")
    for suffix in ("-journal", "-wal", "-shm"):
        other = path.with_name(path.name + suffix)
        _require(not other.exists() and not other.is_symlink(), "store recovery required")


def _context(path, expected_sha256, chain_tip):
    saved = paper_series._control_plan(path, expected_sha256)
    body, setups = paper_series._configuration()
    _require(_bytes(saved) == _bytes(body), "paper series release or plan drift")
    chain_path = path / "account.grogchain"
    _safe_store(chain_path)
    chain = ChainLog(chain_path)
    _require(_bytes(chain.template()) == _bytes(body["template"]), "series template drift")
    state, trace = chain.verified_trace(chain_tip)
    model = body["template"]["chains"][0]
    key = (model["strategy"], model["scenario"], model["account"])
    return body, setups, chain, key, state, trace


def _admissions(path, body, expected_sha256, trace, row, chain_tip):
    """Check each immutable admission against the preceding independent chain."""
    prior = body["genesis_tip"]
    admitted = []
    for tip, event in trace:
        if event["schema"] == "study-child-v1":
            name = event["window"]
            _require(name not in admitted, "duplicate series admission")
            paper_series._verify_admission(path, expected_sha256, prior, name)
            admitted.append(name)
        prior = tip
    windows = row["windows"]
    _require(admitted == [w["id"] for w in windows[:len(admitted)]],
             "noncontiguous series admission")
    with _control(path) as control:
        present = {p.name for p in control.iterdir() if p.name.startswith("admitted-")}
        emergency = paper_series._emergency_present(control)
        stopped = _halt_present(control) or emergency
    known = {f"admitted-{name}.json" for name in admitted}
    extra = present - known
    unbound = None
    if extra:
        _require(row["open"] is None and not row["halted"] and not row["blocked"]
                 and row["index"] < len(windows), "unexpected series admission")
        unbound = windows[row["index"]]["id"]
        _require(extra == {f"admitted-{unbound}.json"}, "unexpected series admission")
        paper_series._verify_admission(path, expected_sha256, chain_tip, unbound)
    _require(known <= present, "missing series admission")
    for window in windows:
        name = window["id"]
        child = path / name
        if name in admitted:
            _directory(child)
        elif name != unbound:
            _require(not child.exists() and not child.is_symlink(), "unadmitted child exists")
    return stopped, emergency, admitted, unbound


def _verify_incident_store(item, slot):
    # Revalidate the exact risk snapshot recorded when the incident was linked.
    # This is not proof of a flat position or definitive execution outcome.
    with item.gate._transaction() as db:
        found = _store_digest(db, _digest(["study-incident-store-v1", item.gate.policy.key]))
    _require(found == slot["risk_at_record"]["store"], "incident store mismatch")


def _inspect(path, *, expected_sha256, chain_tip, receipt_tips, context):
    body, setups, chain, key, state, trace = context
    row = state["chains"][key]
    slots = {s["window"]: s for s in row["slots"] if s["status"] in ("finished", "incident")}
    _require(type(receipt_tips) is dict and set(receipt_tips) == set(slots),
             "exact linked receipt tips required")
    for pin in receipt_tips.values():
        research._pin(pin)
    stopped, emergency, admitted, unbound = _admissions(
        path, body, expected_sha256, trace, row, chain_tip)
    evidence = {}
    cash = state["genesis"]
    for window, setup in zip(row["windows"], setups, strict=True):
        name = window["id"]
        if name not in slots:
            continue
        slot = slots[name]
        cell = path / name
        _directory(cell)
        registry, risk, _ = paper._paths(cell)
        _safe_store(registry)
        _safe_store(risk)
        item, _ = paper_series._original_item(cell, setup, cash, receipt_tips[name])
        receipt = read_receipt(item.registry, item.attempt, expected_tip=item.expected_tip,
                               artifacts=item.artifacts)
        data = setup[1]
        root = cell / "development"
        _directory(root)
        # Completed observations are decoded independently by eligibility reporting.
        # A failed terminal still requires the original content-addressed input bytes.
        if receipt.outcome == research.Outcome.COMPLETE:
            item = replace(item, root=root, max_bytes=len(data))
        else:
            with TemporaryDirectory() as temp:
                research.copy_verified(root, item.source.input_sha256, len(data),
                                       Path(temp) / "verified")
        if slot["status"] == "incident":
            _verify_incident_store(item, slot)
        else:
            cash = Fraction(slot["cash"])
        evidence[name] = item
    report = continuous_report(chain, expected_tip=chain_tip, strategy=key[0],
                               scenario=key[1], evidence=evidence)
    finished = sum(s["status"] == "finished" for s in slots.values())
    _require(report["linked_windows"] == finished, "missing financial terminal evidence")
    incidents = [w for w in report["windows"] if w["status"] == "recorded unresolved incident"]
    _require(all(w["original_receipt_verified"] for w in incidents)
             and len(incidents) == sum(s["status"] == "incident" for s in slots.values()),
             "missing incident evidence")
    statement = []
    for window in report["windows"]:
        if window["status"] != "linked flat terminal":
            continue
        performance = window["report"]["performance"]
        sessions = performance["sessions"]
        _require(type(sessions) is list and len(sessions) == 1, "paper statement session")
        period = sessions[0]
        statement.append(dict(window=window["window"], reason=window["report"]["reason"],
                              **{k: period[k] for k in (
                                  "opening", "closing", "gross", "fees", "net", "trips",
                                  "submitted", "unfilled")}))
    performance = report["performance"]
    if performance is not None:
        _require(sum((Fraction(s["net"]) for s in statement), Fraction(0))
                 == Fraction(performance["net"])
                 and Fraction(performance["closing"]) == cash, "series statement mismatch")
    open_window = row["open"]["window"] if row["open"] is not None else None
    if open_window is not None or unbound is not None:
        state_name = "RECOVERY_REQUIRED"
    elif report["incident"]:
        state_name = "INCIDENT_RETAINED"
    elif report["continuity_verified"]:
        state_name = "VERIFIED_COMPLETE"
    elif stopped:
        state_name = "STOPPED_AT_BOUNDARY"
    else:
        state_name = "INCOMPLETE"
    chain.verified_trace(chain_tip)
    return dict(schema="local-paper-inspection-v1", mode="OFFLINE", qualified=False,
                external_entry_enabled=False, state=state_name, plan_sha256=expected_sha256,
                chain_tip=chain_tip, receipt_tips=receipt_tips.copy(),
                halt_requested=stopped, emergency_requested=emergency,
                admitted_windows=admitted, unbound_admission=unbound,
                open_bound_window=open_window, exposure_verified=False,
                reconciliation_required=state_name in ("RECOVERY_REQUIRED", "INCIDENT_RETAINED",
                                                       "INCOMPLETE"),
                verified_receipts=len(evidence), incident_stores_verified=len(incidents),
                statement=statement, report=report)


def inspect_series(path, *, expected_sha256, chain_tip, receipt_tips):
    """Reconstruct a stopped run from independent pins; no order replay or store writes."""
    _directory(path)
    with lease(path):
        context = _context(path, expected_sha256, chain_tip)
        return _inspect(path, expected_sha256=expected_sha256, chain_tip=chain_tip,
                        receipt_tips=receipt_tips, context=context)


def reconcile_checkpoint(path, *, expected_sha256, prior_tip, chain_tip, receipt_tips,
                         terminal_tip):
    """Verify exactly one already-linked result beyond a retained checkpoint."""
    _directory(path)
    with lease(path):
        context = _context(path, expected_sha256, chain_tip)
        body, _, _, key, state, trace = context
        _require(len(trace) >= 2, "missing checkpoint link")
        before = trace[-3][0] if len(trace) > 2 else body["genesis_tip"]
        binding, terminal = trace[-2][1], trace[-1][1]
        name = binding["window"]
        _require(before == prior_tip and binding["schema"] == "study-child-v1"
                 and terminal["schema"] in ("study-terminal-v1", "study-incident-v1")
                 and binding["chain"] == terminal["chain"] == list(key)
                 and name == terminal["window"] and state["chains"][key]["open"] is None,
                 "checkpoint link provenance")
        _require(type(receipt_tips) is dict and name not in receipt_tips,
                 "checkpoint receipt prefix")
        research._pin(terminal_tip)
        pins = receipt_tips | {name: terminal_tip}
        result = _inspect(path, expected_sha256=expected_sha256, chain_tip=chain_tip,
                          receipt_tips=pins, context=context)
        return dict(result, reconciled_window=name, prior_tip=prior_tip)
