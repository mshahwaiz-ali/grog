# Next offline implementation · from synthetic cells to a defensible experiment

## R2 · Existing evidence crosswalk and remaining gaps (1 January 2027)

Use the R0 passing baseline and R1 split-run evidence in [24](24-implementation-checkpoint.md); do not repeat unchanged checks at every editing step. Run the changed behavior and immediately affected interactions; R3 independently consolidates the complete final tree. The following is a source/test crosswalk, not a claim that every item was executed in one study or that B3a is accepted.

| B3a / R2 requirement | Existing test evidence | Evidence boundary |
|---|---|---|
| Pure causal H1 strategies, no strategy dispatch | `test_strategy.py::test_future_append_invariance` (all four rule types), `test_no_risk_or_execution_imports_in_strategy`, `test_independent_exact_indicator_oracle` | Decision identities and exact synthetic arithmetic |
| Frozen S1, gap/sequence failure, provenance and seal exclusion | `test_s1_replay.py::test_prefix_and_fail_closed_on_bad_sequence`; `test_research_input.py::test_future_append_preserves_prefix_not_input_seal`, `test_segments_drive_decisions_walk_and_reject_holdout`, `test_registration_and_file_pins`; `test_research.py::test_data_boundary_rejects_before_yield` | Synthetic development only; no holdout read |
| Complete attempt accounting and capacity rejection | `test_trial_inventory.py::test_all_cells_retries_missing_and_cross_cell_lineage`; `test_trial_study.py::test_synthetic_h1_matrix`, `test_full_h1_matrix_is_blocked_before_any_claim`; `test_study_roster.py::test_roster_preflight_does_not_shard_or_drop_missing_cells` | 72-cell fixture retained (60 complete, 12 failed); full 672-cell design blocked |
| Actual filled paired paths and independent carry | `test_paired_forward.py::test_filled_pair_carries_independent_cash_and_restarts_without_writes`, `test_paired_incident_after_realized_loss_blocks_only_affected_role`, interruption cases; `test_s1_scored_report.py` | R1 original receipt/gate/chain identity; synthetic fixture only |
| Actual fee/cash reconciliation and missed opportunities | `test_economic_oracle_integration.py`, `test_opportunity_report.py`, `test_opportunity_valuation.py`, `test_continuous_report.py` | Distinguish observed realized cash from hypothetical missed outcomes |
| Comparable stress versus strategy and no incomplete inference | `test_stress_pairs.py`, `test_paired_inference.py`, `test_scenario_inference.py`, `test_study_criteria.py` | Missing/incident results are excluded from scoring, retained in inventory |

Nine criteria still deliberately report insufficient in `study_criteria._assessment`. Do not promote them from separate passing fixtures or caller assertions. Same-run evidence or an explicit exclusion remains required:

| Criterion | Evidence or exclusion |
|---|---|
| `s1_comparability` | R1/common-scored paired fixture proves mechanics, not matching the full G01 roster. Exclude unmatched cells from inference. |
| `fee_replay` | Fixed-fill sensitivity is already distinguished from causal replay. The new causal changed-fee fixture in `test_trial_run.py` verifies independently registered fee changes against identical input, including resizing and exact ledger charges; owner-reported PASS at 7117409. Full same-study coverage remains open. |
| `venue_cost_calibration` | No empirical venue economics or executable historical feed; external blocker. |
| `combined_faults` | Individual synthetic lifecycle faults exist. The precommitted gap plus vanished-liquidity fixture has owner-reported targeted PASS at 04680dc3. A full combined severe scenario tied to the original study is not verified. |
| `monetary_opportunity` | Separate synthetic reference tests; no same-study counterfactual coverage. Do not credit ledger or qualification. |
| `economic_feasibility` | Independent synthetic statement/reservation tests; venue-specific FX/collateral/minimum size still unknown. |
| `operational_safety_review` | R1 mechanics are synthetic; independent safety review and later operational rehearsal remain open. |
| `frozen_protocol` | `synthetic_freeze_record` is a content-addressed draft planning artifact. It binds the roster, declared metadata and budgets, records all unresolved freeze fields and never authorizes execution. Actual G01 remains draft. |
| `sealed_sample` | Seal metadata only. Independent release is prohibited; no read or qualification. |

