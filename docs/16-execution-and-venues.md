# Execution architecture and lawful venue qualification

## Pakistan-specific constraint

SBP offshore forex/margin/CFD restrictions and SECP warnings require a lawful, account-specific venue decision before funded use. PMEX is the first candidate to investigate, not a certified broker or confirmed automation interface. Gold futures differ from OTC XAUUSD CFDs. Do not use offshore deposits, intermediaries or workarounds to evade restrictions. Check current law, licensed broker identity and product eligibility with regulator/qualified professional and written venue/broker responses. Technical feasibility never establishes legal permission.

## Venue qualification checklist

Obtain dated primary evidence: regulated legal entity and current license; resident eligibility; exact account type and demo vs live server identifiers; customer agreement, automated trading/EA/API terms and explicit permission; instrument specification, session/holiday/expiry/roll, tick/multiplier/quantity/currency/margin/fees/taxes and liquidity; historical data rights and executable bid/ask/depth coverage; official supported API/protocol and rate limits; authentication, account metadata, orders/deals/positions/history, sequence and timestamps; client correlation/idempotency support; native protective orders, partial fills, stop trigger rules, cancel/replace/OCO, netting/hedging, close semantics and outage behavior; reconciliation/export, emergency broker support and operational costs. Record official links, written answers, exact version, test evidence and unresolved items. No demo orders until required evidence and demo permissions verified; no funded use until independent legal review and separate approval.

Preferred order: qualified Linux-native API; otherwise approved minimal MQL5 bridge using a dedicated MT5 Wine prefix/account if broker confirms EA support; otherwise remain simulator/shadow. MT5 Linux runs under Wine; Python package compatibility and terminal coupling must be tested, not assumed. cTrader/OANDA/IBKR/CME alternatives are technical references only unless separately lawful and suitable. No UI automation or scraping as order transport.

## Durable execution lifecycle

OrderIntent persisted with immutable request, intent/client correlation ID, mode/account/venue/instrument, quantity/price/expiry, protection, risk reservation, source decision, hashes and timestamp before dispatch. One account writer and a single dispatcher. Proposed states:

PERSISTED -> SEND_PENDING -> ACKNOWLEDGED/WORKING -> PARTIALLY_FILLED -> FILLED; definitive REJECTED/CANCELLED/EXPIRED are terminal for remaining quantity. CANCEL_PENDING and REPLACE_PENDING do not imply success. UNKNOWN/RECONCILIATION_REQUIRED is a latched uncertainty overlay whenever external outcome cannot be proven. Fill/deal facts are independently append-only; a late fill can follow cancel request or be reported after cancellation. Preserve cumulative fill and remaining quantity; do not erase fill evidence on terminal order state. Accept broker-defined status only with authoritative observation. Order request success is not fill, and price touch is never a real fill.

Outbox commit and external send cannot be one atomic transaction. Crash after external send but before local acknowledgement must enter unknown recovery; never blindly replay a send. Use broker-supported stable correlation/idempotency only after its semantics are independently verified. Where unavailable, reconcile orders, deals, positions and history with exact unique identity; if ambiguous, stop new risk, alert and require resolution. Never infer unique match from price/time alone. Persist broker identifiers and event dedup keys; sequence gaps/out-of-order events trigger snapshot/history reconciliation with overlap and documented watermark. No cross-account or cross-mode reuse.

## Protection and position management

Use broker-held protective stop/bracket only when tested and supported for actual filled quantity; partial fills must receive protection. Broker confirmation is required for stop create/modify/cancel. If protection fails, halt new risk and follow tested controlled reduction/flatten of verified owned exposure; alert if unsafe or impossible. Respect venue-specific order trigger, reduce-only/netting/hedging/close semantics; do not implement generic opposite-order flatten without verified semantics. Exit actions may run despite entry halt only if risk-reducing and account/position identity known. A stop can gap and execution is uncertain. See 07.

## Reconciliation

On start/reconnect, remain disarmed for entries; identify server/account/mode and capabilities, query authoritative account/orders/positions/recent deals/history, compare ledger/projections/reservations and verify protection. Capture snapshots and watermark, process subsequent events with overlap and dedup, repeat until consistent or declare blocked. External/manual activity in dedicated account is an incident; do not adopt or close unknown positions automatically. Reconcile at configured intervals, after ambiguous results and before rearming. Broker statement independently confirms trade quantities, prices, currency, fees and balances; unexplained difference blocks promotion.

## Adapter acceptance

Offline contract tests and fake adapter first. Then authorized demo preflight, minimal-size entry, protective stop acknowledgement, modify, exit, reject, cancel, partial where venue supports, duplicate/event reorder, disconnect, crash windows, restart, expired orders, venue closed, stale price, unknown outcome and external activity tests. Preserve raw sanitized evidence and reconcile independently. If a scenario cannot be induced safely in demo, simulate and explicitly record native evidence gap; no fabricated acceptance. Broker API credentials never stored in repo or logs. Live endpoints and real account permissions remain unavailable until separate release gate.
