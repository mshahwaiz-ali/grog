# Market data, instruments and time

## Instrument identity

Separate reference and execution streams. Instrument metadata must be versioned and tied to venue, broker, server, symbol, contract month/expiry, settlement rules, price currency, settlement/account currency, multiplier or venue profit-calculation rules, minimum/maximum quantity and step, price tick, fees/taxes, margin schedule, price/size limits, calendar and applicable order capabilities. Do not hardcode generic XAUUSD lot conventions or substitute CME/CFD costs for PMEX. Preserve exact historical contract IDs; no executable continuous futures symbol. Research rolls must document selection, adjustment, trading/roll costs and availability; no future volume or expiry knowledge.

## Event contract

Normalize immutable source identity, instrument, event ID/sequence, event UTC timestamp, receipt UTC timestamp, source availability, event type, raw payload hash, bid/ask and sizes when supplied, trades/volume when supplied, flags and provenance. Distinguish quote, trade, bar, snapshot, calendar, metadata and account events. Prices and quantities exact at boundaries. Reject invalid, non-finite or crossed quotes; locked markets and valid zero values governed by contract. Preserve distinct same-millisecond ticks. Explicitly handle out-of-order events and deduplicate only with defensible source identity/sequence and identical normalized facts; same identity with conflicting payload is quarantined, not silently discarded. Record dropped data and gaps. Arrival order governs information availability; monotonic clocks measure timeout. Retain the B1.1 candidate but test durable identity, raw-byte verification, strict decoding and clock/availability gating before acceptance.

Retain V1's UTC half-open buckets, as-of finalized bars, no synthetic empty bars and confirmed-pivot availability. Extend beyond M1/M5/M15/H1 only when required (H4/D1, actual exchange-session aggregation). Bars cannot be traded at a theoretical close before evidence of finalization. Historical bar datasets with unknown receipt latency must declare assumptions and are lower-fidelity research. In an illiquid instrument, no trade is not necessarily a missing quote; use heartbeat, venue schedule, sequence and available depth to distinguish. Never forward-fill a tradable quote across gaps.

## Sources and retention

- First: documented licensed venue/broker quote/tick data, contract history, statements and fees. PMEX publishes instrument specifications and an OHLC report portal; historical bid/ask depth coverage, export access, rights and completeness are open.
- Global reference data (e.g. MT5 reference XAUUSD, authorized futures feeds) can inform regime research; it cannot certify actual PMEX execution economics.
- Official FOMC and BLS schedules for scheduled events; version known-at timestamps and time zones. FRED/ALFRED vintages for slow contextual factors, never today's revised series in a historical decision. A date alone is not an intraday release timestamp.
- Synthetic data for deterministic and fault tests only. Third-party historical files require provenance, license, timestamps, coverage and independent checks. No assumed free source or redistribution permission.

Retain immutable raw files with manifest, SHA-256, source/adapter versions, acquisition time, license and coverage. Prefer partitioned Parquet only if representative storage/read benchmarks demonstrate measurable benefit and exact preservation; partition by source/instrument/date, record raw-to-normalized lineage; use lazy/chunked reads and bounded buffers on 16 GB RAM. SQLite stores catalog and durable runtime events, not necessarily every historic tick. Preserve/reuse V1 atomic import patterns; implement streaming validation instead of unbounded whole-file loading. Archive/replay actual quotes and order events as permitted; never expose private account data.

## Quality gates

Instrument identity, tick/quantity rules, session and expiry, freshness/sequence, clock skew, gaps, warm-up, spread/depth and fee/margin metadata must be known and within preregistered thresholds for new exposure. Missing or stale data yields UNKNOWN/HALT, never a signal bypass. Historical data can warm features but cannot create executable live intents during catch-up. A reconnect needs fresh verified market/account snapshots and explicit reconciliation. Data validation covers UTC/DST, same-time events, corrections, gaps, restart, source mix, symbol changes, roll/holiday and partial availability. See [validation](08-validation.md).

## Candidate source register (2026-12-31)

| Source | Observable capability | Use and limitation |
|---|---|---|
| [PMEX OHLC report](https://mportal.pmex.com.pk/mt5bonew/Home/OHLCReport) | Public report interface includes traded volume, settlement price and FX rate fields | Investigate obtainable historical coverage and rights; OHLC is not executable bid/ask or queue history |
| PMEX/broker MT5 or authorized data export | Platform availability documented; exact symbols, tick history, contract changes and retention unverified | Primary qualification candidate; request samples and explicit access/usage terms before integration |
| [Dukascopy historical export](https://www.dukascopy.com/api/data/get/historical-data-export) | Provider describes bid/ask and volume history | Possible reference-only research dataset after confirming gold availability, provenance, permitted use and coverage; no account/funding requirement assumed or offshore trading integration |
| [CME DataMine](https://www.cmegroup.com/market-data/real-time-and-historical-data.html) | Commercial history including trades, top of book and depth | Reference futures benchmark if rights and budget permit; not PMEX execution data |
| [World Gold Council gold prices](https://www.gold.org/goldhub/data/gold-prices) | Aggregated gold price history; historical LBMA data access is restricted | Context and longer-horizon reference only, not tick execution; verify licensing |
| [ALFRED](https://fred.stlouisfed.org/docs/api/fred/alfred.html) | Historical release/revision vintages | Slow macro context; confirm intraday release availability separately |

Acquire a small sample first; verify contract identity, time basis, missing intervals, quote vs trade semantics, spread/depth and rights before committing resources to full history. Source availability and quality are not yet tested. Do not claim that data is free or suitable simply because a public export page exists.

## Candidate screening update (2027-01-02)

See [37](37-local-paper-engine.md#m4am4b1-verified-m4b2-source-qualification-review--2027-01-02) for the source-document review and M4 disposition. [Biquote](https://biquote.io/docs/) offers public indicative XAUUSD bid/ask and streaming, with internal use and storage addressed in its [terms](https://biquote.io/terms.html), subject to upstream rights. Its sampled feed has no native sequence and no order-book depth; it is not executable liquidity, a PMEX proxy or an admitted source. No source has been qualified. Retain unknown facts as unknown; do not synthesize them to pass the admission gates. No actual quotes were acquired in this review.

