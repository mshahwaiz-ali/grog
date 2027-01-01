# Headless operator workflows

Functionality precedes presentation. Existing desktop and terminal signal tools remain legacy, unchanged during the reset. Future interfaces must read engine state, not own trading decisions.

## Intended workflow and present limits

The scripted offline session already supports run, status, halt and disarmed recovery. The O source increment adds `preflight PATH --scenario {gap,trail}` and `export PATH` to `python -m grog.v2.session`. Preflight checks an unused path, local filesystem free blocks/inodes, source/lock identity and explicit synthetic mode; it cannot establish quota or guarantee future writes. Export leases the original directory, reconstructs the pinned market, opening journal, independent statement and both closed risk stores without trusting report.json, recovery or new execution. Unresolved, changed or missing original evidence blocks export. These additions were owner-verified at 591a240 (31 passed, 14 deselected in 9.18 s, Ruff passed).

The paired research API is separate. `inspect_paired_forward` now accepts the exact frozen epochs and independently retained chain and receipt tips, returning authenticated prefix coverage without starting a missing cell. An open binding, orphan directory or missing receipt refuses inspection and requires explicit recovery. The persisted operator source candidate adds `grog.v2.paired_operator.write_plan` for native preregistered synthetic epochs and `python -m grog.v2.paired_operator preflight PLAN WORK --sha256 PLAN_DIGEST`, `start PLAN WORK --sha256 PLAN_DIGEST`, and `inspect WORK CHECKPOINT --sha256 CHECKPOINT_DIGEST`. The canonical JSON plan binds exact source/lock/runtime, development path, template genesis, metadata, capacities and seal metadata; no pickle, dynamic loader, history, external route or holdout reader. Preflight checks unused work directory, declared artifact bytes, free blocks/inodes and input file metadata; actual digest verification remains in the causal runner. Start is one-shot and retains each committed receipt checkpoint (announced on stderr before another cell); retain those hashes independently. Inspect checks the original plan and chain against an externally retained checkpoint and does not start or repair anything. A failed checkpoint stops further cells. Explicit recovery is still required after an interruption; there is no implicit resume or paired active-cell halt command. This source candidate awaits targeted verification and is not an unattended supervisor. See the [journey matrix](32-v2-reassessment.md) for outstanding operator, strategy and venue integrations. The complete workflow below remains a target.

1. Inspect configuration, code version, mode, account identity, contract, data health and storage; do not connect for order placement yet.
2. Ingest/version data; generate a reproducible research manifest; simulate with the same risk and event semantics as demo.
3. Inspect report, compare preregistered variants and accept/reject each stage. Shadow qualified real-time data without orders.
4. Explicitly arm a dedicated demo session after checking account/server, clock, venue hours, margins, protective order support, risk policy and reconciled state. A session is autonomous after arming, within immutable limits.
5. Observe current account equity, open and pending exposure, orders, protection, strategy state, risk reasons, heartbeat, data age, latest reconciliation and strategy/data versions.
6. Halt new risk on demand or fault; cancel outstanding entry orders separately; controlled flatten only known owned exposure through authorized verified account. Confirm outcome from broker. A stop command must not silently remove broker-held protection or imply the account is flat.
7. Export run/account reports, reconcile with broker statement, review incidents and obtain independent sign-off before any release promotion.

## Interface contract

Future CLI capabilities (names provisional; no command in this list is claimed to exist): inspect configuration/doctor, import and validate, backtest/research report, shadow, demo preflight, demo start/arm, status, halt-new-risk, cancel entries, controlled flatten, reconciliation and audit export. Distinguish read-only operations from mutations; require explicit mode/identity for execution-related operations. Noninteractive JSON output plus concise human logs. Exit codes distinguish invalid configuration, unavailable data, reconciliation required and execution uncertainty. Never echo credentials.

A persistent halt survives process restart. Starting a service must not imply arming. Default offline. Operator-visible mode banner and account alias always shown; no real account controls until a later approved live release.

## Alerts

Notify operator on halted state, unknown order outcome, external/manual account activity, stale feed, disconnect, missing protection, limit breach, failed backup or storage/time synchronization fault. Alerts do not authorize new orders. Deduplicate repeated alerts and show acknowledgement/recovery status. No external messaging integration required for the initial console-based milestone; unattended demo needs a tested alert delivery path.
