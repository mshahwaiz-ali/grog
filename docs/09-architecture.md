# Architecture — selected V2 design

Linux-native Python modular monolith with a single authoritative trading event loop and independently tested boundary adapters. One dedicated account and one instrument in the initial runtime. Keep existing pure domain code; do not rebuild GUI or introduce distributed services. Components below are target boundaries, not an accepted runtime. The isolated B1.1 prototype is retained pending T0; see [24](24-implementation-checkpoint.md).

## Component boundaries

- Domain: immutable InstrumentSpec, MarketEvent, AccountSnapshot, StrategyIntent, RiskDecision, OrderIntent, ExecutionEvent, PositionProjection, RiskState and IDs. Exact money/tick/quantity units and versioned schema.
- Data: source adapters -> validation/normalization -> immutable events and bounded causal bars/features; raw/normalized research storage and lineage.
- Strategy: deterministic feature/intent interface, no broker I/O; one selected frozen strategy at a time.
- Risk/account: valuation, cash/margin, sizing, limit state, protective requirements and reservations; fail-closed gate independent of strategy.
- OMS/execution: durable intent/order/fill state, broker port, send/modify/cancel/query, reconciliation. No strategy or GUI bypass. Broker authority distinguished from simulator.
- Event runtime: ordered dispatch to common strategy/risk/OMS core; modes and adapter allowlist; bounded I/O tasks feed events into one serialized state owner. Timers explicit; no blocking research jobs in execution loop.
- Simulator: execution port driven by a virtual clock and historical availability, account and fills; shared contracts with demo, separate evidence labels.
- Persistence: SQLite durable transaction (initial rollback journal, synchronous FULL; WAL conditional on [23](23-technology.md)) for intent + risk reservation + outbox, append-only broker observations, projections and checkpoints. Separate new account ledger/state path from legacy manual journals and simulation databases. Immutable research manifest/results, Parquet partitioned history.
- Operations: read-only CLI/status and explicit control events, process/account lock, startup/reconnect and health, alert, backups. No UI dependency in headless path.

## Event flow

Market data -> normalize/validate -> causal features -> strategy intent -> eligibility and risk reservation -> durable OMS intent -> authorized execution adapter -> broker observations -> reconciliation -> account/position projection -> risk and strategy management. All external facts, decisions and reasons recorded with event/receipt and causal sequence. On identical input prefix and configuration, deterministic decisions; no simulated fill on an already consumed trigger quote unless an explicitly justified venue model, never retrospectively. Broker execution events can arrive out of order: normalize and reconcile without falsifying their timestamps.

ExecutionPort target: connect/preflight identity and capabilities, submit immutable request, cancel/modify by confirmed identity, query account/orders/positions/recent deals/history, subscribe events, disconnect. Read-only MarketDataPort separate. No assumption about API names or supported methods before qualification. See [16](16-execution-and-venues.md).

## Technologies

Preserve Python 3.11 for B0. Trial standard CPython 3.13 in a separate uv environment at [T0](23-technology.md). Standard dataclasses/protocols/Decimal or integer ticks, asyncio or bounded worker I/O only where needed, pytest/Ruff. NumPy + Polars/Parquet for offline arrays/columnar analysis; SQLite runtime transaction ledger; systemd user service after approved demo deployment. Pin dependency versions after actual installation and tests. No pandas/Polars duplication by default, no heavy ORM, message broker, distributed database, GPU or cloud. SciPy/scikit-learn optional later research only. Free framework does not imply free licensed data or trading.

Evaluate NautilusTrader first under T0. LEAN remains an alternative if venue support changes. Build custom order and simulation components only for demonstrated gaps. GROG owns risk approval and durable intent; exactly one execution component owns routing and order transitions, as specified in 23. No competing ledger or direct broker bypass. Neither framework has a verified PMEX route here. MQL5 is conditional bridge only, not chosen alpha language. Native broker API preferred if officially supported and lawful.

## Migration

Leave V1 src/grog, existing CLI, config, uv.lock, fixtures and tests unchanged in documentation reset. At implementation, introduce explicit V2 runtime/mode boundaries, reuse domain/analysis/market-data/journal patterns after characterization tests. Keep legacy signal/replay available as a historical comparator during migration. Legacy GUI and launchers are excluded from the V2 target runtime; keep source and tests through B0, optionalize dependencies only after regression, and physically retire legacy interfaces only after required headless operations are verified and the owner approves. No compulsory GUI feature parity. New account schema must not reinterpret old manual rows as actual executions. Preserve old docs and source through pinned history. Audit disposition: [15](15-repository-audit.md).

## Capacity and fault tolerance

Target Ubuntu Core i5/16 GB; bounded queues/batches, no entire multi-year tick array in runtime, no unbounded suffix scan per trade. Provisional targets: core <4 GB resident and research batch <8 GB on owner host; benchmark with real data, reduce batch size as needed. One worker/process for authoritative account; separate research workload; no active-active failover. Backpressure stops new risk rather than dropping execution events. Recovery and operations in [17](17-operations.md).

## Execution technology qualification update

PMEX officially offers an MT5 web/demo terminal and its platform vendor reports the exchange's migration to MT5. The published Exchange rulebook nevertheless requires prior approval for machine trading. An MT5 adapter is therefore the leading **conditional** integration candidate for PMEX, not an approved execution route. Native Linux Python remains the core; the current official MetaTrader5 PyPI release files inspected are Windows wheels and the Linux terminal runs under Wine. If authorized, compare an isolated minimal MQL5 bridge versus an official, supported native interface documented by the Exchange; test capabilities, stability and recovery on the host before choosing. MQL5 transaction callbacks can arrive out of order and their finite queue can lose events when handlers are slow; use lightweight event capture and independent snapshot/history reconciliation. Do not run blocking IPC or expensive analysis in a transaction callback. Neither a local script nor the broker API is a substitute for the persisted OMS. [16](16-execution-and-venues.md) owns the gate.

The [module disposition map](19-module-disposition.md) defines path-level migration choices and acceptance groups. Introduce an isolated V2 authority boundary within the existing Python package and reuse proven primitives rather than duplicate them; proposed module names are subject to source review. No source or dependency changes are implied by the documentation reconciliation. The existing prototype remains unaccepted until the T0 decision and applicable B1 tests.
