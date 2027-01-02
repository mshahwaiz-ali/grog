"""M3a: explicit LOCAL_TEST inspection, durable operator veto and flat repair.

No operator action can rearm, resend, fabricate a missing fill, or clear uncertainty.
Status is an observed store snapshot, not a cross-database atomic account proof.
"""

from dataclasses import dataclass
from pathlib import Path

from grog.v2.ledger import read
from grog.v2.lifecycle import Lifecycle
from grog.v2.market_binding import LocalMarketSource, _initial
from grog.v2.market_terminal import publication_state, publish_prepared, read_local_gate
from grog.v2.risk import Gate, _require
from grog.v2.session import lease


@dataclass(frozen=True, slots=True)
class LocalPaperStatus:
    phase: str
    halted: bool
    attempts: int
    reserved: int
    position: int | None
    protected: int | None
    pending: int | None
    cash: str | None
    risk_receipt_sequence: int
    source_receipt_sequence: int
    source_fault: str | None
    source_tip_matches: bool
    ledger_tip: str
    publication: str
    mode: str = "LOCAL_TEST"
    qualified: bool = False


def _gate(source, ledger):
    _require(type(source) is LocalMarketSource, "original local source required")
    ledger = Path(ledger)
    _require(ledger.suffix == ".grogledger", "original local ledger required")
    return Gate(ledger.with_suffix(".grogrisk"), source.economics.policy), ledger


def inspect_local(source, ledger) -> LocalPaperStatus:
    """Read-only; no lease, dispatch, reconciliation, or store initialization.

    When a controller is active, separate source and risk snapshots can differ.
    A visible position is the local OMS projection, not an independent proof.
    """
    gate, ledger = _gate(source, ledger)
    source.journal.verify_model_origin()
    with read_local_gate(gate, source, ledger) as db:
        _, _, seq, chain = _initial(db)
        state = source.journal.verify()
        match = state.fault is None and (state.sequence, state.chain) == (seq, chain)
        halted = bool(db.execute("SELECT halted FROM control").fetchone()[0])
        attempts = db.execute("SELECT count(*) FROM attempts").fetchone()[0]
        token, phase, reserved = db.execute(
            "SELECT token,state,reserved FROM outbox"
        ).fetchone()
        position = protected = pending = cash = None
        if phase != "SEND_PENDING" and db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='reports'"
        ).fetchone() and db.execute(
            "SELECT 1 FROM attempts WHERE token=?", (token,),
        ).fetchone():
            view = Lifecycle(gate, token).inspect(db)
            if not view.unknown and not view.breach and match:
                position, protected, pending = view.position, view.protected, view.pending
                cash = str(view.cash)
            else:
                phase = "UNKNOWN"
        if phase == "SEND_PENDING":
            phase, halted = "UNKNOWN", True
        history = read(ledger, gate.policy.book)
        _require(not history.blocked, "unresolved local ledger")
        result, published, committed = publication_state(db, gate, source, ledger)
        if committed:
            publication = "COMPLETED"
        elif published:
            publication = "LEDGER_PUBLISHED_AUDIT_PENDING"
        elif result is not None:
            publication = "PREPARED"
        elif db.execute(
            "SELECT 1 FROM audit WHERE reason LIKE ?", ('["local-paper-terminal-v%',),
        ).fetchone():
            # Earlier terminal formats lack the independent preparation contract.
            publication = "LEGACY_TERMINAL"
        else:
            publication = "RECONCILIATION_REQUIRED" if halted or not match else "UNPREPARED"
        return LocalPaperStatus(
            phase, halted, attempts, reserved, position, protected, pending, cash,
            seq, state.sequence, state.fault, match, history.tip, publication,
            mode=source.journal.policy.evidence.kind.value,
        )


def operator_halt_local(source, ledger):
    """Persist an independent veto, including while the controller holds the lease.

    The next scheduled controller boundary performs its existing checked closeout.
    This function does not claim cancellation, reduction, or flatness.
    """
    gate, ledger = _gate(source, ledger)
    with read_local_gate(gate, source, ledger) as db:
        clock = db.execute("SELECT clock FROM control").fetchone()[0]
    gate.halt("local operator veto", clock)


def contain_interrupted_local(source, ledger) -> LocalPaperStatus:
    """Require an exclusive lease before halting an abandoned local run.

    Retain original reports, reservations, positions and all custody artifacts.
    Even a known flat projection cannot supply missing independent preparation.
    """
    gate, ledger = _gate(source, ledger)
    with lease(ledger.parent):
        with read_local_gate(gate, source, ledger) as db:
            clock = db.execute("SELECT clock FROM control").fetchone()[0]
            terminal = db.execute(
                "SELECT 1 FROM audit WHERE reason LIKE ?", ('["local-paper-terminal-v%',),
            ).fetchone()
            if terminal:
                _, _, committed = publication_state(db, gate, source, ledger)
                _require(committed, "legacy or invalid terminal cannot be contained here")
        if not terminal:
            gate._contain(clock)
        return inspect_local(source, ledger)


def recover_local_publication(source, ledger):
    """Resume only a prepared flat ledger publication, never order execution.

    If the terminal was already committed, return its original verified result
    without mutating the account. Otherwise persist halt before attempting repair.
    No prepared independent witness means no publication.
    """
    gate, ledger = _gate(source, ledger)
    with lease(ledger.parent):
        with read_local_gate(gate, source, ledger) as db:
            clock = db.execute("SELECT clock FROM control").fetchone()[0]
            terminal = db.execute(
                "SELECT 1 FROM audit WHERE reason LIKE ?", ('["local-paper-terminal-v%',),
            ).fetchone()
            if terminal:
                result, _, committed = publication_state(db, gate, source, ledger)
                _require(committed, "legacy or invalid terminal cannot be recovered here")
                return result
        gate._contain(clock)
        return publish_prepared(gate, source, ledger)
