# Local paper engineering — P1 candidate

Baseline: `a096377a3fcb38b19b44ba5e8cd604cb55f6e0b7`. Owner's demo-first direction permits isolated offline engineering. This additive candidate does not change the eight accepted cards, B3a partial status, V0, G01 draft or the 72-cell cap. It does not authorize B4/B5/B6 or funded use. Canonical docs/24, 34–36 remain authoritative for formal qualification.

## Scope

The `grog.v2.paper` module uses the existing checked H1 S2(20,2) replay and synthetic account, simulator, registry, lifecycle, risk and receipt primitives. It is a finite generated exercise, not a continuously running live-price service. It does not call a provider or read any external input. All prices, times, currency, virtual cash and costs are fixture facts, not executable venue terms or expected returns. The unused forward/holdout partitions have only separate placeholder digests; no bytes exist and no release is implemented. The manifest code identity binds actual local source-file hashes (not a claimed Git tree). No configuration from V1 is repurposed. No legacy changes.

- Preflight is read-only; it verifies the bounded fixture plan, basic storage and a fresh run path. Quota is not verified. It supplies a release-bound plan digest.
- Start is create-only; it holds the existing single-writer lease and binds immutable synthetic input, the independent opening ledger, policy, registry, and existing claim envelope before replay. The operator must independently retain the `before-replay` event and `prepared` receipt from stderr outside the run directory. Never reuse or clear the run directory. No automatic resume or rearm.
- Status verifies a supplied independent registry tip and, when terminal, the original claim and receipt artifact. It is not verification of current exposure, current store integrity, or a live health monitor. An unfinished result explicitly reports unknown current exposure.
- Recover requires the exact retained plan, pre-FINISH registry and claim pins, uses the existing writer lease and `recover_trial`, and never enters replay. If the prepared terminal has already committed, inspect with its independently retained receipt tip. If any required record is absent, retain the run and investigate disarmed. Do not guess a pin from the affected store. No active-run halt or independent ongoing account supervisor is claimed here; the finite replay retains existing risk halts, and unfinished recovery contains exposure. A separate P3 must implement and qualify active operator controls without mutating completed evidence.

## Proposed verification (not yet executed)

With the locked local environment, use a fresh dedicated TMPDIR under `~/data_drive/temporary/grog` and preserve logs under `~/data_drive/test-evidence/grog`. Verify touched files with Ruff, then run only `tests/v2/test_paper.py`. Expected: preflight creates nothing and refuses an incorrect plan digest; breakout completes one reconciled synthetic round trip matching the existing known fixture cash oracle, quiet does not invent fills, duplicate start refuses, exact prepared recovery never replays, unfinished claim recovery contains risk. A native failure is evidence, not a reason to relax a control. The existing consolidated regression is not rerun solely for P1.

Example after focused tests pass (run in the repository, with its locked `.venv`; set `RUN` to a new path in the dedicated temporary directory):

```sh
.venv/bin/python -m grog.v2.paper preflight "$RUN" --scenario breakout
# Retain the returned plan_sha256 independently as PIN.
.venv/bin/python -m grog.v2.paper start "$RUN" --scenario breakout --sha256 "$PIN"
# Retain the reported receipt tip independently as TIP.
.venv/bin/python -m grog.v2.paper status "$RUN" --sha256 "$PIN" --registry-tip "$TIP"
```

Recovery, only for a verified stopped run and independently retained `before-replay` pins:

```sh
.venv/bin/python -m grog.v2.paper recover "$RUN" --sha256 "$PIN" \
    --registry-tip "$BEGIN_TIP" --claim-sha256 "$CLAIM"
```

## Dependency-ordered follow-on

1. Native P1 verification and evidence review; do not claim completion before it passes.
2. P2: multi-session single-account path with actual predecessor cash/risk and verified input/clock, rather than reset per exercise; no arbitrary dataset or seal access.
3. P3: active supervision, stop admission, unknown-state containment, durable operator controls and interrupted-process drills. No automatic rearm.
4. P4: independent store-backed statements, marks, drawdown, cash/fee reconciliation and coverage reports; do not confuse terminal receipt with present exposure.
5. P5: consolidated isolated paper UAT and disposition. External feed/demo and funded qualifications stay independent and blocked until their existing gates pass.

P1 candidate has no acceptance decision and does not modify existing canonical evidence or source. Preserve all five stashes. Do not install provider software, connect accounts, change caps, open a holdout, or contact venues under this scope.

