# 22 · Build GROG one chat at a time

**Current handoff.** Read [24](24-implementation-checkpoint.md) and [31](31-b3a.md) first. B2d passed its offline gate. B3a remains partial. Use [32](32-v2-reassessment.md) for the review and [33](33-b3a-implementation-plan.md) for the proposed next implementation batches within the authorized card. Start at the first incomplete gate in 24. R1 must exercise filled paired paths, original-store restart and asymmetric incident handling. Current checkout is ~/data_drive/grog. Older prompts below retain historical paths. Preserve unrelated work and stashes. No external access, qualified edge, demo authority or funded release.

## Historical B0 prompt (already completed; repeat only if baseline changes or evidence is invalidated)

> Work in /home/muhammad-shahwaiz-ali/data_drive/avenor/grog. Read AGENTS.md, docs/00-index.md, docs/22-chat-build.md and the applicable groups in docs/19-module-disposition.md. Execute B0 only. Verify local and remote commits, preserve all changes, inspect dependency and resource limits, and establish the unchanged V1 baseline using the locked environment in disposable local state. Report exact pytest and Ruff outcomes including skips and failures. Do not edit source, tests, dependencies or config, connect to a broker, use credentials, build UI, commit or push. Stop with a handoff and the next eligible card.

## Historical T0 prompt (completed; repeat only to resolve invalidated evidence or a new measured question)

> Run the offline T0 comparison in docs/23-technology.md after reviewing the B0 evidence. Use only disposable isolated environments and synthetic inputs. Preserve the V1 lock, source and tests. Verify exact accounting, order authority, restart and memory behavior. Record evidence and the framework decision in the specified docs. No broker access, real data purchase, live deployment, commit or push. Stop before B1.

## Subsequent chats

> Complete only card [ID] below. Inspect current code, prior evidence and specialized contracts first. Preserve unrelated work. Write failing tests for the card's acceptance cases before implementation where applicable. Run targeted and regression checks in isolation. Keep all external order routes disabled. Report evidence, blockers and a copyable checkpoint. No UI, live access, secrets, commit, push or destructive cleanup. If approval or data is missing, document the blocked gate without simulating a pass.

These prompts authorize offline work only within the owner's explicit scope. Their no-commit/no-push default may be overridden by explicit owner authorization for a specific GitHub publication; never infer permission for other writes. B4 feed use and B5–B6 demo sessions need separately scoped permission. Each row inherits all [roadmap](10-roadmap.md) and [module](19-module-disposition.md) gates. Split a card further if necessary. Do not advance on missing evidence.

| Card | Deliver one usable result | Failure test / completion evidence |
|---|---|---|
| B0 | Reproducible baseline and path map | Verify interpreter and lock, disposable HOME/data, no broker credentials, memory, test counts and optional UI skips. Investigate failures before migration. |
| V0 alongside B0–B2 | Evidence register from [20](20-market-decision.md) and [16](16-execution-and-venues.md) | Show exact missing documents and contract economics. Draft enquiries only. Record a rejection if unsupported. |
| T0 | [Engine selection](25-t0-evaluation.md) | Experiments completed, mixed native results; approved decision published at e8ab3e3. No V1 lock changes. |
| B1a | Reuse/characterize preserved candidate; versioned instrument, trading clock, event identity and immutable input manifest | Strict decoding, exact tick/step/FX boundaries, metadata/economic spec separation, expired versions, ambiguous clocks and stale/conflicting duplicates; no broker access; compatibility and combined regression before acceptance. |
| B1b | Stream synthetic quotes through quality checks and closed H1 bars | Shuffle arrivals, break a sequence, restart and append future data. Compare prefix hashes, explain quarantines and measure peak memory. |
| B2a | One synthetic round trip from cash through settlement | Independently reconcile long, short, partials, FX, daily variation margin, aggregate fee rounding, append-only fee correction and no double counting. Check [21](21-first-study.md) and [25](25-t0-evaluation.md). |
| B2b | Risk reservations and durable halt | Atomic budget reservation and one-use bound authorization; no margin/notional bypass, no unauthorized send. Test minimum size, pending exposure, gaps, daily/weekly floors and peak halt across restart. Recompute after partials/late fills; test all prior probe cases. |
| B2c | Persisted order lifecycle and simulated broker | Replay crash matrix and T0 lost-ack/fee-conflict cases; UNKNOWN stays latched until definitive reconciliation; reconstruct identical exposure, fills and charges; test storage durability. |
| B2d | End-to-end offline session and operator controls | Replay a deterministic scripted intent through risk, fill, protection, close, report and restore. Verify no network execution route. Compare hashes and independent ledger. |
| B3a | Frozen study and strategy unit tests | Generate flat, S2, EMA, momentum and S1 intents from causal inputs. Prove no strategy can submit an order. Seal future partitions and log attempted runs. |
| B3b | Reproducible result or documented rejection | Require V0-quality historical economics for qualification. Publish every trial, controls, stress and signed holdout access log. Reject or stop if [21](21-first-study.md) fails. |
| B4 | Approved read-only shadow | Replay captured inputs against decisions. Explain every divergence, gap and latency outlier. Verify no order credentials or send capability. |
| B5 | Separately approved isolated demo lifecycle | Wrong account, account switch and unknown server block arming. Prove minimum-size fill, protection, cancel, close and statement match before unattended testing. |
| B6 | Frozen demo qualification | Meet both 60 actual trading days and 100 reconciled round trips plus all [08](08-validation.md) requirements. Independent reviewer checks statements, costs and incident drills. |
| B7 | Separate decision memo only | No automatic activation. Require current lawful eligibility, funded-specific risk policy, independent approval and explicit owner release. |

## B2c crash matrix to repeat before demo

| Cut point | Required observable state |
|---|---|
| Reservation committed before send, process dies | Recover durable intent and reservation. Reconcile before any further action. |
| Send accepted, reply lost, restart sees flat position | Query open orders, deals and history. Flat alone cannot release the reservation or justify retry. |
| Partial fill, cancel pending, late second fill | Account each unique deal once. Protect total filled size and reserve unresolved balance until terminal evidence. |
| Stop modification rejected or connection lost | Verify prior protection remains. Halt new risk. Use the approved emergency process if missing. |
| Operator halts while broker stop fills | Reconcile residual exposure before any reduce action. Flat must stay flat. |
| Disk full, second worker, lease loss or account mismatch | Block sends, alert independently, preserve broker protection and require controlled recovery. |

## Copy into the next chat

- Card, verdict (PASS / FAIL / BLOCKED), date, local HEAD, remote HEAD, working diff and prior checkpoint
- Source and test paths inspected, changes, exact commands, environment, pass/fail/skip counts and evidence paths
- Dataset and policy hashes, evidence class, expected versus actual numbers, unresolved discrepancies
- Safety state, approvals present or missing, rollback procedure, first unmet criterion and next single card

Keep sensitive statements outside Git. A green test suite proves only tested behavior. A rejected strategy is a valid study result.
