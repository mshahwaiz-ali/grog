# Implementation checkpoint — GROG V2

Date: 2026-12-31. Current gate: T0, after B0. This file records progress and evidence; the canonical risk, data, execution and validation contracts are unchanged. B1.1 is a preserved offline prototype (partial N01 / F01 / K01), not an accepted milestone.

## Baseline and owner evidence

- Verified remote main before changes: 23ca7cb64db0a9ebcb8fbddfb1b0e22b74787b4d; tree 72ef71a2eaff488366142b1930dbd78949d192ad.
- D0 independently verified all 176 existing non-documentation paths identical to the V1 reset baseline and all 22 original documents archived with exact original blobs.
- Owner previously reported successful locked environment synchronization with CPython 3.11.16 and desktop extras. On continuation the owner reported `.venv/bin/ruff check src tests`: all checks passed; `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q -ra`: 883 passed in 428.25 seconds. No skips or failures reported in that summary.
- B0 regression evidence is owner-reported, not independently executed here. The subsequent local output confirmed HEAD 23ca7cb64db0a9ebcb8fbddfb1b0e22b74787b4d, Python 3.11.16 and documentation-only uncommitted changes. At that time available RAM was 4.3 GiB and swap was effectively full (680 KiB free of 4.0 GiB). B0 is accepted on that evidence; resource preflight must be repeated before T0. Native V2 prototype acceptance remains open.

## Reconciliation

- Published additive prototype: d25f3f1f56e1210f9f403223d8d0d39a30a8f17b (tree 4da86b03c4fca788a9b70b40df4848ab0fd1b98c).
- Astra documentation branch: docs/astra-t0-review at 0a08690572add7a1aba2d6983d67dcda72fddfd5 (tree 981e9ed6398300ad7b28a9a0b33ea9c0199b3b99); verified common parent 23ca7cb6. Astra's branch changes only documentation. A two-parent merge preserves both histories.
- Adopt the revised T0-first roadmap and G01 draft. CPython 3.13 and NautilusTrader are candidates, not adopted dependencies. SQLite rollback journal with synchronous FULL is the initial V2 choice; WAL is conditional. Exactly one execution authority is mandatory. No further B1 work until the framework decision is recorded. No source, dependency, configuration, test or fixture changes are part of the reconciliation.
- The checkpoint moves from 20-implementation-checkpoint.md to 24-implementation-checkpoint.md to preserve the numbering of Astra's documents 20–23.

## B1.1 prototype scope (preserved, acceptance deferred)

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

1. Preserve the pushed Astra branch; synchronize local main by fast-forward only to the reconciled remote main. Confirm clean checkout, exact HEAD, unchanged V1 lock/interpreter and current resources. The unchanged B0 suite need not be repeated solely for this documentation merge.
2. Run focused Ruff and native Python 3.11 tests for the preserved prototype when practical; expected 39 tests, not yet verified locally. Record actual results. This is characterization, not B1 acceptance. Full post-prototype regression remains outstanding.
3. Obtain explicit scoped T0 authorization and run [23](23-technology.md) using disposable environments outside the V1 lock. Recheck RAM/swap, use sequential runs and enforce the stated resource budget; stop if pressure grows. Pin the candidate release and interpreter only in the isolated trial. Compare synthetic order/accounting/restart/risk-veto cases against independent expectations. No purchased data or account access.
4. Record T0 evidence and single-authority decision in the applicable docs before resuming B1. Reassess prototype reuse based on that decision; avoid duplicate domain or execution authorities. Do not mark B1 accepted before its roadmap gates.
5. Venue qualification remains a separate blocked external gate. No actual demo or funded orders. All current development is offline.