## P1 native verification — 2 January 2027

Owner-local `73c7ded13c5d3f021da90db46132ad1d6db06390`: touched-file Ruff PASS; 4 passed, 1 failed in 1.26 s. The four passing tests cover breakout with one reconciled round trip, quiet/no invented fills, duplicate start refusal, exact prepared recovery and unfinished claim containment. The preflight test failed at its initial empty-directory assumption: `tests/conftest.py::isolated_home` is autouse and creates `tmp_path/home` before the test. The original failed run remains evidence. No indication of a launcher-created directory in that failure, but later assertions in that test were not reached.

Correction: capture the pre-existing recursive path set before preflight, require it unchanged after preflight and after rejected requests, retain the independent plan-digest rejection and invalid scenario assertions. No runtime changes, no removal of test isolation, no risk or qualification changes. Repeat only touched-file Ruff and the five P1 tests in a new scratch directory. P1 acceptance remains pending until native verification is reported.

## P1 native result and P2 implementation candidate

Owner-local `4b35d43951a186ec7776ac35fca1c6b820e6301d`: touched-file Ruff PASS, 5/5 tests passed in 1.25 s, clean main and unchanged ordered stash digest (checked by the owner command). Evidence: `~/data_drive/test-evidence/grog/p1-fix.DFQ1Yb/pytest.log`. The previous failure remains above. This is focused native synthetic engineering verification, not formal B3a/G01 acceptance or a claim of independent external qualification.

P2 (N01–N08 offline integration) introduces `src/grog/v2/paper_series.py` and `tests/v2/test_paper_series.py`, extending the internal fixture generator in `src/grog/v2/paper.py` to support fixed, separate UTC windows on one immutable synthetic contract. Existing single-window public commands and scenario semantics are intended to remain unchanged. The finite three-window roster is frozen before execution: breakout, quiet, breakout. Each window has the existing per-window capacity limits; three windows are below the unchanged 72-cell engineering cap. Initial virtual USD 100,000 is a fixture, not a recommendation.

- Create-only preflight/start, single-writer lease, release and exact roster/input digests, original child registry and receipt pins announced before/after each linked execution. No arbitrary inputs or external providers; no train or holdout bytes created. The series uses draft FORWARD registry partitions only to reuse the existing checked forward machinery, not as actual out-of-sample evidence.
- Resolve next opening cash from the pinned account chain. Reauthenticate original predecessor receipt/store and carry (including high-water and loss bases) before creating a child; the linked controller repeats verification and binds the child before replay. The unchanged risk policy/OMS executes autonomously, not an operator order script. Features rewarm in each bounded window; account cash/risk do not reset. No invented risk-day resets: retain daily/weekly bases until a proper pinned calendar is qualified.
- Existing continuous reporting verifies original store-backed financial continuity and marks across the three windows. Eligibility coverage is explicitly unavailable in this candidate; full operator reporting and independent read-only restart inspection remain P4. Gaps between windows are unscored, never presented as real returns. Expected fixture arithmetic: 100000 -> 99992.2 -> 99992.2 -> 99984.4 (two synthetic round trips, no new fill in idle window).
- A failed receipt or exception stops admission of subsequent windows. The original run remains intact. No automatic resume, active external halt or claim of current exposure. P3 will implement persistent supervisor controls and authenticated interruption recovery. Existing release-bound P1 evidence remains inspectable with its original code/environment, not by claiming equivalence after a new release.

Proposed native verification (not yet run on P2): touched-file Ruff and only `tests/v2/test_paper.py tests/v2/test_paper_series.py`. Verify P1 regression, create-only preflight, independent cash oracle, idle carry, exact complete linked report, predecessor tamper veto, failed middle-window containment, interrupted-run refusal. Preserve all logs and stashes; no full-regression rerun solely for this batch. No dependencies or gate changes. P2 is not accepted before native results.

Example with a new scratch path and independently retained pins:

```sh
.venv/bin/python -m grog.v2.paper_series preflight "$RUN"
.venv/bin/python -m grog.v2.paper_series start "$RUN" --sha256 "$PIN"
```

Retain stderr boundary events separately from the run; a partial or failed result is not permission to restart the same account. P3/P4/P5 and all external/formal qualification gates remain open.

## P2 native result and P3a operator containment candidate

