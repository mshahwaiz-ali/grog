# GROG V2 · What is worth building next?

## 1 January 2027 · Product assessment at 1f58969

**Finish the offline workflow before widening research.** The engine can exercise independent pieces of a trading day. The unresolved question is whether a frozen plan can run from cold start through a real simulated loss, carry its consequences across rolls, restart safely and produce the same accountable result without test-fixture intervention. A second question is whether any permissible minimum trade can earn its costs. Only the first can be answered synthetically. Stop adding reports unless a missing fact changes a gate decision.

Static inventory by tracked path at this revision gives 89 entries under src/grog outside v2, 58 under src/grog/v2 and 105 under tests/v2. [19](19-module-disposition.md) maps the reset baseline. V1 cli, desktop, signals, journal, live/reference adapters and replay remain isolated. Keep its no-trading tests. V2 module stems below refer to src/grog/v2. This is a contract and focused source review, supplemented by the [R0 regression](24-implementation-checkpoint.md), without line-by-line certification.

### Capability and acceptance matrix

A = accepted and verified at the historical offline gate in [26–30 via index](00-index.md). T = implemented and tested on the stated earlier subset. I = implemented but incompletely verified. P = partial. M = missing. X = externally blocked. D = deferred or unnecessary. R0 is green for the available environment. The classifications below distinguish fixture coverage from workflow verification. Only B0, T0, B1a/b and B2a–d count as accepted.

| Journey | Evidence and status | Remaining proof or dependency |
|---|---|---|
| 1 Install and configure | A B0 baseline and T0 choice. A session scripted runner. P operator setup | Reproduce locked V1 environment and isolated V2 startup on clean Linux. Reject invalid config before state creation. No assumption of 3.13 qualification. |
| 2 Select instrument/account | A domain identity, accounting Book and scoped risk Policy. X actual account | V0 evidence and explicit mode, account and contract match. Reject changed identity or foreign positions. |
| 3 Validate inputs | A ingest, boundary and causal bars. T synthetic economics fixtures. X licensed quotes, calendar, depth, fees, FX and margin | Independently price minimum step through settlement, gap and roll against actual specification. Reject unknown or unaffordable costs. |
| 4 Select strategy | P strategy, decision_stream, S1 replay, controls, research Registry, trial_entry/run/study and inventory. M qualified selection | Independent B3a freeze and attempt audit, then V0 and B3b evidence. Disarmed if no eligible version. |
| 5 Start unattended | A session scenario. I paired_forward freeze and resume. M sustained qualified operating loop | Resolve original stores after process exit from a pinned plan. Prove one writer, deterministic run and refusal of stale state. |
| 6 Reject opportunities | A risk veto. T matched S1/H1 execution (68 focused at 4b45266). T scored eligibility at 5c1183a, covered by R0 | Reconcile every decision including warm-up, idle, stale, occupied, veto and miss. Separate incompatible windows. |
| 7 Enter | A Gate reservation, lifecycle simulation. P repeated paired fills. X external routing | Verify actual changed cash drives next size. Exercise partial, lost acknowledgement and duplicate delivery through controller. |
| 8 Protect | A simulated lifecycle. P management integration | Prove protection through modification failure, late fills and halt. X server semantics require a permitted adapter. |
| 9 Exit | T synthetic rotation and closeout paths in [31](31-b3a.md). P full paired path | Verify gap stop, trailing, time and calendar exits, exact residual and flat-before-roll. Never discard an open leg. |
| 10 Reconcile | A ledger and accounting. T matched multi-cycle valuation (75 focused at a31dd02). P continuous paired inference. X independent broker statement | Tie gross to net, marks, fees and missed quantities across epochs. Block incomplete totals. |
| 11 Restart | A disarmed session recovery. T prior halt cuts (36 focused at f3a8af6). T linked interruption cases restored in R0. P cold paired restart | Restore from original artifacts, refuse changed or ambiguous outcomes. No blind retry. |
| 12 Monitor and halt | A session status and halt. P unattended supervision | Prove operator visibility of stale feed, halt reason, protection and remaining exposure during faults. Restore disarmed. |
| 13 Promote | P B3a, X V0/B3b, M B4 feed integration and B5 adapter, X B6/B7 decisions | Separate permissions and gates in [10](10-roadmap.md). D desktop expansion, cloud, ML services and second engine. |

