# Competitor and framework assessment

2026-12-31 design research. Distinguish publicly described features from audited performance. No commercial robots purchased, installed or independently backtested in this phase.

See [32](32-v2-reassessment.md) for the comparison against the implemented offline core. It pairs each feature with a GROG experiment, including consumption of available depth, contract rolls, delayed pricing, data truncation and missed-trade stress. [33](33-b3a-implementation-plan.md) specifies the proposed evidence before relying on any of these capabilities.

| Product/platform | Observable approach / lesson | GROG decision |
|---|---|---|
| MetaTrader 5 Expert Advisors / MQL5 Market gold EAs | Commercial gold products commonly advertise trend, breakout, indicator combinations, news filters, grids or money management. Native strategy tester and order/deal events offer useful engineering references. | Adopt tested lifecycle and execution concepts, not seller parameters or returns. Reject recovery grids/martingale; qualify EA permission at actual broker. |
| cTrader Automate/cBots and Open API | Programmable automation and separate API endpoints/authentication. | Technically attractive if lawful venue and suitable instrument proven; no selection now. |
| QuantConnect LEAN | Open-source event-driven research/trading engine, brokerage/reality models and portfolio accounting. | Reference independent accounting, fill/slippage models; heavier deployment and unverified PMEX connectivity argue against immediate migration. |
| NautilusTrader | Event-driven Rust/Python core, shared backtest/live abstractions and reconciliation concepts. | T0 v1.231.0: useful comparator, rejected as runtime authority on tested margin, accounting and recovery failures; no verified PMEX adapter. |
| OANDA v20 / IBKR APIs | Programmatic execution, account/transaction or order status interfaces; useful alternative designs. | Technical comparisons only, not lawful Pakistan broker recommendations. |
| Legacy GROG S1 | Detailed causal multi-timeframe pullback, deterministic events and local risk-plan research. | Preserve as controlled comparator; no evidence of net edge or live execution. |

## Commercial robot diligence

Treat marketplace backtests, screenshots, advertised win rates, statements without full provenance, selected periods, profit factor and claims of no martingale as vendor claims. Before considering a particular robot as an independent benchmark, record product URL, version, seller, exact claims, evidence access date, verified third-party account statement if available, leverage, instrument and fee assumptions, drawdown including open positions, lot progression, data splits and robustness. Never reverse-engineer proprietary code or purchase a black box as a shortcut. No product performance ranking is justified by current evidence.

## Architecture comparison criteria

Legal eligibility and broker capabilities first; then order identity and lifecycle, protection semantics, account reconciliation, data fidelity, latency/fill models, deterministic replay, risk authority, licensing, platform compatibility, maintainability, host memory, testability and ownership. Benchmark selected framework alternatives with same event fixture and account outcomes only if needed; don't confuse advertised features with tested integration.

