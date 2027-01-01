# V2 module disposition and implementation acceptance map

Date: 2026-12-31. Source inventory pinned to [V1 reset baseline](https://github.com/mshahwaiz-ali/grog/tree/060fc328b7dfe431a768a94e079eb3316b4d9873); current documentation parent 8e569e2f163c44fe9ccb435094d41aeb926162f9. This is a migration plan, not a source change or a test result. It covers every tracked non-documentation path outside README.md, AGENTS.md and docs/ at the parent tree, including test fixtures and packaging. File paths are exact; each existing path belongs to exactly one group.

Read [architecture](09-architecture.md), [roadmap](10-roadmap.md), [audit](15-repository-audit.md), [validation](08-validation.md) and [venue gate](16-execution-and-venues.md) before implementation. The specialized contracts remain authoritative; this map does not authorize live trading or change risk/strategy parameters.

## Current implementation overlay

For the later V2 modules use the [capability matrix](32-v2-reassessment.md), [evidence](31-b3a.md) and [acceptance sequence](33-b3a-implementation-plan.md). The path groups below retain their original baseline. A NEW designation alone says nothing about current coverage.

## Disposition semantics

| Decision | Meaning |
|---|---|
| KEEP | Preserve behavior and provenance, reverify when reused. Not an assertion that code is bug-free. |
| REFACTOR | Retain useful implementation or patterns; change only after characterization, with explicit V1/V2 boundaries and regression. Conditional groups may remain legacy-only if not needed. |
| REPLACE | Build a separate authoritative V2 component; do not convert V1 simulation/manual records into broker facts. Retire legacy path only after appropriate verification and owner approval. |
| REMOVE | Not part of V2's target runtime/distribution. Initially isolate/optionalize; physical deletion requires a later scoped approval after baseline and replacement acceptance. Git history stays intact. |
| NEW | Required V2 capability not yet implemented; proposed names below are design boundaries, not existing files or API contracts. |

No source, test, dependency or configuration changes during this documentation cleanup. B0 runs the original baseline, including legacy UI tests where feasible. Never delete tests or reduce assertions simply because V2 is different.

## Complete existing-file inventory

- KEEP: 88 tracked files
- REFACTOR: 38 tracked files
- REPLACE: 10 tracked files
- REMOVE: 40 tracked files
- Total: 176 existing non-documentation files, classified exactly once.

### K01 — KEEP (2 files) — B0/B1

Exact clock and deterministic identifier primitives; preserve public behavior.

**Acceptance:** Injected clock and prefix-invariance tests; same-timestamp identity, monotonic timer and restart fixtures; no network or UI imports.

- `src/grog/domain/clock.py`
- `src/grog/domain/ids.py`

### K02 — KEEP (1 files) — B1

Pure EMA and Wilder ATR recurrence; reuse as numerical primitives, not a strategy endorsement.

**Acceptance:** Independent reference vectors, seed/warm-up/zero-volatility tests and causal prefix parity; financial values remain exact.

- `src/grog/analysis/ema_atr.py`

### K03 — KEEP (5 files) — B0/B2

Existing migration history and schema package; never edit historical migration bytes or reinterpret operator records.

**Acceptance:** Restore a V1 database in disposable state and prove unchanged legacy rows; new ledger uses isolated schema and additive migrations.

- `src/grog/journal/migrations/0001.sql`
- `src/grog/journal/migrations/0002.sql`
- `src/grog/journal/migrations/0003.sql`
- `src/grog/journal/migrations/0004.sql`
- `src/grog/journal/migrations/__init__.py`

### K04 — KEEP (2 files) — B3

Frozen S1 detector and synthetic replay generator as research comparator and fixtures only.

**Acceptance:** Preserve original parameter/trace hashes and legacy deterministic results; any V2 wrapper applies V2 risk and execution semantics, never routes legacy READY to orders.

- `src/grog/replay/synthetic.py`
- `src/grog/strategies/s1_pullback.py`

### K05 — KEEP (76 files) — B0 onward

Legacy test modules, fixtures, helpers and their original assertions, including hand-authored data and fixture documentation.

**Acceptance:** Run unchanged baseline; preserve provenance and counts. If retiring a legacy interface later, first preserve relevant invariant coverage, record equivalent or intentionally retired behavior, and obtain explicit approval. No weakening tests to manufacture passes.

- `tests/acceptance/test_m09_integrity.py`
- `tests/acceptance/test_r0_error_paths.py`
- `tests/acceptance/test_r0_operator_journey.py`
- `tests/conftest.py`
- `tests/desktop_gate_support.py`
- `tests/fixtures/reference/syn__20261001T000000Z__000001.grogref`
- `tests/fixtures/reference_producer_bytes/README.md`
- `tests/fixtures/reference_producer_bytes/syn__20261001T000000Z__000001.grogref`
- `tests/fixtures/synthetic_xauusd_v1.csv`
- `tests/integration/test_cli_import.py`
- `tests/integration/test_import_batches.py`
- `tests/integration/test_journal_concurrency.py`
- `tests/integration/test_positions.py`
- `tests/integration/test_r_and_marks.py`
- `tests/integration/test_reference_cli.py`
- `tests/integration/test_reference_feed.py`
- `tests/integration/test_reference_session.py`
- `tests/integration/test_replay_analysis.py`
- `tests/integration/test_replay_bars.py`
- `tests/integration/test_replay_runs.py`
- `tests/integration/test_replay_s1.py`
- `tests/integration/test_replay_signals.py`
- `tests/integration/test_store.py`
- `tests/quote_stream.py`
- `tests/reference_support.py`
- `tests/s1_fixtures.py`
- `tests/ui/test_desktop_d03.py`
- `tests/ui/test_desktop_d04.py`
- `tests/ui/test_desktop_d05_chooser.py`
- `tests/ui/test_desktop_d05_replay_parity.py`
- `tests/ui/test_desktop_overview.py`
- `tests/ui/test_desktop_preferences.py`
- `tests/ui/test_desktop_robustness.py`
- `tests/ui/test_desktop_signals_page.py`
- `tests/ui/test_desktop_source_errors.py`
- `tests/ui/test_desktop_worker.py`
- `tests/ui/test_lanes_exposure.py`
- `tests/ui/test_manual_journal.py`
- `tests/ui/test_mark_freshness_ui.py`
- `tests/ui/test_r0_layout.py`
- `tests/ui/test_r0_views.py`
- `tests/ui/test_ui_cli.py`
- `tests/ui/test_workstation.py`
- `tests/ui_support.py`
- `tests/unit/test_bars.py`
- `tests/unit/test_cli.py`
- `tests/unit/test_contexts.py`
- `tests/unit/test_desktop_d03_model.py`
- `tests/unit/test_desktop_d04_diagnostics.py`
- `tests/unit/test_desktop_d05_launcher.py`
- `tests/unit/test_desktop_d05_parity.py`
- `tests/unit/test_desktop_frames.py`
- `tests/unit/test_desktop_gate_d01.py`
- `tests/unit/test_desktop_presentation.py`
- `tests/unit/test_desktop_probe.py`
- `tests/unit/test_desktop_signals_model.py`
- `tests/unit/test_ema_atr.py`
- `tests/unit/test_health.py`
- `tests/unit/test_import_csv.py`
- `tests/unit/test_mt5_discovery.py`
- `tests/unit/test_mt5_feed_probe.py`
- `tests/unit/test_mt5_launch_config.py`
- `tests/unit/test_mt5_process.py`
- `tests/unit/test_mt5_startup.py`
- `tests/unit/test_package.py`
- `tests/unit/test_pivots.py`
- `tests/unit/test_quote_model.py`
- `tests/unit/test_reference_format.py`
- `tests/unit/test_reference_safety.py`
- `tests/unit/test_replay_identity.py`
- `tests/unit/test_replay_outcomes.py`
- `tests/unit/test_risk_plans.py`
- `tests/unit/test_s1_detector.py`
- `tests/unit/test_settings.py`
- `tests/unit/test_signals.py`
- `tests/unit/test_synthetic.py`

### K06 — KEEP (2 files) — B0

Baseline interpreter selector and Python entrypoint delegation.

**Acceptance:** Verify pinned interpreter and entrypoint with locked dependencies; do not upgrade language version just because host python3 is newer.

- `.python-version`
- `src/grog/__main__.py`

### F01 — REFACTOR (8 files) — B1

Domain models/enums and package metadata; maintain V1 contracts while defining venue-specific identity and explicit V2 event types.

**Acceptance:** Reject invalid/nonfinite/crossed values; instrument/expiry/currency/quantity step and exact ordering; source/mode/account isolation; retain legacy import contracts.

- `src/grog/__init__.py`
- `src/grog/domain/__init__.py`
- `src/grog/domain/enums.py`
- `src/grog/domain/models.py`
- `src/grog/replay/__init__.py`
- `src/grog/risk/__init__.py`
- `src/grog/signals/__init__.py`
- `src/grog/strategies/__init__.py`

### F02 — REFACTOR (5 files) — B1

Market-data ingest, catalog, bars and health; reuse integrity patterns, stream historical batches, bound hot state and validate provider plus receipt clocks.

**Acceptance:** Atomic import and content hashes; no fabricated prices, gap/calendar semantics, same-ms and disorder cases, checkpoint/restart parity, multi-year memory benchmark; unknown source/time/contract blocks exposure.

- `src/grog/market_data/__init__.py`
- `src/grog/market_data/bars.py`
- `src/grog/market_data/batches.py`
- `src/grog/market_data/health.py`
- `src/grog/market_data/import_csv.py`

### F03 — REFACTOR (4 files) — B1/B3

Analysis context, parameters and pivots; keep V1 frozen comparator behavior, isolate generic features, add gap-quality policy and bounded history.

**Acceptance:** EMA/ATR and pivot availability parity; invalid/gapped warm-up, session transitions, no future features, bounded-state equivalence and explicit feature provenance.

- `src/grog/analysis/__init__.py`
- `src/grog/analysis/contexts.py`
- `src/grog/analysis/params.py`
- `src/grog/analysis/pivots.py`

### F04 — REFACTOR (4 files) — B2/B3

Reuse SQLite transaction, research-run hashing and reporting patterns; existing V1 journal/outputs remain historical evidence.

**Acceptance:** Rollback/lock/concurrency tests; separate ledger and research state; original events immutable; run hashes reflect code/data/policy; cash P&L includes costs and unresolved states.

- `src/grog/journal/__init__.py`
- `src/grog/journal/research.py`
- `src/grog/journal/store.py`
- `src/grog/replay/report.py`

### F05 — REFACTOR (1 files) — B2

Existing quote-side stop/target, rounding and economics helpers are reusable arithmetic, not a complete account risk engine.

**Acceptance:** Independent long/short/tick/FX/fee vectors; conservative gap/rounding; reject invalid cost/contract; no double-charge of spread; account risk remains independent.

- `src/grog/risk/quotes_and_plans.py`

### F06 — REFACTOR (13 files) — V0/B4 conditional

Read-only MT5 reference adapter, session, clock probe, exporter and MT5-specific startup diagnostics; only if qualified reference feed needs them. Move non-UI helpers out of desktop namespace only if actually used.

**Acceptance:** Verify source timestamps/offsets and actual native exporter bytes, file/cursor integrity, no stale/backfill execution, account/path identity, bounded restart state; preserve read-only permissions. Do not turn exporter into order bridge.

- `mql5/GrogClockProbe.mq5`
- `mql5/GrogReferenceExporter.mq5`
- `src/grog/adapters/__init__.py`
- `src/grog/adapters/mt5_reference/__init__.py`
- `src/grog/adapters/mt5_reference/feed.py`
- `src/grog/adapters/mt5_reference/format.py`
- `src/grog/desktop/mt5_discovery.py`
- `src/grog/desktop/mt5_feed_probe.py`
- `src/grog/desktop/mt5_launch_config.py`
- `src/grog/desktop/mt5_process.py`
- `src/grog/desktop/mt5_startup.py`
- `src/grog/live/__init__.py`
- `src/grog/live/session.py`

### F07 — REFACTOR (3 files) — B0/B1

Packaging and ignore rules; keep lock reproducibility, separate headless core from optional legacy UI and avoid unapproved dependencies.

**Acceptance:** Baseline locked install first; resolve real dependency changes with lock update and tests; headless import without Qt/Textual; protect secrets/state from commits.

- `.gitignore`
- `pyproject.toml`
- `uv.lock`

### R01 — REPLACE (4 files) — B1/B2

Legacy CLI/settings and research example configuration lack V2 mode/account authorization. New explicit V2 runtime and config coexist during migration.

**Acceptance:** Default offline; reject unknown keys, unknown identity, live endpoints and unsafe flags. No broker order route in research/simulation/shadow; separate state per mode/account; tested legacy command compatibility until retirement.

- `config/research.example.toml`
- `config/synthetic-demo.fixture-only.toml`
- `src/grog/cli.py`
- `src/grog/settings.py`

### R02 — REPLACE (3 files) — B2/B3

V1 signal engine/pipeline and manual position journal cannot serve as order/portfolio authority. Introduce V2 intents, independent risk and broker-authoritative ledger; keep old manual facts isolated.

**Acceptance:** Unknown costs fail closed; atomic reservation+intent; deterministic dedup, partials, cancel/replace races, restart/unknown-send recovery; no synthetic/manual fill promoted to broker fact.

- `src/grog/journal/positions.py`
- `src/grog/signals/engine.py`
- `src/grog/signals/pipeline.py`

### R03 — REPLACE (3 files) — B2/B3

Legacy replay runner/session/service evaluate signal outcomes or UI playback, not an event-ordered execution account. Preserve as historical comparator until its replacement is verified.

**Acceptance:** Nonzero execution latency, bid/ask, fees/margin, order/position events, open/pending risk, pessimistic ambiguity, deterministic seeded fault scenarios and exact account conservation.

- `src/grog/replay/runner.py`
- `src/grog/replay/service.py`
- `src/grog/replay/session.py`

### X01 — REMOVE (37 files) — B1 optionalization; retirement after acceptance

Legacy desktop and Textual presentation are not V2 requirements. Remove from V2 runtime/dependency path; physical deletion is deferred pending owner-approved cleanup. Retain Git history and required control functions in headless form.

**Acceptance:** Headless CLI/status/health/controls and regression verified; inventory imports/launchers and old state access; preserve any safety invariant coverage. No GUI feature parity requirement; no source deletion in D0 or B0.

- `src/grog/desktop/__init__.py`
- `src/grog/desktop/chooser.py`
- `src/grog/desktop/diagnostics_model.py`
- `src/grog/desktop/diagnostics_page.py`
- `src/grog/desktop/display_preferences.py`
- `src/grog/desktop/form_dialog.py`
- `src/grog/desktop/frames.py`
- `src/grog/desktop/help_dialog.py`
- `src/grog/desktop/journal_model.py`
- `src/grog/desktop/journal_worker.py`
- `src/grog/desktop/launcher.py`
- `src/grog/desktop/loading.py`
- `src/grog/desktop/main.py`
- `src/grog/desktop/manual_controller.py`
- `src/grog/desktop/manual_forms.py`
- `src/grog/desktop/overview_model.py`
- `src/grog/desktop/presentation.py`
- `src/grog/desktop/probe.py`
- `src/grog/desktop/records_model.py`
- `src/grog/desktop/records_pages.py`
- `src/grog/desktop/replay_worker.py`
- `src/grog/desktop/settings_page.py`
- `src/grog/desktop/signals_model.py`
- `src/grog/desktop/signals_page.py`
- `src/grog/desktop/source_select.py`
- `src/grog/desktop/theme.py`
- `src/grog/desktop/window.py`
- `src/grog/ui/__init__.py`
- `src/grog/ui/app.py`
- `src/grog/ui/format.py`
- `src/grog/ui/forms.py`
- `src/grog/ui/grog.tcss`
- `src/grog/ui/lanes.py`
- `src/grog/ui/manual.py`
- `src/grog/ui/panels.py`
- `src/grog/ui/screens.py`
- `src/grog/ui/widgets.py`

### X02 — REMOVE (3 files) — After X01 acceptance

GUI launch and screenshot scripts only serve legacy visual workflows. Exclude from V2 deployment; physical deletion later only with owner approval.

**Acceptance:** No active deployment/CLI references; legacy regression recorded and operational status/control path works independently; preserve pinned history.

- `scripts/gold-desktop-preview.sh`
- `scripts/gold-desktop.sh`
- `scripts/r0_screenshots.py`

## New V2 capabilities and acceptance criteria

[T0](25-t0-evaluation.md) completed before B1 acceptance. GROG will implement N01–N07 as a single isolated authority, with fake execution port only through B2. NautilusTrader is a comparator, not a wrapper/dispatcher/ledger. The three additive B1.1 files (`src/grog/v2/__init__.py`, `src/grog/v2/domain.py`, `tests/v2/test_domain.py`) remain tracked separately in [24](24-implementation-checkpoint.md) as an unaccepted prototype and do not change historical V1 inventory counts.

Introduce a small, isolated V2 authority boundary within the existing Python package (provisional namespace `src/grog/v2/`). Reuse proven primitives from existing packages. Do not duplicate an equivalent implementation solely to match this illustrative layout. Final filenames and contracts follow actual source review; no empty modules or speculative dependencies. One event loop, one account and one instrument initially.

| ID / milestone | Proposed component boundary | Required implementation and verification |
|---|---|---|
| N01 / B1 | domain/events and instrument metadata | Immutable types and exact financial units, versioned canonical serialization, venue/account/mode identity and UTC availability; property tests and independent numeric fixtures; deterministic event ordering and duplicate/disorder policy. |
| N02 / B1 | data normalization, storage and feature state | Strict validation, bounded streaming/manifest and causal aggregation, clock/sequence/quality gates and explicit calendar; restart checkpoints, prefix invariance, no future values, realistic resource benchmark; Parquet conditional on measured need. |
| N03 / B2 | account valuation and ledger | Broker/simulator facts only, exact cash/equity/margin/FX/fees and position projections; independent accounting vectors, fills/partials/cash flows, no negative or fabricated quantities, variation margin, aggregate fee rounding, immutable linked corrections, conservation and independent statement reconciliation. |
| N04 / B2 | risk and reservations | Policy in 07, atomic stressed risk reservation, size floor, venue/notional/margin/liquidity and protection constraints, persistent loss limits, one-use authorization bound to immutable request; boundary/race/gap/unknown tests, no entry bypass. |
| N05 / B2 | execution port, OMS and durable outbox | Persist before send, unique correlation, dedup and full-payload conflict detection, explicit order/remaining quantity/UNKNOWN overlay, definitive outcomes only; crash before/after dispatch and acknowledgement, timeout, duplicate/reordered/late fills, cancellation/modification, corrections and reconciliation tests. Fake port only at B2. |
| N06 / B2 | deterministic account simulator | Same order/intent/risk contracts as runtime; virtual-clock order arrival, bid/ask, liquidity, latency, partials, reject/cancel, stop gap, fees/margin and close-out; independent P&L, account conservation, repeat hashes and adverse scenario tests. |
| N07 / B2 | mode/config and headless control | Offline default, explicit account/mode separation, validated policy, one state owner, persistent halt, read-only status and audit; attempts to submit outside authorized modes fail; crash/restart/lock/storage and control tests. |
| N08 / B3 | pure strategy interfaces and research runner | Frozen S2 and controls plus S1 comparator using identical simulator; exact intent validity, experiment registry and all trials, walk-forward/sealed holdout and stress results under 05/08; reject unqualified candidates. No strategy imports broker execution. |
| N09 / B4 | qualified read-only shadow adapter | Actual approved data rights and quality, reference/execution instrument distinction, heartbeat plus source age, backfill fence, decisions and hypothetical outcomes; reconnect parity, measured cost/latency and no order route. |
| N10 / B5 conditional | external demo execution adapter | Only after written Exchange/broker approval and exact DEMO account/contract identity; supported API or isolated approved MQL5 bridge, real order/deal/protection lifecycle, native tests and independent statements. Never connect a funded endpoint. |
| N11 / B5/B6 | operation supervisor and evidence | Unattended health, emergency halt/cancel/controlled reduction, alerts, backups/restore, account lease, versioned release manifest and reconciliation; fault injection and operator incident drill; no auto-rearm after unknown outcome. |
| N12 / B6 | independent qualification record | Complete frozen strategy and OOS/demo evidence required by 08, broker statement reconciliation, no unresolved safety or venue exception; independent review and owner decision. |
| N13 / B7 separate | funded-release boundary | Not part of the initial build; requires independent legal/venue/account clearance, qualification, approved funded-specific limits and explicit owner approval. No live implementation by implication. |

Add targeted `tests/v2/` suites alongside untouched baseline tests. Use fake brokers/synthetic inputs for correctness only, never as profitability evidence. Prefer simple standard-library components and the selected research stack; no extra UI, distributed service or ML by default.

## Migration and retirement gates

1. B0: exact checkout and locked V1 regression; document every failure/skip, actual RAM and swap; no source migration until known baseline.
2. T0 selected GROG ownership. After reviewed docs publication, B1 establishes domain/data boundaries and verifies the preserved candidate. Make legacy UI optional only after verifying package imports, lock and baseline tests. Do not remove UI code yet.
3. B2: prove isolated simulator, account authority, risk, durable OMS and headless controls. No external order sends.
4. B3: use frozen controls and S1 comparator; qualification may reject all strategies. Keep comparator evidence reproducible.
5. After a replacement passes its gate, record the actual path-level diff, dependency references, data preservation and owner acceptance before physical retirement. Archive via Git; never erase historical evidence or manual records.
6. B4–B7 remain governed by venue authorization, source quality, independent qualification and explicit approvals. Completion of documentation or software tests does not certify a profitable or lawful live trader.

Every implementation commit must cite its group IDs and stage, name exact paths touched, list actual test commands/results and distinguish untested claims. If a new file appears, update this inventory or successor stage record. Historical code references to old numbered specs resolve to the [V1 archive](archive/README.md), not current V2 sections.