Owner-local `a1aa1daabab523469535d1c0bb1171c1b8615846`: touched-file Ruff PASS, 10/10 P1/P2 tests passed in 4.17 s; clean main, unchanged ordered stash digest verified by the owner command. Evidence: `~/data_drive/test-evidence/grog/p2.tLBwbK/pytest.log`. This verifies the bounded three-window synthetic cash oracle and failure containment, not external trading performance.

P3a (N07/N08 offline operator integration; no N11 acceptance) modifies only `src/grog/v2/paper_series.py`, adds `tests/v2/test_paper_control.py` and records this stage. Reuse the existing short admission-control lock independently of the writer lease, and write a create-only admission record before each child is created. A plan-pinned, immutable halt marker prevents subsequent admissions. Even an unreadable/torn halt marker vetoes new admission; do not delete it. An already-admitted bounded synthetic window retains its normal protection, reconciliation and terminal behavior. This is **stop at the next window boundary**, not instantaneous cancellation, mid-window emergency reduction or a claim of verified flat exposure. Observational status exposes writer and halt/admission metadata only. No automatic resume, rearm or reset. A new process must not reuse a run directory.

Recovery requires the original independently retained plan digest, predecessor chain tip, current bound chain tip, exact terminal registry tips for the preceding linked windows, and active registry tip. Resolve an unfinished claim with its independently retained claim digest; this may recover a prepared terminal or commit a contained interrupted failure, never enter replay. Separately recover a committed flat terminal or link an unresolved incident using the checked existing APIs. Both acquire the exclusive writer lease, authenticate the prefix and original bound stores, retain a persistent halt, and never admit a suffix. If the pre-dispatch claim is absent, records/pins are lost or inconsistent, or a link committed without a retained response, preserve the original and investigate; no inference or automatic retry. Recovery result tips must be retained outside the affected directory. Independent inspection/checkpoint reconciliation and a more general active-window emergency supervisor remain subsequent work.

Commands (release-bound series run; retain stdout/stderr evidence independently):

```sh
.venv/bin/python -m grog.v2.paper_series status "$RUN" --sha256 "$PIN"
.venv/bin/python -m grog.v2.paper_series halt "$RUN" --sha256 "$PIN"
# Stopped original run, with independently retained pins. Repeat --receipt-tip for
# every previously linked window (omit for genesis), never derive pins by guessing.
.venv/bin/python -m grog.v2.paper_series resolve-claim "$RUN" --sha256 "$PIN" \
    --prior-tip "$PRIOR" --chain-tip "$BOUND" --registry-tip "$BEGIN" \
    --receipt-tip "epoch-01=$FIRST_TERMINAL" --claim-sha256 "$CLAIM"
.venv/bin/python -m grog.v2.paper_series recover-link "$RUN" --sha256 "$PIN" \
    --prior-tip "$PRIOR" --chain-tip "$BOUND" --registry-tip "$TERMINAL" \
    --receipt-tip "epoch-01=$FIRST_TERMINAL" --kind terminal
```

Use `--kind incident` only for a verified unresolved failed receipt. These examples depict a second-window interruption. Verify the exact retained pins and receipt outcome first. No automatic recovery from unknown or missing pins.

Native candidate verification pending: Ruff touched Python files and `tests/v2/test_paper.py tests/v2/test_paper_series.py tests/v2/test_paper_control.py`. New checks: stop at genesis, at bound admission, after link; wrong plan/claim/predecessor/prefix refusal; unprepared interruption and incident containment; committed receipt recovery; prepared terminal recovery, no replay or suffix. Retain prior native evidence and five stashes. No full regression, external provider, real-money authority, cap change or G01 qualification.

## P3a native result and P3b cooperative active-window control

Owner-local `ce0ed02883b9b19b7d00b78e93d7634ee9edd516`: Ruff PASS, 16/16 focused P1–P3a tests passed in 7.52 s, clean main and unchanged ordered stash digest (owner command). Evidence: `~/data_drive/test-evidence/grog/p3.kDhqOl/pytest.log`. Original logs retained.

P3b N04/N05/N06/N07/N08 candidate: separate `emergency-halt` from the existing boundary-only `halt`. A plan-pinned create-only emergency marker vetoes subsequent admissions and is polled cooperatively at verified receipt boundaries (including immediately before initial reservation and after a checked match/dispatch). A torn marker is also a veto. An already in-flight observation can finish; this is not a wall-clock emergency deadline, asynchronous broker cancellation, or proof of flatness. No external adapter or order route.