References: [12](12-references.md). Historical signal-product research: [pinned V1](https://github.com/mshahwaiz-ali/grog/blob/060fc328b7dfe431a768a94e079eb3316b4d9873/docs/13-competitor-research.md).

## Named gold EA product review (2026-12-31)

Public seller listings were reviewed; the following are claims/features, not independent tests, purchases or recommendations.

| Product listing | Seller-described method | Lesson / limitation |
|---|---|---|
| [Gold Trend Breakout XAUUSD](https://www.mql5.com/en/market/product/221891), v1.10, published 27 Dec 2026 | Closed H1 channel breakout filtered by H4 EMA/slope/ADX, ATR protection, daily loss control, one position | Seller says default parameters were chosen on the same 2024–2026 backtest period; 1-minute OHLC and 144 trades reported. Not independent OOS or tick-level execution evidence. Use only as a conceptual comparator. |
| [Gold Trend Machine EA](https://www.mql5.com/en/market/product/186195), v12.5 | Multi-timeframe trend/ADX, pullback and breakout, ATR protection and spread/news filters | Seller also advertises optional risk escalation/recovery and high-risk zone recovery despite no-martingale language. Reject these modes. A stop and filters do not prove risk-adjusted edge. |
| [Gold Breakout Regime](https://www.mql5.com/en/market/product/194284), v1.0 | M15 breakout and regime-dependent trading | Listing explicitly describes fitting to 2023–2026 gold uptrend. Regime-specific overfitting and prolonged carry are concerns; do not assume a model can detect future regime change reliably. |
| [Meta5 EA](https://www.mql5.com/en/market/product/194279), v1.25 | M30 breakout/retest with multi-timeframe context, fixed R target and breakeven | Seller says public live MQL5 signal is not yet attached and reported results are backtests. Treat advertised safety as unverified. |
| [Gold Trailblazer](https://www.mql5.com/en/market/product/202206), v1.0 | H1 EMA filter, short-window M15 intrabar breakout, ATR trailing and time exit | Fixed-lot sizing claimed; unsuitable as GROG default because cash loss depends on stop distance, quantity and actual contract. Evaluate trailing/time exits as isolated hypotheses. |
| [Gold Trend Breakout](https://www.mql5.com/en/market/product/208295) | Closed H1 breakout, wider ATR stop, trailing channel, one position, equity risk | Seller describes an optional minimum-size exception that can exceed target risk. GROG must reject if minimum quantity exceeds policy. |

No proprietary algorithm copied; no product-level return, drawdown or live-account evidence independently verified. Features found across products reinforce testing simple trend/breakout, cost/session filters, stop/trailing/time exits and bounded risk separately. Do not add a filter solely because competitors advertise it. Products target broker-specific XAUUSD and do not establish PMEX compatibility. The release-study design in [08](08-validation.md) is intentionally stricter than accepting marketplace screenshots.

### Framework decision rationale

LEAN documents customizable fill/slippage/fee/buying-power and settlement models, explicitly warning that defaults assume liquid markets. NautilusTrader documents shared live/backtest components and independent startup/runtime reconciliation. Both offer engineering cross-checks, not proof that their default simulators match a PMEX contract. Completed T0 selected the GROG-owned execution/accounting path based on tested failures, not language preference. Retain NautilusTrader as isolated comparator. Reconsider alternatives only on new measured correctness, adapter and maintenance evidence. See [25](25-t0-evaluation.md). Current repository has no verified native PMEX execution adapter.

## BM Trading gold EA review · 1 January 2027

The [catalogue](https://bmtrading.de/en/expert-advisors/) distributes compiled MT5 programs. Strategy Tester access is free. Running the free editions on charts requires a qualifying linked account. GROG can independently test a publicly described trading idea with its own simulator and risk controls. This review proposes no EA installation or broker integration.

| EA | Research decision |
|---|---|
| Range Breakout | Queue one independent session-range hypothesis after the first study. A fixed intraday observation window tests time-of-day structure beyond G01's rolling H1 breakout. |
| ATR Candle Breakout | Defer. The seller reports only 91 gold trades and a profit factor of 1.10. |
| Ninja Turtle Scalper | Defer. A shorter-horizon Donchian breakout overlaps the existing breakout family and needs finer execution evidence. |
| The Fisherman | Defer. GROG already has a trend-pullback comparator in S1. |
| Go Long and Turnaround Tuesday | Omit from the gold backlog. The published use case and reported trades concern equity indices. |

The seller's [account breakdown through 17 December 2026](https://bmtrading.de/en/track-record/) attributes 635 closed XAUUSD trades, €39,070 net, a 54.3% win rate and a profit factor of 1.42 to Range Breakout. This was the strongest reported market for that EA on one account. Settings, sizing and execution were specific to that account. The figures exclude open positions at cutoff. The linked Myfxbook record was unavailable for independent inspection during this review. Gold-specific equity drawdown and transferability to GROG's target contract remain unknown.

For a later study, preregister one session window against the target contract calendar (including daylight-saving transitions), range construction, entry expiry, opposite-order cancellation and exit rules. Replay executable bid/ask quotes with gaps, slippage and fees; account for both orders becoming executable before cancellation. Compare against cash and the existing breakout on common dates at matched risk. Give the study its own untouched sample under [the validation protocol](08-validation.md). The [first study](21-first-study.md) retains its original confirmatory rule.
