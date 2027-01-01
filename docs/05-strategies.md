# Strategy research plan

All rules here are proposed research hypotheses, not profitable strategies or funded trading parameters. Register complete definitions and variants before testing. Choose a strategy only after the [validation gate](08-validation.md); a no-trade outcome is acceptable.

## S2 — first directional breakout candidate

Single position or pending entry, one instrument. H1 finalized bar closes above highest high of previous N completed H1 bars (excluding signal bar) for long, below lowest low for short if permitted. Do not issue if no causal warm-up, conflicting position, blocked regime or quote/account/risk gate. Baseline N=20, Wilder ATR period=14, stop distance=2 ATR from conservative expected entry, rounded adversely to venue tick. ATR and channel only from information available at the decision. Intent expires at the next H1 close or earlier session/event boundary; actual execution may use first eligible quote after configured nonzero latency, not the signal-close price or earlier quote.

Baseline exits: initial verified protective stop; monotone trailing stop from best confirmed H1 close since entry minus 2 current ATR for long (reverse for short), never loosen original stop; update only after accepted broker modification. Exit on opposite channel signal, 12 eligible H1 bars elapsed, or session/expiry/event close-out boundary, whichever first. Use a preregistered close-out lead time based on venue liquidity and measured order latency; no new orders near unavailable session/news windows. If protection or exit cannot be verified, escalate according to risk and execution docs. No profit target in the first baseline. Fixed-target/bracket exits are separate experiments. No averaging, pyramiding or reversal in one atomic intent; close and reconcile before opening other side. Initially no planned holding through session closure, expiry or high-impact blackout; unresolved carry is an incident, not a backtest fill at a convenient close.

Limited sensitivity grid N in {12,20,36}, stop ATR multiplier in {1.5,2,2.5}; register all nine variants and any exit changes as separate trials. Hold the initial time stop and ATR period fixed. This grid is a hypothesis, not an optimization license. If turnover, min quantity, margin or cost makes it infeasible, reject instead of lowering protections.

## Controls and comparators

- Flat/no-trade and gold buy-and-hold or fully specified rolling exposure (where economically comparable) as benchmarks, not necessarily executable alternatives.
- Simple time-series momentum: sign of prior 20 completed H1 bar return at H1 decisions; same risk, latency, protection and session policy.
- EMA crossover: EMA(20)/EMA(50) on completed H1; enter on crossing, same risk/exit policy where applicable; define warm-up and exact crossover.
- Existing S1: freeze V1 parameters, compare causally with same V2 execution/account cost model; retain original replay as a legacy comparator, not a certified strategy. See pinned [V1 S1](https://github.com/mshahwaiz-ali/grog/blob/060fc328b7dfe431a768a94e079eb3316b4d9873/docs/05-strategies.md).
- Later mean reversion: separate stationary/ranging hypothesis using normalized deviation and explicit trend/volatility veto; no averaging down, no simultaneous unqualified strategy mix.
- Later longer horizon and ML only if baseline studies justify them. No news-spike chasing, ultra-short scalping or sentiment agents initially.

## Selection discipline

Use identical instrument, data availability, capital, fees, margin, latency and risk for fair comparisons. Report long/short, turnover, session/regime breakdown, net expectancy, drawdown and uncertainty. Choose simplest robust candidate, including no-trade if none passes. Parameter instability, concentrated profits, costs or excessive exposure invalidate apparent edge. See [research findings](18-research-findings.md).

For the first study use [G01](21-first-study.md). Only the fixed central S2 rule is eligible for confirmation. Other trials are diagnostic.

## Study order

Only S2(20,2) is confirmatory in [G01](21-first-study.md). Attribute costs and regimes without changing eligibility. The [research queue](18-research-findings.md) distinguishes the proposed session breakout from conditional mean reversion. No adaptive switching, new exit or vendor rule enters G01.