The checked H1 paper-only protocol binds the optional operator control in the original claim. Scored research, other protocols, S1 and event-calendar execution cannot use this callback. Before the first reservation, an observed stop aborts the trial into durable failed containment. If a send is already committed, latch the existing risk store, preserve the reservation and protection, await known ACK, request cancellation/reduction only against independent matching proof, and reconcile using the existing fixture witness and later eligible quotes. Never create a synthetic close solely because a stop was requested. Unknown or unverified states fail closed; retain the original incident. A verified flat halted terminal carries actual money and blocks the suffix. The ordinary boundary halt behavior remains unchanged.

Files: `lifecycle.py` adds a proof-checked operator closeout, `trial_entry.py` integrates a receipt-boundary veto and witness reduction, `trial_run.py` binds/validates the paper-only control in claim provenance, `paper_series.py` adds a durable emergency marker and status, `test_paper_control.py` updates its exact status assertion, `test_paper_emergency.py` adds focused predispatch, submitted-order and held-position tests. No provider, production, dependencies, strategy parameters, capacity or formal qualification changes. Native verification pending; run focused paper tests plus trial-entry/trial-run/lifecycle regression. In particular verify stop after dispatch and during exposure without manufactured cancellation/fill, preserve P3a recovery and admission behavior. Real process concurrency, delayed/absent post-stop quotes and unresolved operator incidents require further adversarial verification before P5. Independent reporting/checkpoint reconciliation remain P4.

```sh
.venv/bin/python -m grog.v2.paper_series emergency-halt "$RUN" --sha256 "$PIN"
```

This command confirms the durable request only. It does not assert cancellation, reduction, exposure or completion. Keep the original run and independently retain the resulting receipt and chain pins.

## P3b native result and P4 authenticated inspection candidate

Owner-local `7eaa516a32e89b523d240c8432cf71408d36f01a`: V2/touched paper Ruff PASS, 141/141 focused paper/trial-entry/trial-run/lifecycle tests passed in 37.70 s. Clean main and unchanged ordered stash digest verified by the owner command. Evidence: `~/data_drive/test-evidence/grog/p3b.7momQd/pytest.log`. P3b cooperative emergency behavior has native fixture evidence, not real-time or broker qualification.

P4 (N03/N07/N08 offline integration; N11/N12 qualification unchanged) adds `src/grog/v2/paper_report.py`, extends the series CLI and adds `tests/v2/test_paper_report.py`. It uses the independent plan, current chain and exact linked receipt tips retained outside the affected run. Reconstruct original policies and manifests, check admission order, bind each completed/failed receipt to original stores, independently verify original financial flows and marked drawdown via the existing continuous report. Reconstruct feature/calendar/latency opportunity coverage from the original completed development bytes in bounded temporary scratch; verify failed input bytes without replaying orders. The statement lists only authenticated flat terminals (opening/closing/gross/fees/net/submitted/trips/unfilled). Verify the recorded incident-store digest but never assert flat exposure or invent incident cash. Distinguish open binding, admission before binding, incomplete run, stopped prefix, retained incident and verified complete. Missing/changed evidence and SQLite recovery-required stores fail closed. No writes to the run by inspection; existing SQLite readers acquire locks, and the coverage calculation creates disposable scratch outside the run. Exact same release/runtime required; do not reinterpret older runs using changed release hashes.

An explicit read-only checkpoint reconciliation verifies exactly one already-linked terminal/incident beyond the independently retained previous chain tip and receipts. It requires the new independently retained chain and terminal registry tips; returns the reconstructed checkpoint pins, not an automatically trusted latest state. No automatic continuation, rearm, claim resolution, or link mutation. Retain the output outside the run. An open/unbound child still requires explicit recovery investigation; the inspector never infers current exposure. No external venue, performance endorsement, real-money authority or formal gate change.

```sh
.venv/bin/python -m grog.v2.paper_series inspect "$RUN" --sha256 "$PIN" \
    --chain-tip "$CHAIN" --receipt-tip "epoch-01=$FIRST_TERMINAL"
# Supply every linked receipt tip (omit all for genesis).
.venv/bin/python -m grog.v2.paper_series reconcile-checkpoint "$RUN" --sha256 "$PIN" \
    --prior-tip "$PRIOR" --chain-tip "$AFTER" --terminal-tip "$SECOND_TERMINAL" \
    --receipt-tip "epoch-01=$FIRST_TERMINAL"
```

