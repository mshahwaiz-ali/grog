"""M2b1: read-only first-entry preview for an explicitly hypothetical local account.

The public preview never reserves or dispatches. Its private calculation is also
used by the separate explicitly armed local-test controller. Never mint a research
Manifest for these observations.
"""

from dataclasses import asdict, dataclass, replace
from pathlib import Path

from grog.v2.domain import QuoteEvent, StreamRole, _digest, exact_units
from grog.v2.evaluation import Friction
from grog.v2.execution_profile import ExecutionProfile
from grog.v2.ledger import read
from grog.v2.market_decisions import MarketDecisions
from grog.v2.market_ingress import DeliveryMode, EvidenceClass, MarketJournal, MarketReceipt, _sha
from grog.v2.research import Window
from grog.v2.risk import Policy, Request, Reservation, Snapshot, assess, capacity
from grog.v2.strategy import Action, decide


@dataclass(frozen=True, slots=True)
class HypotheticalEconomics:
    """Explicit, versioned local-test assumptions, not verified broker economics."""

    policy: Policy
    friction: Friction
    assumptions_sha256: str

    def __post_init__(self):
        if type(self.policy) is not Policy or type(self.friction) is not Friction:
            raise ValueError("explicit hypothetical economics required")
        _sha(self.assumptions_sha256)
        if self.assumptions_sha256 == "0" * 64:
            raise ValueError("missing economics assumptions")
        if self.friction.residual_ticks > self.policy.gap_ticks:
            raise ValueError("unreserved slippage")

    @property
    def key(self) -> str:
        return _digest([
            "local-paper-economics-v1", self.policy.key,
            asdict(self.friction), self.assumptions_sha256,
        ])


@dataclass(frozen=True, slots=True)
class AdmissionPreview:
    """Exact risk sizing result and source pins, never an approval token."""

    evidence: str
    receipt_sequence: int
    receipt_chain: str
    event_id: str
    ledger_tip: str
    economics: str
    profile: str
    intent: str
    quantity: int
    adverse_entry: int
    stop: int
    expiry_ms: int
    budget: Reservation | None
    reason: str


def checked_current(
    journal: MarketJournal, receipt: MarketReceipt, economics: HypotheticalEconomics,
) -> QuoteEvent:
    """Verify an original fresh receipt against a complete hypothetical contract."""
    if (
        type(journal) is not MarketJournal
        or type(receipt) is not MarketReceipt
        or type(economics) is not HypotheticalEconomics
    ):
        raise ValueError("original local observation required")
    source = journal.policy
    policy = economics.policy
    contract = policy.book.contract
    if (
        source.evidence.kind not in (EvidenceClass.LOCAL_TEST, EvidenceClass.INDICATIVE_MODEL)
        or source.stream.role is StreamRole.REFERENCE
    ):
        raise ValueError("unsupported local paper source")
    if source.evidence.kind is EvidenceClass.INDICATIVE_MODEL and (
        journal.model is None or policy.book.run != journal.model.key
        or economics.assumptions_sha256 != journal.model.economics_sha256
    ):
        raise ValueError("indicative economics binding")
    if source.grid != contract.grid:
        raise ValueError("instrument grid mismatch")
    state, actual = journal.verified_tail()
    if (
        state.fault is not None or actual != receipt
        or (state.sequence, state.chain) != (receipt.sequence, receipt.chain)
        or receipt.mode is not DeliveryMode.CURRENT or receipt.status != "current"
    ):
        raise ValueError("unverified or stale current receipt")
    q = receipt.quote
    _check_contract_quote(journal, economics, q)
    stamp = q.stamp
    index = contract.session_index(stamp.event_time_ms)
    if not journal.fresh(
        max_age_ms=min(policy.max_age, economics.friction.max_age_ms),
        before_ms=contract.sessions[index].end, receipt=receipt,
    ):
        raise ValueError("unverified or stale current receipt")
    return q


def _check_contract_quote(journal, economics, q):
    """Contract checks only, including after simulated friction. Not source proof."""
    source = journal.policy
    policy = economics.policy
    contract = policy.book.contract
    stamp = q.stamp
    now = stamp.received_time_ms
    index = contract.session_index(stamp.event_time_ms)
    if (
        stamp.stream != source.stream or q.grid != contract.grid
        or stamp.source_sequence is None or stamp.source_available_ms is None
        or stamp.clock_conflict or stamp.available_at_ms != now or q.source_flags
        or not 0 <= now - stamp.event_time_ms <= min(
            source.max_age_ms, policy.max_age, economics.friction.max_age_ms,
        )
        or index < 0 or contract.session_index(now) != index
        or stamp.event_time_ms < contract.known_at
        or q.bid_ticks >= q.ask_ticks
    ):
        raise ValueError("unsupported current observation")
    policy.book.price(q.bid_ticks)
    policy.book.price(q.ask_ticks)
    policy.book.rate(now, None)


def preview_first_entry(
    runtime: MarketDecisions, economics: HypotheticalEconomics, ledger: Path,
) -> AdmissionPreview:
    """Read-only counterfactual; never creates an approval or account state."""
    return _prepare_first_entry(runtime, economics, ledger)[0]


