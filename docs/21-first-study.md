# 21 · First study protocol G01

**Draft pending freeze.** [Synthetic engineering runs](31-b3a.md) exist. No qualifying historical G01 result has been established. Can a fixed H1 breakout produce positive net expectancy on a specific gold contract at affordable size? The fallback earns zero trading P&L. Profit maximization without a loss constraint is outside the objective.

## What success means

Use [07](07-risk-and-monitoring.md) as hard design ceilings and [08](08-validation.md) as minimum evidence. Optimize for repeatable net results within those constraints. A strategy with higher gross profit and a breached limit fails. Only S2(20,2) is confirmatory in G01. An attractive alternative requires its own untouched future sample. No switching winners on the final period.

### Freeze sheet

Before running, assign an experiment ID and record immutable versions for code, environment, raw files, cleaning decisions, symbol by date, calendar, policy, simulator and report. Record trial parent and all attempted variants including aborted runs. Fill these currently open fields before qualification.

- Account currency, starting balance, zero external flows, permitted sides, order type, volume steps and capacity. Use one dated contract at a time. Freeze a calendar-based switch schedule known in advance, close before switch, warm up on actual new series history and never fill on a stitched price.
- Exact UTC windows, session anchor, scheduled news source as known then, blackout intervals, entry expiry, flatten lead, quote age/spread limits and gap policy. Unknown calendar blocks entries. No discretionary exclusions of losing dates.
- Tick economics, settlement FX timestamps, margin tiers, all fees, latency distribution, empirical slippage and executable size by side/session. Version seeds, clock resolution, bootstrap implementation and reviewer. Missing inputs permit labelled exploration only.

### Open design questions before freeze

The expanded synthetic roster requires 672 cells against a global ceiling of 72. Keep the full plan blocked. No sharding, reduction, automatic capacity change or holdout access. A bounded pair cannot substitute for this study. Resolve feasibility independently before execution. The [session breakout proposal](18-research-findings.md) is a separate hypothesis and changes none of the following rules.

The [review](32-v2-reassessment.md) and [proposed evidence plan](33-b3a-implementation-plan.md) leave the central rule and thresholds unchanged. Resolve the following in the versioned freeze sheet before scoring.

- Map each nominal month boundary below to disjoint fit, purge, embargo and evaluation intervals in actual session time. Specify which side supplies the embargo, the maximum holding and exit latency horizon, and which earlier observations are available solely for warm-up. Do not double count intervals or use an evaluation outcome to fit its own assumptions.
- Pin the first eligible bar after initial warm-up, every roll and each data gap. Record indicator-only history separately from scored opportunities. Show actual eligible time, idle sessions and the feasibility of the trip count before considering the separate evaluation year.
- Identify the exact forward predecessor for each strategy and stress path. Keep training cash separate. Pair on common dates, genesis, economic assumptions and rules. Report differences in actual exposure, execution semantics and feasibility. Exclude incomparable S1 paths from rankings and retain all vetoes and failed attempts.
- Freeze paired resampling, conditional cost estimates, missing-input handling, rounding and the comparison to zero. An attribution study of costs relative to ATR does not introduce a filter in G01. Any challenger needs separate preregistration and fresh evaluation data.

### Causal rules supplementing [05](05-strategies.md)

Use full session-anchored half-open H1 intervals of validated two-sided quotes. Bid OHLC for signals, actual bid and ask for fills. A boundary tick belongs to the next interval. Finalize only after the data watermark. Late corrections never change a prior decision. Skip scheduled partial bars for indicators, supervise risk continuously. Reset and rewarm after an unresolved data break or instrument change. Carry the prior close across scheduled breaks for true range.

1. True range is max(high−low, abs(high−previous close), abs(low−previous close)). Seed with the mean of 14 valid ranges, then update (13 × previous ATR + TR)/14. Require positive ATR. Seed each EMA with its first period mean then use alpha 2/(period+1). Use a common 100 completed bars minimum for S2, EMA and momentum. Extend the common comparison start if S1 needs more.
2. Strict close outside the prior 20 highs/lows triggers S2. Equality gives no entry. Include the just-closed bar in ATR only after finalization. Use the stop and trailing rules in 05. The first full H1 interval beginning at or after fill counts as holding bar one. Earlier protection and emergency exits always operate. Revalidate risk on every fill. A requested stop change has no effect until confirmed.
3. Momentum uses sign of C[t]−C[t−20], zero means abstain. EMA enters when fast moves from at or below slow to strictly above, reverse for short. Both use their own opposite signal to close and S2 baseline protection/time rules. Re-entry requires a new eligible decision after flat confirmation. Keep S1 parameters and signal expiry pinned, translate to the common execution model and publish deviations. Exclude incomparable S1 results from rankings.
4. No discretionary regime filter in the primary beyond required validity and risk vetoes. Record regimes for attribution. One separate portfolio per trial. The nine S2 cells include the primary, with multiplier applied to initial and trailing distances. Add momentum, EMA, frozen S1 and flat. Report passive exposure separately if a financeable roll can be priced. Never combine votes or pool trades across runs.