P4 native candidate verification pending. Run touched-file Ruff and paper tests; additionally exercise the existing continuous/window performance, account-chain and eligibility suites. Check exact statement oracle, no original byte changes, active-writer refusal, tampered receipt/input/risk/admission refusal, interrupted and unbound admission states, incident store preservation, one-link checkpoint reconstruction without replay. Remaining P5 must exercise actual separate-process controls, delayed/absent post-stop observations and consolidated end-to-end paper operator UAT. Preserve earlier evidence and stashes; do not reopen G01 or rerun a full repository regression for this small reporting integration alone.

## P4 native result and P5 consolidated offline UAT candidate

Owner-local `b59097b51bc679ff41a58d7fc25767f65be511d9`: touched paper Ruff PASS, 61/61 paper/account-chain/continuous/window/eligibility checks passed in 17.65 s; clean main and unchanged ordered stash digest (owner command). Evidence: `~/data_drive/test-evidence/grog/p4.nFEVwb/pytest.log`. P4 verifies authenticated statement reconstruction, original-store and input mismatch refusal and checkpoint inspection on this bounded fixture scope. No independent external acceptance.

P5 (N03/N04/N05/N06/N07/N08 engineering UAT, not N11/N12 qualification): add `tests/v2/test_paper_uat.py` only, plus this record and the handoff pointer in [24](24-implementation-checkpoint.md). Runtime, dependencies, release gate, strategy and formal study limits unchanged. Test the actual CLI preflight/start/inspect journey in separate native interpreters, retaining independently announced plan, chain and receipt pins. Verify expected virtual cash 100000 -> 99992.2 -> 99992.2 -> 99984.4 with two completed trips, USD 16 fees, net -15.6 and no external entry authority. Compare original run bytes before/after inspection and refuse duplicate starts or missing receipt pins.

Deterministic, test-only spawned-worker barriers pause **after committed operations**, not by wall-clock sleeps: after one linked window, after dispatch, after a confirmed position, and after a committed receipt before chain linkage. A separate actual CLI process requests halt/emergency halt while the worker holds its lease; verify admission stop, receipt-boundary protection and cancellation/reduction without invented fills. Kill the isolated test child only at a confirmed barrier and recover from separately retained original pins. Check full dispatch/order/report/quote identity, conservative unknown reservation, immutable incident store, no suffix and no auto-resume. Recover a lost link for an already committed flat receipt without changing execution facts. Child timeout/failure must fail the test, and cleanup affects only that test worker.

Adverse variants are newly content-addressed, preregistered **test-only** synthetic bytes (not changes to production fixtures, strategy or G01). Delay the first eligible close liquidity until the last receipt, remove all post-entry bid depth, or end the stream after entry. Stop while holding confirmed exposure. Delayed close must wait for actual depth; zero depth and EOF must retain an unresolved incident with no invented close or financial terminal. Inspect via original-store verification. No external or real prices, credentials, connection, funded orders, strategy promotion or historical acceptance.

Native P5 candidate verification pending: touched-file Ruff, all paper tests and focused existing risk/lifecycle/trial-entry/trial-run/account-chain/continuous/window/eligibility regression. Preserve outputs, stash digest, current source/lock identity. No need to rerun the historical full repository solely to reconstruct previous evidence. Formal 8/15 remains unchanged; local engineering disposition requires actual P5 results. A successful result would establish the bounded synthetic CLI, not an unattended live-price paper service, market-calibrated performance, or external demo readiness. A provider-independent real-data paper runtime and an actual authorized data source are separate subsequent decisions.

## P5 native closure — 2027-01-02

Owner-local `cb031b1b6af8ca352cb6a2000eacbc05a1f2319b`: V2 and paper-test Ruff PASS; **193 passed in 62.92 s**, clean `main...origin/main`. The owner command checked the unchanged ordered stash digest before reporting this result. Evidence: `~/data_drive/test-evidence/grog/p5.PBXDkN/pytest.log`. Command scope: `tests/v2/test_paper*.py`, `test_trial_entry.py`, `test_trial_run.py`, `test_lifecycle.py`, `test_account_chain.py`, `test_continuous_performance.py`, `test_window_performance.py`, and `test_eligibility_report.py` in a new dedicated scratch directory. This is the reported native result, not a fresh independent inspection of the underlying local log. No new full-suite or physical power-loss certification is claimed.