def _entry_inputs(runtime, economics):
    """Exact current strategy/contract inputs shared by first entry and rotation."""
    if type(runtime) is not MarketDecisions or type(economics) is not HypotheticalEconomics:
        raise ValueError("local decision and economics required")
    decision = runtime.current_decision()
    if (
        decision is None or decision.frame is None or decision.proposal is None
        or decision.proposal.action is not Action.ENTER or decision.cutoff_ms is None
    ):
        raise ValueError("no current entry proposal")
    q = checked_current(runtime.journal, decision.receipt, economics)
    p, f = economics.policy, economics.friction
    c = p.book.contract
    if tuple((s.start, s.end) for s in runtime.sessions) != tuple(
        (s.start, s.end) for s in c.sessions
    ):
        raise ValueError("session calendar mismatch")
    stamp = q.stamp
    now = stamp.received_time_ms
    frame = decision.frame
    intent = decision.proposal
    if (
        frame.bar.scope != runtime.scope
        or frame.bar.seq != runtime.feature_sequence(stamp.arrival_sequence)
        or frame.bar.available != now or intent.decision_ms != now
        or intent != decide(
            runtime.strategy, frame, occupied=False, short_allowed=runtime.short_allowed,
            entries_allowed=True,
        )
    ):
        raise ValueError("entry proposal binding")
    index = c.session_index(now)
    session = c.sessions[index]
    cutoff = runtime.calendar.state_at(now).entry_deadline
    if cutoff is None or decision.cutoff_ms != min(cutoff, runtime.sessions[index].flatten_at):
        raise ValueError("entry calendar mismatch")
    expiry = min(intent.expires, decision.cutoff_ms, session.end)
    if now + f.latency_ms >= expiry:
        raise ValueError("no eligible execution interval")
    if not q.bid_size_steps or not q.ask_size_steps:
        raise ValueError("unknown or zero displayed depth")
    side = intent.side
    price = f.price(q.bid_ticks, q.ask_ticks, side)
    stop = price - side * intent.distance
    profile = ExecutionProfile(f, Window(session.start, session.end), stamp.arrival_sequence)
    order = Request(
        intent.identity, "OFFLINE", c.account, c.grid.identity.contract_id,
        "BUY" if side == 1 else "SELL", c.min_steps, price, stop, expiry,
    )
    return decision, q, order, profile


def _size_entry(policy, profile, order, snapshot, now):
    """One existing financial authority for both opening and cumulative accounts."""
    stressed = replace(snapshot, liquidity=profile.friction.depth(snapshot.liquidity))
    quantity = capacity(policy, order, stressed, now)
    budget = None
    if quantity:
        order = replace(order, quantity=quantity)
        profile.check_request(policy, order, snapshot, now)
        budget = assess(policy, order, snapshot, now)
    return order, quantity, budget


def _entry_fresh(runtime, economics, decision, order):
    p, f = economics.policy, economics.friction
    now = decision.receipt.quote.stamp.received_time_ms
    expiry = order.expiry
    # Never return an apparently usable preview after a tighter risk/friction
    # age limit, the remaining latency horizon, or a calendar change has passed.
    # Receipt time authenticates the decision; it is not the current clock.
    next_calendar_change = runtime.calendar.next_change(now)
    deadline = expiry - f.latency_ms
    if next_calendar_change is not None:
        deadline = min(deadline, next_calendar_change)
    if (
        runtime.current_decision() != decision
        or not runtime.journal.fresh(
            max_age_ms=min(p.max_age, f.max_age_ms), before_ms=deadline,
            receipt=decision.receipt,
        )
    ):
        raise ValueError("decision expired during preview")


def _prepare_first_entry(runtime, economics, ledger: Path):
    """Internal calculation; actual arm, lease and account controls are separate."""
    decision, q, order, profile = _entry_inputs(runtime, economics)
    p = economics.policy
    stamp = q.stamp
    now = stamp.received_time_ms
    frame = decision.frame
    intent = decision.proposal
    ledger = Path(ledger)
    if ledger.suffix != ".grogledger" or ledger.is_symlink() or not ledger.is_file():
        raise ValueError("original local opening ledger required")
    history = read(ledger, p.book, expected_tip=p.book.scope)
    if history.rows or history.blocked:
        raise ValueError("unreconciled opening ledger")
    equity = exact_units(p.book.initial, p.book.quantum)
    liquidity = q.ask_size_steps if order.side == "BUY" else q.bid_size_steps
    # Counterfactual flags here; the execution controller must revalidate controls.
    snapshot = Snapshot(
        scope=p.book.scope, revision=1, observed=now, quote_observed=stamp.event_time_ms,
        armed=True, reconciled=True, lease=True, protection=True, halted=False,
        occupied=False, equity=equity, daily_base=equity, weekly_base=equity, peak=equity,
        other_risk=0, margin_used=0, available_margin=equity, liquidity=liquidity,
        bid=q.bid_ticks, ask=q.ask_ticks,
    )
    order, quantity, budget = _size_entry(p, profile, order, snapshot, now)
    _entry_fresh(runtime, economics, decision, order)
    price, stop, expiry = order.adverse_entry, order.stop, order.expiry
    evidence = _digest([
        "market-admission-preview-v1", runtime.journal.policy.record(),
        decision.receipt.chain, q.event_id, q.payload_hash, history.tip,
        economics.key, profile.key, runtime.calendar.key, frame.tip,
        intent.identity, quantity, price, stop, expiry, asdict(budget) if budget else None,
    ])
    preview = AdmissionPreview(
        evidence, decision.receipt.sequence, decision.receipt.chain, q.event_id, history.tip,
        economics.key, profile.key, intent.identity, quantity, price, stop, expiry, budget,
        "capacity available (preview only)" if quantity else "insufficient risk capacity",
    )
    return preview, order, snapshot, profile, decision