### Why the full study cannot run

study_roster.logical_roster creates eight folds × two phases × three cost scenarios = 48 groups. Each group contains nine S2 configurations, EMA, momentum, flat and S1. That gives 624 nominal cells. The distinct common-boundary H1 companion for S1 adds 48, so the plan exceeds 72 by 600. Rows describe commitments, not completed attempts. A paired prefix cannot validate the remaining schedule.

study_criteria._assessment deliberately returns only REJECT or INSUFFICIENT. It leaves nine checks unresolved, including S1 comparability, causal fee replay, venue calibration, combined faults, monetary opportunity, economic feasibility, safety review, protocol and seal. Some have separate synthetic modules. Cross-reference evidence by immutable run identity before attributing coverage. Keep venue, independent review and seal gates external. Never turn a module's existence into a positive gate.

### What the reports actually establish

The matrix callback in trial_study and a chain of forward accounts solve different problems. Keep independent cell results separate from continuous equity. In linked_scoring, completed paired terminals pass through common_scored_report. Even “insufficient warmup” counts towards common_coverage_verified. The success case in test_paired_forward asserts zero attempts in all six stores and a zero observed difference. That is an idle continuity test. The report deliberately leaves paired_net_difference and ranking unset and qualified false. Its incident fixture fails both roles. Neither establishes asymmetric continuation after a single-role incident or independent performance inference.

Eligibility counts do not price rejected trades. missed_execution identifies missed execution and missed_opportunity supports precommitted matched valuation. Do not project those amounts onto unsubmitted signals or across unmatched accounts. Keep missing value unknown. Extend only if required by the frozen estimand. Full economic attribution for every hypothetical rejection is unnecessary to prove safe execution.

## Historical assessment