Disposition: **P1–P5 bounded synthetic paper engineering verified (5/5)**. The ten new UAT cases establish the finite CLI operator journey, separate-process stop requests, SIGKILL after committed dispatch/position/receipt, exact recovery and no redispatch, delayed/absent close liquidity and EOF containment. The cash oracle, two trips and fees are deterministic fixture facts only. The original P1 failure and prior regression evidence remain recorded above. P5 does not qualify a strategy, establish market-calibrated returns, or close any of V0, B3a, G01, B4–B7. Formal accepted count remains 8/15. Preserve all five stashes and evidence; no repeated native test is required merely to record this docs-only closure.

## Next offline engineering: market-observation-driven local paper runtime

Owner direction: finish a useful autonomous virtual-account product before considering external demo orders or funded release. A bounded synthetic harness is not that service. The following is a dependency-ordered engineering plan, not an authorization to obtain any market feed, open an account or execute a real order.

Current source inspection at `cb031b1`:
- `paper.py::_configuration` generates fixed synthetic input and hypothetical economics. `paper_series.py` freezes three windows, resolves actual predecessor balances and uses linked trial receipts. `paper_report.py` independently inspects completed original stores.
- `boundary.py::Manifest` explicitly accepts SYNTHETIC streams only. `research_input.py::_open_epoch` verifies and projects a bounded, content-addressed partition before replay; `decision_stream.py::open_decisions` and `trial_entry.py::open_first` depend on registered research input. The research registry cannot be used as a live feed cursor with an unknowable future digest.
- `session.py` is an offline fixture controller. `trial_entry._Schedule` advances timers from observed receipts or explicit deadlines, rather than a standalone real-time watchdog. P3b stop is cooperative at receipt boundaries, not a real-time latency guarantee.
- The legacy `adapters/mt5_reference/feed.py` has read-only normalization, heartbeat and cursor machinery; it is not a V2 execution adapter or evidence of authorized data access. Existing domain `StreamRole.REFERENCE` is not equivalent to executable quote/depth data.
- Do not weaken the synthetic-only manifest, retag external observations as SYNTHETIC, invent depth or assume real contract economics. A separate local simulated account may use properly identified observations under explicit hypothetical economics, but cannot assert venue fills or qualification. If suitable data or execution assumptions are missing, reject new paper exposure or keep the source reference-only.

| Stage | Deliverable | Verification / dependency |
|---|---|---|
| M1 | Separate provider-independent market observation ingress contract, bounded durable accepted-event cursor, explicit evidence class and permission/provenance envelope; local test adapter only. | Verify schema/identity, raw hash, source role, UTC/receipt and monotonic timeout distinction, duplicate/conflict/gap, freshness and restart/capacity behavior. No trade route and no external input acquisition. |
| M2 | Incremental causal feature/decision loop plus simulated account supervisor. Reuse existing risk, OMS, protection, accounting and statement primitives; design only the necessary adapter around their existing synthetic/research contracts. | Compare accepted prefix to existing deterministic fixtures; reject catch-up entries, unknown economics/depth, stale clocks, queue overload, and lost ownership. Test independent watchdog when there is no quote; halt without invented fills. Keep one account/one instrument and no external execution transport. |
| M3 | Complete local operator journey: strict config, create-only identity, restart/reconciliation, persistent stops, durable event/statement evidence, bounded service controls. | Separate-process end-to-end tests using local permitted test input, crash/reconnect, storage errors, no new risk on uncertainty, no automatic rearm. Reuse P1–P5 evidence, test deltas, then consolidated UAT. |
| M4 | Actual market-data paper exercise, only when a suitable source and explicit local simulated instrument/economics are verified. | Independently verify rights/terms, quote semantics, data/depth/clock quality, coverage and hypothetical cost assumptions before connecting/using that source. Retain original provenance and qualify the paper runtime separately. No actual broker order, account opening or funded release. |

M1 is the next proposed implementation assignment for Milo. Do not build additional research scoring modules or rerun completed synthetic exercises simply to advance a progress count. External source choice/rights discovery is a separate dependency, not a reason to block isolated M1–M3 development. PMEX, MT5 and IBKR remain conditional options, not dependencies. Formal G01 capacity, freeze, sample requirements and B4–B7 remain governed by 08, 16, 21, 33 and 36. Independent review/owner decision are required for their respective acceptance gates.

