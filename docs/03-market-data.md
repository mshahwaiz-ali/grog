# Market data, instruments and time

## Instrument identity

Separate reference and execution streams. Instrument metadata must be versioned and tied to venue, broker, server, symbol, contract month/expiry, settlement rules, price currency, settlement/account currency, multiplier or venue profit-calculation rules, minimum/maximum quantity and step, price tick, fees/taxes, margin schedule, price/size limits, calendar and applicable order capabilities. Do not hardcode generic XAUUSD lot conventions or substitute CME/CFD costs for PMEX. Preserve exact historical contract IDs; no executable continuous futures symbol. Research rolls must document selection, adjustment, trading/roll costs and availability; no future volume or expiry knowledge.

## Event contract

Normalize immutable source identity, instrument, event ID/sequence, event UTC timestamp, receipt UTC timestamp, source availability, event type, raw payload hash, bid/ask and sizes when supplied, trades/volume when supplied, flags and provenance. Distinguish quote, trade, bar, snapshot, calendar, metadata and account events. Prices and quantities exact at boundaries. Reject invalid, non-finite or crossed quotes; locked markets and valid zero values governed by contract. Preserve distinct same-millisecond ticks. Explicitly handle out-of-order events and deduplicate only with defensible source identity/sequence; record dropped data and gaps. Arrival order governs information availability; monotonic clocks measure timeout.

Retain V1's UTC half-open buckets, as-of finalized bars, no synthetic empty bars and confirmed-pivot availability. Extend beyond M1/M5/M15/H1 only when required (H4/D1, actual exchange-session aggregation). Bars cannot be traded at a theoretical close before evidence of finalization. Historical bar datasets with unknown receipt latency must declare assumptions and are lower-fidelity research. In an illiquid instrument, no trade is not necessarily a missing quote; use heartbeat, venue schedule, sequence and available depth to distinguish. Never forward-fill a tradable quote across gaps.

## Sources and retention

- First: documented licensed venue/broker quote/tick data, contract history, statements and fees. PMEX publishes instrument specifications and an OHLC report portal; historical bid/ask depth coverage, export access, rights and completeness are open.
- Global reference data (e.g. MT5 reference XAUUSD, authorized futures feeds) can inform regime research; it cannot certify actual PMEX execution economics.
- Official FOMC and BLS schedules for scheduled events; version known-at timestamps and time zones. FRED/ALFRED vintages for slow contextual factors, never today's revised series in a historical decision. A date alone is not an intraday release timestamp.
- Synthetic data for deterministic and fault tests only. Third-party historical files require provenance, license, timestamps, coverage and independent checks. No assumed free source or redistribution permission.

Retain immutable raw files with manifest, SHA-256, source/adapter versions, acquisition time, license and coverage. Partition normalized Parquet by source/instrument/date, record raw-to-normalized lineage; use lazy/chunked reads and bounded buffers on 16 GB RAM. SQLite stores catalog and durable runtime events, not necessarily every historic tick. Preserve/reuse V1 atomic import patterns; implement streaming validation instead of unbounded whole-file loading. Archive/replay actual quotes and order events as permitted; never expose private account data.

## Quality gates

Instrument identity, tick/quantity rules, session and expiry, freshness/sequence, clock skew, gaps, warm-up, spread/depth and fee/margin metadata must be known and within preregistered thresholds for new exposure. Missing or stale data yields UNKNOWN/HALT, never a signal bypass. Historical data can warm features but cannot create executable live intents during catch-up. A reconnect needs fresh verified market/account snapshots and explicit reconciliation. Data validation covers UTC/DST, same-time events, corrections, gaps, restart, source mix, symbol changes, roll/holiday and partial availability. See [validation](08-validation.md).
