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
