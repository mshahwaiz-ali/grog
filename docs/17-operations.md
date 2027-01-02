# Operations, recovery and security

## Deployment profile

Initially owner Ubuntu host, Core i5, 16 GB RAM. Separate Git checkout, pinned dependencies, dedicated unprivileged process/account and state directory per mode/venue/account. No production ERP access. Research can run offline; avoid heavy analysis concurrent with active demo. systemd user service is a later qualified option, not installed now. No active-active multi-instance runtime. Use exclusive account lease and process lock; loss or uncertain lock halts new risk. An unexpected restart is disarmed until reconciliation and explicit rearm. No automatic switching to funded endpoints.

## Configuration and secrets

Versioned strict config, reject unknown keys/modes, non-finite inputs and unsafe limits. Every run records immutable config hash and strategy/adapter version; no hot changes to risk or strategy during active session. Explicit account/server allowlist and DEMO proof, not account name heuristic alone. Offline default, no live credentials in demo deployment. Secret storage via owner-controlled restricted local files/environment or OS credential store; permissions least privilege, no secrets in commands/logs/reports/Git, redact connection payloads. TLS verification for supported APIs, local bridge authenticated and restricted to dedicated loopback/IPC if needed. Fail closed if required capability or identity cannot be verified.

## Startup and runtime

Preflight code/config, mode/account, lease, clock/NTP, disk and DB integrity, instrument metadata/calendar, data and broker health, current orders/positions/fees/margin, state replay/reconciliation and protection. Keep explicit disarmed/armed/halted/reconciliation-required states. Persist risk high-water and session baselines, incident and halt reason. Heartbeats and watchdogs measure feed, adapter, event backlog and process health separately; no heartbeat-only market freshness. Use monotonic elapsed time for timeout. Bound queues and retry with backoff only for safe reads or verified idempotent operations. Never drop execution events to reduce backlog; stop entries and reconcile on overload.

## Failure behavior

- Network outage/stale data: halt entries, cancel known pending entries if safe, retain server protection, alert; recover only after authoritative reconciliation.
- Unknown send/modify/cancel outcome: latch uncertainty, don't resend or assume flat; query and reconcile.
- Missing protection or risk breach: execute tested risk-reduction procedure for known exposure, alert, reconcile; escalate to owner/broker manual emergency if unavailable.
- DB/disk failure: halt entries; preserve existing broker protection and alert. No external entry send if durable intent/reservation cannot be committed. Reconcile before restarting.
- Crash/power loss: no assumption about account state; recover ledger and outbox, reconcile broker and pending intents, verify stops and limits before arm.
- Shutdown: halt entries, handle pending orders per policy, preserve protection and report verified exposure; stopping process is not flattening.

## Observability and evidence

The offline paired operator candidate (see [02](02-workflows-and-ux.md)) observes the writer lease and persistent stop/admission/checkpoint metadata without claiming account or storage integrity. Its stop is serialized at the next cell-admission boundary, not an emergency active-position control. A malformed existing stop marker blocks further admissions; a failed marker creation reports failure and cannot guarantee that a separate running process has stopped. Keep the original plan and independently retained checkpoint digests. Explicit recovery may link only a proven committed original terminal or an explicitly selected, already halted unresolved incident; no rearm, fabricated flatness, or implicit retry. The stop/recovery increment has owner-local targeted PASS at c31b245. The next candidate exposes optional boundary pins on stderr before downstream operations; retain the stream independently. Explicit claim resolution verifies the original claim digest under the registry lease and uses native prepared-receipt recovery or halted uncertainty containment. Checkpoint reconciliation verifies one original already committed link and may publish a missing checkpoint without changing the account stores. A corrupt existing checkpoint remains retained and blocks publication. No recovery action resumes execution. O4 owner-local split-run tests passed at c791c19 and 00db678 after correcting the synthetic-fill interruption hook. Final-tree regression and independent R3 review remain pending; neither increment establishes actual power-loss durability or unattended supervision.