R2 candidate adds the versioned freeze record to the existing `study_roster.py` (no separate diagnostic module). `test_synthetic_freeze_record_*` exercise canonical serialization, the 672-cell visibility / 72-cell guard, changed declarations and holdout-key refusal. The causal changed-fee fixture reuses the existing trial builder; it is a synthetic comparison, not calibrated fee evidence. The owner reported all three new tests passing across the original and corrected runs at 7117409; retain the generated JSON with the run evidence. The next increment adds a precommitted gap plus vanished-liquidity test in test_trial_entry.py and winning/losing original-fill checks against the independent economic statement oracle in test_trial_run.py. Owner reported the three cases passing and Ruff passing at 04680dc3; retain their original logs. Do not rerun unchanged R2 tests before the R3 consolidation. No changes to thresholds, study authority or historical evidence. A bounded synthetic dossier cannot substitute for the blocked G01 study; full combined stress, wider venue-calibrated causal fees and same-study evidence are explicit exclusions. Independent R3 review and acceptance remain separate.

## 1 January 2027 · Execution order for Milo

This sequence supersedes the order of the December batches below. Retain their technical checks as references. Start at the first unverified gate in [24](24-implementation-checkpoint.md). Use [32](32-v2-reassessment.md) for product scope and [18](18-research-findings.md) for strategy priorities. No new cards. Offline synthetic work only until a separate gate opens. No automatic permission to publish.

**Verification convention.** Paths are relative to src/grog/v2 and tests/v2. For each row, run the named tests as a single focused invocation in the isolated environment from [31](31-b3a.md). Add the proposed tests before relying on a behavior. Use Bash brace expansion as shown. Keep a fresh base per invocation. Include touched-file Ruff and diff checks, original input/output hashes, failure traces and remaining blockers in the handoff. Repeat a full suite at integrated acceptance or after cross-cutting changes. Never run live operations from these commands.

⚠️ Local checks write disposable state. Define this function only inside the provisioned shell in 31 after the environment exports. Each call uses a new directory.

```bash
grog_verify_batch() {
    local batch
    batch=$(mktemp -d "$run/batch.XXXXXXXX") || return 1
    .venv/bin/python -m pytest -q -ra --tb=short -o cache_dir="$batch/cache" \
        --basetemp="$batch/tests" "$@"
}
```

### R0 · P0 restore the baseline (verified at 8cda906)

From the exact failed tree and documentation delta, inspect all failure groups in 24. Align only the linked interruption hook with trial_run, keep paired_forward incident retention intact. Verify the storage preflight and run the focused and consolidated commands in 31. No deletion, skip expansion, changed exception handling or risk edits. Require zero failures, explained skips, stable stash IDs and a clean publication boundary. Investigate residual failures before advancing to R1.

### R1 · P0 prove the paired engine trades and resumes (next)

Requires R0. Reuse paired_forward, linked_scoring, account_chain, trial_entry, trial_run, recovery_pin and the native filled builders in test_linked_scoring and test_s1_repeat. Drive freeze_paired_forward and run_paired_forward directly. Do not assemble a successful report by invoking each cell manually.

1. Precommit a bounded synthetic pair with sufficient common warm-up. Produce a filled H1 and idle S1 epoch, a later repeated S1 fill path and at least one net loss with fees. Exercise a permitted transition and explicit gap. Match independent expected ticks, quantities, fees, closing cash, peak, day/week bases and next risk size per role. Reject adjacent same-contract splits while unsupported.
2. Start a fresh process with original stores and pinned metadata. Reconstruct only verified evidence, compare against uninterrupted chronology and economic results, and verify report-only reinspection leaves originals intact. Inject failures before claim, after binding, after terminal commit before link and after link. Recover only proven terminals through existing recovery. Quarantine open or uncertain work. Never discard a directory or replay a possible fill.
3. Fail one role only after divergence. Check the blocked suffix, retained loss and healthy role's continuation. Reject substituted receipts, missing predecessors, stale tips, changed seal and extra cells. If a test already passes, retain the evidence and avoid a new abstraction. No strategy, capacity or eligibility changes.

⚠️ `grog_verify_batch tests/v2/test_{paired_forward,linked_scoring,linked_forward,linked_recovery,linked_incident,s1_repeat,epoch_continuity}.py`

Exit to R2 only on exact reconciliation, no duplicates and deterministic refusal of uncertain state. A quiet run or symmetric bad input alone is insufficient.

### R2 · P0 assemble the B3a evidence and stop expanding diagnostics

Requires R1. Reuse strategy, s1_replay, management, research, research_input, trial_study, trial_inventory, study_roster, eligibility_report, missed_opportunity, continuous_performance, paired_inference and study_criteria. Map each [22](22-chat-build.md) requirement to a test and a retained artifact. Close only demonstrated gaps.

