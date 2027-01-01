# GROG V2 — Autonomous quantitative gold trading

Status: **8/15 cards accepted through B2d. B3a remains partial.** See the [review](docs/32-v2-reassessment.md), [regression record](docs/24-implementation-checkpoint.md) and [next batches](docs/33-b3a-implementation-plan.md). G01 remains a draft. There is no qualified strategy.

B0 accepted. T0 published at e8ab3e3. Offline B1 verified. [B2a accounting](docs/27-b2a.md) and [B2b entry risk](docs/28-b2b.md) feed the [B2c offline simulator](docs/29-b2c.md). The [B2d offline runner](docs/30-b2d.md) supports scripted sessions, read-only status, halt and disarmed recovery. No external order route exists. See the [T0 evidence and decision](docs/25-t0-evaluation.md).
GROG's purpose is to research, qualify and operate an autonomous gold trading engine that can enter, manage and exit positions without per-trade human intervention, within explicit risk and venue constraints. Profitability is an empirical question; no strategy is guaranteed to profit or avoid losses.

The [B3a research candidate](docs/31-b3a.md) includes causal decisions, registered synthetic replay, linked S1/H1 comparisons and paired forward orchestration. Full-study execution and strategy qualification remain open.

Start with the [owner decision](docs/20-market-decision.md), [first study](docs/21-first-study.md), [one-chat build cards](docs/22-chat-build.md) and [technology comparison](docs/23-technology.md). The [implementation checkpoint](docs/24-implementation-checkpoint.md) records the current gate and evidence.

## Current reality

The unchanged V1 code at the reset baseline [060fc328](https://github.com/mshahwaiz-ali/grog/tree/060fc328b7dfe431a768a94e079eb3316b4d9873) remains a manual/research workstation. It contains causal market data and analysis, a deterministic signal replay, a local journal, and a read-only MT5 reference-data integration. It does not place or manage broker orders. The isolated V2 candidate in `src/grog/v2/` covers synthetic quotes, metadata, durable ingestion, closed bid bars, exact accounting, entry risk and a simulated order lifecycle. See [B1 evidence](docs/26-b1.md). Existing launch commands, configuration restrictions and safety tests still describe that legacy implementation, not a V2 release.

The new direction supersedes the V1 manual-only, S1-only, scalping and mandatory desktop requirements. Keep valuable code and Git history. Do not disable legacy safeguards to pretend autonomous execution is implemented.

## Decisions

- Linux-native Python modular monolith; pure strategy and risk logic, durable event/order ledger, deterministic simulator, independent execution adapters.
- Preserve the locked V1 CPython 3.11 environment; target standard CPython 3.13 for V2, subject to integration qualification. Use uv/pytest/Ruff, exact financial arithmetic and an isolated SQLite ledger. NumPy, Polars and Parquet are conditional offline research choices, not runtime requirements.
- Start with one gold instrument and one dedicated account; PMEX is the first candidate for lawful venue qualification for a Pakistan resident. Global XAUUSD can be reference data, not an assumed executable contract.
- Research simple momentum/breakout and EMA controls, benchmark legacy S1, assess mean reversion only as a separate experiment. No claim of edge.
- Offline research, simulation, shadow, authorized demo execution, independent qualification, then a separate live decision. Real-money execution remains prohibited until lawful eligibility and explicit owner approval.
- Capital preservation, broker-confirmed fills, risk ceilings, server-held protection where verified, recovery and auditability before strategy complexity. No martingale, grid recovery, uncontrolled pyramiding or loss-chasing.
- Headless/terminal first. GROG owns execution, risk and accounting; NautilusTrader 1.231.0 is an isolated comparator, not runtime authority. GUI, cloud, multi-venue, AI APIs and ML are not initial requirements.

## Documentation

Read [canonical index](docs/00-index.md), [product requirements](docs/01-product-vision.md), [architecture](docs/09-architecture.md), [roadmap](docs/10-roadmap.md) and [decisions](docs/11-decisions.md) first.
The [repository audit](docs/15-repository-audit.md), [research findings](docs/18-research-findings.md), [competitor analysis](docs/13-competitor-research.md) and [references](docs/12-references.md) explain the evidence and limits. The detailed market-data, strategy, risk, execution, validation and operations contracts are linked in the index. The [module disposition and acceptance map](docs/19-module-disposition.md) classifies every existing non-documentation file and the required new V2 capabilities. All old V1 specifications are isolated in the [historical archive](docs/archive/README.md); they are not implementation requirements.

## Development

GitHub main is the source of truth. Local target: Ubuntu, Core i5, 16 GB RAM. Use disposable state, never production systems. Preserve the locked V1 environment and B1.1 candidate. Owner evidence: 883 legacy tests and 39 focused native V2 tests passed, clean Ruff; these historical results predate the [current checkpoint](docs/24-implementation-checkpoint.md). T0 was completed in a separate trial without adopting framework dependencies. The V2 session module supports scripted offline commands. The synthetic paired controller is a Python research interface. Neither provides a broker connection.

See [roadmap](docs/10-roadmap.md) for gates and [AGENTS.md](AGENTS.md) for engineering rules. No real-account access, credentials, funding, orders or production changes are authorized by this design.

## Venue authorization gate (verified research update)

PMEX's published Rule Book, clause 5.15(f), requires prior Exchange authorization and approval for machine trading. Therefore PMEX/MT5 availability and a demo login do not authorize an automated GROG order. Obtain written confirmation of applicable current rules and permission for the exact account, environment and interface; keep all external automated execution disabled until verified. The local simulator can be fully autonomous without contacting a broker. See [execution and venues](docs/16-execution-and-venues.md).
