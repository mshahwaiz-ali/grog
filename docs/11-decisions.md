# Architecture decision record — V2 reset

Date: 2026-12-31. Authority: owner request for complete research/audit/redesign and bounded autonomous gold execution. Decisions below are engineering selections for V2, not proof of working implementation.

| ID | Status | Decision and rationale |
|---|---|---|
| V2-01 | Selected | Autonomous entry/management/exit; supersede manual-only product and S1/scalping mandates. Retain V1 legacy behavior until tested migration. |
| V2-02 | Selected | Linux-native Python modular monolith, one dedicated account/instrument; reuse causal core and SQLite patterns. Simple local deployment beats mandatory GUI/cloud. |
| V2-03 | Selected / conditional | Decimal/integer financial boundaries; GROG-owned SQLite transaction ledger; uv/pytest/Ruff. CPython 3.13 target subject to integrated qualification; preserve V1 lock. NumPy/Polars/Parquet conditional on measured offline research needs. |
| V2-04 | Conditional | PMEX first lawful-venue qualification candidate, broker and actual contract unresolved; published Rule Book 5.15(f) requires prior Exchange approval for machine trading. Global XAUUSD reference not equivalent to tradable instrument. |
| V2-05 | Conditional | Prefer official approved native API; if PMEX broker explicitly supports EA, minimal separate MQL5 bridge under isolated Wine. No assumed retail API/EA permission; no direct native Linux MT5 Python assumption. |
| V2-06 | Selected | Shared event-driven strategy/risk/OMS and deterministic simulation; broker-authoritative order facts, durable intent/outbox and explicit UNKNOWN state. |
| V2-07 | Research | Lower-turnover breakout/momentum first, EMA and legacy S1 comparison, regime/context ablations. Parameters in 05 are preregisterable hypotheses, not qualified edge. |
| V2-08 | Proposed demo policy | Conservative limits in 07; unknown fees/contract/account block orders. Owner funded risk and capital unresolved. |
| V2-09 | Selected | Research -> simulation -> shadow -> verified demo -> independent release review. Live order path forbidden until separate lawful authorization and owner approval. |
| V2-10 | Deferred | ML until baseline and sufficient OOS data; GUI improvements, cloud, multi-account/instrument and active-active deployment not initial scope. |
| V2-11 | Rejected | Martingale, grid loss recovery, loss-driven risk escalation, unchecked averaging/pyramiding, unknown-data bypass, guaranteed profitability, unlicensed execution or restriction evasion. |
| V2-12 | Selected | GROG-owned execution/accounting core; NautilusTrader 1.231.0 isolated comparator only following [T0](25-t0-evaluation.md). LEAN and other frameworks deferred absent new evidence. |
| V2-13 | Selected | Docs-only atomic reset, retain all existing code, fixtures, tests and history; historic docs pinned to baseline. Do not remove no-trade safeguards from legacy runtime. |

Open decisions/evidence: current venue and account-specific legal eligibility, PMEX broker and automated demo interface, exact instrument metadata/history/fees/margin/quote coverage and rights, protective order behavior, permissible size and liquidity, actual data quality, supported environment/dependencies, validation results and independent reviewer, later funded policy. Record owner-approved changes with date, rationale, affected docs, evidence and requalification implications.