- Exercise flat, EMA, momentum, S2 and pinned S1 on causal synthetic prefixes. Append future extremes, corrupt a sequence, change a pin and attempt a forbidden partition read. Require identical preceding decisions, no direct order path and a complete attempt inventory including failed, idle and blocked work. Compare like-for-like friction separately from stress.
- Tie decisions to admissions, submitted quantities, partials, fills, charges and marks. Compare one winning and one losing path against independent statements. Explain missed fills separately from unsubmitted observations. Keep hypothetical monetary estimates outside the ledger. Refuse inference on incomplete or non-comparable coverage. Reuse the cost and economic checks below.
- Trace the nine unresolved study_criteria checks listed in [32](32-v2-reassessment.md) to same-run evidence or explicit exclusions. Keep synthetic outputs unqualified.
- Produce a versioned synthetic freeze record and list every unresolved [21](21-first-study.md) field. Verify complete 672-cell visibility and rejection against 72 **before execution**. Smaller independent fixtures are engineering checks only. No splitting, truncation, seal access, ceiling change or substitution for the planned study.

⚠️ `grog_verify_batch tests/v2/test_{strategy,management,research,research_input,trial_study,trial_inventory,study_roster,s1_scored_report,opportunity_report,opportunity_valuation,continuous_report,paired_inference,study_criteria,economic_oracle_integration}.py`

Exit to R3 with a reproducible synthetic dossier or name the exact missing invariant. Do not build another valuation model to fill unknowns.

### R3 · P0 independent B3a decision

Requires R2. A reviewer independent of implementation uses the pinned tree, original artifacts and existing 19/22 acceptance tests. Recompute cash, stress, carry, exclusion counts and ledger identity independently. Repeat one cold restart and one attempted seal violation on synthetic fixtures. Measure wall time, memory, disk and inodes. Run the consolidated procedure in 31 once. Compare the attempted roster with the registered one. No self-certification.

Separate proof of strategy mechanics from the requirement for a frozen study. If the required freeze or feasible scope is missing, record B3a as partial and escalate the specific decision. Do not redefine the card. Only dated independent evidence and owner acceptance change 8/15. Proceed to historical work only with R3, V0 and an approved feasible protocol. Internal operator rehearsal can proceed separately within authorized synthetic scope.

### O · P1 one headless workflow, offline only

After R1, reuse session.run/status/halt/recover with the paired controller, risk.Gate, lifecycle, ledger and management. Retain scripted scenarios. Add the smallest entry point needed to select a pinned synthetic plan, preflight storage, mode and identity, start once, inspect health, halt entries, reconcile and export a checked statement. Avoid a parallel OMS, dashboard or network client. Use [02](02-workflows-and-ux.md) as operator contract.

⚠️ `grog_verify_batch tests/v2/test_{session,watchdog,lifecycle,management,trial_crash,paired_forward}.py`

O source increment adds the existing session's preflight and checked export plus paired prefix inspection; local verification is pending. Require cold-start to closed statement without hand-edited state, readable halt reason, one writer, stale quote refusal, gap exit, failed stop replacement, disk fault and restart disarmed. Unknown outcomes block exposure. No acceptance credit for an untested CLI. Feed this evidence into B4 preparation.

### V0 · P0 feasibility in parallel, external work blocked

Review [16](16-execution-and-venues.md) and [20](20-market-decision.md) against economic_feasibility, economic_statement and accounting. Offline, demonstrate a zero-size veto and exact long/short statement with fee minima, settlement and FX. The new shared synthetic minimum-ticket/statement test covers adverse FX and exact fee floors at a zero-size boundary; it awaits local execution. No contact or acquisition. Later require separately authorized documentary verification of rules, rights, instrument, account, margin, automation permissions, session calendar, protection, costs and sample statement. Record issuer, scope, effective dates and reviewer. Never infer consent from a login.

⚠️ `grog_verify_batch tests/v2/test_{economic_feasibility,economic_statement,economic_oracle_integration,accounting,risk}.py`

A PASS here covers only fixtures. Stop the pairing on infeasible minimum size or unsupported currency. Missing external evidence keeps the affected gate closed.

### Remaining gates in order

Commands below cover local regression only. Future integration test filenames are proposals to create in tests/v2. Actual external validation needs a separately approved runbook, permissions and independent evidence. Do not invent adapter commands.

