# Implementation roadmap and stage gates

**Current phase.** B3a offline research is partial. Eight of 15 cards are accepted through B2d. [24](24-implementation-checkpoint.md) tracks current evidence. [31](31-b3a.md) records the synthetic work. G01 is a draft and V0 remains open. No qualified strategy or external execution route exists.

| Stage | Work | Required evidence before progression |
|---|---|---|
| D0 | Audit, research, documentation reset | Coherent canonical docs, preserved Git/source history, explicit unknowns |
| B0 | Verify existing checkout and baseline | Verify exact main/tree, locked environment, existing pytest/Ruff results, characterize failures and resource usage, disposable data |
| V0 | Venue and data qualification discovery, parallel to offline work | Current SECP/SBP rules, PMEX contract and broker list, written Exchange machine-trading approval or written demo-specific applicability confirmation, broker/API/protection/fees/permission evidence, data sample and rights; no funded account |
| T0 | [Offline framework comparison](23-technology.md) after B0 | Completed experiments, including failures; record the GROG-owned authority and provenance in [25](25-t0-evaluation.md), owner approval and publication completed at e8ab3e3 |
| B1 | Domain/events, data storage and clock | Versioned instruments, streaming data, causality/quality, deterministic replay, tests and measured resource bounds |
| B2 | Account ledger, risk, OMS and simulator | Exact cash, quantity, margin, settlement, aggregate fees and corrections; persistent risk reservations and halt, one-use send approval, protection, order lifecycle, conflict/UNKNOWN reconciliation, crash and storage durability tests; independent calculation comparisons; no external orders |
| B3 | Strategy research | Frozen controls/S2/S1, experiment registry, qualified historical costs and walk-forward; reject nonrobust candidates |
| B4 | Read-only shadow | Verified actual data, decisions and hypothetical outcomes, health/recovery, no order routes; measured latency/quality |
| B5 | Qualified demo adapter | Written Exchange and broker approval for the exact automated demo environment, isolated account, real demo identity, protective order semantics; minimal demo lifecycle tests after explicit arming, reconciliation and emergency controls |
| B6 | Autonomous demo and independent qualification | Frozen version, demo sample and OOS gates in 08, broker statement reconciliation, restore and incident drills, independent review |
| B7 | Future funded release decision | All legal, broker/account, independent performance and safety evidence plus funded-specific policy, explicit owner approval and separate release; no automatic progression |

Venue/API/data blockers do not prevent isolated B0–B2 development or exploratory reference-data research, but must block claims of execution/strategy qualification and any actual demo order until cleared. B3 may reject every strategy. If PMEX does not permit/support safe retail automation, remain simulation/shadow or investigate another demonstrably lawful venue; no offshore workaround.

At each milestone: inspect current source, define tests and scope; implement minimal changes; record source/commit, test counts/skips, environment, assumptions, unresolved issues and next gate. Keep Git changes scoped; no invented pass counts. Do not migrate production or use unrelated credentials. Local verification commands should be labeled read-only or state-changing and target local checkout only.

## Demo-first local paper engineering

P1–P5 bounded synthetic CLI/process UAT is verified at `cb031b1` (193 native checks). Follow [37](37-local-paper-engine.md) for the next M1–M4 dependency order: provider-independent ingress, incremental decision/simulation supervision, local operator UAT, and a separately authorized market-data exercise. No change to B-card acceptance, strategy/risk policy, source/venue rights, or external order authority. A live-price paper service is not yet complete; actual source acquisition/connection remains conditional. Offline engineering need not wait for funded-account eligibility.

## Next formal research and venue work

Follow the [Chat Mode handoff](35-chat-mode-handoff.md) and [gate register and results sheet](36-gates-and-results.md). Use [34](34-independent-r3c.md) for the R3-C disposition. Prepare V0 evidence and the G01 feasibility decision. Keep 672 cells blocked at 72. No sharding or unapproved increase. These subdivisions add no acceptance points.

Continue to require qualified economics and a frozen protocol for B3b. Synthetic runs, vendor claims and public price charts confer no rights to data, holdout or account access.

The initial D0 review records the official PMEX machine-trading gate, named commercial product comparisons, market-data candidates and exact source references. Remaining account/venue-specific questions require written external evidence; offline B0–B2 can proceed without them. No tests, actual broker connection, data acquisition, account opening or trade execution are claimed by D0. Scope of static audit: repository-wide inventory and focused review, not formal line-by-line certification; characterize and review modules before changing them.

## Historical D0 documentation cleanup and B0 handoff

The V1 documentation snapshot is isolated in [archive](archive/README.md). The [module disposition map](19-module-disposition.md) covers the original non-documentation tree and migration gates. D0 did not run or modify source or tests. At B0 the owner reported Ubuntu host Python 3.14.4, uv 0.14.0, repository Python 3.11.16, 4.6 GiB available memory, nearly full 4 GiB swap, 883 passing tests and clean Ruff. T0 ran separately. Its 39 focused native characterization tests predated B1 acceptance. Recheck resources before heavy work. Use the locked project environment, disposable state and controlled workloads. Preserve host Python and source history.