### M1 observation ingress candidate — 2027-01-02

N02 / F02 reuse, demo-first isolated M1 (not a formal acceptance card). Add `src/grog/v2/market_ingress.py` and `tests/v2/test_market_ingress.py`. Reuse the existing schema-1 quote, canonical decoder, exact instrument grid, source role, raw digest, arrival cursor and injected UTC clock; preserve the synthetic-only manifest, V1 reference adapter and all risk/OMS/accounting paths. A separate create-only `.grogmarket` SQLite DELETE/FULL journal pins one stream, grid, local-test evidence and policy; every well-formed delivery is committed with its cursor, status and chain. Duplicate facts do not refresh, source sequence gaps/conflicts and identity/clock faults latch, catch-up/stale/flagged quotes remain historical. Strict contiguous source sequence is required; a source without a defensible sequence mapping is not supported. A malformed envelope, local arrival gap, future local receipt or storage error raises without committing an invented event; the later supervisor must halt on such failures. The test-only evidence envelope has explicit provenance and permission digests but cannot enable external admission. Reference, execution and synthetic stream roles retain their meaning; no receipt is an execution authorization or proof of real depth.

Bounded retention: at most 4096 deliveries per original, raw <= 16 KiB and canonical quote <= 64 KiB; no deletion/rotation or silent truncation. Full stores refuse further delivery and report no fresh data. Open replays all retained receipts; bounded reads are pinned by sequence and chain. The digest checks detect inconsistent custody, not a malicious rewrite of the entire store without an independent anchor. Freshness is ephemeral, uses injected UTC and monotonic clocks and never resumes from replay; it is not a persistent stop, independent watchdog, cross-process lease or strategy gate. Those belong to M2/M3. No network, credentials, broker, external feed, order route, invented depth, synthetic manifest change or actual-market claims.

Focused native verification pending: `ruff check src/grog/v2/market_ingress.py tests/v2/test_market_ingress.py` and `python -m pytest -q tests/v2/test_market_ingress.py tests/v2/test_domain.py` (existing decoder/ingest coverage to be included if affected). Source candidate only: GitHub connector inspection; no native runner or repository checkout available here. M1 is not verified until actual results are recorded. M2 must consume a verified prefix and use existing feature/risk/OMS/accounting contracts; independent no-quote watchdog, reconciliation and rotation remain open. P1–P5 evidence, 8/15 formal acceptance and V0/G01/B3a–B7 remain unchanged. Real-money HOLD.

### M2a incremental H1 decision candidate — 2027-01-02

Add `market_decisions.py` and focused tests without changing existing research, strategy, risk, OMS or accounting modules. Consume the original M1 local-test journal, replay and verify its bounded prefix before use, enforce sequence/chain continuity and reject a concurrent cursor advance. Reuse `DecisionFeatures`, `Bar`, `SessionWindow`, `EventCalendar.state_at` and the pure H1 `decide` contract. Bid bars close only on a later accepted observation; preserve scheduled short tails and actual receipt timestamps, never flush at EOF or synthesize empty bars. For the initial deliberately narrow local fixture, require the first observation exactly at the configured full-bar start, cap scheduled bars at the M1 delivery bound, and reject an unexplained missing full bucket, out-of-calendar input, unknown source flags and stale CURRENT delivery. Explicit CATCHUP can warm the features but cannot emit a proposal; reopening rebuilds without emitting prior proposals. Actual data sources that cannot provide those initial guarantees need a separately verified adapter/epoch-start contract.

Only a fresh, current finalized frame with known calendar/session horizon and positive displayed bid/ask size may produce a diagnostic flat-account counterfactual; reference streams never propose entry. No account state, risk authorization, hypothetical contract/fee evidence, execution request or fill is created. Expose a no-quote watchdog check callable separately from arrival, and latch on stale observations, cursor/clock/storage faults or live-to-catch-up transition. This is still a serialized in-process consumer; the independent scheduled watchdog, cross-process lease and persistent control state are not yet supplied. A fresh quote following restart can produce a new diagnostic proposal, never rearm trading.