| Batch and dependencies | Changes and exclusions | Required evidence and next decision |
|---|---|---|
| B3b P1 after R3, V0 data/economics, feasible capacity decision and distinct history authorization | Bind approved historical ingestion to ingest, research_input, trial_study, trial_report, stress_pairs and fold_inference. Freeze G01 dates, embargo, code, all costs and comparisons before evaluation. No proxy qualification or retuning. | Reproduce manifests, reconcile all trials and apply 21 forward gates. Only separately released one-time seal after forward success. Record reject, insufficient or eligible for shadow review. No substituted winner. |
| B4 P1 after O, eligible result, approved feed and read-only scope | Connect a read-only boundary to ingest, decision_stream and session with simulated lifecycle only. Exclude send capability. | Replay captures and compare timestamps, decisions, virtual fills, latency, gaps, alerts and restart against frozen tolerances. Any drift or order route blocks B5. |
| B5 P1 after B4 and written exchange/broker permission for exact isolated demo | Add one adapter behind risk, lifecycle and ledger. Verify identity and mode at dispatch, explicit arming, durable intent, server protection and reconciliation. No V1 bridge or funded fallback. | Separately authorized minimum-size demo lifecycle, wrong-account refusal, unknown acknowledgement, partial/cancel race, disconnect, protection and statement proof. No unresolved discrepancy into B6. |
| B6 P1 after B5 and separate autonomous demo approval | Freeze session, policy and adapter. Retain independent statements, alerts, execution deviation and restore evidence. No tuning during sample. | Both 60 actual trading days and 100 reconciled trips plus all 08 gates, no unresolved safety issue, independent review. If insufficient, wait or reject. Requalify changes. |
| B7 decision only after B6 | Review 07, 08, 16 and 17, funded-specific authority, controls and legal evidence. No activation or credentials. | Dated go/no-go memo with hashes, rollback and owner decision. Default disarmed. Any future funded release is separate. |

⚠️ Run the corresponding line locally after implementing its proposed tests. B7 has no execution test that can confer permission.

```bash
grog_verify_batch tests/v2/test_{historical_study,trial_report,stress_pairs,fold_inference,study_criteria}.py
grog_verify_batch tests/v2/test_{shadow,ingest,decision_stream,session}.py
grog_verify_batch tests/v2/test_{demo_adapter,risk,lifecycle,accounting}.py
grog_verify_batch tests/v2/test_{demo_reconciliation,watchdog,session,trial_crash}.py
```

## December technical reference · historical sequence

