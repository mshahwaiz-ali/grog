# GROG V2 — Autonomous quantitative gold trading

Status: **V2 offline foundation in development, 2026-12-31. No V2 trading runtime exists yet.**
GROG's purpose is to research, qualify and operate an autonomous gold trading engine that can enter, manage and exit positions without per-trade human intervention, within explicit risk and venue constraints. Profitability is an empirical question; no strategy is guaranteed to profit or avoid losses.

## Current reality

The unchanged V1 code at the reset baseline [060fc328](https://github.com/mshahwaiz-ali/grog/tree/060fc328b7dfe431a768a94e079eb3316b4d9873) remains a manual/research workstation. It contains causal market data and analysis, a deterministic signal replay, a local journal, and a read-only MT5 reference-data integration. It does not place or manage broker orders. The isolated V2 domain foundation adds exact instrument grids and immutable quote contracts only; see the [implementation checkpoint](docs/20-implementation-checkpoint.md) for evidence and remaining gates. Existing launch commands, configuration restrictions and safety tests still describe that legacy implementation, not a V2 release.

The new direction supersedes the V1 manual-only, S1-only, scalping and mandatory desktop requirements. Keep valuable code and Git history. Do not disable legacy safeguards to pretend autonomous execution is implemented.

## Decisions

- Linux-native Python modular monolith; pure strategy and risk logic, durable event/order ledger, deterministic simulator, independent execution adapters.
- Python/uv/pytest/Ruff; Decimal or exact integer ticks/quantity units at financial boundaries; NumPy and Polars/Parquet for offline research, SQLite for transactional runtime state. New dependencies are design selections, not installed or tested yet.
- Start with one gold instrument and one dedicated account; PMEX is the first candidate for lawful venue qualification for a Pakistan resident. Global XAUUSD can be reference data, not an assumed executable contract.
- Research simple momentum/breakout and EMA controls, benchmark legacy S1, assess mean reversion only as a separate experiment. No claim of edge.
- Offline research, simulation, shadow, authorized demo execution, independent qualification, then a separate live decision. Real-money execution remains prohibited until lawful eligibility and explicit owner approval.
- Capital preservation, broker-confirmed fills, risk ceilings, server-held protection where verified, recovery and auditability before strategy complexity. No martingale, grid recovery, uncontrolled pyramiding or loss-chasing.
- Headless/terminal first. GUI, cloud deployment, multi-venue and machine learning are not initial requirements.

## Documentation

Read [canonical index](docs/00-index.md), [product requirements](docs/01-product-vision.md), [architecture](docs/09-architecture.md), [roadmap](docs/10-roadmap.md) and [decisions](docs/11-decisions.md) first.
The [repository audit](docs/15-repository-audit.md), [research findings](docs/18-research-findings.md), [competitor analysis](docs/13-competitor-research.md) and [references](docs/12-references.md) explain the evidence and limits. The detailed market-data, strategy, risk, execution, validation and operations contracts are linked in the index. The [module disposition and acceptance map](docs/19-module-disposition.md) classifies every existing non-documentation file and the required new V2 capabilities. All old V1 specifications are isolated in the [historical archive](docs/archive/README.md); they are not implementation requirements.

## Development

GitHub main is the source of truth. Local target: Ubuntu, Core i5, 16 GB RAM. Use a separate local checkout and disposable state, never production systems. The owner reported a clean Ruff check and 883 passing unchanged baseline tests. Verify the exact local HEAD and locked environment, then run the additive V2 regression according to the [implementation checkpoint](docs/20-implementation-checkpoint.md). Existing V1 dependency files are intentionally preserved during this documentation reset; no V2 CLI or execution functionality should be inferred from these specifications.

See [roadmap](docs/10-roadmap.md) for gates and [AGENTS.md](AGENTS.md) for engineering rules. No real-account access, credentials, funding, orders or production changes are authorized by this design.

## Venue authorization gate (verified research update)

PMEX's published Rule Book, clause 5.15(f), requires prior Exchange authorization and approval for machine trading. Therefore PMEX/MT5 availability and a demo login do not authorize an automated GROG order. Obtain written confirmation of applicable current rules and permission for the exact account, environment and interface; keep all external automated execution disabled until verified. The local simulator can be fully autonomous without contacting a broker. See [execution and venues](docs/16-execution-and-venues.md).
