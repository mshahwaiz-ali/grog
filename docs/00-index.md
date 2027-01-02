# GROG V2 canonical specification index

**2 January 2027 · Demo-first continuation** — [P1–P5 and M1–M4 paper engineering](37-local-paper-engine.md), [Chat Mode handoff](35-chat-mode-handoff.md) and [gate register](36-gates-and-results.md). Synthetic UAT (193 tests), bounded M1–M3 runtime and M4a–M4b1 raw capture/review (27 tests) verified. M4 source screening found an indicative reference candidate but no qualified execution feed; external admission and actual market UAT remain blocked. Formal V0 evidence and G01 capacity decisions remain separately open.

**2 January 2027 · [Independent R3-C review](34-independent-r3c.md)** passes bounded offline engineering with historical provenance exceptions. B3a remains partial pending a feasible freeze. Recommended and existing owner-approved count remains 8/15. Next eligible work is V0 evidence review and the G01 feasibility decision. Keep 672 cells blocked at 72. Earlier pending entries below describe their own revisions.

Effective 2026-12-31. The following documents form the active engineering specification. They describe target behavior, not a released V2. All implementation and acceptance remain gated by the roadmap. The owner-approved autonomous objective supersedes older product restrictions, but no real-money authorization is granted.

## Start here

Start with [24 Implementation checkpoint](24-implementation-checkpoint.md) for current status, [31 B3a](31-b3a.md) for dated evidence, [32 V2 reassessment](32-v2-reassessment.md) for the research review and [33 Implementation plan](33-b3a-implementation-plan.md) for the current Milo sequence from regression repair through the separate release decision. Eight of 15 cards accepted. B3a is partial, G01 remains a draft and V0 is open. The review, plan and batch implementation change no acceptance or permissions.

The [technology decision](23-technology.md) and [T0 evidence](25-t0-evaluation.md) explain the GROG-owned core. Earlier offline gates cover [B1 replay](26-b1.md), [B2a accounting](27-b2a.md), [B2b entry risk](28-b2b.md), [B2c lifecycle and recovery](29-b2c.md) and [B2d session](30-b2d.md).

Read [20 Market decision](20-market-decision.md) for the product and venue choice, [21 First study](21-first-study.md) for the proposed G01 protocol and [22 Chat build](22-chat-build.md) for card boundaries and handoff rules. These supplement the specialized contracts below.

| Document | Canonical responsibility |
|---|---|
| [01 Product vision](01-product-vision.md) | Requirements, non-goals, release conditions |
| [02 Workflows](02-workflows-and-ux.md) | Operator workflow and headless interface |
| [03 Market data](03-market-data.md) | Instruments, lineage, clocks, historical/live quality |
| [04 Analysis engine](04-analysis-engine.md) | Causal features and regime classification |
| [05 Strategies](05-strategies.md) | Research hypotheses, baseline experiments, exits |
| [06 Signals and scoring](06-signals-and-scoring.md) | Intent lifecycle and decision gates |
| [07 Risk and monitoring](07-risk-and-monitoring.md) | Sizing, limits, protection, circuit breakers |
| [08 Validation](08-validation.md) | Reproducibility, statistical and execution gates |
| [09 Architecture](09-architecture.md) | Component boundaries, event flow and technology |
| [10 Roadmap](10-roadmap.md) | Ordered milestones and acceptance |
| [11 Decisions](11-decisions.md) | Selected, conditional, deferred and rejected choices |
| [12 References](12-references.md) | External evidence and provenance |
| [13 Competitor research](13-competitor-research.md) | Product/framework comparison |
| [15 Repository audit](15-repository-audit.md) | Baseline findings and migration disposition |
| [16 Execution and venues](16-execution-and-venues.md) | Venue qualification, order lifecycle and reconciliation |
| [17 Operations](17-operations.md) | Runtime, configuration, recovery and audit |
| [18 Research findings](18-research-findings.md) | Evidence synthesis and hypotheses |
| [19 Module disposition](19-module-disposition.md) | Exact file inventory, KEEP/REFACTOR/REPLACE/REMOVE/NEW and stage acceptance gates |
| [20 Market decision](20-market-decision.md) | Product direction and venue evidence register |
| [21 First study](21-first-study.md) | Draft G01 protocol, freeze and rejection rules |
| [22 Chat build](22-chat-build.md) | Ordered work cards and handoffs |
| [23 Technology](23-technology.md) | T0 comparison and execution authority selection |
| [24 Implementation checkpoint](24-implementation-checkpoint.md) | Current progress, test evidence, unresolved gates and next action |
| [25 T0 evaluation](25-t0-evaluation.md) | Completed experiments, negative findings, evidence provenance, architecture recommendation and acceptance obligations |
| [26 B1](26-b1.md) | Domain, input boundaries and replay |
| [27 B2a](27-b2a.md) | Accounting and ledger |
| [28 B2b](28-b2b.md) | Entry gate and reservations |
| [29 B2c](29-b2c.md) | Simulated lifecycle and recovery |
| [30 B2d](30-b2d.md) | Offline command-line session and verification |
| [31 B3a](31-b3a.md) | Partial offline research primitives and verification gaps |
| [32 V2 reassessment](32-v2-reassessment.md) | Synthetic economics, external research, competitor capabilities, technology and experiment priorities |
| [33 Implementation plan](33-b3a-implementation-plan.md) | Proposed offline batches, counterexamples and evidence for review |
| [37 Local paper engineering](37-local-paper-engine.md) | Verified P1–P5 bounded synthetic scope, next provider-independent local paper runtime plan |

## Historical material

All V1 documents are now isolated under the [historical archive](archive/README.md), with their original relative document structure and exact original blobs. The active directory contains only V2 canonical documents; numbering intentionally skips 14, the retired V1 R0 audit, to preserve existing V2 links. Old source docstrings referencing numbered V1 sections refer to the archive or [pinned V1 baseline](https://github.com/mshahwaiz-ali/grog/tree/060fc328b7dfe431a768a94e079eb3316b4d9873/docs), not the new V2 numbered sections. Historical requirements are not active instructions.

## Conflict policy

Owner requirements and legal/venue eligibility are overriding. Within the design, the specialized document owns its subject: risk limits in 07, execution states in 16, validation thresholds in 08. Cross-links do not override these contracts. Unknown facts remain unknown. If a new decision changes a contract, revise all affected documents and record it in 11 before implementing. Historical test results are not current V2 acceptance.
