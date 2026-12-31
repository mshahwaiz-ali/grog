# GROG · Technology decision from first principles

**Decision, 31 December 2026.** Select a headless, GROG-owned Python execution/accounting core on Ubuntu. NautilusTrader 1.231.0 remains an isolated comparator, not a runtime dependency or order authority. See [25](25-t0-evaluation.md) for completed T0 evidence and unresolved gates. The independent accounting oracle remains test-only. No broker connection, actual return or production capacity is claimed.

[32 · Technology reassessment](32-v2-reassessment.md) retains the current architecture and project lock. Recheck interpreter support, filesystem durability and measured bottlenecks before a change. The conditional Python 3.13 target still requires its own qualification. The next offline work in [33](33-b3a-implementation-plan.md) requires no new infrastructure.

## What the system must do well

One personal account, one expiring gold instrument, hourly decisions, continuous protection and fill supervision. A missed fill, a wrong contract multiplier or a cost assumption can reverse the research result. Prioritize accounting, replay fidelity and restart safety over raw throughput. A faster language alone has no demonstrated link to higher net returns. The same choice would apply with an empty repository.

**First spending decision** — obtain a permitted sample and full cost schedule before buying history, a VPS or any robot. [PMEX OHLC](https://mportal.pmex.com.pk/mt5bonew/Home/OHLCReport) displays settlement, FX and traded volume fields. They can help reconcile daily values. They cannot establish an executable spread, intraday order path or queue position. Require dated bid/ask, size where relevant, fees, latency evidence and contract changes. A missing feed keeps results exploratory. See local documents 20 and 16 for the enquiry and permission checks.

## Stack and ownership

| Layer | Choice | Boundary |
|---|---|---|
| Application | Standard CPython 3.13 V2 target, uv, type annotations, pytest, Ruff | T0 installed 3.13.15 separately; integrated lock, package behavior, compatible CPU/glibc, clean reinstall and native regression must qualify before migration. Preserve V1 Python 3.11.16 and lock. Never modify system Python. |
| Research | Conditional Polars lazy scans/partitioned Parquet, NumPy for offline statistics | Adopt only with measured benefit on representative licensed data; verify version/lock, bounded memory, lineage and exact round-trip. Preserve original timestamps, sequence and hashes; partition by instrument, expiry and UTC date if adopted. Never convert a full tick archive into Python objects. No runtime dependency required. |
| Strategy | Pure Python decision functions | Closed bars plus as-of state in, expiring intent out. No credentials, broker handles, model calls or storage writes. |
| Simulation | GROG-owned deterministic event engine and fake execution port | NautilusTrader 1.231.0 isolated comparator only. No competing OMS or accounting core. Profile actual workloads before any compiled extension. |
| Financial records | Integer ticks, quantity steps and minor units with Decimal conversions | Record tick value currency, rounding rules, settlement FX and contract version. Reject lossy conversion at framework boundaries. Never drive sizing from a floating-point report. |
| Persistence | SQLite local disk, one writer, explicit transactions | T0 rollback journal/FULL recovery baseline. Evaluate EXTRA in DELETE mode and filesystem/power-loss durability before B2 acceptance; verify configuration. Require measured reason for [WAL](https://sqlite.org/wal.html), verified WAL reset fix, checkpoint tests and consistent backup/restore drill. Never share DB across hosts. |
| Operations | Local CLI, structured redacted logs, health checks and systemd after qualification | Persist armed state as disarmed on startup. Reconcile before accepting risk. Detect sleep, stale feed, lease loss and disk exhaustion. A process restart cannot guarantee protection. |
| Execution | Approved native API first, minimal MQL5 bridge only if explicitly supported | Broker records govern execution. No connection selected. No web clicking, scraping or assumed Linux Python terminal support. |

Avoid Kafka, Redis, Docker as a requirement, Kubernetes, GPU infrastructure, web dashboard and separate ML platform. Revisit only after measured necessity. No AI API or external inference integration is required; exclude it from dependencies and roadmap. A later offline statistical research hypothesis requires independent OOS value.

## Framework comparison

| Candidate | Strength | Deciding constraint |
|---|---|---|
| NautilusTrader | Existing event model, replay and [reconciliation](https://nautilustrader.io/docs/latest/concepts/execution/reconciliation/) | T0 native margin veto, variation margin, aggregate fee rounding, commission conflict and lost-ack behavior failed tested contracts. Comparator only; no verified PMEX route. |
| QuantConnect LEAN | Mature [fill and cost models](https://www.quantconnect.com/docs/v2/writing-algorithms/reality-modeling/key-concepts) and [brokerages](https://www.quantconnect.com/docs/v2/lean-cli/live-trading/brokerages) | No demonstrated advantage for this venue to justify adding a .NET host. Reopen if a qualified adapter becomes available. |
| MT5 / MQL5 only | Terminal-native order events when allowed | [Callback semantics](https://www.mql5.com/en/docs/event_handlers/ontradetransaction) require independent reconciliation. [Published Python wheels](https://pypi.org/project/metatrader5/) reviewed target Windows. Keep terminal integration replaceable. |
| Small Python event engine | Exact control over venue semantics | Selected for demonstrated gaps; own lifecycle/ledger once, use fake venue port and independent fixtures. Maintenance/correctness remain B1/B2 obligations. |
| Vectorized backtest only | Fast indicator and parameter checks | Cannot alone establish causal execution through partial fills, stop updates and disconnects. Use for screening only. |

## T0 · Historical offline comparison protocol (completed; retain for reproducibility)

Run after B0 with separate implementation authorization. Use disposable environments outside the V1 lock. Start sequentially with a 100,000-event synthetic stream, then 1 million if memory allows. Recheck host resources first. Swap was nearly full at planning time. Initial trial budget is 1 GiB peak RSS per run with no sustained swap growth. Stop and diagnose pressure. These are local engineering targets, not production capacity estimates.

1. Hand-author a small independent table of expected fills, charges, exposure, cash and marked equity. Use the worked examples in 21 plus a short, a fee rounding boundary, two contracts with different tick values, daily variation margin and an FX change. Compute expected values independently of framework models. A simple table suffices for the reference. Do not build two full engines.
2. Replay the same ordered fixture through the candidate. Record decision time, arrival, side, executable price, remaining quantity, order identity and account deltas. Inject duplicates, a partial plus late cancel, a gap through stop, a fee correction and a lost acknowledgement. Reject unknown execution as a reason to resubmit. Prove a rejected risk decision reaches no send path.
3. Replay twice and after interruption. Compare canonical event hashes excluding wall-clock telemetry, exact ledger values and independent statement projections. Append future quotes and verify prior decisions stay identical. Run all input handling offline with no broker secrets or live endpoints.
4. Record exact versions, fixture hashes, cold start, events/second, peak RSS, p99 dispatch delay, mismatches, required adapter work and unsupported assumptions. Repeat with measured venue burst rates once available. A synthetic throughput pass cannot certify real capacity.
5. Choose Nautilus for the functions that pass only if there is no core fork, duplicate order authority or unrecoverable state. If it needs a second competing ledger to correct fills, isolate it as a comparison tool and implement the smallest venue-specific path. If evidence is incomplete, record BLOCKED. Document the result in 09, 11 and 19 before B1.

**Authority contract.** GROG owns the serialized state transition loop, risk budgets and one-use durable approval, order lifecycle, ledger/projections and routing. Exactly one execution port implementation per authorized session; only fake offline port now. Broker facts remain authoritative for future external execution. Persist intent/reservation/authorization before dispatch, bind exact mode/account/instrument/side/quantity/expiry and request hash. Timeout cannot prove rejection; latch UNKNOWN and reconcile, no blind resend. SQLite local transaction is not atomic with venue send. No secondary framework ledger or direct broker bypass. Independent oracle is test-only.

## Historical T0 acceptance record

Read this table as the state at the T0 decision. Later offline integration evidence is recorded in [27](27-b2a.md), [28](28-b2b.md), [29](29-b2c.md) and [30](30-b2d.md). See [24](24-implementation-checkpoint.md) for the current work.

| Question | State at T0 |
|---|---|
| V2 interpreter and framework lock reproducibly install? | Isolated CPython 3.13.15 / NautilusTrader 1.231.0 trial installed; integrated GROG V2 lock and clean reinstall pending |
| Exact accounting and deterministic replay across restart? | Mixed native results; independent recovery 5/5; integrated B2 ledger not implemented |
| Risk veto and single execution authority proven? | Native margin veto failed; independent probe 50/50, zero unauthorized sends; integrated single authority pending |
| Data quality, permission and route confirmed? | Unknown |
| Positive net performance after realistic costs? | Unknown |

The [PMEX rule book](https://pmex.com.pk/wp-content/uploads/2025/04/PMEX-Rule-Book.pdf#page=28) lists machine trading without prior Exchange approval. Confirm current applicability in writing. If resident in Pakistan, check the [SBP circular](https://archive.sbp.org.pk/epd/2022/FECL8.htm) before considering offshore products. A terminal login, a passing benchmark or demo gains cannot clear the funded decision.