Focused native tests pending for M1/M2a: `ruff check src/grog/v2/market_ingress.py src/grog/v2/market_decisions.py tests/v2/test_market_ingress.py tests/v2/test_market_decisions.py`; `python -m pytest -q tests/v2/test_market_ingress.py tests/v2/test_market_decisions.py tests/v2/test_domain.py`. The 100-bar comparison builds the expected bars independently and compares existing exact decision frames. Additional cases cover depth, reference roles, calendar, replay, timeout without arrivals, gaps, partial starts and short tails. GitHub main inspected; connector-only development, local checkout inaccessible and no repository CI workflow found. Do not infer native PASS. M2b still needs an authenticated local paper accounting/OMS context, non-research simulated observation adapter, explicit hypothetical economics and actual independently scheduled supervision. Do not pass market quotes to synthetic-only proof routes or forge synthetic manifests. Formal 8/15 and all external/funded gates unchanged.

### M2b1 local-paper admission candidate — 2027-01-02

Add `src/grog/v2/market_admission.py` and extend M1/M2a receipt and decision interfaces and their focused tests. Separate the original-journal observation proof from the synthetic B1 Manifest. `verified_tail` returns the actual committed final receipt and replayed state in one read transaction; check the full receipt, not only a caller-supplied digest. The decision consumer retains only its latest in-process current diagnostic, invalidates it on a new observation/health loss, and now requires known source availability even during feature warm-up. Existing local fixtures explicitly supply source availability. Existing synthetic research interfaces remain unchanged.

A separately declared hypothetical economics pin binds the existing exact Book/Policy/Friction contracts. Verify LOCAL_TEST custody and original stream role, complete matching instrument grid, known source availability, verified original tail, current receipt age, valid contract/session and price bounds, and reference-source restrictions. The read-only first-entry preview checks the exact current H1 proposal, as-of calendar/session cutoff, explicit execution latency and depth haircut, and the original empty opening ledger. Reuse the existing pure risk capacity, profile and reservation calculation rather than a second financial authority. Output only a diagnostic preview, not a Request, Snapshot, approved token or fill. Counterfactual armed/lease/protection flags exist only inside the preview to calculate capacity; they do not establish actual runtime authorization. Zero stressed liquidity returns no feasible quantity. Nonempty or foreign ledgers are not supported by this opening boundary. No actual broker data, credentials, external source admission, gate mutation, reservation, simulated dispatch or ledger write occurs. Replay verification on preview is intentionally bounded, not a measured continuous matching loop.

Native focused Ruff/pytest still pending for M1, M2a and M2b1. Added cases for source availability, opening capacity, ledger immutability, preserved fixture roles, depth haircut, stale/forged tail, wrong grid/ledger and reference/timeout veto. Source inspection confirms the existing Lifecycle and risk reconciliation accept only B1 Manifest; do not fabricate a synthetic manifest or bypass its checks. Next M2b2: verify these candidates, then connect a distinctly typed local-observation proof to existing Gate/Lifecycle transactions with durable source binding, independent statement reconciliation, actual scheduled watchdog and persistent halt. One-cycle entry/close first, then verified continuous account rotation. No new acceptance points; P1–P5 original evidence, 8/15 and all external/funded gates unchanged.

### M2b1 verification-boundary correction — 2027-01-02

Static source review identified that the prior `checked_current` evaluated the tighter risk/friction age at receipt time while the ingress watchdog allowed its own, potentially longer, age limit. A diagnostic preview could therefore survive past the tighter economics deadline. Narrow freshness at both current-receipt validation and final preview return using the minimum of ingress/risk/friction age, the actual UTC and monotonic elapsed time, the original receipt sequence/chain, and an exclusive session/entry-latency/calendar-change horizon. The freshness sample follows the store snapshot; a narrower failure invalidates ephemeral freshness. This is deliberately conservative, not a runtime arm or a matching authorization. New counterexamples exercise both wall and monotonic progression, an exclusive deadline, attempts to widen ingress limits, and stale receipt identity. No research, risk, OMS or accounting behavior was changed.

M1–M2b1 native verification remains a genuine prerequisite to the execution-bearing M2b2 increment. Current GitHub push runs and combined status checks were empty; the analysis container has Python 3.13 and pytest but no checkout of the owner repository, no Ruff on PATH and cannot resolve github.com. Use a single owner-local focused verification for the accumulated market path and adjacent reused contracts; retain the prior P1–P5 evidence and five stashes. No historical full-suite rerun, external feed or funded activity requested. Formal acceptance remains 8/15. This is a source correction, not evidence of native PASS.