Structured append-only audit events with UTC, monotonic timing where relevant, account alias, mode, instrument, intent/order/deal IDs, reason codes, versions and data lineage. Metrics: quote/account age, sequence gaps, decision/order latency, execution costs, errors/retries, outstanding/unknown orders, protection and exposure, equity/drawdown, CPU/RAM/disk and reconciliation age. Alerts deduplicated and delivery tested before unattended demo. Separate operational logs from authoritative ledger; rotate logs safely without deleting evidence. Access control and privacy for account data.

## Backup, restore and release

Use SQLite consistent online backup/checkpoint procedure, immutable data manifests, hashes and encrypted/restricted backups as needed; do not just copy an active WAL database file. Verify restore in a disposable path and compare ledger/projection, event IDs and risk state. Additive migrations with pre-migration backup and failure rollback; no rewriting historical execution facts. Retain evidence under venue terms. Release manifest: exact commit/lock/config/schema, data and strategy versions, tests and known limitations. Upgrade only disarmed with verified exposure/protection and recovery plan. Rollback must not roll back broker history; reconcile actual account before rearm.

Operator runbook must document explicit halt-new-risk, cancel known entries, controlled flatten, broker manual emergency route, incident contact, restoration and independent approval procedure. Initial development has no installed service, alert provider or broker account.

Use a separate V2 rollback-journal database. FULL was the isolated T0 recovery baseline; SQLite documents that FULL in DELETE mode may lose the most recent transaction after power loss depending on filesystem. The accepted offline paths in risk, ledger and ingest check DELETE and FULL. The [process interruption evidence](29-b2c.md) and [backup exercise](30-b2d.md) do not establish physical power-loss durability. Evaluate EXTRA and prove storage behavior, disk-full response and recovery before relying on durable external dispatch. Use the [isolated regression procedure](31-b3a.md) for development. WAL remains conditional on the measured and safety gates in [23](23-technology.md). The five successful synthetic recovery probes do not certify physical power loss.

## Bounded local-paper supervisor (M3b candidate)

The Python entry point `grog.v2.market_supervisor.run_local_supervisor` owns a preflighted `MarketDecisions` instance with its original `StepClock`, a bounded `LocalInbox`, explicit timing limits, the current verified preview digest, and explicit local arm. Start from the existing verified warm-up/current proposal and original empty local ledger; producer input consists of normalized scheduled LOCAL_TEST observations only. The supervisor is synchronous and owns the financial state transitions under the existing lease. Do not mutate the logical clock or journal from a producer. Seal the inbox on EOF; request stop to allow bounded later closeout quotes; the independently persisted M3a `operator_halt_local` remains the durable veto. A completed outcome requires the original independent terminal publication. A contained outcome or raised failure is not proof of flatness. Inspect original stores, retain outstanding reserves/protection and unconsumed input, and use the explicit M3a lease-scoped containment or prepared flat recovery APIs only. Never rerun the same claim to submit again.

The pacing loop waits independently of observations, rejects a receipt behind logical time or beyond the lag bound, and checks timer overrun at boundaries. It is not a hard real-time process watchdog, external connector, installed service or permission to acquire data. Native deterministic pacing tests and subsequent measured OS/runtime qualification must pass before describing it as an operational unattended service.

## Standalone local-market launch (M3c candidate)

Use a new directory under the owner's dedicated local temporary/evidence area and retain the preflight SHA-256 independently. The following invocations are examples from an activated repository virtual environment, not evidence of execution:

```sh
python -m grog.v2.market_cli preflight "$run" --scenario protective-stop --step-ms 2000
python -m grog.v2.market_cli start "$run" --scenario protective-stop --step-ms 2000 \
    --sha256 "$pin" --arm-local-test
python -m grog.v2.market_cli status "$run" --sha256 "$pin"
```

The path must not exist for preflight/start; set `run` to the intended new directory and `pin` to the exact returned `plan_sha256`. Keep stdout/stderr and the original run directory. The generated protective-stop fixture should close with a checked terminal ledger; the separate `open-eof` fixture deliberately leaves open exposure and must exit nonzero, retain reservations and report reconciliation required. All values and timing assumptions are hypothetical, explicitly local-test only. During execution a separate terminal can invoke `halt` with the same path/pin. SIGINT or SIGTERM requests bounded closeout at the next controller boundary. For an abandoned run use `contain` under the exclusive lease; `recover` completes only an original independently prepared flat publication. Never rerun start against the same directory or interpret an unfinished outcome as flat. Preserve exact source release/lock/runtime and all original inputs/stores. This CLI does not install an OS service, fetch market data, enable broker orders or certify actual OS pacing.

