# Product requirements

## Mission and success

Build an autonomous quantitative gold trading system that, after explicit mode/account arming, independently observes qualified data, evaluates a versioned strategy, sizes risk, enters, protects, manages, exits and reconciles positions. Success is durable, measurable risk-adjusted performance net of realistic costs plus operational integrity. Inactivity is a valid decision. No minimum daily trades, guaranteed return, zero-loss target or income promise.

See the [current journey and evidence matrix](32-v2-reassessment.md) for implementation status against these requirements.

## Required capabilities

| ID | Requirement | Acceptance |
|---|---|---|
| P01 | Causal, source-identified market data | Exact replay; no future data, fabricated quotes or stale-entry bypass |
| P02 | Pure, versioned strategies and regime context | Deterministic intents; independent reproducible experiments |
| P03 | Account-aware risk and quantity sizing | Every order passes risk; unknown inputs block; pending exposure reserved |
| P04 | Autonomous entry, protection, management and exit | Simulated lifecycle then verified broker demo lifecycle, no manual fill assumptions |
| P05 | Broker-authoritative state and crash recovery | Unknown outcomes reconcile; no duplicate fills/orders due to retry; restart-safe limits |
| P06 | Honest historical simulation | Real costs/latency, portfolio cash/margin/equity, partial/rejected orders, no look-ahead |
| P07 | Independent research validation | Preregistered walk-forward, held-out data, costs/stress and statistical uncertainty |
| P08 | Local unattended operation with controls | Health, persistent halt, alert, explicit arming, audit and restore tests |
| P09 | Pakistan venue and broker eligibility | Written legal, Exchange, broker, account and API confirmation before external automated execution; separate funded approval |
| P10 | Demo then independent release gates | No automatic promotion to live; owner decision and independent evidence |
| P11 | Maintainability and provenance | Modular tests, locked dependencies, experiment and event lineage |
| P12 | Bounded capital exposure | Stops, max loss/exposure limits, no martingale or loss-recovery sizing |

## Scope and non-goals

One dedicated account and one tradable gold instrument initially. PMEX gold futures are a qualification candidate, not a selected broker. XAUUSD reference prices, gold futures and gold CFDs are not interchangeable. Support short positions only when venue/account permits and strategy independently qualifies. Initial research favors lower turnover, transparent strategies over sub-minute latency competition. Capital size, funded risk and broker remain undecided.

No compulsory GUI, social trading, multi-asset diversification, copy trading, AI API or agent integration, online retraining, cloud cluster or proprietary high-frequency infrastructure in the first release. No automatic funding/withdrawal, offshore restriction evasion, strategy marketplace or investment service for others.

## Modes and releases

RESEARCH and SIMULATION cannot send broker orders. SHADOW observes a real feed and records virtual decisions. DEMO sends orders only through an independently qualified demo adapter and verified account; manual arming authorizes the bounded session, not each trade. LIVE is a separate future release/approval, not a boolean toggle or fallback. See [execution](16-execution-and-venues.md) and [validation](08-validation.md).

**Current state.** Legacy V1 is preserved. The GROG-owned V2 core has passed the offline B1 through B2d gates. [B3a](31-b3a.md) is partial. Real market data, venue eligibility, trading performance and live readiness remain unqualified. See [24](24-implementation-checkpoint.md) for current evidence and [25](25-t0-evaluation.md) for the framework evaluation.

**What an operator should be able to verify.** Follow one opportunity from the data available at decision time through the risk decision, executable price, fill or abstention and reconciled account outcome. Show the cost of trading, the reason for every veto and the loss beyond planned risk when a gap occurs. A day with no affordable setup is a valid result. See [32](32-v2-reassessment.md) for the measures and alternatives.

The local simulator may exercise autonomous entry, management and exit immediately after the internal safety gates are implemented. External demo execution is separately gated by current applicable Exchange and broker authorization; a demo account is not by itself permission for machine trading.
