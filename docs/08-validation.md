# Validation and independent qualification

## Evidence levels

Source inspection is not a passing test. Synthetic tests demonstrate invariant behavior, not edge. Historical results are simulated, shadow results use virtual orders, demo fills are venue-confirmed non-funded executions; demo conditions may differ from live. None is a guarantee. Every stage must have an immutable manifest (code/tree, environment, data/contract hashes and coverage, configuration, seeds, all trials, assumptions, result artifacts, tester and date).

## Testing ladder

1. Baseline: verify exact Git checkout without discarding local work; run locked dependency setup, existing pytest suite and Ruff checks in disposable local state. Record skips/failures; preserve V1 behavior and no-trading safety. No baseline execution claimed at reset.
2. Unit/property: causal prefix invariance, timestamps/DST, numeric ticks/steps, invalid/stale data, sizing and margin, accounting, reservation, stop/target ordering, expiry, P&L/FX/fee conservation, event IDs and state transitions. Differential check core calculations against independent analytical/reference cases.
3. Deterministic simulator: chronological shared event path, account cash/equity/margin and reservations, quotes as available; order arrival latency after decision; adverse spread/slippage, partials/rejects/cancel races, stop gaps, liquidity, sessions/rolls, commissions/taxes/funding if applicable. Bar-only ambiguity remains indeterminate or pessimistic with explicit sensitivity, not best-case path. Compare repeat runs by hashes; fault-inject crash before/after send/ack/commit, duplicated/missing/out-of-order events, disconnect, account changes, stale data, disk full and restart.
4. Historical strategy study: acquire legally usable, versioned data. Prefer 3–5+ years spanning multiple volatility/trend/liquidity regimes where available; actual venue quote/contract/cost evidence required for qualification. Global reference/EOD data can reject ideas or explore, cannot qualify an executable intraday strategy by itself.
5. Shadow: verified current feed, no broker orders; capture quote, decision, hypothetical latency/cost and data/account conditions; detect divergence and operational faults.
6. Demo: verified dedicated demo account and adapter; begin with controlled minimal-size lifecycle tests within limits, then autonomous sessions. Reconcile every order/deal/fee/position against independent statement; measure actual latency, spread, fills, slippage, rejects, partials and recovery. No real orders.

Use [G01](21-first-study.md) for the proposed first study. Its additional requirements apply only to that study once frozen.

## Statistical design

Before access to held-out results, register hypothesis, exact definitions, data availability, chronological splits, all search spaces, costs, risk and release metrics. Starting study template: rolling 12-month training, following 3-month validation/testing windows, with final 6–12 months sealed as independent holdout; allocate nonoverlapping OOS folds and purge/embargo overlapping outcomes at boundaries based on maximum holding/label horizon. Adapt dates to available history only before evaluation. Fit transforms and thresholds on train data only; no random row split, no future rolls, no revised macro values. Log all attempts, including failures. Use sensitivity, ablation, regime/session/long-short and comparable baseline results. Estimate uncertainty using block bootstrap or other dependence-aware methods, not IID trade assumptions. Consider deflated Sharpe and probability of backtest overfitting where trial count/sample permits; report assumptions and limitations. A changed hypothesis after holdout inspection requires fresh independent data.

## Reporting and provisional quantitative gate

Report net cash P&L, daily equity curve including unrealized, drawdown and duration, expectancy in money and initial R, profit factor, hit rate, turnover, holding time, exposure, fees/slippage, missing/unresolved events, risk violations, daily-return Sharpe/Sortino with calendar and annualization, and confidence intervals. No inferred win from unresolved or unfilled orders. Compare with no-trade, simple controls and relevant gold exposure.

Initial release-study gate (preregister/tighten before testing; never weaken to salvage results): at least 12 months aggregate OOS and multiple folds, at least 200 completed OOS round trips or a preregistered defensible effective-sample requirement for a slower strategy; positive net expectancy with dependence-aware 95% lower confidence bound above zero, net profit factor >1, drawdown within 07 policy and no hard safety violations. Stress spread 1.5x and 2x, empirical latency and slippage tails, outages, gap shocks, missed ticks and reduced liquidity. Require positive net under realistic adverse cost case and bounded risk under severe stress; document failures and sensitivity. These are design criteria, not observed results or guaranteed limits. No candidate passes if required evidence is missing.

Demo qualification: at least 60 actual trading days AND 100 reconciled completed round trips under frozen strategy/policy; sample/regime coverage and net performance must be independently judged adequate. Zero unresolved order discrepancies, unintended duplicates, silent risk bypasses, or unprotected exposure outside verified protective procedure; incident tests and backup/restore must pass. Compare demo execution costs and behavior to preregistered simulator tolerance; recalibrate using training/demo observations only and requalify changed assumptions. Do not manufacture trades to meet sample count.

## Independent release review

Reviewer independent of tuning must verify manifests, code paths, data lineage, holdout integrity, risk/OMS tests, actual broker reconciliation, venue/account/legal permission and operational recovery. Record signed/dated gate decision, exceptions (no unresolved safety/legal exception), approved artifact hashes and explicit owner approval. Live remains blocked until all conditions, funded-specific limits, broker contract and a separate live release are approved. No promotion on backtest or demo profitability alone; if edge is absent, remain research-only or stop.
