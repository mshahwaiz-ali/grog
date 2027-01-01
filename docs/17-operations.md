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
