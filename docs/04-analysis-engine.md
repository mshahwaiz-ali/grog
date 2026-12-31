# Causal analysis and market regimes

## Feature contract

Given a versioned instrument, decision event and available data prefix, return immutable feature values with as-of time, availability time, quality and version. No orders, broker calls or mutable global decisions. Retain pure EMA, ATR and confirmed pivots from V1 after regression. Compute indicators on finalized, causally available bars, not unclosed bars. Warm-up is explicit; missing/invalid values block dependent strategies. Decimal/exact ticks at financial boundaries; numerical feature arrays may use finite floats with deterministic tolerances and tests.

## Initial features

- Trend: prior-window returns, closed-bar EMA fast/slow relationship and slope, prior-window channel highs/lows excluding current bar.
- Volatility: Wilder ATR and realized return volatility; volatility/price and rolling percentiles computed only from prior available observations. Avoid duplicating several correlated indicators as independent votes.
- Liquidity: spread in ticks and relative to volatility; quote age, activity, available size/depth, session state. If required quantity/depth is unavailable, model conservatively or reject the opportunity.
- Market regime: directional versus ranging conditions from preregistered simple measures; volatility low/normal/high from training or trailing-only distribution; illiquid/event/closed as hard execution states. Regime labels are diagnostics until their rules prove incremental value.
- Macro context: scheduled FOMC, CPI, employment and other explicitly qualified releases; real yields, broad USD, risk conditions from point-in-time releases. These are explanatory/contextual, not deterministic buy/sell switches. Never infer release surprise from revised data or future knowledge. Unscheduled shocks are handled by price/liquidity/risk controls, not presumed predictable.

## Research procedure

Baseline H1 directional decisions with faster quote execution; M5/M15 for management only if the experiment specifies it. Explore H4/D1 separately if sessions and overnight risks can be modeled. Compare against simple momentum/EMA and no-trade controls; S1 is not mandatory. Every feature addition requires an ablation versus the same costs, split and risk model. Regime thresholds must be frozen before testing; no retrospective regime labels. No learned model or adaptive parameter change in the execution process initially.

Later candidate offline statistical ML: calibrated logistic regression or shallow tree ensembles only if sufficient independent observations, point-in-time features, chronological purged splits, train-only transformations and incremental OOS net performance justify them. Keep feature/model hashes, calibration and drift monitoring; no online retraining without a new qualification cycle. No AI API or LLM/RL trader requirement; no external model belongs in the execution path or dependency plan.

Unit and property tests: prefix invariance; exact boundary/availability; warm-up; missing data; same-ms events; deterministic numeric tolerances; no data leakage from future bars, macro revisions, normalizers or roll selection. See [strategy](05-strategies.md) and [validation](08-validation.md).

## V1 characterization required before reuse

The existing series updates EMA/ATR even for GAPPED bars and exposes irregularity flags separately (contexts.py:52–73, 94–102, 238–268); pivot windows also carry an irregularity flag. This is intentional V1 behavior, not a qualified V2 feature gate. Define a strategy-specific quality policy: valid scheduled closures vs unknown gaps, required contiguous or explicitly calendar-aware warm-up, invalidation/rebuild after material gaps, and state checkpoint provenance. Never silently treat a numerically valid indicator as reliable after a data incident. V1 history/pivot arrays and some context queries grow with session length; bound hot state, preserve cold evidence and verify prefix equivalence, restart and memory scaling before deployment. Source audit: [15](15-repository-audit.md).
