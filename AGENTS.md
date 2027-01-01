# GROG engineering instructions (V2)

Effective 2026-12-31. The owner explicitly superseded previous manual-signal-only, S1-only, scalping and mandatory UI requirements. V2 is an autonomous quantitative gold engine. Follow the canonical specifications in [docs/00-index.md](docs/00-index.md). Preserve legacy V1 alongside the offline V2 core. Consult [24](docs/24-implementation-checkpoint.md) for current acceptance.

## Authority and boundaries

- Work from current GitHub main, inspect the tree and relevant behavior before changes; use explicit baseline SHA and maintain Git history. Follow [24](docs/24-implementation-checkpoint.md) and [25](docs/25-t0-evaluation.md). T0 was published and B1 through B2d accepted offline. Follow [33](docs/33-b3a-implementation-plan.md) for remaining gates and [31](docs/31-b3a.md) for isolated verification. Historical prompts do not reopen completed phases.
- No real-money account connections, deposits, credentials or orders without independently verified lawful venue/account eligibility, successful qualification and separate explicit owner approval. Demo mode may be built and tested only within the approved isolated demo boundary; explicitly arm a verified demo account before sending any orders.
- Never bypass Pakistan restrictions, broker terms, KYC, account mode or risk limits. No assumption that a foreign broker accepting registration is lawful. No account credentials in Git, chat output, fixtures or logs.
- No work on erp.omchouse.com, other production systems or unrelated repositories. Local Ubuntu and approved isolated demo environments only. Never use destructive commands on production. Mark terminal inspection commands with a green label and state-changing commands with a warning label outside copyable blocks.
- A documentation change does not change current runtime permissions. V1 settings, read-only reference adapters and tests continue to prohibit trading within V1; when V2 is implemented, scope legacy tests to legacy paths and add stronger V2 tests. Never simply remove safety assertions.

## Engineering discipline

1. Identify the milestone, constraints, baseline source/tests and success criteria. Audit existing modules before writing; prefer surgical changes and verified reusable primitives.
2. Work in independently verified small phases; test expected behavior, adversarial paths, recovery and regression. Report exact commands/results and remaining gaps. Distinguish source inspection, synthetic testing, historical results, shadow results, demo fills and independent approval.
3. Keep strategies pure: they emit intents, never send orders. Independent risk/OMS is the only authorized route to execution. One deterministic event ordering contract across simulator and runtime.
4. Fail closed for new exposure on unknown identity, contract, costs, margin, quote freshness, calendar, account position or order state. Preserve and supervise existing protection. No hidden fallback to live mode. Never assume rejection or fill from network timeout or quote touch.
5. Financial values use validated Decimal or integer ticks/quantity steps. Reject non-finite, inconsistent, stale or missing inputs. Use explicit UTC event and receipt times; monotonic elapsed times for deadlines; no look-ahead, future macro revisions, mid-price fills or retroactive fills.
6. Persist immutable intent/reservation before external send. Deduplicate, reconcile broker snapshots/events after reconnect, and handle unknown outcomes without blind resubmission. Broker orders/deals/positions are authoritative; manual or simulated entries cannot become real fills.
7. Keep data lineage, experiment registry, code/config/data hashes, holdout isolation and reproducible evidence. Never promote a model or relax a gate after seeing the holdout without a new preregistered study and new independent holdout.
8. No grid/martingale, increasing position size to recover losses, uncontrolled averaging or self-modifying live strategies. No claims of guaranteed returns. Stop losses do not guarantee maximum loss.
9. Prefer a small Linux-native service, one account/instrument initially. GROG owns the event loop, risk, OMS and ledger; the isolated framework comparator is not an execution path. No AI API or agent integration is required. Do not add any external model service, distributed infrastructure, cloud or UI dependency without separate scope, measurable benefit and owner approval. Offline statistical ML is a separate potential research hypothesis, never an order authority.
10. Preserve historical docs in the V1 archive and via pinned baseline links. Current specs describe intended V2 behavior unless explicitly marked observed. No invented APIs or broker eligibility. Consult official contracts and actual demo evidence.

## Read in order

Current checkpoint, product vision, architecture, roadmap, technology comparison and decisions; then the audit and research findings; then domain-specific data, strategy, risk, execution, validation and operations documents. Resolve inconsistent requirements in canonical docs first. Do not treat older V1 docstrings or historical archives as V2 requirements.

## Explicit exchange authorization gate

PMEX Rule Book 5.15(f) prohibits machine trading without prior Exchange approval. No automated PMEX orders, including demo orders, until applicable demo/account-specific permission has been confirmed in writing by the Exchange and broker. Do not infer approval from a demo login, enabled terminal setting, platform marketing or an API that accepts requests. Use local simulated execution while permission is unresolved. Do not contact brokers, create accounts or request secrets without owner instruction. See [venue gate](docs/16-execution-and-venues.md).

## Module disposition and archival boundary

Before touching a module, read [docs/19-module-disposition.md](docs/19-module-disposition.md) and its acceptance group. KEEP/REFACTOR/REPLACE/REMOVE/NEW are migration decisions, not implemented states. REMOVE means excluded from target V2 runtime; no physical deletion until replacement/retirement acceptance and explicit owner approval. Keep all existing source/tests/dependencies/config unchanged through D0/B0. Only the root AGENTS.md and canonical V2 index govern new development. Files under docs/archive/ are historical, read-only evidence; old instructions and CLI/strategy restrictions there are not V2 authority.
