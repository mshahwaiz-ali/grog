# 22 · Build GROG one chat at a time

**Current handoff** — D0 documentation only. B0 pending. [T0 technology decision](23-technology.md) follows B0 before B1. V0 unverified. No measured edge, authorized demo route or live release. Local working docs may be ahead of GitHub. Preserve them when checking main. Never reset a dirty tree to start a chat.

## Paste this first

> Work in /home/muhammad-shahwaiz-ali/data_drive/avenor/grog. Read AGENTS.md, docs/00-index.md, docs/22-chat-build.md and the applicable groups in docs/19-module-disposition.md. Execute B0 only. Verify local and remote commits, preserve all changes, inspect dependency and resource limits, and establish the unchanged V1 baseline using the locked environment in disposable local state. Report exact pytest and Ruff outcomes including skips and failures. Do not edit source, tests, dependencies or config, connect to a broker, use credentials, build UI, commit or push. Stop with a handoff and the next eligible card.

## Second chat after B0 passes

> Run the offline T0 comparison in docs/23-technology.md after reviewing the B0 evidence. Use only disposable isolated environments and synthetic inputs. Preserve the V1 lock, source and tests. Verify exact accounting, order authority, restart and memory behavior. Record evidence and the framework decision in the specified docs. No broker access, real data purchase, live deployment, commit or push. Stop before B1.

## Subsequent chats

> Complete only card [ID] below. Inspect current code, prior evidence and specialized contracts first. Preserve unrelated work. Write failing tests for the card's acceptance cases before implementation where applicable. Run targeted and regression checks in isolation. Keep all external order routes disabled. Report evidence, blockers and a copyable checkpoint. No UI, live access, secrets, commit, push or destructive cleanup. If approval or data is missing, document the blocked gate without simulating a pass.

This generic prompt authorizes offline work only. B4 feed use and B5–B6 demo sessions need separately scoped permission. Each row inherits all [roadmap](10-roadmap.md) and [module](19-module-disposition.md) gates. Split a card further if necessary. Do not advance on missing evidence.

| Card | Deliver one usable result | Failure test / completion evidence |
|---|---|---|
| B0 | Reproducible baseline and path map | Verify interpreter and lock, disposable HOME/data, no broker credentials, memory, test counts and optional UI skips. Investigate failures before migration. |
| V0 alongside B0–B2 | Evidence register from [20](20-market-decision.md) and [16](16-execution-and-venues.md) | Show exact missing documents and contract economics. Draft enquiries only. Record a rejection if unsupported. |
| T0 | [Engine selection](23-technology.md) | Compare isolated Nautilus replay with independent expected values. Report exact versions, failures, memory and single-authority decision. No changes to V1 lock. |
| B1a | Versioned instrument, trading clock, event identity and immutable input manifest | Reject invalid tick, step, FX, expired version, ambiguous times, stale or conflicting duplicates. Verify boundary ticks. |
| B1b | Stream synthetic quotes through quality checks and closed H1 bars | Shuffle arrivals, break a sequence, restart and append future data. Compare prefix hashes, explain quarantines and measure peak memory. |
| B2a | One synthetic round trip from cash through settlement | Independently reconcile long, short, partial, fee rounding, FX change and daily settlement. Check [21](21-first-study.md) worked examples. |
| B2b | Risk reservations and durable halt | Concurrent intents must not spend one budget twice. Test minimum size, pending exposure, gaps, daily/weekly floors and peak halt across restart. |
| B2c | Persisted order lifecycle and simulated broker | Replay crash matrix below. Rebuild from storage with identical exposure, fills and charges. |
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