Planning proposal, 31 December 2026. Source baseline [1812018](https://github.com/mshahwaiz-ali/grog/tree/181201891568371d950cf7102d9bc577c2f37dfe). Read [32](32-v2-reassessment.md) for findings, sources and trade-offs. This document grants no permissions and changes no strategy, acceptance, risk ceiling or runtime. Use [07](07-risk-and-monitoring.md), [08](08-validation.md), [16](16-execution-and-venues.md), [19](19-module-disposition.md), [21](21-first-study.md) and [22](22-chat-build.md) as the governing contracts. The work below subdivides existing cards. It adds no acceptance points.

**First deliverable.** A reviewer should be able to trace one forward position from the precommitted study plan to its actual closing cash, reproduce the next opening and reject a changed input, omitted losing window, repeated event or lost halt. A second reviewer should be able to tell exactly how much of its return came from movement, spread, timing and explicit charges. Do this synthetically before exploring new signals.

## Baseline findings to verify before editing

These are source observations and test hypotheses. Reproduce each issue with the smallest useful counterexample before calling it a defect. Keep existing passing cases and failed evidence.

| ID | Evidence at the baseline | Why it matters |
|---|---|---|
| A1 | [research.py](../src/grog/v2/research.py) `control_comparison` requires different strategy **and** simulator pins. [Existing test](../tests/v2/test_research.py) expects this. [trial_study.py](../src/grog/v2/trial_study.py) already runs same-profile strategy cells. | A two-factor contrast cannot isolate strategy value. Keep its identity check as a legacy diagnostic, separate paired comparisons. |
| A2 | [trial_entry.py](../src/grog/v2/trial_entry.py) binds the opening snapshot when a signal appears. [trial_run.py](../src/grog/v2/trial_run.py) consumes an accounts tuple at rotations. [Fixture setup](../tests/v2/test_trial_entry.py) supplies a snapshot for a known observation. | Useful fault fixtures. A real study must handle an unpredictable first signal, subsequent idle periods, vetoes and all further rotations causally. |
| A3 | [Policy.key](../src/grog/v2/risk.py) includes [Book.scope](../src/grog/v2/accounting.py) with opening cash. `Manifest.profile` includes the policy pin. The matrix pre-registers every cell. [study_report](../src/grog/v2/trial_report.py) sets `continuity_verified=False`. | Cash after fold one is unknowable before replay. Independent accounts cannot establish a continuous peak, drawdown duration or cumulative return. |
| A4 | `authenticate_opening` checks the current registry tip and prior gate. The new link checks time and destination. `run_contracts` handles distinct contracts, while the matrix appends many terminal records. | After intervening finishes the earlier receipt tip is no longer the current registry tip. Prove membership and the exact predecessor without accepting stale histories. |
| A5 | [research_input.py](../src/grog/v2/research_input.py) has one rewarm timestamp in the segment path and rejects overlapping validity on contract changes. [decision_stream.py](../src/grog/v2/decision_stream.py) applies a single reset flag. | Metadata listings may coexist. Execution windows must never overlap. Multi-roll research must not silently skip an earlier warm-up. |
| A6 | [trial_report.py](../src/grog/v2/trial_report.py) groups by exit session. [marked_statement.py](../src/grog/v2/marked_statement.py) verifies streamed marks and a local drawdown clock. The [validator](../src/grog/v2/trial_run.py) and report check different subsets of fields. | Exit P&L is distinct from daily marked equity. Carrying peak alone cannot determine time underwater. Verify nested metrics and failure-state consistency across consumers. |
| A7 | [cycle_history.py](../src/grog/v2/cycle_history.py) bounds cycles at 128. [strategy.py](../src/grog/v2/strategy.py) bounds bars at 50,000. The registry caps attempts at 4,096. The artifact reader has a size limit. | Long training windows can exhaust limits. Do not truncate losers, silently reset indicators or remove limits to finish a study. |
| A8 | [Risk](../src/grog/v2/risk.py), [accounting](../src/grog/v2/accounting.py), [cycle_statement](../src/grog/v2/cycle_statement.py) and [boundary](../src/grog/v2/boundary.py) impose different currency and event restrictions. [32](32-v2-reassessment.md) describes the mismatch. | A passing USD fixture gives no evidence that the proposed PKR-settled instrument works. |
| A9 | [study fixture](../tests/v2/test_trial_study.py) uses synthetic pins inherited from [test_research_input](../tests/v2/test_research_input.py). Local claims use file identities. Replay comparison digests omit local claim and registry hashes but retain the carry binding. | Placeholder pins, path-local identity and independently reproducible execution have different uses. A copied report cannot open an account. |
| A10 | [run_study](../src/grog/v2/trial_study.py) builds a Cartesian product. [simulator_pin](../src/grog/v2/trial_entry.py) distinguishes first-only S1, repeated S1 and H1. | Adding S1 to every H1 profile would create invalid combinations. Match economic assumptions, not incompatible execution identities. |

## Batch 1 · Make comparisons and evidence unambiguous

Work in the existing research, study, report and trial boundary modules. Version new evidence additively. Keep legacy attempts, v1/v2 claims, current simulator pins and incomparable results readable with their original evidence level. Do not rewrite historical artifacts.

- Add separate comparisons for **strategy** (same fold, phase, data, starting state, policy rules, calendar, permissions, cost and simulator configuration, different strategy only) and **stress** (same strategy, data and controls, only declared stress components differ). Keep the existing two-factor helper out of ranking. A changed fee schedule or latency cannot be described as strategy improvement. Detect differences in both the raw inputs and derived report.
- Different forward strategies legitimately acquire different balances. Pair whole paths from the same genesis under the same rules and calendar. Report the diverging state. For local signal attribution use a separate common-size shadow diagnostic under both feasible limits. Never substitute a reset portfolio for either deployed-path simulation.
- Bind the set of valid (strategy, execution model, scenario) combinations. Either use separate S1 and H1 rosters with an explicit comparison manifest, or a versioned sparse roster. Preserve complete Cartesian coverage inside legacy studies. Include a first-only control only where declared. No missing control, unannounced retry or failed attempt may be silently dropped.
- Create a single version-aware validation path reused by preparation, FINISH, receipt, inventory, report and carry where applicable. Recompute trips, chronology, fill counts, gross/fees/net/cash, realized loss over risk, marked last equity and branch-specific status. Check no-signal, unfilled, halted-flat and unresolved cases separately. Fail closed on conflicting fields, booleans masquerading as integers, noncanonical money, invalid timestamps, unverified evidence and changed claims. Use the authenticated store when a summary alone cannot prove a fact. For interrupted claims, preserve the existing exclusive ownership and recovery rules. A claim with no provable result cannot be silently reclaimed or retried.
- Preserve the current output that rejected 12 stressed cells. Introduce distinct machine-readable reasons for expected pre-dispatch veto, genuine simulation/integrity failure, unresolved exposure and an actual protective halt. An expected veto can continue scanning only under an explicitly versioned policy, on a fresh decision and after proving zero outstanding effects. Never swallow arbitrary exceptions or turn a failed historical artifact into zero P&L.

**Roster size check.** Nine [S2](05-strategies.md) variants plus EMA, momentum and flat give 12 H1 entries. Eight folds × two phases × three scenarios × 12 gives 576 logical cells. One repeated S1 comparator per equivalent case adds 48 for a possible total of 624. This is a planning calculation, conditional on comparable assumptions, before extra shocks, contract epochs or separate retries. Use it for capacity planning only. One unit test should enumerate the manifest without replay, detect collisions, verify exactly one primary per comparison group and report any unsupported combination. Only S2(20,2) is confirmatory. S1 remains diagnostic. A standalone S1 roster must reference its H1 comparison group without declaring another primary.

**Specific integrity probe.** The streamed mark comparison hashes `row[:-1]` while the trial summary counts reasons in the last field. Change only that list on an otherwise identical synthetic mark. Check the entire validation chain before declaring a vulnerability. Independently recompute breach reasons from the original policy, contemporaneous bases, marks and applicable risk state. Reject a missing or invented violation even if a local summary was rebuilt. Preserve existing evidence versions.

**Pass evidence.** Run one signal on identical assumptions with two strategies, then one strategy at two frictions. Both isolated comparisons work. A changed strategy and changed fee is rejected for attribution. Inject equal closing cash with altered costs or mark path, wrong phase, fake flat, missing control and changed terminal reason. Verify no authority is gained. Include the old invariant tests.

## Batch 2 · Bind one causal account across forward windows

This is the main engineering dependency. Keep exact runtime identity. **Do not delete initial cash from Book.scope, weaken the policy equality checks, predict future cash at registration or let a caller set a continuity flag.**

1. **Freeze a template before execution.** Pin protocol, source tree and lock, data and calendar identities, ordered windows, authorized series and switch events, strategy and version, scenario, costs, risk limits, allowed sides, quantity grid, deterministic replay seed, genesis equity, account identity and the rule that resolves state from the immediate prior forward result. Tests may use clearly labelled artificial pins. Research output must distinguish verified content pins from placeholders.
2. **Separate static and resolved identities.** Add a versioned plan/child binding rather than overloading the legacy profile. The parent commits the entire ordered roster and permitted transitions before the first result. Each child binds its static cell ID, actual predecessor proof, realized opening, account snapshot, full exact book/policy key and resolved simulator settings **before reading its execution window**. A single writer uses an atomic expected-tip check. A competing child or replay of the same cell must fail. If using per-cell registries, bind their tips in the parent log before any later window. No choice of a more convenient predecessor.
3. **Prove continuity.** Key the chain by study, strategy, scenario and account. Train never funds forward. Genesis occurs exactly once per forward path. Link to the previous forward terminal event for that chain, even when other trials finished in between. Validate its historic FINISH position against the retained current tip and all intervening events. Verify original claim, gate, archive, flat proof, settlement, last mark, calendar, no outstanding action, no later incident and no external flow. Reject forks, omitted intermediate windows, swaps between stress cases and synthetic restarts that reuse a new empty gate.
4. **Carry real state.** Preserve exact cash, historical peak, time of peak, time underwater, session/weekly bases, valuation provenance and any halt. Idle windows, holiday gaps and retraining time cannot clear them. Apply [07](07-risk-and-monitoring.md) boundary rules. Do not reset at a roll without an approved account-level calendar rule. A failing predecessor blocks further exposure on that path. Record blocked descendants and cause explicitly. Do not fabricate a run, skip the roster slot or hide the incident.
5. **Derive account observations causally.** Build each simulated snapshot at decision time from verified ledger, settled and open facts, current quote/depth, policy and active reservations. Consume only facts available then. Keep supplied snapshots as an independent fault oracle. Compare derived cash and margin against separate calculations. Exercise flat, repeated entries, partial execution, lost reply and an idle epoch with no supplied future snapshot list.
6. **Keep execution and custody distinct.** Local gate/inode checks still protect opening. Keep the independently retained current tip. For repeatability compare ordered semantic results including resolved values, source and configuration, window, marks, ledger and semantic parent digest. Isolate machine-specific file IDs from comparison only. Never substitute that digest for a receipt. A relocated copy is inspection-only until independently authorized recovery exists.

**Required counterexamples.** Include real synthetic gains and losses from fills. In synthetic cash units, start at 10,000 and reach a marked peak of 10,200. The 5% floor is 9,690. Check equality and a breach at 9,689. For an isolated reservation test, use verified later day and week bases of 9,700 and equity of 9,700. With no other risk, a 20-unit stressed order fits the 24.25 entry budget and leaves 9,680, above the daily and weekly floors but below 9,690. Prove a drawdown veto through the actual gate. A deliberately rebased control at peak 9,700 would permit it with all other constraints satisfied. Keep that control separate from the continuous path. The sentence that allowed a landing exactly on 9,690 was the pre-decision hypothesis. [V2-21](11-decisions.md) selects the stricter equality already used by the mark latch: landing on a daily, weekly, or hard floor is a breach. The 2d9c70f checkpoint keeps the earlier result. The ceilings are unchanged. Also test stale clock, no-signal between fills, one-unit deposit, time overlap by one millisecond, changed destination, mismatched FX/policy, deleted failed fold, stale parent, two competing writers and interrupted child commit. A failed or missing observation keeps the path ineligible.

**Report permission.** Independently recompute each link, not merely its file hash. Only a fully verified, complete, correctly ordered path may expose a combined performance curve and stratified bootstrap. Retain partial paths for incident review. Preserve independent per-fold results and the current refusal to pool unrelated accounts. Never pool different variants, scenarios, train and forward, or bring an unresolved trade into successful statistics.

**First end-to-end acceptance trace.** Precommit two parallel synthetic scenarios and at least three ordered forward windows per scenario. Interleave the terminal writes. Make the base path gain, stay idle through a calendar boundary, then lose on a different contract. The adverse path must diverge without borrowing any cash or peak from base. Reconstruct both ledgers from genesis. Repeat with a genuine halt and prove later exposure is blocked. Retain all six planned slots, predecessor IDs, event times, raw and verified cash, peak, daily/weekly bases, halt, terminal reason and proof reference. This small trace tests the account links and recovery behavior. Extend to the full proposed roster only once equivalence is demonstrated.

## Batch 3 · Exercise realistic paths, restarts and capacity

- Build deterministic **multi-session** long, short, no-breakout, equality, reversal, trend, chop, gap, holiday, early close and stale-feed paths. Include the first eligible decision after 100 completed bars, trailing stop acknowledgement and the actual 12 eligible H1 holding bars. Test guaranteed-flat training cutoff, pre-event flatten, no next executable quote, multiple distinct rolls, and a profitable then losing path. Generate regimes and faults independently of the strategy. Inserted target quotes after READY remain mechanical tests only.
- Distinguish listing validity, known-at time, selected exposure interval and actual expiry. Keep the present overlap veto until a separately versioned rule proves that multiple listed contracts never create overlapping selected risk. Prefer one authenticated epoch per selected contract. Reject unsupported segment sequences before replay. Rewarm on every change. Supply permitted earlier observations of the new series for features only under an explicit warm-up policy. No prior-contract bar, adjusted roll jump, retroactive fill or entry before eligibility. Preserve supervision outside signal hours.
- Freeze scheduled events with UTC, original timezone, revision, publication availability, blackout and flatten lead. Include US daylight-saving transitions and a release rescheduled after an earlier decision. Before and after every cutoff test one millisecond on either side and exact ties. Missing calendar state blocks new exposure. No final-revised macro surprise in a decision.
- Replay S1 using repeated checked semantics and its original frozen parameters. At submit, partial, cancel, stop replacement, timeout, final fill, archive and prepared-result boundaries inject a crash or lost reply. Compare uninterrupted and recovered facts, position, remaining risk, protection, fees, state and terminal proof. When exact continuation is impossible require durable halt, uncertainty and reconciliation, never automatic resend. Preserve first-only compatibility and negative cases.
- Bound resources. Forecast attempts, cycles, archive bytes and terminal size before starting. At, below and above limits, either prove versioned, flat, linked chunking with exact uninterrupted equivalence or stop explicitly. A chunk boundary must not reset indicators, carry, accrued fees, trial identity or mark duration. Do not lift caps blindly. Measure read, decode, feature, registry, simulation and reporting time, peak resident memory and disk with input counts. Compare semantic output before optimizing.

**Pass evidence.** Prefix decisions remain identical when future prices, rollover volumes or later release revisions change. Startup history variation is quantified for decisions as well as indicators. Exercise every claimed branch. A sparse benchmark is only an engineering measurement.

## Batch 4 · Explain costs, tail losses and uncertainty

**Separate the accounting from the attribution.** For a filled side let sign be +1 for buy and −1 for sell. Let M be the decision midpoint, Q the executable side then, A the executable side at eligible arrival and F the actual fill. In price units, signed shortfall is sign × (F − M). Its components are sign × (Q − M), sign × (A − Q) and sign × (F − A). Use each fill's quantity, multiplier and applicable conversion. Keep price movement and FX effects separate. This benchmark is diagnostic only. Do not fill at M or deduct already embedded spread a second time. Report explicit charges from the ledger once. Show unknown when a quote cannot be established. Opportunity cost on unfilled quantities is a predeclared counterfactual, never cash.

- Test buy and sell, multiple fills, improvement, negative net with positive gross, no fill, zero cost, fee floors, fee correction, delayed FX and gap beyond reserved risk. Report reconciliation residual, signed cost, loss over initial risk, break-even extra cost per unit and turnover, coverage and missing inputs. Cost headroom cannot be positive when executable gross is nonpositive.
- Compare baseline, 1.5× and 2× spread after outward rounding. Flag coincident realized scenarios. Vary latency, jitter, depth, missed updates, stale interval, refusal, delayed cancellation, stop gap, margin shock and outage separately and in a precommitted combination. Include both winning and losing missed trades. Reprice at the delayed book. Do not double-charge latency, spread or residual slippage. Label synthetic constants. Realistic tail estimates need training observations and sufficient coverage.
- Report every eligible session including idle ones, unfilled and halted outcomes, per-side and session attribution, peak-to-trough and recovery times, worst day/week, realized excess loss, exposure, turnover, fee share, cash and marked equity. Include a loss-tail statistic with the tail count, definition and insufficiency flag. Keep exit-session net separate from marked daily returns and explicit cash movements. Undefined ratios remain undefined. Reconcile open, realized, unrealized, settlement and closing equity exactly.
- For verified paths use the [G01](21-first-study.md) 5/10/20-session moving blocks, 10,000 draws, seed 4201, sampling within folds. Paired strategy comparisons use identical session selections, including zero-trade days, separately from strategy-specific expectancy. Respect missing intervals and dependence. Use stable paired coverage and common evaluation dates. Show leave-one-quarter-out totals, adjacent-grid behavior and fee stress. No post-result replacement for the primary or change to the sealed sample.

## Batch 5 · Economic feasibility and external blockers

**In scope for a later authorized offline implementation:** a synthetic contract worksheet and independent statement oracle. Distinguish quote, P&L, settlement, collateral, fee and account currencies. Compare a direct one-unit change, aggregate ten units, short position, partial fill, correction and settlement then exit. Demonstrate exactly one FX conversion at the documented cash-flow stage, no double-counted variation and no favorable rounding. When the rule is unknown the worksheet must say unsupported.

For each allowed size compute notional, adverse entry, legal stop, gap, total fees including minimums, worst admissible conversion, collateral, free buffer, liquidation conditions and all [07](07-risk-and-monitoring.md) limits. Report the binding constraint and feasible quantity including zero. Use exact arithmetic. A tier or fee floor can break a simple per-unit assumption. Prove monotonicity before binary search and compare small domains to exhaustive enumeration. Keep this oracle out of the dispatch path. No new currency is enabled for entry under this handoff.

**Blocked pending evidence:** use the [V0 checklist](20-market-decision.md) and [32](32-v2-reassessment.md). No contract or exchange rule is inferred from the fixture. No receipt of a public PDF counts as authorization. The threshold for requesting data should be one independently reproducible, permitted statement and a viable minimum ticket. B3b, external history, holdout, shadow, demo and funded work retain their own gates.

## How to hand work back

- Start with the relevant tests and a minimal failing case for observed gaps. Verify one coherent change at a time. Reuse the locked repository environment. Use synthetic disposable state. Run targeted tests for changed behavior and immediate interactions, touched-file Ruff and diff checks. Reserve a full suite for a separate milestone decision. Do not start an unrelated migration.
- Record the branch, source SHA, dirty paths, exact commands and results, environment, evidence identifiers, falsified assumptions and open requirements in [24](24-implementation-checkpoint.md) and [31](31-b3a.md). Preserve all unrelated changes and stashes. No publishing by a downstream agent without its own explicit authorization.
- Return a short evidence table per batch, a trace of one actual positive and one negative synthetic path, rejected cases, unexplained differences, and the next unblocked task. Keep proposals distinct from implemented contracts. Retain [22](22-chat-build.md) card boundaries. A green fixture does not accept B3a or qualify a strategy.