## Original market sample assessment (M4a candidate)

The read-only command is `python -m grog.v2.market_review "$sample_dir" --sha256 "$review_pin"`. Use a separate private local directory outside Git, containing an independently pinned canonical `review.json`, `sample.jsonl`, and opaque original documentation files named `rights.evidence`, `provenance.evidence`, `mapping.evidence`, `clock.evidence`, `calendar.evidence`, `economics.evidence`. Do not include account credentials or secrets. The first two documents are mandatory; the other four may be missing and must be represented by JSON null in the manifest. Their hashes establish byte integrity only, not their validity. The canonical manifest is sorted compact ASCII JSON followed by a newline; its SHA-256 is retained separately before assessment.

The manifest fields are exactly: schema (`market-sample-review-v1`), sample_sha256 (whole JSONL file), source_sha256 (digest of the canonical SourceStream record), grid_sha256 (InstrumentGrid fingerprint), role (REFERENCE or EXECUTION as originally documented), first_source_sequence, start_ms and end_ms (half-open original receipt-time capture window), min_rows, max_gap_ms, max_age_ms, max_spread_ticks, and evidence (object with the six documentation names above as keys and SHA-256 or null as values). Pin the quality limits and scope before inspecting results. Each sample row is a canonical JSON array of three strings: original normalized schema-1 quote record, lowercase hex of the original raw source bytes, original quote payload hash; one newline-terminated record per delivery in original arrival order, starting local arrival sequence 1. No provider file format or semantic mapping is implied. The sample is limited to 4096 deliveries and 16 MiB; each original evidence file is capped at 4 MiB. Do not invent missing source clocks, sequence, depth or feed metadata to fit the format.

The report exposes technical defects and evidence hashes checked without outputting quote payloads. A zero process exit means only its pinned technical tests passed and required evidence files were present. `qualified`, `rights_verified`, `mapping_verified` and `external_entry_enabled` remain false. No connection, paper launch, external-source permission, research acceptance or broker execution follows. A genuine sample and independent documentation review are prerequisites to further source integration. Preserve original input and report privately, including failed checks.

## Raw-first bounded quote capture (M4b1 candidate)

The Python API `grog.v2.market_capture.capture_sample` takes the original private plan directory, a new output directory, independently retained plan hash, matching `SourceStream` and `InstrumentGrid`, finite authorized raw-byte iterable and reviewed mapper returning `SourceQuote`. No installed provider client is supplied. The original `capture-plan.json` is canonical newline-terminated JSON with exact fields: schema (`market-capture-plan-v1`), review (the M4a manifest without sample_sha256), max_rows (between min_rows and 4096), max_clock_drift_ms (nonnegative), clock_mode (SYSTEM or INJECTED). Pin the original rights, provenance, mapping and clock documents and any supplied calendar/economics documents before capture. SYSTEM samples actual local UTC and monotonic clocks at iterable yield; INJECTED requires both explicit clocks and is for controlled tests. Neither establishes source-specific timestamp correctness. The caller must ensure lawful input, original raw-message framing, bounded read timeout, cancellation and no credentials in captures. Do not pass an unreviewed network adapter.

Keep the create-only private capture directory and independently retain the returned plan_sha256 and seal_sha256. Do not restart or overwrite a partial capture. Inspect a completed original with:

```sh
python -m grog.v2.market_capture "$capture" \
    --plan-sha256 "$plan_pin" --seal-sha256 "$seal_pin"
```

The inspector validates original capture linkage and invokes M4a technical quality review. Each raw/normalized log is capped at 16 MiB; raw messages at 16 KiB. Invalid or interrupted capture has no final seal and requires original-evidence investigation. A zero review exit is not admission. Do not relabel data, fabricate source facts or use capture as a trading input until the separate source and runtime qualification gates are met.