Prior decisions remain historical at [V1 baseline](https://github.com/mshahwaiz-ali/grog/blob/060fc328b7dfe431a768a94e079eb3316b4d9873/docs/11-decisions.md).

### V2-14 — external machine-trading permission (hard gate)

Selected, 2026-12-31: no external automated order until applicable current Exchange rules and written account/environment-specific automation permission are verified, including the demo path. PMEX 5.15(f) is concrete evidence, not a conclusion that automated trading is categorically impossible. MT5 technical support is separate from permission. PMEX's non-leveraged Sahulat account is an account type to investigate, not chosen; official pages disagree on the cap (PKR 1m vs 3m) and actual eligibility, product and machine-trading permission must be confirmed. See [16](16-execution-and-venues.md).

### V2-15 — archive and module disposition

Selected, 2026-12-31, owner-approved documentation cleanup: isolate the complete V1 documentation snapshot under [archive](archive/README.md); active root documentation contains only V2 contracts. Retain original Git history and exact V1 document blobs. [19](19-module-disposition.md) classifies every existing non-documentation path and new V2 capability. Legacy UI is not part of V2's target runtime; its physical removal and replacement of legacy authority paths require verified acceptance and explicit owner approval. Source, tests, dependencies and configuration remain byte-identical during D0. Venue/strategy/real-money gates unchanged.

## 2026-12-31 · Research and implementation handoff

Retain the existing repository and isolate the V2 path. [20](20-market-decision.md) records the market evidence and unknowns. [21](21-first-study.md) proposes a single primary candidate to reduce selection bias. Its stricter thresholds are research design choices pending freeze. [22](22-chat-build.md) divides the existing gates into chats. No changes to risk authority or broker access.

### V2-16 — T0 reconciliation and single execution authority

T0 was mandatory before accepting B1 or adopting new framework/dependency choices. Preserve the additive B1.1 candidate (d25f3f1) without acceptance. T0 experiments are complete; [25](25-t0-evaluation.md) records positive and negative evidence. GROG owns risk, OMS, ledger and routing, with an independent test-only oracle. Keep the V1 lock unchanged. CPython 3.13 is the V2 target, not a completed migration. SQLite rollback FULL is the tested baseline; evaluate EXTRA and actual disk durability in B2, WAL remains conditional. G01 stays a draft preregistration protocol. The owner-approved decision was published at e8ab3e3.

### V2-17 — no AI API requirement

Selected, 2026-12-31: deterministic strategies, risk and accounting need no external AI API, agent, inference service or LLM dependency. Exclude such integration from the architecture, roadmap and dependency plan. Offline statistical ML is a separate optional research hypothesis only with adequate point-in-time data and measurable independent OOS benefit. Any future external AI integration needs a new explicit owner request and engineering justification; no order authority.

### V2-18 — epoch risk is not rebased at the new cash

Selected, 2026-12-31: opening a later synthetic epoch from terminal cash must keep the historical peak and a hard-drawdown halt. Daily and weekly baselines move only on a verified same-contract risk-calendar boundary. Genesis remains the only path that sets peak equal to opening cash. A result dictionary is not transition authority; the registry tip, claimed artifact and prior gate are. Recovery persists containment before validation, and a failed halt write quarantines the session instead of reporting a stored halt. No external cash flow is inferred. This does not accept B3a or qualify G01. See [07](07-risk-and-monitoring.md).

### V2-19 — a registered FINISH hash is not terminal evidence

Selected, 2026-12-31: `run_registered_walk` accepts a cell only after `read_receipt` matches the registry tip to a claimed artifact. The claim file must name the same attempt, plan and pre-finish tip. A placeholder digest such as sixty-four `a` characters does not finish the walk. Missing claims are rejected. This is still the trusted offline registry, not an external attestation, and it does not accept B3a.

### V2-20 — proposed priorities after the offline research review

Proposal, 2026-12-31. [32](32-v2-reassessment.md) finds that a short generated exit, independent starting accounts and unqualified trading costs cannot answer the G01 question. [33](33-b3a-implementation-plan.md) proposes isolated comparisons, precommitted forward chains, causal snapshots, multi-session recovery and cost attribution. Validate instrument affordability separately. Preserve V2-16 through V2-19, the current lock, execution authority, strategy parameters and risk limits. No release gate changes. A different filter, horizon, risk policy or venue requires its own evidence and decision before use. This record grants no implementation, market or publication authority.

### V2-21 — equality at a drawdown floor is already through it

Selected, 2026-12-31. `through_floor` treats `units * 100 <= percent * base` as a breach. Equity at exactly 95 percent of the retained peak is halted, and a stressed reservation that lands on the 1 percent daily floor, the 2 percent weekly floor, or the 5 percent hard floor is rejected. The ceilings themselves are unchanged. A result strictly above a floor stays eligible. Rebasing the peak remains a separate control and is not the continuous account.

The implementation plan's isolated gate example said a 10-unit stress that lands on 9,690 was allowed. That sentence describes the earlier strict inequality, and the checkpoint at `2d9c70f` keeps it. From `b24cb69` the reservation gate uses the same equality predicate as the mark latch. This does not accept B3a, qualify G01, or move a risk ceiling.

## 2027-01-01 · Review recommendation

Prioritize direct controller tests and operator integration over additional diagnostic modules. A successful idle pair cannot establish cost-bearing continuity. Keep the [single-strategy research order](18-research-findings.md), formal card count and all external gates unchanged. The [current execution sequence](33-b3a-implementation-plan.md) supersedes earlier ordering proposals. No architecture migration or new permission follows.

### V2-22 — demo-first engineering order; funded HOLD

2027-01-02, owner-directed sequencing: prioritize a useful autonomous local virtual-account engine. P1–P5 bounded synthetic engineering is verified at `cb031b1`; [37](37-local-paper-engine.md) distinguishes this from the proposed market-observation-driven runtime. Use separate evidence classes and keep the synthetic-only research contracts intact. A future read-only market source requires applicable permission and data-quality review; hypothetical paper economics are not broker fills. Reuse the existing risk/OMS/accounting authority, no broker-specific dependency by default. This is a work-order decision, not a change to V2-09, V2-14, formal G01, B-card acceptance, strategy/risk limits or any external/funded permission.

### V2-23 — isolated indicative paper simulation

2027-01-02, owner continuation after the M4 source-screening recommendation: develop a distinct reference-driven hypothetical simulation mode. Preserve original reference facts, explicitly unknown sequence/depth/availability and their actual receipt clocks. Model-local ordering and hypothetical liquidity may exist only in a separately named and pinned model, never asserted as observed source or venue facts. No result may qualify G01 or PMEX execution. No change to existing LOCAL_TEST or authorized execution admission, financial limits, OMS authority or funded HOLD. Source acquisition still requires applicable rights and upstream review; runtime integration requires separate provenance, time, calendar, liquidity, economics, recovery and containment checks. First batch is bounded source-schema capture and read-only model projection; see [37](37-local-paper-engine.md).

