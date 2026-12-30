# Competitor and framework assessment

2026-12-31 design research. Distinguish publicly described features from audited performance. No commercial robots purchased, installed or independently backtested in this phase.

| Product/platform | Observable approach / lesson | GROG decision |
|---|---|---|
| MetaTrader 5 Expert Advisors / MQL5 Market gold EAs | Commercial gold products commonly advertise trend, breakout, indicator combinations, news filters, grids or money management. Native strategy tester and order/deal events offer useful engineering references. | Adopt tested lifecycle and execution concepts, not seller parameters or returns. Reject recovery grids/martingale; qualify EA permission at actual broker. |
| cTrader Automate/cBots and Open API | Programmable automation and separate API endpoints/authentication. | Technically attractive if lawful venue and suitable instrument proven; no selection now. |
| QuantConnect LEAN | Open-source event-driven research/trading engine, brokerage/reality models and portfolio accounting. | Reference independent accounting, fill/slippage models; heavier deployment and unverified PMEX connectivity argue against immediate migration. |
| NautilusTrader | Event-driven Rust/Python core, shared backtest/live abstractions and reconciliation concepts. | Strong candidate for independent cross-check or future adoption if adapter feasibility and maintainability justify it; no verified PMEX adapter. |
| OANDA v20 / IBKR APIs | Programmatic execution, account/transaction or order status interfaces; useful alternative designs. | Technical comparisons only, not lawful Pakistan broker recommendations. |
| Legacy GROG S1 | Detailed causal multi-timeframe pullback, deterministic events and local risk-plan research. | Preserve as controlled comparator; no evidence of net edge or live execution. |

## Commercial robot diligence

Treat marketplace backtests, screenshots, advertised win rates, statements without full provenance, selected periods, profit factor and claims of no martingale as vendor claims. Before considering a particular robot as an independent benchmark, record product URL, version, seller, exact claims, evidence access date, verified third-party account statement if available, leverage, instrument and fee assumptions, drawdown including open positions, lot progression, data splits and robustness. Never reverse-engineer proprietary code or purchase a black box as a shortcut. No product performance ranking is justified by current evidence.

## Architecture comparison criteria

Legal eligibility and broker capabilities first; then order identity and lifecycle, protection semantics, account reconciliation, data fidelity, latency/fill models, deterministic replay, risk authority, licensing, platform compatibility, maintainability, host memory, testability and ownership. Benchmark selected framework alternatives with same event fixture and account outcomes only if needed; don't confuse advertised features with tested integration.

References: [12](12-references.md). Historical signal-product research: [pinned V1](https://github.com/mshahwaiz-ali/grog/blob/060fc328b7dfe431a768a94e079eb3316b4d9873/docs/13-competitor-research.md).
