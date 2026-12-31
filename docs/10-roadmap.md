# Implementation roadmap and stage gates

Current phase: B0 accepted on owner-reported evidence; T0 offline experiments completed. Preserve the B1.1 prototype without accepting B1. No further B1 implementation until the decision is approved and published. See [24](24-implementation-checkpoint.md) and [25](25-t0-evaluation.md). No external execution or qualified strategy exists.

| Stage | Work | Required evidence before progression |
|---|---|---|
| D0 | Audit, research, documentation reset | Coherent canonical docs, preserved Git/source history, explicit unknowns |
| B0 | Verify existing checkout and baseline | Verify exact main/tree, locked environment, existing pytest/Ruff results, characterize failures and resource usage, disposable data |
| V0 | Venue and data qualification discovery, parallel to offline work | Current SECP/SBP rules, PMEX contract and broker list, written Exchange machine-trading approval or written demo-specific applicability confirmation, broker/API/protection/fees/permission evidence, data sample and rights; no funded account |
| T0 | [Offline framework comparison](23-technology.md) after B0 | Completed experiments, including failures; record the GROG-owned authority and provenance in [25](25-t0-evaluation.md), obtain owner approval and publish docs before B1 |
| B1 | Domain/events, data storage and clock | Versioned instruments, streaming data, causality/quality, deterministic replay, tests and measured resource bounds |
| B2 | Account ledger, risk, OMS and simulator | Exact cash, quantity, margin, settlement, aggregate fees and corrections; persistent risk reservations and halt, one-use send approval, protection, order lifecycle, conflict/UNKNOWN reconciliation, crash and storage durability tests; independent calculation comparisons; no external orders |
| B3 | Strategy research | Frozen controls/S2/S1, experiment registry, qualified historical costs and walk-forward; reject nonrobust candidates |
| B4 | Read-only shadow | Verified actual data, decisions and hypothetical outcomes, health/recovery, no order routes; measured latency/quality |
| B5 | Qualified demo adapter | Written Exchange and broker approval for the exact automated demo environment, isolated account, real demo identity, protective order semantics; minimal demo lifecycle tests after explicit arming, reconciliation and emergency controls |
| B6 | Autonomous demo and independent qualification | Frozen version, demo sample and OOS gates in 08, broker statement reconciliation, restore and incident drills, independent review |
| B7 | Future funded release decision | All legal, broker/account, independent performance and safety evidence plus funded-specific policy, explicit owner approval and separate release; no automatic progression |

Venue/API/data blockers do not prevent isolated B0–B2 development or exploratory reference-data research, but must block claims of execution/strategy qualification and any actual demo order until cleared. B3 may reject every strategy. If PMEX does not permit/support safe retail automation, remain simulation/shadow or investigate another demonstrably lawful venue; no offshore workaround.

At each milestone: inspect current source, define tests and scope; implement minimal changes; record source/commit, test counts/skips, environment, assumptions, unresolved issues and next gate. Keep Git changes scoped; no invented pass counts. Do not migrate production or use unrelated credentials. Local verification commands should be labeled read-only or state-changing and target local checkout only.

Next action — approve and publish the docs-only T0 decision. Confirm exact main/tree, clean local baseline and artifact provenance without rerunning completed experiments. Then B1a characterizes and extends the preserved domain candidate under the selected core; B1b validates durable ingestion, bounded causal processing and recovery. Full combined V1/V2 regression and every B1 acceptance criterion remain required. No fresh clone, MT5 installation or broker funding is required.

The initial D0 review records the official PMEX machine-trading gate, named commercial product comparisons, market-data candidates and exact source references. Remaining account/venue-specific questions require written external evidence; offline B0–B2 can proceed without them. No tests, actual broker connection, data acquisition, account opening or trade execution are claimed by D0. Scope of static audit: repository-wide inventory and focused review, not formal line-by-line certification; characterize and review modules before changing them.

## D0 documentation cleanup and B0 handoff

The V1 documentation snapshot is isolated in [archive](archive/README.md). The [module disposition map](19-module-disposition.md) covers the complete non-documentation tree and proposed new capabilities with acceptance gates. D0 did not run or modify source or tests. B0 environment observation (owner output, 2026-12-31): Ubuntu host python3 3.14.4, uv 0.14.0, repository .python-version 3.11, 4.6 GiB available memory and nearly full 4 GiB swap at the time of inspection. Recheck memory and installed supported interpreter; use the pinned 3.11 baseline, locked dependencies, disposable state and sequential/controlled test workload. Do not change host Python or run heavy research until resource conditions are understood. Owner reported 883 passing baseline tests, clean Ruff and Python 3.11.16. T0 completed in a separate disposable environment; native V2 candidate characterization passed 39 focused tests, but B1 and combined regression remain unaccepted. See 24 and 25. No physical source deletion or lock changes are authorized by this decision.
