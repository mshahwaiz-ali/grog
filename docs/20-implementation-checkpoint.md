# Implementation checkpoint — GROG V2

Date: 2026-12-31. Current stage: B1.1, offline instrument and quote-event foundation (partial N01 / F01 / K01). This file records progress and evidence; the canonical risk, data, execution and validation contracts are unchanged.

## Baseline and owner evidence

- Verified remote main before changes: 23ca7cb64db0a9ebcb8fbddfb1b0e22b74787b4d; tree 72ef71a2eaff488366142b1930dbd78949d192ad.
- D0 independently verified all 176 existing non-documentation paths identical to the V1 reset baseline and all 22 original documents archived with exact original blobs.
- Owner previously reported successful locked environment synchronization with CPython 3.11.16 and desktop extras. On continuation the owner reported `.venv/bin/ruff check src tests`: all checks passed; `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q -ra`: 883 passed in 428.25 seconds. No skips or failures reported in that summary.
- B0 regression evidence is owner-reported, not independently executed here. Exact local pre-pull commit, lock/interpreter and current memory/swap have not been supplied with that output. The additive B1.1 foundation is based on the exact verified remote source; no legacy source or test migration is performed. B0 checkout evidence and B1.1 native acceptance remain open.

## B1.1 implemented scope

- `src/grog/v2/__init__.py` — isolated namespace; no runtime or broker authority.
- `src/grog/v2/domain.py` — immutable instrument identity (venue, symbol, contract, optional broker/server), versioned normalization grid, explicit reference/execution/synthetic stream roles, source stamp and quote event, canonical JSON and SHA-256 identity/payload hashes, exact unit conversion and pure contiguous local arrival cursor. Reuses the existing canonical JSON, SHA-256 and source-ID primitives.
- `tests/v2/test_domain.py` — 39 focused tests for numeric boundaries, canonical identities, frozen records, metadata conflicts, same-time distinct events, repeated deliveries, invalid payloads and clock/arrival behavior.

B1.1 engineering choices: positive gold price ticks and nonnegative optional displayed sizes use signed-int64-compatible integer counts; unknown size is distinct from zero. Exact Decimal grid conversion uses integer ratios, rejects off-grid values and does not depend on ambient Decimal precision. Normalized Decimal coefficients are limited to 38 digits and exponents to +/-38 to bound normalization work; adapters must verify compatibility with actual contracts. Identifier strings are bounded and source IDs reuse the existing safe path validation. The source event key must be a defensible provider or import identity, not a timestamp. Stable event identity includes source/stream role, exact contract and source event key, excluding local receipt and arrival sequence. Normalized payload hashes distinguish identical redelivery from conflicting content, including metadata changes; durable deduplication is not yet implemented. Raw hashes record supplied provenance; only a later ingestion layer can verify the original bytes. Arrival sequence is contiguous in the local delivery log, independent of provider time. Contradictory clocks are exposed, not silently corrected; source availability can remain unknown. A locked quote is representable but has no eligibility implication.

The grid describes normalization, not an executable instrument specification: full metadata, account identity, mode authorization, fee/margin/settlement/calendar rules, eligibility and protection are not implemented. Stream roles are descriptive and grant no execution authority. Quote is the only implemented event payload; trades, bars, account/execution events and strict persisted-record decoding are subsequent scoped work.

## Verification performed

Isolated harness using Python 3.13.5 and pytest 9.0.2, with exact existing package initializer and domain ID helper blobs copied from the verified GitHub baseline. No repository checkout, package installation, broker connection, data acquisition or network access.

- `PYTHONPATH=src python -m pytest -q tests/v2/test_domain.py`: 39 passed on the final source.
- Python 3.11 grammar parsing and 100-column source checks passed. This is not Python 3.11 execution or Ruff verification.
- An initial absolute import check in the sandbox saw networking modules preloaded at interpreter startup. Comparing the import delta against the existing package initialization in a clean no-site interpreter confirmed that the V2 module introduced no UI, network, journal, SQLite or live-runtime imports. The unchanged native import regression remains required.
- Final tested source/test Git blob hashes:
  - `src/grog/v2/__init__.py`: 7fbdc7dbbe9a75f9b5a9450d8d853ab9a91ca4db
  - `src/grog/v2/domain.py`: b20e2c843b6a3fa704a74790ccf275f80a24fe3e
  - `tests/v2/test_domain.py`: 26d8f7994fc142c0bce60d021b7e2c280803ac7e

Full source lint, installed locked Python 3.11 behavior and the complete legacy plus V2 suite have not been executed on this revision. No strategy results, actual market data, execution, venue authorization or profitability evidence.

## Next gate

1. Confirm clean local main and exact pre-pull SHA, verify Python 3.11 locked environment and current resource availability.
2. Fast-forward only to the published B1.1 commit. Run `.venv/bin/ruff check src tests`, `.venv/bin/python -m pytest -q -ra tests/v2/test_domain.py` and `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q -ra`. Expect the existing 883 and 39 additional tests; report actual results, not expected counts as passes.
3. If accepted, continue B1.2: inspect existing market-data import/aggregation and clock code, implement strict record decoding, validated streaming normalization and persistent identity/arrival handling with atomic checkpoint/restart tests; follow with causal bars/features, explicit gap/clock policies and measured memory bounds. Do not claim B1 complete before the roadmap gates.
4. Venue qualification remains a separate blocked external gate. No actual demo or funded orders. All current development is offline.