31 December 2026 · Review of [1812018](https://github.com/mshahwaiz-ali/grog/tree/181201891568371d950cf7102d9bc577c2f37dfe) · Research and planning only

**Keep the engine and test the cost of one trade first.** Can the smallest permitted gold position fit the risk budget, enter and exit at executable prices, and earn enough to cover costs? Then ask whether the result holds across one continuous account history. Adding indicators first would give us more ways to fit the same data.

GROG targets a local, headless autonomous gold engine. One dedicated account, one dated instrument at a time, deterministic decisions, an independent risk gate, a single order manager and a reconciled ledger. No trade is an acceptable output. Autonomy describes the eventual design. Only offline synthetic work is in scope. The [implementation plan](33-b3a-implementation-plan.md) lists proposed work. The [checkpoint](24-implementation-checkpoint.md) owns current acceptance. **8/15 accepted, B3a partial, G01 draft, V0 open.** No readiness percentage follows from that count.

## Read the evidence before changing the strategy

The saved one-fold engineering report was re-read during this review. I matched all 72 referenced artifact byte hashes and reconciled gross less fees to net and closing less opening for all 54 cells with economics. This was an arithmetic and file-integrity check on previously generated material. It did not rerun the engine, reauthenticate the original local gates or reproduce results at current HEAD.

| Spread case | Filled cells | Flat control, no signal | Failed cells | Primary gross per trip | Fees | Primary net |
|---|---:|---:|---:|---:|---:|---:|
| Base | 22 | 2 | 0 | +0.20 | 8.00 | −7.80 |
| Adverse | 16 | 2 | 6 | −0.20 | 8.00 | −8.20 |
| Severe | 16 | 2 | 6 | −0.20 | 8.00 | −8.20 |

Amounts are synthetic USD. Train and forward repeat a generated breakout at different times. The primary held for **9 milliseconds** in each case. With two units worth 0.10 each per tick, the fixture needs 40 favorable executable ticks to pay 8.00, before any extra costs. It captured one in base. In this fixture both wider cases round to the same three-tick spread. The 12 failures concern 1.5 ATR stops under widened quotes. Preserve the failed artifacts. Changing those stops to improve the table would invalidate the experiment.

This tells us the fixture charges costs and catches a stop constraint. It cannot determine H1 profitability, select a channel, estimate fill probability or imply 54 independent market observations. A nine-millisecond scheduled exit exercises order timing. The next engineering fixture needs actual holding bars, delayed fills, reversals and no-trade days.

Evidence identifiers for comparing the saved report with later runs

- Report SHA-256 `6aa02e97687a1029554245facb72818221f6e2889fbd619159a9c428fd88057c` (local evidence, not shipped with source)
- Registry tip `fb4cfa4e23afd306c39bf207fa24db16856c433609540c36187f432639b627e1`
- Replay comparison `97fd13aedc587b5403243c4e5d6b68b0b9407a50afe9bbdb6bd94c909bc4fd76`
- [Fixture](../tests/v2/test_trial_study.py) and [historical evidence](31-b3a.md). The separate [eight-fold probe](../tests/v2/benchmark_trial_study.py) uses 32 cells, a flat control and primary S2 with independent opening accounts. The three [S1 rolls](../tests/v2/test_s1_repeat.py) repeat a synthetic path under distinct identities. Neither is an eight-quarter linked performance study. Counts must stay separate.

## What the next spending decision depends on

**Obtain authoritative terms before funding any data purchase or adapter.** The [PMEX USD Gold historical specification, pp. 1–2](https://pmex.com.pk/wp-content/uploads/2019/09/PMEX-USD-Gold-Futures-Contract.pdf) describes a 0.001 troy ounce trading unit, USD per ounce quotes, a 0.10 USD per ounce tick, PKR cash settlement and margins, USD/PKR conversion of mark-to-market profit or loss, and possible special margin. The [product description](https://pmex.com.pk/products/metal/gold-milli-ounce/) and [OHLC portal](https://mportal.pmex.com.pk/mt5bonew/Home/OHLCReport) help identify questions. The portal separates traded volume, close, settlement price and FX. It does not provide the quote sequence required to establish stop fills. Confirm current circulars, expiry times, actual tradable quantity and interface mapping. One milli-ounce is not necessarily one platform lot, minimum ticket or one commission unit.

This is a concrete design mismatch. [Book](../src/grog/v2/accounting.py) expects price and settlement currencies to agree. Its FX facility supports a separate account currency. [Policy](../src/grog/v2/risk.py) currently requires account and settlement currencies to agree and whole cash quanta per tick. [Cycle reconciliation](../src/grog/v2/cycle_statement.py) assumes no fill FX. The margin calculation uses fixed per-step margin with a notional floor. [Terminal opening](../src/grog/v2/trial_run.py) also restricts currencies. Testing conversion in accounting alone cannot qualify that whole path. Do not disguise PKR settlement as USD or remove guards.

**A dimensional test before any venue claim.** If the historical unit and tick apply, a one-tick change per listed unit is 0.0001 USD. With an invented 280 PKR per USD it is 0.028 PKR. For ten units it is 0.28 PKR. Rounding each unit to 0.03 would give 0.30. This two-paisa difference illustrates why the aggregation point matters. Neither the FX example nor the rounding rule is a current exchange term. The conversion of a change in USD value at an official fixing can differ from subtracting two PKR-converted notionals. Prove the actual rule on dated statements.

| Decision | Minimum evidence | If unavailable |
|---|---|---|
| Can the account use this instrument? | Residency and licence checks, exact account and dated symbol, order rights, documented machine-trading scope for each environment | Keep execution disabled |
| Can one order fit? | Broker volume-to-units mapping, minimum, step, min stop distance, price limits, observed depth, effective margin schedule and liquidation terms | Return unknown or zero capacity, with binding constraint |
| Can we reproduce cash? | FX side, publication time and corrections, statement examples for one tick, one round trip and daily settlement, per-side and minimum charges, taxes, rounding and fee revisions | Keep the economics profile unqualified |
| Can we replay? | Written retention rights, raw bid/ask and sizes, timestamp semantics, corrections, holiday/roll calendars and gaps across ordinary, volatile and expiry sessions | Reference work only, no executable P&L claims |
| Can an open position survive a process failure? | Documented protective orders, partial protection, disconnect behavior, correlation IDs, independent history and emergency route | Reject unattended operation |

The [published PMEX rulebook §5.15(f)](https://pmex.com.pk/wp-content/uploads/2025/04/PMEX-Rule-Book.pdf#page=28) requires prior Exchange approval for machine trading. [SBP's advisory](https://www.sbp.org.pk/assets/documents/press-release/Pr-18-May-2022.pdf) addresses offshore FX, margin and CFD platforms for Pakistan residents. Public sources do not settle current amendments, individual eligibility or demo applicability. Follow [16](16-execution-and-venues.md) and the unsent [V0 enquiry](20-market-decision.md). No contact, credential, purchase, broker or feed access is requested here.

## What “better” should mean

1. **Accounting accuracy** means that an independent calculation recreates every position, charge, settlement, available balance, open-risk reserve and equity mark within the documented rounding rule. One unexplained difference blocks reliance.
2. **Execution accuracy** means that order eligibility, missed opportunities, partial quantity, delay and stop outcomes match the evidence we actually have. Report unknowns and coverage. Later compare predicted and observed fills by spread, session, size and volatility with predeclared tolerances. Simulated fills cannot validate themselves.
3. **Trading value** means positive forward net expectancy with credible uncertainty, acceptable marked drawdown and tail losses, enough independent opportunities and compliance with [07](07-risk-and-monitoring.md) and [08](08-validation.md). A higher win rate can coexist with worse results. For example, 80 wins of 1 and 20 losses of 5 lose 20 even before fees.
4. **Operational accuracy** means zero duplicate dispatch from retry, no protective state invented after restart, and an auditable reason for every veto, missed fill or unexplained event. “Unknown” must stay distinct from “flat”.

Always display quantities alongside percentages. Report triggered, eligible, vetoed by reason, reserved, sent, acknowledged, partially or fully filled, unfilled, closed and unresolved. A disconnected run cannot silently disappear from the denominator. Preserve reconciled losses on failed runs. Count the harm from skipped winners as carefully as avoided losses.

## What others offer and what to take from it

Public documentation and seller descriptions checked for this review. Features are not independent trading results. No competitor was installed or benchmarked here.

| Reference | Useful capability or limitation | Specific GROG experiment |
|---|---|---|
| [QuantConnect LEAN futures](https://www.quantconnect.com/docs/v2/writing-algorithms/universes/futures) and [fill models](https://www.quantconnect.com/docs/v2/writing-algorithms/reality-modeling/trade-fills/key-concepts) | Separates a continuous research series from the dated contract. Built-in fills generally assume complete fills. | Make the tradable contract explicit in every fact. Insert a roll price jump with unchanged economic value. No synthetic gain, stitched fill or cross-contract stop. Test partial depth. |
| [NautilusTrader matching](https://nautilustrader.io/docs/latest/concepts/backtesting/fill-prices-and-matching/) and [reconciliation](https://nautilustrader.io/docs/latest/concepts/execution/reconciliation/) | Recorded liquidity consumption and reconciliation are distinct concerns. Synthetic book assumptions matter. | Spend displayed liquidity once per evidenced update. Test duplicate snapshots, correction after restart and lost ACK with a real later synthetic fill. Keep T0 negative vectors. |
| [HftBacktest](https://hftbacktest.readthedocs.io/en/latest/order_fill.html) | Market replay cannot show the market's response to the simulated order. | Test a size ladder against partial and vanished depth. Mark larger-size impact and queue priority unknown without supporting data. |
| [MetaTrader 5 tester](https://www.metatrader5.com/en/terminal/help/algotrading/tick_generation) | Generated ticks can replace missing intraminute history. Chart and execution prices can differ. | Record tick origin and coverage. Reject generated paths as qualifying quote evidence. Do not let an OHLC touch certify an exit. |
| [Freqtrade lookahead](https://www.freqtrade.io/en/latest/lookahead-analysis/) and [recursive analysis](https://www.freqtrade.io/en/develop/recursive-analysis/) | Truncating input and changing history length reveal different forms of bias. Untriggered branches can escape detection. | Compare decision, quantity, risk and exit hashes at many cut points. Report which branches actually fired. Vary startup history and test after restarts. |
| [StrategyQuant cross-checks](https://strategyquant.com/doc-new/cross-checks-robust-testing-overview/) | Perturbs trading assumptions and missed trades. | Freeze shock families and seeds. Replay full ordered paths where missed fills change later exposure. Keep all failed scenarios. |
| [IBKR arrival benchmark](https://www.interactivebrokers.com/campus/glossary-terms/arrival-price/) and [CFA Institute trading costs](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/trading-costs-and-electronic-markets) | Distinguish decision, arrival, execution and opportunity cost. | Add a per-order cost explanation. A midpoint may be an analytical reference only. Executable sides govern trades and cash. |
| [Mizzen Gold Range](https://www.mql5.com/en/market/product/208609) and [Gold Trend Breakout guide](https://www.mql5.com/en/blogs/post/781476) | Sellers describe session ranges, breakouts, spread limits and minimum-lot handling. | Measure session, spread and feasible-size effects before testing any filter. No vendor parameters, account return claims or minimum-size exceptions. |

## Which research ideas deserve the next experiment?

The evidence is mixed. A [precious-metals intraday study](https://ideas.repec.org/a/eee/intfin/v52y2018icp102-113.html) reports predictive content in some longer moving-average rules for gold. A [Shanghai gold futures study](https://www.sciencedirect.com/science/article/abs/pii/S1042443121001876) found poor persistence after considering costs, data snooping and rebalancing. [Time-series momentum](https://www.sciencedirect.com/science/article/pii/S0304405X11002613) examines much longer horizons across many futures. None establishes an H1 PMEX edge. Keep the central G01 candidate falsifiable.

| Priority | Hypothesis or diagnostic | Comparison and rejection |
|---|---|---|
| Now | Is there enough gross movement to pay for entry and exit? | Break out gross, observed spread, delay, fees, impact uncertainty and net by size and session. Reject infeasible minimum size. A nonpositive executable gross cannot support positive extra costs. |
| Now | Do losses cluster near news, session edges, rolls or stale liquidity? | Attribute all cases, including vetoes, by the state observable at the decision. Keep [05](05-strategies.md) unchanged. Compare later fills against the same frozen decision set. |
| Later, first separate challenger | Does abstaining when predicted all-in cost is high relative to trailing ATR improve net results? | Freeze one training-only threshold or percentile, estimator, missing-data rule and side assumptions before viewing new forward results. Use a common monetary unit. Compare paired session net including idle days and full path replay. Reject if gain comes only from shrinking exposure, is unstable, or fails adverse costs. |
| Later, conditional | Does a slower decision horizon reduce churn enough to offset fewer signals? | New study and fresh evaluation data. Use the same risk ceilings, no overnight assumption, comparable eligible windows and turnover-matched controls. Reject if execution coverage or independent opportunities are inadequate. |
| Later, defensive | Can volatility-sensitive size reductions reduce tail loss at acceptable cost? | Test downscaling only against unchanged risk and a constant smaller exposure. Freeze lag, bounds and fallback. No increase to recover losses. Compare [Moreira and Muir](https://www.nber.org/papers/w22208) with [out-of-sample counterevidence](https://www.sciencedirect.com/science/article/pii/S0304405X2030132X). Both concern other settings. |
| Defer | ML, nonlinear regimes, mean reversion and mixtures | Require a separately approved hypothesis with fresh data. Start with a simple estimate of adverse execution cost or fill likelihood and check calibration against naive baselines. No online learning or model authority. |

[Metal futures announcement evidence](https://ideas.repec.org/a/eee/jbfina/v36y2012i1p51-65.html) and [intraday seasonality research](https://www.rieti.go.jp/jp/publications/dp/17e120.pdf) justify measuring event and session conditions. They supply no universal best hour. Use versioned [BLS schedules](https://www.bls.gov/about-bls/dissemination.htm), [FOMC calendars](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) and [vintages](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html) only with actual known-at timestamps and rights. Handle postponements and daylight-saving changes. No direction inferred from revised figures.

**Selection discipline.** Before observing outcomes, log every hypothesis, discarded version, change in costs, dates, filters and stopping rule. Report paired differences on a common calendar. A screen across many ideas needs family-level inference or independent confirmation. [Data snooping and the bootstrap](https://onlinelibrary.wiley.com/doi/10.1111/0022-1082.00163) and [the Deflated Sharpe Ratio](https://davidhbailey.com/dhbpapers/deflated-sharpe.pdf) motivate accounting for selection. A DSR calculated on a tiny or selectively reported sample gives no release authority. Keep G01's primary fixed. A diagnostic winner begins a new study.

## How the next result changes the plan

First check whether the design can produce a meaningful sample. G01 asks for 200 completed trips in its separate twelve-month evaluation. An illustrative 250 eligible sessions would require 0.8 trips per session on average. Count actual eligible windows after warm-up, blackouts, flat cutoffs, embargo and roll rules, then estimate plausible activity on development history only. A session can have zero or multiple trades. An arithmetic ceiling below the required count makes the design infeasible. A weak activity forecast is a warning, never permission to inspect the sealed year or force trades.

| Observation on verified development paths | Decision before any new evaluation |
|---|---|
| Missing economics, incomplete coverage, account mismatch or too few independent observations | Report insufficient evidence. Resolve the missing evidence first. |
| Minimum order breaches a limit, protection unavailable or unresolved execution incident | Reject this pairing or block until the safety issue is resolved and independently checked. |
| Net loss with nonpositive gross on executable sides | Inspect signal timing and exits, including reversals and missed trends. Lower explicit fees alone cannot rescue this sample. Retain the no-trade baseline. |
| Positive gross consumed by costs | Report the maximum affordable extra charge with uncertainty. Diagnose cost relative to range and turnover. Preregister at most one challenger for fresh data after review. |
| Positive base net but failed adverse costs, leave-one-quarter-out stability or neighborhood requirements | Fail the relevant [G01 tests](21-first-study.md). Keep the result and sensitivity table. No selection of a replacement winner. |
| All forward criteria met | Submit for independent evidence review. Any access to the separate evaluation period still requires its own authority. |

Do not choose a challenger from the synthetic table. For a later cost filter, record the ratio of expected round-trip costs to the cash value of one trailing ATR at the proposed size, using only estimates available before entry. A zero or unknown denominator is undefined. Compare against both the unfiltered path and a predeclared activity-matched control (independent seeded thinning of eligible entries with the same expected acceptance rate estimated in training). Replay both paths through risk, inventory and exits. Report realized exposure differences even when expected counts match. This distinguishes avoiding expensive opportunities from simply trading less.

## Technology decision after rechecking alternatives

- **Keep the GROG-owned Python event loop, exact ledger and independent risk authority.** The version-specific [T0 findings](25-t0-evaluation.md) justify keeping NautilusTrader isolated. Reconsider a framework only on an identical corpus including failure and recovery traces, a verified venue capability, measurable maintenance benefit and parity on every safety-critical fact. A language rewrite cannot fix cost assumptions.
- **Keep the current lock and interpreter for implementation.** Python 3.11.16 was observed locally. The [CPython lifecycle](https://devguide.python.org/versions/) places 3.11 and 3.13 in security support with scheduled ends in October 2027 and October 2029. Retain the approved conditional 3.13 target. Before migrating, compare the qualifying 3.13 build with an actively maintained bugfix release in isolated environments, including dependency wheels, repeat hashes, memory and restore behavior. No host upgrade or lock change here.
- **Keep SQLite single-writer.** [SQLite documents](https://www.sqlite.org/pragma.html#pragma_synchronous) an additional directory sync with EXTRA in DELETE mode. Compare FULL and EXTRA on the intended filesystem with kill, storage and restore probes. Process-kill evidence cannot certify power-loss durability. No journal switch or distributed service.
- **Benchmark first.** The 32-cell probe in [31](31-b3a.md) reports about 3.9 seconds for execution and inventory on 1.65 MB of sparse inputs. It cannot size a dense multi-year workload. Compare existing streaming reads with [Polars scan projection and filtering](https://docs.pola.rs/api/python/stable/reference/api/polars.scan_parquet.html) on permitted representative data only if decoding dominates. Preserve source order, exact ticks, checksums, duplicate handling and partition access checks. Profile registry history checks separately. Never skip evidence validation for speed.
- **Keep UI, live infrastructure, new dependencies and external AI off the critical path.** The immediate deliverable is a reproducible account and cost explanation for each outcome. [Implementation contract](33-b3a-implementation-plan.md) turns these findings into testable batches.