### Example fixtures · synthetic units only

| Input | Required result |
|---|---|
| Previous high 100, current high 103, close 101, ATR 2 | Long candidate. Using 103 as the threshold would be an error because the signal bar must be excluded. |
| Decision at 10:00:00.000, arrival +150 ms, quotes +100 and +180 ms | Earliest eligible observed buy is the +180 ms ask subject to liquidity. No fill at close. |
| Buy 2 units at ask 101, sell at bid 104, value 10 per point per unit, round-trip fee 4 per unit | Gross 60, fees 8, net 52. Spread already included. No extra spread debit. |
| Equity 100,000, unused budgets, stressed loss 110 per unit including costs, unit step 1 | Per-entry ceiling 250 allows at most 2 before margin and other limits. Loss 251 per minimum unit means zero. |
| 60 wins of 1 and 40 losses of 1.25 before costs, cost 0.12 each | Gross +10, net −2 over 100 trades. Reject despite 60% wins. |

## Evaluation calendar and decision algorithm

Proposed 48 complete months. Number months from 1. Use training 1–12 then forward 13–15, rolling by three months through training 22–33 and forward 34–36. Eight distinct forward quarters. Seal 37–48 separately. With less history, register a new feasible calendar before scoring or report insufficient evidence. Train assumptions on past data only. Purge overlapping labels and embargo a full maximum holding horizon at boundaries. Warm indicators causally, start flat, prohibit entries unable to finish before cutoff, disclose excluded intervals and unresolved events. Do not reset drawdown to erase losses between forward folds.

1. Run negative controls and deterministic fixtures first. Verify prefix invariance by appending extreme future quotes. Shift a decision by one event and verify fills never precede arrival. Repeat identical manifests and compare ordered event and result hashes.
2. Report all cells by fold. Base uses executable prices. Adverse widens spread to 1.5× around midpoint with outward rounding, uses training session p95 latency and adverse residual slippage. Severe uses 2×, p99, reduced size, missed quotes, disconnection and gap-through-stop scenarios individually and together. Define shock sizes before scoring. Reprice from the delayed book and charge residual impact only once. Reject unsupported tail estimates. Require positive net in adverse and compliance with risk gates in severe. Record any realized overshoot separately.
3. For each evaluation segment, group net round-trip P&L and count by exit session including idle sessions. Resample contiguous 5-session moving blocks within folds with replacement to original length, truncate final block, 10,000 draws, seed 4201. Compute total net divided by total completed trips per draw. Report 2.5th and 97.5th percentiles and repeat with 10 and 20 sessions. Undefined estimates or sign instability prevent acceptance. Review longer dependence before freezing. Use marked equity separately for drawdown.
4. Require 08 on forward results before opening the seal. For G01 require the same 12 months, 200 completed trips, positive lower bound and other performance/safety thresholds independently on the sealed year, treated as four reporting quarters with no tuning. No pooling to rescue thin results. Flag dependence on any single quarter by removing each in turn. Require positive remaining aggregate net each time and positive base net for at least three of four immediate grid neighbors on development forwards. These additional conservative research choices can reject a viable slow rule.
5. Open once for the frozen primary and predetermined controls only. Report paired daily net differences against controls and zero. If a simpler control dominates on net and drawdown, defer promotion and register a fresh comparison. Any retuning consumes the seal. Keep the full trial history for selection-bias review. No claims of universal superiority.

## One-page output per run

Lead with REJECT, INSUFFICIENT or ELIGIBLE FOR SHADOW REVIEW and the first failed criterion. Show dates and evidence class above the numbers. Attach the full [08 metric set](08-validation.md), all fold rows, exceptions, data exclusions and the reconciliation below.

| Case | Sessions / trips | Gross | Fees / FX / funding | Net | Net per trip and CI | Worst marked drawdown / duration | Unresolved | Verdict |
|---|---|---|---|---|---|---|---|---|
| Forward / sealed / adverse / severe separately | pending | — | — | — | — | — | — | — |

Reconcile opening equity plus net realized P&L, change in unrealized P&L, settlement and other cash movements to closing equity without counting variation margin twice. Include cost to break even per unit of turnover and compare incremental friction to observed uncertainty. Attach a funnel of eligible bars → signals → risk vetoes by reason → submitted → partial/full → closed. Low activity must be explained, never corrected by forcing trades.

**Next hypothesis only after review.** If rolling breakouts repeatedly reverse, preregister a separate range study using prior 20-close mean and population deviation, entry on return inside ±2 deviations after an outside close, exit at mean or six bars, fixed 2 ATR protection, no adds. Freeze trend veto, costs and new dates first. If costs dominate, test slower turnover before adding indicators. If the smallest order fails risk, stop strategy work for that pairing.
