# Implementation checkpoint — GROG V2

**2 January 2027 · Continue here** — [Chat Mode handoff](35-chat-mode-handoff.md) and [gate register and results sheet](36-gates-and-results.md). Start with V0 evidence and the G01 capacity decision.

**2 January 2027 · [Independent R3-C review](34-independent-r3c.md)** passes bounded offline engineering with historical provenance exceptions. B3a remains partial pending a feasible freeze. Recommended and existing owner-approved count remains 8/15. Next eligible work is V0 evidence review and the G01 feasibility decision. Keep 672 cells blocked at 72. Earlier pending entries below describe their own revisions.

## 2 January 2027 · R3-C engineering reconciliation disposition

Owner supplied a second bounded read-only directory/environment inspection at local f6c01c8 (local origin/main was also f6c01c8). Published main a8abdff was two commits ahead of that local tree and changed only docs/24, docs/31 and docs/33, as independently checked through GitHub. Synchronize by ordinary fast-forward; no source divergence was found. Five current ordered stash identities hash to `0b1bf25f5cf4a1e8afbefd4c63718fe9183e75f92d67844ff2197be3c3c5ce22`, exactly matching the before/after files from both recent BASE and economic batches. Do not extend that claim to earlier runs whose ordered records have not been compared.

The original R3 environment record identifies commit `c913ae8fe590abf48b21dec3091878b478c6778d`, tree `d5be42daca2c2541e82f68292632f24dd9b3e899` and uv.lock SHA-256 `3f5c3fa3c512ed2776420a3c6abe1fb50d9d7856156c65ec13090a26d2506862`. All three match GitHub: fetched the historical commit and independently recomputed SHA-256 from its ASCII lockfile bytes (hash implementation checked against the standard abc vector). This confirms source and declared lock identity, not a fresh reconstruction of the installed environment. Owner-reported Python 3.11.16, Ruff 0.17.3, ext4 root, 146G free disk, 13,778,764 free inodes, 1.1 GiB available RAM and almost fully used 4.0 GiB swap at the recorded preflight. Quota utility unavailable; do not assume absence of quota. Resource feasibility for a 672-cell study is not established.

The final bounded directory listing found extensionless reviewer files (before, after, env, results, time), O1 before/after records and test directories, and the three R2 test/cache/ruff directories. Original R0 logs and R2/O1 standalone result logs remain unlocated in the inspected scope; no deletion claim. See [31](31-b3a.md) for exact paths and remaining review exceptions. Do not request repeated general inventories or replace originals with new tests. Internal text/digest reconciliation is concluded with these exceptions. Independent reviewer must examine original native stores, extensionless review outputs and open provenance exceptions in place, then record a dated R3-C/B3a disposition. No self-certification. No new feature or regression run is warranted solely for this documentation update.

Next actual milestones are independent R3-C review and V0/feasible G01 scope decisions; B3b cannot start on the current 672/72 mismatch or synthetic economics. No external contact, account connection, capacity change, sharding, holdout release or acceptance change. Formal 8/15, B3a partial, G01 draft, V0 open.

## 2 January 2027 · R3-C owner-local text inventory

Owner ran the bounded read-only log inventory at local HEAD f6c01c8, with five stashes present. GitHub main was b79a60a (documentation-only descendant); no source discrepancy. The supplied inventory reports the original R3 consolidated 2,055 passed/19 skipped, R3-A 26 passed, R3-B initial 1 failed and corrected 1 passed, O2–O4 and R1 split-run counts consistent with prior records. The failed R3-B directory is now identified as `test-evidence/grog/r3b.bDkoqLC8`. Two distinct BASE 31-pass logs exist; do not aggregate or treat the second as new coverage. Latest three named batch records and the extra BASE run have matching before/after ordered stash-file SHA-256; current stash count alone does not establish historical ordered identity.

The [owner-local log digest crosswalk](31-b3a.md#2-january-2027--owner-local-log-digest-crosswalk) retains the exact reported hashes and exclusions. No original R0 log was returned by the scan; R2, O1 and reviewer directories were seen but no eligible text files were listed at the inspected levels. These are unresolved discovery exceptions, not proof of deletion. The aborted R1 consolidated and nonpassing R3 attempt have log hashes but no passing summary. Do not reconstruct or overwrite original evidence. A final bounded inventory of unresolved directories, R3 environment identity and current ordered stash digest can narrow those exceptions; independent native-store reconciliation and reviewer disposition remain required. No new runtime, acceptance, authority, capacity or study changes.

## 2 January 2027 · Matched economic verification and remaining gate disposition

Owner-local [f6c01c8](https://github.com/mshahwaiz-ali/grog/commit/f6c01c8042625c8142f925f9bc91fef9561429a6): touched-file Ruff PASS; **34 passed in 12.68 s**, zero reported failures/skips, across opportunity valuation, opportunity report and causal fee replay. Clean synchronized main; no stash difference reported by wrapper. Original run `~/data_drive/test-evidence/grog/b3a-economic-fix.0Emqtb7E`, scratch `~/data_drive/temporary/grog/b3a-economic-fix.0Emqtb7E`. Retain the preceding Ruff-only failure at 31f846f; pytest did not run there. Original local files have not been reopened in this documentation update.

GitHub compare c913ae8→f6c01c8 confirms 11 descendant commits, no divergence, five runtime files (paired_operator, fold_inference, scenario_inference, missed_opportunity, fee_replay), four test files and three documents. The full regression is evidence for c913ae8 only; the later changes have the separate R3-A/R3-B, 31-pass and 34-pass focused records on their respective trees. Do not aggregate counts or rerun the complete suite solely for documentation.

Internal engineering disposition: the demonstrated common-opening and matched-economic integrity gaps are repaired and owner-local verified. Existing S1/H1 common-scored replay, fee replay, opportunity allocation, economic oracles and combined-fault tests remain bounded synthetic evidence with explicit exclusions, not a single qualifying G01 study. No new operator feature or diagnostic expansion absent a demonstrated requirement gap. Next collect an in-place inventory of original R0–R3/O1–O4 and later evidence, compare revision/log identities and stash records, and identify missing R0/R2 locations. The independent R3-C reviewer still must examine original native stores and decide the remaining findings. Current source is not an independently accepted B3a release.

The full logical G01 roster is 672 cells (84 per complete fold), exceeding 72; the capacity stop remains in force. B3b requires R3 disposition, V0-quality licensed data/contract economics, an independently approved feasible study and distinct historical authorization. B4/B5 are not currently eligible. Preserve 8/15, B3a partial, G01 draft, V0 open, nine insufficient criteria, frozen strategy/risk parameters, all five stashes and holdout isolation. No new runtime, tests, capacity or authority changes in this evidence publication.

## 2 January 2027 · Matched economic candidate lint correction

Owner-local 31f846f stopped at Ruff I001 in tests/v2/test_fee_replay_report.py; pytest was not reached. Original evidence retained at `~/data_drive/test-evidence/grog/b3a-economic.liURAqkL`. Apply Ruff's exact import split only; no runtime, test assertion or acceptance change. Repeat the same focused economic verification. Do not report the interrupted run as a pytest failure or pass.

## 2 January 2027 · BASE comparison verification and matched economic integrity candidate

Owner-local `8a9bd02da91dc00287ca0cc8a304c517d0710684`: Ruff PASS and **31 passed in 8.62 s** across fold/scenario inference; clean synchronized main, 144G free, 13,755,849 free inodes. Retained evidence `~/data_drive/test-evidence/grog/b3a-opening.sIu26Xwt`, scratch `~/data_drive/temporary/grog/b3a-opening.sIu26Xwt`. No stash difference reported by wrapper. Original local files not reopened here. The BASE provenance repair is engineering-verified; no independent R3/B3a disposition.

Matched economic audit: the single-cycle missed-opportunity valuation previously matched a narrower identity than multi-cycle valuation and did not reject REVISE_FEE facts when aggregate fees happened to equal the linear schedule. Reuse the full entry identity and shared unrevised-fee predicate for both versions without changing their schemas or posting hypothetical cash. Causal fee replay already pins configuration and opening observations, but did not explicitly compare policy-independent scored eligibility across fee levels. Reuse existing _score signatures, excluding idle differences, only on scored windows; missing evidence remains missing. This guards fee-only comparisons against a confounded opportunity denominator without treating actual size/occupancy differences as invalid. Add adversarial tests for both valuation versions and mismatched fee eligibility; retain existing native valuation and changed-size replay tests. Source/test candidate pending native focused verification. No strategy, ledger, risk, authorization or capacity change. Run `tests/v2/test_opportunity_valuation.py tests/v2/test_opportunity_report.py tests/v2/test_fee_replay_report.py` with touched-file Ruff. Same-study coverage, venue economics, independent acceptance and actual G01 freeze remain outstanding. Formal 8/15, nine insufficient criteria, G01 draft, V0 open and 72-cell ceiling unchanged.

## 2 January 2027 · Internal R3-C source reconciliation and BASE comparison candidate

Engineering review pinned GitHub main `677195d1769cb0f61d249d8e8b6b60e35bbea6f6` (tree `d17aea09ab84f3eb09e9f3356973c84a1c593c00`). Fresh GitHub comparisons confirm: c913ae8→677195d is eight commits ahead, no divergence, with only paired_operator.py, test_paired_operator.py and three checkpoint/plan documents changed; b0de84b→859378a changes only that test and the three documents; 859378a→677195d is documentation only. The R3 full result remains pinned to c913ae8, R3-A to b0de84b and R3-B to 859378a. The [original evidence index](31-b3a.md#2-january-2027--r3-c-evidence-index-and-independent-disposition) is retained. Internal published-source boundary reconciliation is complete for this baseline; original logs, native stores, lock/interpreter records and stash identities are not accessible in this chat environment. Missing R2 original locations remain review exceptions. Independent R3-C disposition remains pending; no acceptance change.

Comparative source audit: scenario_report checks common original opening quote bindings, and fee_replay_report has equivalent path matching, but standalone multi_fold_report previously omitted that guard despite checking configuration and eligibility. Reuse the existing exact quote/observation/bid/ask comparison in fold_inference for every supplied BASE cell, preserving the scenario check and allowing independently carried cash to differ. Missing evidence remains missing; a supplied cell with missing or confounded opening provenance must fail closed. Add native two-fold primary/flat cases with valid persisted chain events but missing or substituted opening quote pins; require standalone financial path continuity and reject the comparative inference without modifying the chain. No change to execution, sizing, strategy parameters, fee models, holdout or capacity. This is a source/test candidate pending focused native verification; no new pass count. Run `tests/v2/test_fold_inference_report.py tests/v2/test_scenario_inference.py tests/v2/test_scenario_inference_report.py` with touched-file Ruff. Existing causal fee, opportunity, combined-fault and feasibility fixtures remain bounded synthetic evidence, not full same-study qualification. Nine insufficient criteria, formal 8/15, G01 draft, V0 open and 72-cell limit unchanged.

## 2 January 2027 · R3-B native pass; R3-C evidence dossier indexed

Owner-local [859378a](https://github.com/mshahwaiz-ali/grog/commit/859378a734f13319ecb397c5ecc4f0ea5a34649b): touched-file Ruff PASS; **1 passed, 26 deselected in 47.26 s**. Evidence: `~/data_drive/test-evidence/grog/r3b-fix.lh8VRSa2`. The prior cold comparison failure is retained; full canonical JSON equality, restart refusal and unchanged-store assertions now passed. R3-A remains 26/26 at b0de84b. Independently compared GitHub source trees: since c913ae8 the only runtime file changed is paired_operator.py; from b0de84b to 859378a only test_paired_operator.py and the three checkpoint/plan documents changed. These are focused passes on the stated trees, not a new full final-tree regression. Original local logs and native stores are not independently accessible through GitHub.

R3-C: [31](31-b3a.md#2-january-2027--r3-c-evidence-index-and-independent-disposition) indexes original evidence, exclusions and remaining review requirements. Independent reviewer must close original-log/native-store reconciliation and decide the two repaired operational findings; no self-acceptance. Formal 8/15, B3a partial, G01 draft, V0 open, 72-cell ceiling, unchanged frozen strategy/risk and offline-only authority. Do not add another operator feature or repeat a full suite without a demonstrated gap or independent reviewer requirement.

## 2 January 2027 · R3-B first native run and wire-format correction

Owner-local a06a9c0: touched-file Ruff PASS; **1 failed, 26 deselected in 46.29 s**. The new combined scenario reached its final cold CLI report equality assertion after passing the preceding protected-fill, carried risk, stale observation, failed replacement, competing writer, recovery artifact fault, persistent halt, torn checkpoint repair and original-store assertions. The displayed difference is nested under the matched comparison window. Source inspection identifies a concrete Python/JSON representation mismatch: s1_comparison_report returns tuple-valued deviations, serialized by the CLI as a JSON array; the existing paired-forward cold process test already normalizes through JSON. Compare the full canonical wire reports, retaining every field and value and all subsequent restart/unchanged-store assertions. No runtime, fixture or safety changes. Retest the one combined scenario; preserve the original failure log. Until the retest passes, exact wire equality and final restart/no-write assertions are unverified. No independent R3 sign-off or acceptance change.

## 2 January 2027 · R3-B combined operational scenario (test candidate)

Build on the verified R3-A runtime without changing it. New native test starts with a real synthetic H1 loss and a later carried protected H1 fill; injects a replacement request, observation timeout and explicit replacement rejection through existing lifecycle APIs; tests competing CLI recovery refusal under the original writer lease and persistent halt. Interrupt actual recovery artifact creation after native risk containment, then retry the original pinned claim, interrupt checkpoint publication and authenticate stopped repair. Require unchanged original position, protection, cash, dispatch facts, carry, daily/weekly bases and peak, no reduction fill invented, no admission of a later cell, preservation of original prior cells and incident evidence, and cold read-only inspection. The replacement reports are deliberately injected synthetic observations, not venue behavior or a demonstration that a strategy produced that replacement. Candidate native execution is pending; no independent operational sign-off, actual power loss, external execution, risk threshold or acceptance change.

## 2 January 2027 · R3-A native verification passed

Owner-local [b0de84b](https://github.com/mshahwaiz-ali/grog/commit/b0de84bf278c1b897cd02706375fb10957e002b1): touched-file Ruff PASS; `tests/v2/test_paired_operator.py` **26 passed in 30.47 s**, zero reported failures. Retained logs: `~/data_drive/test-evidence/grog/r3a.SN0O8hKa`. Disk-backed ext4 reported 144G available, 13,757,618 free inodes. Owner wrapper compared ordered stash hashes with no reported difference; original local logs and native artifacts have not been independently reopened. This verifies R3-A on the stated source tree, not actual power-loss durability, cross-release migration or independent R3 sign-off. No runtime changes in this evidence entry.

Next R3-B: combine protected exposure, stale observation, failed protection replacement, competing writer, interrupted recovery storage, persistent halt and original risk controls in a single bounded synthetic scenario. R3-C remains original evidence reconciliation and independent disposition. Formal 8/15 acceptance, B3a partial, G01 draft, V0 open and 72-cell ceiling unchanged.

## 2 January 2027 · R3 independent review and R3-A recovery candidate

Independent review of [917f98b](https://github.com/mshahwaiz-ali/grog/commit/917f98bc945991b5870d0e5c02779f407ad56215) accepted the consolidated regression and synthetic arithmetic, but withheld R3/B3a sign-off. Reviewer reported source/lock identity and original stash match, 2 independent cold-start/seal-refusal checks passed, and 72 cells (60 complete, 12 halted/rejected). The paired synthetic net H1 +13.66 / S1 -6.32 and fees 24 / 16 were reconciled; these are engineered fixtures, not evidence of an edge. Original reviewer logs: `~/data_drive/test-evidence/grog/review.krPmTULb`. Full R0–R2/O1–O4 and operational acceptance remain outstanding.

- R3-A addresses the independently identified post-link torn checkpoint gap. Under the existing run lease, authenticated prior checkpoint, current chain/receipt/admission pins and durable stop, an existing regular single-link file must be byte-identical to the reconstructed canonical checkpoint or its exact prefix (including empty). Exact matches are re-synchronized. Torn prefixes are synchronized and renamed within the checkpoint directory to unique digest-bearing `.torn` evidence names; the directory is synchronized before create-only replacement. Conflicting evidence still blocks. Short writes now fail. Status reports local incomplete-record observations, never authenticated integrity or exposure.
- New focused fault tests cover create, partial and short writes, flush, file and directory sync; repeated failed replacement; protected interrupted-fill incident recovery followed by a torn checkpoint; retained original evidence and refusal of incorrect pins/restart. An isolated Python 3.13 filesystem probe passed empty/partial/identical/conflicting file and interrupted rename/directory-sync retry checks; native tests on the locked owner environment remain pending. Additional source tests cover unsafe original file types and rename-sync failure during authenticated recovery. The probe does not constitute native acceptance. No migration of prior-release run plans: exact release pins remain mandatory.
- R3-B next: bounded combined storage/recovery, protected exposure, stale quote, failed protection replacement, single writer, persistent halt and original risk bases. R3-C: reconcile original evidence/exclusions. Preserve nine insufficient B3a criteria, 8/15 acceptance, G01 draft, V0 open, 72-cell cap and no holdout, venue, network or execution authority. No full regression rerun merely for this candidate.

## 2 January 2027 · R3 consolidated regression passed; independent decision pending

Owner-local consolidated verification on [c913ae8](https://github.com/mshahwaiz-ali/grog/commit/c913ae8fe590abf48b21dec3091878b478c6778d), tree `d5be42daca2c2541e82f68292632f24dd9b3e899`: **2,055 passed, 19 skipped, zero failures; full Ruff PASS**. All 19 skips are optional desktop tests requiring unavailable PySide6. Pytest elapsed 1,778.33 s (29m38s); measured wall time 29m40.48s; peak reported RSS 544,768 KiB (532 MiB); command exit status 0. Python 3.11.16, Ruff 0.17.3. Preflight ext4 reported 146 GiB available (df display 146G), 13,778,764 free inodes; available RAM 1.1 GiB and swap almost full. Quota utility unavailable. Retained run directory `~/data_drive/grog-r3.CyGesC6s`, reported size 1.5G. The wrapper completed without a reported stash mismatch. Earlier interrupted/errored attempt and restored Trash folders are not passing evidence; exact cause of the earlier setup errors was not established.

- Consolidated result supersedes the need for separate routine focused reruns on the unchanged runtime tree. Original owner-local logs, environment/lock digest, stash records and native artifacts remain on the owner's machine; they have not been independently read here.
- Independent R3 review remains pending. Give the reviewer the pinned runtime tree, original R0–R2/O1–O4 and R3 evidence, and existing acceptance contracts. Require independent cash/fee/carry/coverage reconciliation, cold restart, synthetic seal-refusal checks and explicit exclusions. Do not self-certify or repeat the entire full suite merely to publish this evidence-only update.
- Owner storage convention: new runs use `~/data_drive/temporary/grog/` for isolated scratch and `~/data_drive/test-evidence/grog/` for durable logs and selected native evidence. No scattered run directories in the drive root. Preserve original evidence and its paths until review; do not automatically delete or relocate path-bound artifacts.
- Formal acceptance unchanged: 8/15, B3a partial, G01 draft, V0 open. The 672 logical-cell roster still exceeds the 72-cell execution ceiling. No historical/holdout, venue or order authority. No runtime code or frozen strategy/risk configuration changes in this publication.


## 2 January 2027 · O4 focused verification complete; R3 consolidation next

Owner-local [00db678](https://github.com/mshahwaiz-ali/grog/commit/00db678a0d28148fea1dd76e7417b1ea32c75869): touched-file Ruff PASS; corrected `test_unfinished_filled_claim_recovery_contains_original_exposure`: **1 passed in 10.15 s**. Evidence directory `~/data_drive/grog-o4fix.3rmUVBDQ`. Together with four passing cases at c791c19, all five selected O4 cases have passing split-run evidence. Retain the original failure log as well. The owner wrapper compared five ordered stash IDs; the supplied output contains no diff. Local evidence files were not independently accessed.

- O1–O4 engineering increments have owner-local focused verification. No further operator feature expansion before the integrated acceptance review unless a concrete regression or required missing invariant is demonstrated.
- R3: run full repository regression once on the pinned final tree, with full Ruff, exact source/lock/interpreter identity, elapsed time, peak RSS, disk/inode observations, skip reasons and retained original logs. Prior split-run checks need not run separately again.
- Independent reviewer must verify original evidence and cash/fee/carry arithmetic, attempt and exclusion counts, synthetic cold restart and seal refusal, and the unchanged 672 logical-cell / 72-cell execution boundary. The consolidated suite is a prerequisite, not itself independent acceptance.
- Formal acceptance remains 8/15, B3a partial, G01 draft, V0 open. No holdout access, external feed, venue or order authority. Frozen parameters and risk limits remain unchanged.


## 2 January 2027 · O4 focused run and protected-fill test correction

Owner-local [c791c19](https://github.com/mshahwaiz-ali/grog/commit/c791c19ef0f561e229eed94afdba5d38de8b38b7): Ruff PASS; **4 passed, 1 failed, 28 deselected in 52.67 s**. Evidence directory `~/data_drive/grog-o4.Yws8aCcf`. Failure: `test_unfinished_filled_claim_recovery_contains_original_exposure` did not raise its injected interruption. Source inspection shows synthetic quote execution commits the fill using Lifecycle._insert inside Lifecycle._quote, bypassing the public Lifecycle.apply hook. The test now interrupts after the committed Lifecycle.quote result, requiring a real protected synthetic position and preserving the original recovery assertions. It additionally compares original durable dispatch facts and reservation/notional/margin before and after recovery. No runtime or risk-control changes. Retest this failed case only with touched-file Ruff; preserve the four previous passing cases as split-run evidence. The corrected test is pending execution; O4 and R3 are not accepted.


## 2 January 2027 · Safe admission verified; offline interrupted-claim and checkpoint repair candidate

Owner-local fast-forward to [c31b245](https://github.com/mshahwaiz-ali/grog/commit/c31b245b6f48a0e44065d8819b96598e93a4a842). Touched-file Ruff PASS; **20 passed, 5 deselected in 39.92 s**. Retained evidence: `~/data_drive/grog-o3.5vnplKvi`. Owner wrapper compared the five ordered stash IDs; no diff appears in the supplied output. Local files were not independently inspected.

- O4 source candidate closes the interruption between bound/registered claim and receipt, and the gap between a committed account link and checkpoint publication. Optional boundary evidence records expose original bound, receipt and linked tips for independent retention; no inferred trusted pins from the mutable store. Claims require the chain's exact original claim digest under the native registry lease. Explicit claim resolution returns a receipt without linking; explicit recovery selects flat terminal or incident containment. Missing claim, wrong pins or changed originals stop.
- Checkpoint reconciliation authenticates exactly one already linked cell after the independently retained prefix and matching admission, independently reads the native report and retains only the missing checkpoint or verifies an identical one. Never overwrites a partial or conflicting record; no account replay, cash reset, rearm or suffix execution.
- New candidate tests: cold CLI boundary evidence, failed checkpoint publication and repair, and interrupted protected real synthetic fill with recovery to UNKNOWN/retained reservation followed by explicit incident containment. Targeted execution is pending. Previous results do not cover the new tree.
- This is the final planned offline operator recovery increment before integrated fault rehearsal and R3 consolidation; stop adding features unless a demonstrated defect or remaining acceptance requirement warrants it. R3 needs independent review and one consolidated final-tree regression. B3a partial, 8/15 accepted, G01 draft, V0 open, 72-cell ceiling intact. No external execution access. Actual power loss, active-cell emergency halt and continuous supervision remain unqualified.


## 2 January 2027 · Persisted operator verified; safe admission/receipt recovery candidate

Owner-local fast-forward to [113ae1b](https://github.com/mshahwaiz-ali/grog/commit/113ae1b986d126e651aaef6065aef732f5dd8b04). Touched-file Ruff passed; focused paired operator/session/controller checks: **36 passed, 9 deselected in 12.50 s**. Retained evidence `~/data_drive/grog-o2.JOoDYqcp`. The supplied successful wrapper output contains no stash diff; the actual local stash files are not independently accessible. The previous source candidate is owner-verified, not independently accepted or full-regression verified.

- New O increment: short control-directory lease serializes a persistent stop marker and durable per-cell admission records; no later cell admitted after a successful stop. The already admitted synthetic cell is permitted to complete its existing lifecycle. Partial report and original checkpoint remain inspectable. Status is observational and never claims flatness or integrity.
- Explicit stopped recovery validates a prior independent checkpoint, exactly one immediate original open binding, matching admission record and a separately retained terminal receipt. Reuses native committed flat-terminal recovery or explicit unresolved incident containment, then publishes a fresh checkpoint. No quote execution/retry, no clearing halt or fabricating a closed account. Uncommitted trials remain a native containment escalation.
- New tests cover cross-process stop before/after admission, failed admission persistence, malformed halt record, committed terminal and incident recovery, stale tip rejection, original store preservation and no suffix execution. Candidate verification pending; see [31](31-b3a.md). Next gate: integrated operator/fault rehearsal and R3 consolidation, not automatic rearm or venue access.
- Formal acceptance unchanged: 8/15, B3a partial, G01 draft, V0 open, 72-cell ceiling intact. Active-cell emergency control, independent reconciliation of uncommitted work, actual power-loss durability, continuous monitoring/alerts and external venue qualification remain outstanding.


## 2 January 2027 · O focused verification and persisted paired plan (source candidate)

Owner-local fast-forward to [591a240](https://github.com/mshahwaiz-ali/grog/commit/591a2408300f56848a981e0fc29ce57e20646821), correcting the two test-only Ruff B023 closures from 6085974. Touched-file Ruff passed; focused session, paired inspection and minimum-ticket tests: **31 passed, 14 deselected in 9.18 s**. Retained evidence directory `~/data_drive/grog-o.U7pfQBvZ`. The supplied output contains no stash diff; the wrapper compared ordered stash hashes, but independent inspection of the local files is not available. The new candidate below is not covered by those results.

- Persisted paired plan: canonical JSON reconstitutes explicit native types (no arbitrary code loading), validates the frozen template before writes, binds actual local source/lock/runtime separately from existing synthetic study pins, and limits metadata records without changing the 72-cell ceiling.
- New one-shot preflight/start/inspect CLI reuses paired execution and read-only inspection. Each committed cell publishes a create-only, fsynced receipt-tip checkpoint; an observer failure stops before another cell. Inspection needs an independently retained checkpoint SHA-256. Stale/missing/changed evidence and repeated start fail closed; no implicit recovery, resubmission or authority change.
- Focused candidate tests: cold CLI round trip, original-byte inspection, changed release/digest, missing input, storage refusal, committed checkpoint interruption, failed checkpoint write, explicit calendar/segment codec and capacity rejection. See [31](31-b3a.md). No full regression yet.
- Still pending: actual local qualification of this candidate; integrated paired halt at a safe boundary, explicit recovery/reconciliation operator journey, unattended health and storage/power-loss qualification. R3 independent review, G01, V0 and external gates remain open. B3a partial, 8/15 accepted.


## 1 January 2027 · R2 verification and O operator boundary (source candidate)

Baseline [04680dc3](https://github.com/mshahwaiz-ali/grog/commit/04680dc376f9cc3e9db5db7d5adfcddea7335418). Owner-reported targeted R2: 3 passed, Ruff passed (combined exposure fault and independent winning/losing statements). No separate full final-tree or independent review yet. All nine criteria in [33](33-b3a-implementation-plan.md) retain the documented evidence/exclusions. B3a partial, 8/15 accepted, G01 draft, V0 open.

- O: session preflight and checked export; inspect retained paired prefix without executing pending cells. Preserve explicit recovery, no automatic rearm, original source pins and one-writer controls. Read-only export does not trust report.json or write a new statement into the run directory; CLI emits JSON. Free space/inodes are observations, not quota or durability guarantees.
- V0: add an independent synthetic cross-currency minimum-ticket/statement comparison for BUY and SELL with fee floors, adverse FX and exact zero-size veto immediately below the threshold. No new currency or venue is enabled.
- Verification pending: focused session, paired inspection and minimum-ticket integration tests plus touched-file Ruff. R3 dossier and independent consolidated review instructions in [31](31-b3a.md). Full persisted paired-plan CLI, unattended health/recovery rehearsal, storage fault qualification and external evidence remain outstanding. No claim of completed O or V0.


## 1 January 2027 · R2 freeze and fee replay verified; remaining synthetic evidence

Published R1 `21d2523` and R2 [7117409](https://github.com/mshahwaiz-ali/grog/commit/7117409f6a028a7511806464957925cf3be02fa6). Owner-reported R2 run: 2 passed, 1 failed, 45 deselected in 1.24 s; Ruff passed. Failure was a test assertion treating the existing pytest `home` sandbox as an unexpected artifact. The corrected test compares the directory against its pre-export entries plus the new freeze file; targeted retest 1 passed in 0.31 s. No production or safety change. Ordered five-stash comparison passed before the owner published both commits. R1 and R2 results are split-run evidence, not consolidated final-tree regression.

The freeze record preserves all 672 logical cells, a 72-cell limit and a shortfall of 600, with no execution or holdout release. The changed-fee test uses identical synthetic quotes: two steps at USD 4 round-trip per step versus one at USD 150. Gross USD 0.20 / 0.10, fees USD 8 / 150, net USD -7.80 / -149.90 respectively. The independently registered policy/cost pins differ; no fixed-fill counterfactual is presented as causal replay.

Next source increment adds a predeclared open-position gap plus vanished-liquidity test and a two-case independent statement check (expected USD -7.80 and +1.80 on distinct synthetic paths). These new cases await targeted local execution; do not report them as passed. Combined severe G01 stress, empirical costs, historical data, feasible full-roster capacity, same-study coverage, independent review and seal release remain blocked or unverified. No changes to strategy, risk, execution authority, acceptance or limits. B3a partial; 8/15 accepted; G01 draft; V0 open. Use [33](33-b3a-implementation-plan.md) for exact exclusions and R3 independent review. No repeat of unchanged R1/R2 tests before the next integration gate.

## 1 January 2027 · R1 split-run verification; proceed to R2

Baseline `175b7717ecf61ad9b714d3691b938c66d64ba9aa`. R0's independent consolidated result remains 2,017 passed, 19 optional desktop skips, zero failures. R1 modifies `src/grog/v2/paired_forward.py`, `tests/v2/test_linked_scoring.py` and `tests/v2/test_paired_forward.py` (B3a, [19](19-module-disposition.md) N08 / B3 research runner). No strategy, risk ceiling, venue, dependency or capacity changes. `restore_paired_prefix` reconstructs original evidence using retained receipt tips and the frozen roster; abandoned/open/extra cells fail closed. Existing explicit recovery APIs handle committed terminals.

Owner-reported local verification (locked `.venv`, isolated disk-backed ext4 storage; retained original evidence under `~/data_drive/grog-r1.hfIiaODR`):

| Run | Result | Scope |
|---|---|---|
| Initial R1 seven-module pytest invocation | 68 passed, 3 failed in 570.92 s | paired_forward, linked_scoring, linked_forward, linked_recovery, linked_incident, s1_repeat, epoch_continuity |
| Corrected focused invocation | 3 passed, 7 deselected in 166.38 s | filled_pair, terminal, after-link |
| Ruff and Git diff checks | Passed | Initial and corrected touched tests |
| Repeated consolidated R1 invocation | Aborted by owner | No result claimed; not needed to repeat previously exercised unchanged behaviors before R2 |

Two initial failures were test-only `Fraction` versus `Decimal` subtraction; the third reflected a synthetic EOF with unresolved H1 exposure. The original receipt retained the incident and blocked H1 C2 while S1 continued. Original C0 H1 cash 499948/5 (99,989.60), one completed trade; C0 S1 idle. C1 S1 cash 2499842/25 (99,993.68), two completed trades. The positive fixture now predeclares closeout and supplies later executable quotes. No runtime safety check was weakened. The corrected test checks exact fill/fee/cash/risk arithmetic, carried opening/peak/day/week bases, later filled paths, original-store fresh-process restart without writes, and substituted/missing receipt rejection. The asymmetric-incident and early-interruption cases passed in the first run. Retain the failed artifacts as well as the corrected evidence.

R1 implementation can proceed to R2 on this split-run evidence at the owner's direction. **Not a single 71/71 final-tree run, not independent B3a acceptance, and not a verified historical result.** Recheck ordered stash hashes when publishing; aborted or interrupted checks do not constitute PASS. Formal acceptance remains 8/15, G01 DRAFT and V0 open. New changes need impact-based focused tests; consolidate once at R3 on the final tree. See [33](33-b3a-implementation-plan.md) for R2 and remaining restrictions.

## 1 January 2027 · Independent review and failed regression

GitHub main `1f5896978f20732830018f2d8151530769f1fe2c` differs from the tested `2ad650446264ae4996c323fb6147253aa734bcf5` only in [BM research](13-competitor-research.md). **8/15 accepted through B2d. B3a partial.** Use the [capability matrix](32-v2-reassessment.md) and [Milo sequence](33-b3a-implementation-plan.md). Earlier pending notes describe their own revisions.

Owner reported successful fast-forward, diff checks and Ruff, then **1,838 passed, 179 failed, 19 skipped in 777.94 s** (2,036 outcomes). The original shell stopped on pytest under `set -e` before final stash comparison. Five stashes present at review cannot prove that earlier comparison. Independent transcript SHA-256 is `776900ab5965613b95c0504769a760e3d94eb3d4087b3e4611cef0fae7e00c8f`. The command sequence and fast-forward output agree with the stated baseline.

| Reported class | Count | Independent assessment |
|---|---:|---|
| Direct disk quota | 152 | Unique FAILED summaries with OSError errno 122 (EDQUOT). |
| SQLite disk I/O | 21 | OperationalError in the same run. No proof of a common underlying errno. |
| Recovery hook TypeError | 4 | All four tracebacks name retain_incident. |
| Wrapped quota error | 1 | test_no_network_or_optional_packages explicitly embeds errno 122. |
| Unexpected child exit | 1 | test_simulated_process_exit saw 120 instead of 71. No decisive cause in the captured output. |
| Optional PySide6 | 19 skips | 15 grouped SKIPPED lines, all missing PySide6. |

All 179 failures reconcile. 153 explicitly show quota exhaustion including the wrapped error. The local lastfailed cache contains all 179 IDs plus five others. The first quota traceback reaches ingest._verify while writing replay_spool. SQLite failures span verified replay (10), S1 repeat (4), watchdog (4), inventory (2) and session (1). Use the original summary for counts. A later pass can show non-reproduction on healthy storage without proving why each earlier I/O or child process failed.

In `src/grog/v2/trial_run.py`, the linked caller now passes keyword-only `retain_incident` even when false. The replacement for `_finish_link` in `tests/v2/test_linked_recovery.py::_interrupt_finish` rejects it before recording either tip or raising InterruptedError. The fix changes only the nested signature to `def interrupt(_chain, _spec, trial, _book, bound, *, retain_incident=False):` and asserts `retain_incident is False` before the unchanged capture and raise. Keep both idle variants, changed-store refusal and restart=True flat halt, including original byte, tip, fill and suffix checks. Avoid a catch-all or production fallback. `paired_forward.py` explicitly requests True to retain incidents. Preserve that behavior and the dedicated bad-input test.

### R0 verified · next R1

Test-only commit `8cda906406a40eb0eb6fe98bb9ece0f6fa8274b7` on the reviewed main. Verified its working tree before commit with CPython 3.11.16, disk-backed ext4, fresh bases and the [31 commands](31-b3a.md). Diff check and Ruff over src and tests passed. Focused linked recovery, paired forward and session tests passed **30/30 in 9.28 s**. Consolidated **2,017 passed, 0 failed, 19 skipped in 1,514.83 s**. All 179 original failed node IDs occur in the new cache of 2,028 collected IDs. All 15 grouped skip lines match exactly, exclusively optional desktop imports. The count difference between collected IDs and total outcomes includes collection skips. The five ordered stash hashes matched before and after. No runtime edit or new skip.

The two runs together retained about 1.4 GiB and 13,219 filesystem entries at completion. This excludes transient peaks. No original files were cleared. SHA-256 of focused output `f2b548f64079344051191099191aae34ab2f7f39c6815a89733c630fbbd939c9`, consolidated output `448e1981435912abdbb155e13ee78c3fb592f72bc18cc28b5be26c2ecb859d5e`. The new run verifies the compatibility repair and non-recurrence under isolated storage. Historical root causes of the 21 SQLite errors and exit 120 remain unproven.

**Milo continuation.** From current GitHub main in ~/data_drive/grog, read AGENTS.md and docs 00, 19, 24, 31–33. Complete R1 only under the owner's offline implementation scope. Drive filled paired epochs, changed cash and sizing, fresh-process recovery and a one-role incident through the frozen controller. Preserve all five stashes, seals, risk limits and 72-cell ceiling. Use focused checks in 33 and update the checkpoint. No history, holdout, broker access, sharding, acceptance change or publication without separate authority.

## Historical checkpoint

31 December 2026. B2d accepted at acaae9d3. Eight of 15 cards accepted. B3a partial, G01 draft, V0 open. [31](31-b3a.md) records dated synthetic work. All regression counts below belong to their stated revisions.

## 1 January 2027 — Autonomous paired forward controller (source candidate)

Baseline main: `5c1183ac4810b9f795af6a91c8d176522e324c8f`. Linked execution at
`4b4526640bab307afae1a3129858320c8be46d6d` has owner-local 68/68 evidence.
The subsequent common-scored opportunity-coverage changes and this controller
remain pending consolidated regression.

- Add `paired_forward.PairedForwardEpoch`, `freeze_paired_forward` and
  `run_paired_forward` as an offline controller over the existing chain,
  registered trial runner, ledger, risk gate and common-scored report.
  Freeze both ordered forward paths and every static cell/capacity commitment
  before reading development bytes. Require one shared sealed holdout, matching
  synthetic input metadata and economic controls, nonoverlapping epochs and
  permitted contract transitions. This does not release or read the holdout.
- Resolve both per-cell profiles from each account's own verified opening cash;
  derive the first observation from digest-verified development input and
  subsequent sizing from the existing causal execution machinery. Create
  separate dedicated registry, ledger, artifact and risk stores for every
  started cell. Retain the original evidence and reconcile the paired result.
- Resume only an ordered prefix backed by the original committed receipts
  and current chain tip. Reject missing evidence, an open binding or abandoned
  cell directory; require explicit recovery rather than resetting a store or
  retrying an uncertain execution. A committed unresolved incident blocks its
  own frozen suffix and permits the independent paired path to continue.
  The existing linked-run API retains its exception behavior by default.
- New native tests exercise three ordered contract epochs, authenticated idle
  carry, report-only reinspection, omitted original evidence, contained
  bad-input incidents, blocked descendants, changed holdout/capacity and
  abandoned work. They are authored but not yet executed. Existing filled
  H1/S1 continuity and rotation tests remain in the regression selection.

This is a controller for one matched synthetic H1/S1 forward pair, not the
full expanded G01 matrix. No new risk rule, capacity ceiling, qualification,
external execution route, broker/data access or acceptance change. The
672-cell roster remains blocked by the 72-cell ceiling. B3a partial,
8/15 accepted; G01 draft; V0 unresolved. Full repository regression and
independent acceptance remain pending.

## 1 January 2027 — Common-scored opportunity coverage integration (source candidate)

Baseline owner-verified main: `4b4526640bab307afae1a3129858320c8be46d6d`.
The standalone H1 eligibility reader does not know the paired warmup boundary.
For common-scored artifacts it must return unavailable rather than count
pre-boundary H1 frames as scored opportunities. Populate linked-path eligibility
from the reconstructed matched input pass instead. Associate each archived
submission with its exact original observation; count post-boundary candidate
observations with and without submissions separately from actual missed fills.
Preserve partial/warmup/incident coverage, and identify diagnostic candidates
outside scheduled sessions separately. These counts do not establish feasible
risk, missing quantity, counterfactual fills or opportunity money.

Added arithmetic and existing cross-contract integration assertions. This
increment is not yet regression-tested. No risk, execution authority, roster
capacity, qualification or acceptance changes. B3a partial; 8/15 accepted;
G01 draft; V0 unresolved.

## 1 January 2027 — Linked common-scored S1/H1 forward candidate (owner verified)

Baseline main: `6208b9d2f28c09e1c5d78312bd1c0260bc3abc22`. The previous owner-verified targeted
regression was 75/75. The linked execution increment has owner-local targeted
verification as recorded below. B3a remains partial, 8/15 accepted, G01 draft
and V0 unresolved; full repository regression remains pending.

- Register matched H1/S1 forward windows before results, with a common
  balance-independent cell commitment and an unchanged whole-roster capacity
  check. Resolve each role's policy/profile only against its authenticated
  opening cash. Preserve existing isolated-cell keys and schemas.
- Reuse the linked forward claim, first-observation verification, risk gate,
  ledger, execution archive and recovery boundary. Derive entry and repeated
  S1 rotation accounts from actual causal quotes and authenticated flat
  statements, not a fixture balance oracle.
- Retain the predecessor's cash, peak and risk bases; independently verify
  original terminal, carry record and common-scored evidence. Each separate
  contract or explicit unscored gap starts a fresh joint warmup. An adjacent
  same-contract split is rejected rather than silently losing indicator
  continuity. Intra-epoch scheduled session breaks retain the existing rules.
- Report each independent account and matched cell, including insufficient
  warmup, incidents and unscored gaps. Report descriptive realized net
  differences only; do not rank, qualify or infer matched counterfactual
  profit from divergent accounts.
- New native integration tests target a filled H1/idle S1 first contract,
  unequal authenticated closing balances entering a second contract after a
  gap, missing predecessor refusal, and repeated filled S1 rotations.
  The implementation was published at `c3e93a097c1b3e301572a38d50441e967825309a`.
  Ruff initially found one test import-order violation; the import-only fix is
  `4b4526640bab307afae1a3129858320c8be46d6d`. Owner-local fast-forward,
  `git diff --check 6208b9d2..HEAD` and Ruff over `src/grog/v2` and the
  new test passed. The targeted pytest selection (linked_scoring,
  linked_forward, linked_recovery, continuous_report, s1_scored_report,
  s1_comparison_report, s1_repeat, epoch_continuity) passed **68/68 in
  398.94 seconds**, with all five stashes retained. This is native synthetic
  evidence, not a full regression or B3a acceptance.

No resource ceiling, risk limit, legacy retirement, holdout release or
external execution authority changes. The 672-cell roster is still blocked
by the 72-cell limit; do not shard it. Multi-contract full-roster coverage,
independent acceptance and venue/data gates remain open.

## 1 January 2027 — B3a follow-through: multi-cycle matched reference valuation (owner verified)

Source candidate `789de567f2d65f1cb9e5286239e96003f92417d5`; parent `f392981385f956c57cefecdd93172d1931bbe237`. Atomic flat-halt containment is owner verified (36 passed in 5.98s). B3a partial, 8/15 accepted, G01 draft, V0 unresolved.

- Extend the existing missed-opportunity reader with explicitly preregistered `OpportunityDesign(multi_cycle=True)`. The v1 single-cycle protocol hash, report and behavior remain unchanged by default. The v2 protocol/report pins a separate valuation convention; it does not introduce another execution path.
- Reuse original authenticated independent-account H1 archives, matched stress controls and independently reconciled trip economics. Join submitted cycles by unique causal intent; require matching account, contract, side, decision/dispatch clock, expiry and complete opening snapshot (excluding its store-specific evidence digest) for pricing. Verify archived submitted/requested/filled totals and exact per-trip gross/fee reconciliation. Only fully filled reference quantity with compatible requested size and linear unrevised reference charges can price missing stressed quantity.
- Preserve signed pro-rata benchmark allocations per matched cycle, priced quantity and subtotal separately from unpriced quantity. If any submitted missing quantity is unpriced, the complete aggregate money remains unavailable. Record reference-only decisions as unmatched submissions, not inferred missed fills; later account divergence is not a matched economic opportunity. Actual cash, execution permissions, risk policies and capacity ceilings are unchanged. No external access, qualification, ranking or hypothetical money booked to cash.
- Candidate tests cover multiple priced cycles with both signed gains and avoided losses, partial valuation after opening-account divergence, unmatched decisions, duplicate identity, insufficient reference fills, nonlinear charges and empty paths. Native cases reuse the original latency fixture with v2, two fully filled repeated paths with differing cash, and a focused two-cycle latency fixture intended to preserve the first result while missing the second entry. Test-only timing option retains the existing default. The native expected results are assertions, not observations.
- Four changed source/test paths inspected, line-length and fast-forward ancestry checked. Subsequent owner-local verification at `a31dd02bc248af98fb1a91168c17db3758fe2d8d`: **75 passed in 7.61s** (opportunity valuation/report, missed execution and trial entry tests); targeted Ruff and `git diff --check f3a8af63..HEAD` passed. All five stashes retained. Native repeated paths and the matched second-cycle latency miss passed. This extension is restricted to matched independent-account development cells; complete cross-contract/common-scored valuation, unsubmitted signal opportunity coverage, and execution of the complete roster under an independently approved feasible capacity remain open. No acceptance claim.

## 1 January 2027 — B3a consolidated source/evidence review and flat-halt containment (owner verified)

Audit baseline `f914166e68e65292007b8f0c4c3d4a1229afd599`; source candidate `4c17a6b91279b5c00ed21ae1420fb83514873895`. Roster feasibility is owner verified (36 passed in 0.34s). Formal acceptance remains 8/15; B3a partial, G01 draft, V0 unresolved.

**Scope and disposition.** Re-read the governing risk, validation, module-disposition, G01, card, reassessment and implementation-plan contracts (07/08/19/21/22/32/33), current checkpoint evidence (24/31), repository source/test inventory and material implementations in strategy, research, trial/run, account chain, continuous performance, missed execution/opportunity, scored comparison and roster preflight. This is a consolidated source and recorded-test-evidence review, not a freshly executed full suite, independent reviewer sign-off or proof of all branches.

| Requirement | Current synthetic disposition | Remaining condition |
|---|---|---|
| Causal strategy intents, controls, preregistration, holdout exclusion | Implemented; pure strategy module and bounded registered development paths inspected; prior targeted evidence retained | Consolidated regression, frozen executable study design and independent acceptance review |
| Continuous accounts, original predecessor risk, idle periods, marked equity, paired risk-day inference | Native targeted evidence recorded, including 20/20 paired-day, 60/60 recovery and 31/31 carry checks | Broader fault/epoch combinations; flat halted terminal containment addressed below |
| Unknown exposure, recovery and descendants | 66/66 targeted containment tests owner verified | Do not treat unresolved or unauthenticated states as financial terminals |
| Common scored H1/S1 | 61/61 single-cell/archive coverage tests owner verified | Cross-contract/gap rewarm and continuous scored paths are not established; native multi-risk-day scored evidence incomplete |
| Monetary opportunity | Signed pro-rata single-cycle matched reference implemented; source explicitly refuses multi-cycle pricing | General multi-cycle matched reference and explicit unsubmitted-opportunity coverage remain incomplete; no hypothetical money in cash |
| Complete roster and resource feasibility | 36/36 preflight tests owner verified | Full 672-cell matrix exceeds 72-cell limit by 600; even one expanded fold exceeds by 12. No sharding, cap relaxation or inferred resource measurements |
| Real economics, frozen G01 and historical/holdout qualification | Blocked / not undertaken | V0-quality evidence, preregistration and separate authority; historical outcome belongs to B3b, not a synthetic B3a pass |

**Actionable gap.** A flat, financially reconciled protective halt already prevents additional dispatch, but the newer linked controller previously needed separate manual block events to account for descendants. A crash after the FAILED flat receipt also could not finish the link using the recovery-only API. Add opt-in atomic suffix containment to the existing terminal event: retain the real financial terminal, original halt and every blocked descendant under one expected-tip append. The replay validates the exact frozen suffix. No synthetic cash or marks for blocked slots; old terminal events and explicit legacy block calls remain readable. The newer linked path enables this on halt. Recovery additionally accepts only a committed FAILED protective halt with independently verified flat economics, original claim/store and matching durable halt; unresolved failures remain rejected and no execution is replayed. The older registered-forward flat-failure behavior is unchanged.

**Candidate verification.** Four changed source/test paths inspected and fast-forward ancestry checked. Adapt the existing native halt case and add direct/restart cases with two blocked descendants, exact prefix loss, unchanged original risk/registry bytes on recovery, missing evidence and no confirmed series. Subsequent owner-local verification at `f3a8af6342267ae6b27dd559f8e6f64578624c30`: **36 passed in 5.98s** (linked, account chain and continuous report tests); targeted Ruff and `git diff --check 1b0d20b6..HEAD` passed. All five stashes retained. Direct and interrupted reconciled flat-halt suffix containment passed. No strategy, risk, capacity, data-access or execution permission changes. No acceptance claimed.

**Next decision.** Finish the focused regression for this correction, then resolve the material scored-carry and opportunity gaps with bounded native traces. Treat full-roster execution as explicitly blocked under the current cap, not as a missing button or a reason to silently split a preregistered study. Consolidated full regression and independent card decision remain required. Do not advance to B3b, external history, holdout, demo or funded execution.

## 1 January 2027 — B3a follow-through: full logical roster feasibility preflight (owner verified)

Source candidate `3829012700ca919391cb007bc46e35591087be76`; parent `edf2a76df4a852097b687e7802d0aee72ec1e304`. Common scored coverage is owner verified (61 passed in 359.57s). B3a remains partial, 8/15 accepted, G01 draft, V0 unresolved.

- Add read-only `roster_feasibility` over the existing complete logical roster. Each declared development partition must bind to the original synthetic B1 source/segment digest, scope and session/event calendar, with contract validity and known-at checks. Reuse the native bounded schedule and S1 closure geometry; flag missing metadata, unsupported contract transitions and incompatible comparison windows. Reject sealed segment digests, unexpected slots and substituted metadata before any input read. No quotes or files are opened.
- Require explicit positive per-cell allocations for attempts, cycles, bars, archive, terminal and claim bytes. Use the unchanged `forecast` limits and `window_capacity` validation; retain missing allocations, over-limit fields and inadequate scheduled-bar budgets in the complete report. Sum declared allocations without representing them as measured disk, memory or runtime. A scheduled-bar minimum is not readiness evidence.
- Full eight-fold expanded roster requires 672 cells, exceeding the 72-cell limit by 600. Even one complete fold requires 84 cells, exceeding it by 12. The preflight retains all rows and reports a study-level capacity stop regardless of valid individual allocations. It cannot register or execute cells, shard the roster, access the holdout, or qualify a result. Separate contract-epoch planning, measured full workload, actual verified bytes, aligned carry/rewarm and account profile resolution remain unresolved.
- Two-file source/test candidate ancestry inspected, with line-length checks. Five new focused cases cover missing metadata and allocations, valid individually bounded allocations still blocked by the global limit, budget edges, real declared session misalignment for both comparison roles, and substitution/holdout/unknown slot rejection. Native Ruff and pytest remain pending owner verification; no full matrix executed. Subsequent owner-local verification at `1b0d20b6c517316eb356a0fa31025bc3e5d265b9`: **36 passed in 0.34s** (`tests/v2/test_study_roster.py`, `tests/v2/test_path_exercise.py`). Targeted Ruff and `git diff --check d2c5f9d..HEAD` passed; all five stashes retained. The preflight's complete-cell visibility and explicit global capacity stop are verified, not full-roster execution or resource qualification. After targeted verification, independently audit the remaining material B3a requirements rather than adding redundant planning diagnostics.

## 1 January 2027 — B3a follow-through: common scored entry and calendar coverage (owner verified)

Source candidate `5c8f9ec4c074c25f0612fc29f98882573f15ca4b`; parent `f100f24c2b07f9ffc06b23eda249448f7e60f438`. Incident containment is owner verified (66 passed in 12.92s). B3a partial, 8/15 accepted, G01 draft, V0 unresolved.

- Extend the existing common-boundary S1/H1 report rather than adding another execution engine. Recover every original submitted cycle trigger from the verified archive, first execution profile, rotation bindings and quote history. Match its sequence, receipt clock and quote digest against the independently replayed pinned development stream after common readiness. Reconcile total and per-session submitted counts; reject missing or substituted later trigger observations. Keep the existing first-entry and whole-window observed net outputs.
- In that same bounded readiness pass, reconcile all scheduled full bars, finalized bars and pre/post-boundary observations by session. Retain warmup, partial warmup, partial scheduled sessions, incomplete observation coverage, fully included scored calendars, and observations outside the scheduled receipt-time slices. Group only all-included, completely scored scheduled risk-day labels. Distinguish calendar inclusion from continuous joint readiness or tick completeness. Preserve actual observed session net when flat financial boundaries are available, but withhold a complete-period observed H1-minus-S1 difference for warmup, partial, incomplete or unvalued periods. No imputed zero, ranking or bootstrap permission; scheduled gaps are disclosed.
- Candidate arithmetic exercises two fully included sessions on one pinned risk day, a partial-period loss, a scheduled gap, an unfinalized tail, missing and altered later entry observations, and unavailable period money. Existing native short and H1 filled common-boundary cases additionally assert retained coverage and actual loss; a new repeated S1 case obtains the original causal rotation account fixture and checks both actual archived triggers. No changes to S1/H1 parameters, execution logic, risk policy, capacity limits, or historical terminal schemas.
- Six-file source/test candidate and fast-forward ancestry inspected; native tests and Ruff remain pending owner verification. Subsequent owner-local verification at `d2c5f9d9aa931dcd54adcabf601a22ba061484cc` (including the import-order-only correction): **61 passed in 359.57s** (scored, warmup and comparison arithmetic/report tests, repeated S1 and window reporting). Targeted Ruff and `git diff --check 2401415e..HEAD` passed; all five stashes retained. Native single-cell coverage and repeated archived S1 triggers are verified, not full cross-contract scored execution or G01 qualification. The added coverage is within one preregistered cell, not proof of cross-contract S1/H1 scored carry or full joint readiness across gaps. Native multi-risk-day common-scored coverage, cross-contract/gap rewarm equivalence, general multi-cycle monetary missed-opportunity valuation and full roster execution feasibility remain open. Keep G01 draft and no holdout, external execution or formal acceptance.

## 1 January 2027 — B3a follow-through: durable unresolved incident and blocked suffix (owner verified)

Source candidate `98a9ad5ee4334074eae693010446964c5a22f9dd`; parent `1f6214b168fb45ddda778ffa868828750c5dac4e`. Pre-dispatch predecessor risk was owner verified (31 passed in 25.21s). B3a partial, 8/15 accepted, G01 draft, V0 unresolved.

- Add one append-only `study-incident-v1` event that binds a committed unresolved FAILED receipt to the retained original chain child, registry tip, claim, artifact and risk-store identity. Observe the actual latched halt, outbox state, reserved units and attempt count and retain a separate whole-store snapshot digest at recording. Atomically classify the failed slot as incident and all frozen descendants as blocked, without inventing cash, fills, marks or terminal performance. Retain the original child event and the last verified financial prefix. No replay, halt clearing, gate mutation or risk/cap relaxation.
- Both linked-forward and registered-forward paths record committed unresolved failures (including post-binding capacity stops); explicit `record_linked_incident` handles the committed failure after interrupted execution recovery. If receipt/store authentication fails or no committed failure exists, the old open binding remains fail-closed. Proven flat failed terminals keep their separate financial treatment; repeated explicit blocks after a flat halt are now allowed in roster order. The legacy registered controller's flat-failure open-binding behavior is deliberately unchanged.
- Continuous reporting surfaces recorded incidents and blocked suffixes even without original receipt files, labels the captured risk snapshot as historical, verifies supplied original failed receipts, and retains only the authenticated financial prefix. No unresolved cash is supplied to inference. Candidate checks include two blocked descendants after UNKNOWN recovery, substitute receipt/gate rejection, duplicate recording and subsequent dispatch rejection, unchanged original gate/registry bytes, capacity failure, and a verified loss followed by a failed rolled contract and two blocked descendants.
- Eight-file source/test candidate ancestry, remote source excerpts and line-length checks inspected. Native execution and Ruff remain pending owner verification; no claim that candidate assertions pass. Subsequent owner-local verification at `2401415e717eb2913b411a6e1e80ab8f6587e76f`: **66 passed in 12.92s** (linked, account chain, roll account and continuous report tests). Targeted Ruff and `git diff --check 1969264b..HEAD` passed; all five stashes retained. The incident containment and loss-prefix regressions passed; no new acceptance or qualification. Formal acceptance and qualification unchanged. Next: complete material scored opportunity coverage and roster feasibility, then independently audit B3a against canonical requirements.

## 1 January 2027 — B3a follow-through: predecessor risk at the linked dispatch boundary (owner verified)

Source candidate `f4436066856da7453ec09ef1632ce3c2184c15ac`; parent `1bb0b63c5d7b6aee6678d94f19e3bc07926c566f`. Committed linked-terminal recovery is owner verified (60 passed). B3a remains partial, 8/15 accepted, G01 draft, V0 unresolved.

- Source inspection found a distinct pre-dispatch continuity gap: the linked account chain checked the prior terminal tip and closing cash, while the next gate could supply a new or rebased carried state. Later report rejection is not a sufficient protection against new exposure. Require original immediate predecessor `WindowEvidence` in `run_linked_forward` and pristine `recover_linked_forward` for every subsequent forward window; genesis requires no carry or predecessor evidence.
- Reuse the existing original-store performance proof, chain binding, exact timed marks and authenticated opening. Verify the predecessor's claim, actual flat COMPLETE receipt, original gate, historical peak/time-underwater, cash and destination. Require the exact persisted carried-risk object and unchanged risk-policy parameters before new dispatch; reject a changed roll contract. The legacy registered controller keeps its existing independent carry authentication. No risk, resource-cap, execution-mode, or historical-schema change.
- Add two parametrized native regression candidates in `test_linked_carry.py`: direct roll and pristine restart after a synthetic loss and one-hour unscored gap. Refuse missing original evidence, a fresh gate at the exact closing cash, a forged lower peak, and a substituted predecessor gate before any dispatch or new claim. Existing linked, scenario, fee, risk-day, continuous and recovery fixtures now explicitly supply their original predecessor evidence. The exact expected losses and native outcomes are assertions, not measured results.
- Candidate ancestry and remote source/test excerpts inspected; native Python compilation, Ruff and targeted regression remain pending owner verification. Subsequent owner-local verification at `1969264bcba7159bc59c60410fb0c29e3351ca4d`: **31 passed in 25.21s** (linked, continuous, scenario inference, fee replay, fold inference, risk-day and multicycle stress report tests). Targeted Ruff and `git diff --check 126307cf..HEAD` passed; all five stashes retained. The new direct and restart predecessor tests passed. No acceptance or qualification claimed. GitHub code search returned no matches despite known call sites; relevant callers were inspected directly. Full regression is still required at the acceptance milestone. Failed/unresolved bindings remain fail-closed; durable incident/suffix reporting and remaining scored opportunity/roster feasibility work are open. Offline synthetic only, no holdout or qualification.

## 1 January 2027 — B3a follow-through: committed linked-terminal recovery (owner verified)

Source candidate `4eef413b8a856bdac5aff4870c922513bc151e93`; parent `055f418c886350cf5656c7fa606744cf0338c226`. Native paired risk-day evidence is owner verified. B3a remains partial, 8/15 accepted, G01 draft, V0 unresolved.

- Identified a restart boundary: the registry can durably commit FINISH before the continuous account chain commits its terminal. Existing pristine-binding recovery must not replay an already started trial. Add `recover_linked_terminal` for the explicitly pinned COMPLETE H1 result only, with original registry/chain tips, claim, artifact directory, gate identity, policy, window, predecessor and capacity bindings. Reconstruct original flat cash, archive and timed marks through the existing independent performance reader; recheck the whole-store pin and attribution under the original gate transaction and append only the missing chain terminal. No order replay, new data read, halt clearing or cap change.
- Four candidate integration cases in `tests/v2/test_linked_recovery.py`: interrupted filled and idle terminals followed by a one-hour unscored gap and a distinct contract fill, altered original risk store, and an interrupted open trade recovered as UNKNOWN with reserved risk and no subsequent roll. Include stale tip, wrong predecessor, substitute gate, repeated completion rejection, unchanged original registry/risk bytes and gap-sensitive reporting assertions. The synthetic loss expectations are test assertions, not observed results.
- Exact remote source and test content independently compared with the candidate after publication; additive two-file source commit and fast-forward ancestry verified. Native execution, Python compilation, Ruff and regression remain pending owner verification. Subsequent owner verification at `126307cf35bc7fbeacecb5296a147b6b00cde97f`: **60 passed in 8.74s** (`test_linked_recovery.py`, `test_linked_forward.py`, `test_continuous_report.py`, `test_trial_run.py`). Targeted Ruff and `git diff --check 7ec93dd..HEAD` passed; all five stashes retained. The four new integration cases passed, including UNKNOWN reservation preservation and refused roll. No strategy qualification or formal card acceptance. The new recovery route is deliberately unavailable for failed/unresolved terminals; it does not replace the separate original recovery procedure or imply comprehensive fault coverage. No historical qualification or formal card acceptance.

## 1 January 2027 — B3a follow-through: native paired risk-day fixture (owner verified)

Parent `34063fc55e071b79b84273fc170d07031d1f8b39`. The logical roster is owner verified; 8/15 accepted, B3a partial, G01 draft, V0 unresolved.

- Reuse the original registered H1, risk, linked-account, eligibility, performance and scenario reporting paths. Add an opt-in test-only calendar transformation of the existing 101-hour closeout fixture: 20 risk days and 21 scheduled sessions per contract window, including two sessions on the first day. Shift all original event and receipt clocks together and preserve the quote order, economics, contract identity rules and 128-bar fixture forecast. Two adjacent synthetic contract windows, four independent paths (primary BASE, flat control, ADVERSE and SEVERE), eight attempted cells within the existing 72-cell cap.
- Expected first-window synthetic losses from the executable-side prices and two-step fee charges are USD 7.80 BASE and USD 8.20 ADVERSE/SEVERE. The second window is entirely idle and must carry each path's actual cash and marked peak. Compare 42 exit sessions separately from 40 complete risk days; check all boundaries, exact daily returns, risk ratios and identical 5/10/20-day paired bootstrap coverage (10,000 draws). The 20-day block has a deterministic mean. Missing severe suffix must retain the loss but withhold paired inference, and an altered original calendar must reject.
- Isolated Python 3.13.5 compiled the new test and the calendar helper. Independent fixture arithmetic checked 101 scheduled bars, exact receipt offsets, all observations in their sessions, risk-label ordering, flat cutoff, two calendar shapes and expected daily variance. Native test execution and Ruff remain pending owner verification. Expected net values and native outcomes are assertions, not observed results. Subsequent owner verification at `7ec93dd60bc48685ead23319eb8d710ee7b5f1f1`: **20 passed in 16.14s** using `.venv/bin/python -m pytest -q tests/v2/test_risk_day_report.py tests/v2/test_scenario_inference.py tests/v2/test_window_report.py --tb=short`. Targeted Ruff and `git diff --check 15f7ff94..HEAD` passed; all five stashes retained. The native fixture confirmed the stated synthetic losses, 40 risk days, 42 sessions, idle carry, marked drawdown and paired bootstrap checks. No historical inference or qualification.
- No runtime changes, new execution authority, cap changes, data access, or strategy qualification. Complete native verification before additional fault interactions, full scored opportunity coverage, and consolidated B3a acceptance review.

## 1 January 2027 — B3a follow-through: full logical study roster (owner verified)

Parent `d7354b55499d66a1967cf806a4e20fb38169e15b`. Common-boundary synthetic replay is owner verified (76 passed in 46.24s). B3a partial; eight of 15 cards accepted (53.3%), G01 draft, V0 unresolved.

- Add read-only `study_roster.py`: a versioned planning identity commits the complete H1 strategy set, ordered development partitions, declared frictions, short permission, frozen S1 delay and simulator calendar mode. Derive cell identities from the committed schedule, fold, phase, scenario, strategy and execution model. Preserve one designated H1 primary in every group; S1 is diagnostic, not another confirmatory primary. Use existing strategy and simulator pins, not invented executable configurations.
- Eight folds times two phases times three scenarios give 48 comparison groups: 576 ordinary H1 cells and 48 S1 diagnostics (624 nominal). Under the current separate common-scored S1 implementation, an additional aligned primary H1 companion per group is needed unless a future design establishes a reusable matched account. The expanded planning count is therefore 672, not a new authorized roster size or additional confirmatory hypotheses. Keep companions distinct from ordinary H1 paths; preserve unsupported unaligned S1 partitions rather than silently dropping them.
- Logical cells are not registered attempts, resolved account profiles, scored results or a new execution controller. Report the existing 72-cell unqualified study limit and refuse to imply capacity authorization; even a full single-fold nominal matrix has 78 cells. No chunking, resource limit change or holdout access. Actual session alignment, per-contract resolution, causal carry, resource forecasts, complete execution evidence and report integration remain open. This is a planning estimate for the present comparison architecture, not an amendment of the frozen primary or a promise that the proposed 48-month calendar is feasible.
- Both candidate Python files compile under Python 3.13.5, all lines <=100 characters, and the uploaded Git blob hashes match the local candidate. Four focused repository tests cover the full enumeration, uniqueness, matching primary/companion identities, unsupported cells, capacity refusal, changed assumptions and invalid roster. Native pytest and Ruff remain pending owner verification; no native pass claimed for this batch. The subsequent owner-local verification at `15f7ff9427aab780a8c36cb89125b7f54baea1c6` passed **4 tests in 0.18s** (`tests/v2/test_study_roster.py`); Ruff and diff checks passed and all five stashes were retained. This verifies enumeration, not execution of the 672 logical cells.
- Continue with complete native paired risk-day evidence and the remaining acceptance audit. Keep broader gap/roll and recovery coverage, full roster execution, real venue economics, G01 and V0 open. Offline synthetic only.

## 1 January 2027 — B3a follow-through: common-boundary synthetic replay (owner verified)

Parent `ebefcd1769d63f2db7271ba39cd58bb1749224a1`. Causal common-readiness diagnostics are owner verified (24 passed in 65.71s). B3a partial; eight of 15 cards accepted (53.3%), G01 draft, V0 unresolved.

- Introduce an opt-in, separately preregistered common-scored design and distinct simulator pins. Both isolated genesis accounts consume the same verified development observations and the original S1/H1 feature engines; neither can submit before the first joint causal readiness observation. The shared streaming tracker preserves earlier proposals and later readiness losses; it does not reset indicators, infer fills, suppress later supervision or modify the independent risk/OMS. H1 receives its own management semantics. Old design keys, simulator pins and historical artifacts are unchanged. Refuse unbound design, reused/changed controls, carry-in, unsupported rewarm, and mismatched execution mode. No capacity expansion.
- Bind the mode in the pre-execution claim and retain the streaming alignment in the terminal. A read-only common-scored report independently reconstructs readiness and both original reconciled account reports, verifies the archived first-entry sequence and receipt clock against the joint boundary, and checks both terminal alignments. No joint readiness means no scored opportunity, not a zero return. Missing or incident evidence withholds the paired result. Report observed whole-window net differences only when both genesis paths have complete authenticated evidence and no earlier entry. Preserve actual losses and no ranking/qualification/holdout authority.
- The three native candidate cases cover a short window with no dispatch, a dense 250-hour window with an early H1 breakout suppressed and one expected actual post-boundary round trip (independent expected net -10.40 USD from two steps at 400120/400000 and four USD fees per step), and an actual frozen S1 trade after the common boundary. The draft tree initially rejected a blob reference; rebuilt the unpublished tree and verified all nine expected Python paths against the parent before publication.
- Isolated Python 3.13.5: **28 passed in 0.18s** via `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -m pytest -q tests/v2/test_s1_{comparison,warmup,scored}_arithmetic.py --tb=short` (eight new tests plus twenty existing arithmetic cases). The exact local `s1_warmup.py`, `s1_scored.py` and `test_s1_scored_arithmetic.py` match their candidate Git blob hashes. Native checked execution, reader integration, related regressions and Ruff remain pending owner verification.
- This is a single-window synthetic engineering candidate, not complete common scored opportunity coverage across gaps, rolls and risk days; no statistical paired inference or historical qualification. Later readiness changes are disclosed and native strategy-specific gates continue. Keep the complete strategy roster, remaining fault combinations, actual venue economics, G01 and V0 open. Preserve legacy behavior, risk limits and permissions. Offline synthetic only.

- Owner verification at `d7354b55499d66a1967cf806a4e20fb38169e15b`: **76 passed in 46.24s** using `.venv/bin/python -m pytest -q tests/v2/test_s1_scored*.py tests/v2/test_s1_{comparison,warmup}_arithmetic.py tests/v2/test_trial_run.py tests/v2/test_window_report.py --tb=short`. Ruff and `git diff --check ebefcd1..HEAD` passed; all five stashes retained. Verified the single-window common-boundary synthetic replay, including pre-boundary suppression and actual H1/S1 fills. Not historical qualification, complete cross-roll coverage or paired statistical inference.

## 1 January 2027 — B3a follow-through: causal common-readiness alignment (owner verified)

Parent `8fff7e2a370d4dc273f371193bc6b692770f871a`. Separate S1/H1 comparison is owner verified (10 passed in 41.70s). B3a partial; eight of 15 cards accepted (53.3%), G01 draft, V0 unresolved.

- Add a versioned optional alignment commitment to the existing separate S1/H1 comparison design; default v1 keys remain unchanged. The new read-only `s1_warmup.py` requires that commitment and both original authenticated complete matched terminals. Replay only the pinned, byte-bounded synthetic development input, through B1 verified observations, original frozen S1 pipeline and H1 decision frames. Recheck the terminal evidence after reading; no order replay or new access authority.
- Locate the first actual eligible H1 frame where the original frozen S1 analysis context has known H1 bias (neutral permitted), valid positive H1/M15 EMA and M5 ATR, and fresh feed and acceptable quote age. The original thresholds remain pinned (100 H1 bars for H1, 250 H1 and 50 M15 for S1, M5 ATR warm-up as implemented). No future bars or first-trade timestamps determine readiness. Observe and disclose irregular S1 history separately, not a new strategy veto. Count accepted observations, eligible H1 frames, unoccupied H1 signal proposals, fresh S1 READY events and side/timing candidates, joint frames, lost readiness and irregular history before/after the causal boundary; retain the unfinalized H1 tail. These counts use different decision clocks and are not equal executable opportunities or actual fills.
- Missing complete evidence or bounded input withholds alignment. No common scored start, paired net inference or ranking is granted: existing paths may have traded before readiness and are not retrospectively re-scored. A separate precommitted, flat-start common-boundary replay with appropriate gap/roll handling and complete scored opportunity evidence is still required.
- Isolated Python 3.13.5: **20 passed in 0.07s** via `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -m pytest -q tests/v2/test_s1_warmup_arithmetic.py tests/v2/test_s1_comparison_arithmetic.py --tb=short` (12 new alignment cases and eight existing comparison arithmetic cases). All five candidate Python files compiled, lines <=100 characters, and uploaded Git blob hashes match. Two new native cases cover insufficient short history and a dense minute-by-minute neutral stream expected to reach 250 finalized H1 bars on observation 15001, without fills or original-store changes. Native tests and Ruff have not been run in the isolated environment and remain pending owner verification.
- No strategy, risk, ledger, dispatch, legacy or capacity change; diagnostic only. Keep B3a partial, G01 draft, V0 unresolved, common scored replay, full roster/risk-day evidence, remaining fault combinations and real venue economics open. Offline synthetic only.

- Owner verification at `ebefcd1769d63f2db7271ba39cd58bb1749224a1`: **24 passed in 65.71s** using `.venv/bin/python -m pytest -q tests/v2/test_s1_{comparison,warmup}*.py --tb=short`. Ruff and `git diff --check 8fff7e2..HEAD` passed; all five stashes retained. Verified the causal readiness diagnostic, not a common-boundary scored replay.

## 1 January 2027 — B3a follow-through: separate S1/H1 comparison cells (owner verified)

Parent `d2614ea068c4dc7a7c68198502c69b464be1bdad`. Combined faults are owner verified (22 passed in 3.45s). B3a partial; eight of 15 cards accepted (53.3%), G01 draft, V0 unresolved.

- Add read-only `s1_comparison.py`: precommit a single logical comparison cell through two separate registries, one for the primary S2 H1 path and one for repeated frozen S1 diagnostics. Bind the identical partition, phase, fold, code, seed, calendar, input, policy and economic assumptions. Permit only strategy and simulator pin differences; validate the registered execution identity, friction, short permission, S1 delay and original store identity. Refuse duplicate stores, changed designs and mismatched claims. This is a local committed design, not independent timestamp proof.
- Preserve each path's original reconciled window report, including actual net, exposure and terminal failure where evidence is available. Show exact observed H1-minus-S1 cash and exposure differences only for two verified complete paths with equal opening economics; never treat these as paired inference or a ranking. Explicitly distinguish frozen S1 entry-band/M5-expiry/stop/target behavior from H1 channel/ATR/trailing/time rules. Withhold the common scored start and paired comparison until shared causal warm-up is established; equal dates and idle zero P&L alone are not equal scored opportunity. Missing or unfinished evidence stays unavailable. No execution, risk, holdout or strategy parameter changes.
- Isolated Python 3.13.5: **8 passed in 0.06s** using `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -m pytest -q tests/v2/test_s1_comparison_arithmetic.py --tb=short`. All three candidate files compile, lines <=100 characters and their Git blob hashes match. Two native integration candidates exercise a shared quiet window, changed design and reused-store refusal, and an actual frozen S1 trade against a separately executed H1 path on the same input. Native repository execution remains unavailable here (GitHub DNS resolution failure); integration and Ruff pending owner verification.
- The common scored start (including frozen S1's 250-H1-bar warm-up and multitimeframe prerequisites), aligned opportunity evidence, full multi-phase/strategy roster and cross-session inference remain open. S1 remains diagnostic, not a replacement primary. Other outstanding B3a coverage, G01, V0 and real venue economics remain open. Offline synthetic only; no qualification or permissions change.

- Owner verification at `8fff7e2a370d4dc273f371193bc6b692770f871a`: **10 passed in 41.70s** using `.venv/bin/python -m pytest -q tests/v2/test_s1_comparison*.py --tb=short`. The earlier `61395d3` attempt stopped at Ruff I001; `8fff7e2` corrected only import ordering. Ruff and `git diff --check d2614ea..HEAD` passed; all five stashes retained. Separate matched S1/H1 original-store comparison is verified, not common scored inference.

## 1 January 2027 — B3a follow-through: combined cancellation, gap and exit-depth faults (owner verified)

Parent `7a2ab7d930a851722731ab03fc779dd5a739e5f6`. The monetary missed-opportunity benchmark is owner verified (27 passed in 3.27s). B3a partial; eight of 15 cards accepted (53.3%), G01 draft, V0 unresolved.

- Add four checked H1 integration cases in `tests/v2/test_combined_faults.py`, crossing BASE/ADVERSE spread assumptions with restored/unavailable exit liquidity. Reuse the existing native strategy, independent statement, event-calendar revision, OMS and evidence readers; no production source or safety rule changes.
- Require one partial entry, an earlier causally published calendar cutoff, cancellation and reduction requests, a price gap through confirmed protection during pending cancellation with no executable exit depth, and definitive cancellation. The combined scenario must latch a halt, retain the actual exposure until observed execution, and never duplicate dispatch. With restored exit depth the expected one-step stop exit yields -9.60 USD (BASE) or -9.80 USD (ADVERSE), including the 4 USD round-trip fee; retain the reconciled failed loss and excess initial risk rather than treating it as success. With no restored depth the expected position remains open, the watchdog records stale observation evidence, and return/settlement remains unavailable. Neither cancellation nor stop trigger alone is a fill.
- Cross-check the original terminal receipt, fault episodes, displayed depth and authenticated window performance, including no reader writes, no extra cash adjustment, and refusal of terminal reruns. These are explicit mechanical synthetic faults, not historical or venue qualification.
- Candidate file compiled under Python 3.13.5, all lines <=100 characters; independent Fraction arithmetic reproduced the two expected losses; uploaded Git blob matches `aeb14359c6d94a1db25e550a7e6ae2a80e9f54a0`. Native repository execution is unavailable here (GitHub DNS resolution failure); all four integration cases and Ruff remain pending owner verification. No repository pytest pass claimed for this candidate.
- Broader fault combinations remain an open coverage requirement, including independent acknowledgement/unknown-state, restart and contract-boundary interactions not exercised by this fixture. S1 comparability, complete risk-day and strategy roster evidence, real venue economics, G01 and V0 remain open. Preserve risk limits, capacity, all historical evidence and permissions. Offline synthetic only.

- Owner verification at `d2614ea068c4dc7a7c68198502c69b464be1bdad`: **22 passed in 3.45s** using `.venv/bin/python -m pytest -q tests/v2/test_{combined_faults,fault_report,calendar_execution}.py --tb=short`. Ruff and `git diff --check 7a2ab7d9..HEAD` passed; all five stashes retained. Verified the four combined cancellation, gap and exit-depth cases. Broader restart, unknown-state and contract-boundary interactions remain open.

## 1 January 2027 — B3a follow-through: monetary missed-opportunity benchmark (owner verified)

Parent `77f947485ba37ffcd502d8167b82c338d43d3b61`. Fee replay is owner verified (2 passed in 5.03s). B3a partial; eight of 15 cards accepted (53.3%), G01 draft, V0 unresolved.

- Add read-only `missed_opportunity.py`. A versioned opportunity design commits the existing matched stress design and a fixed reference-fill pro-rata convention before any terminal. Require the complete preregistered development matrix, original independent gate stores, unchanged policy/strategy/input controls, and definitive archived missed quantities. Reuse the verified private history from the same read snapshot in `window_performance.py`; public performance output and execution behavior are unchanged.
- Price only a reconciled single-cycle match with the same immutable entry intent, side, expiry, clocks and opening snapshot (excluding attempt-specific evidence identity), fully filled reference quantity at least as large as stressed requested quantity, and reference charges consistent with the linear policy. Allocate reference realized gross and fees in proportion to the submitted-but-unfilled quantity, preserving the signed net. A reference result is not proof that those fills could have occurred under stressed execution or a causal marginal P&L estimate. No hypothetical amount enters cash, risk, reservation, sizing, ranking or qualification. Keep the earlier missed-entry and matched-stress report schemas and meanings unchanged.
- Missing original evidence, noncomplete or unreconciled terminals, incomparable/multiple cycles and insufficient reference quantity withhold valuation; authenticated actual losses remain visible. A complete pair with zero definitive missed quantity reports zero only for this scope; unsubmitted signals and quantity differences due to risk sizing are excluded. Refuse changed design, incomplete registered execution matrix, reused gate stores and mismatched evidence. No authorization change.
- Independent hand calculations: two-step reference winning gross 17.80, fees 8, net +9.80; losing gross 0.20, fees 8, net -7.80. One missed step allocates +4.90 or -3.90, respectively. The actual missed-path cash remains unchanged. The new native fixture reuses the prior winning/losing latency and combined spread/latency/depth cases and is intended to verify these values, retained losses on withheld evidence, and provenance refusals.
- Isolated Python 3.13.5: **14 passed in 0.10s** using `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -m pytest -q tests/v2/test_opportunity_valuation.py --tb=short` in the isolated candidate tree. The exact three new files compile, lines <=100 characters, and their Git blob hashes match. Native report integration, the additive private proof change and Ruff remain pending owner verification. No claim of actual incremental execution, real-world opportunity valuation, historical performance or G01 completion. General multi-cycle allocation, authenticated partial-miss integration, broader fault combinations, S1 comparability, complete risk-day/roster evidence and actual venue economics remain open.

- Owner verification at `7a2ab7d930a851722731ab03fc779dd5a739e5f6`: **27 passed in 3.27s** using `.venv/bin/python -m pytest -q tests/v2/test_opportunity_{valuation,report}.py tests/v2/test_stress_replay.py tests/v2/test_window_report.py --tb=short`. Ruff and `git diff --check 77f94748..HEAD` passed; all five stashes retained. Verified the signed reference allocation and original-store integrations under the declared single-cycle synthetic benchmark. General marginal execution valuation, partial-miss integration and multi-cycle allocation remain open.

## 1 January 2027 — B3a follow-through: causal changed-fee replay (owner verified)

Parent `4aff4aa4e32fb8816e3d7fd493a77ee79ea60196`. The matched multi-cycle stress integration is owner verified: 2 passed in 3.75s. B3a partial; 8/15 cards accepted (53.3%), G01 draft, V0 unresolved.

- Add read-only `fee_replay.py`: commit the primary H1 fold design, common genesis and exact 1x/1.5x/2x integer account-quanta round-trip fees. Require three separate original BASE-friction chains, one per fee level; identical frozen template controls except the initial fee-specific profile, matching source/strategy/simulator/calendar/other economic controls, exact same capacity roster and opening quote bindings. Check actual policy pins and normalize only the declared fee for comparison; reconstruct each original account through the existing continuous report, never carry a balance between paths. Refuse reused chain/gate stores, wrong fee, changed design and stale chain tips. This is a trusted local-controller design, not independent timestamp proof. No gate or execution modification.
- Distinguish actual replays from fee multiplication on fixed observed fills. Expose paired differences and insufficiency reasons; retain authenticated incomplete/incident prefixes and withhold comparison rather than zero-fill. Do not infer monetary missed-opportunity value or claim historical qualification.
- Author `tests/v2/test_fee_replay_report.py` using two adjacent 102-hour synthetic contract windows per fee and the existing multi-cycle fixture. Start each with USD 6500, use identical raw quotes and BASE friction, set 4/6/8 USD per-step round-trip fee at 1x/1.5x/2x and carry each actual closing cash to its own next window. Expected size is 2/2/1 under unchanged 0.25% entry risk; expected four-trip nets are -39.20/-55.20/-35.60 USD. Fixed-fill 2x arithmetic would give -71.20; reduced exposure explains the expected difference and is not evidence of improved strategy performance. Verify original fills, exact charges, flat terminal, paired inference, missing suffix losses and three refusal cases.
- Both new files compile and pass 100-character line checks in the sandbox. Independent Fraction calculations reproduce the expected totals (gross -7.20/-7.20/-3.60, fees 32/48/32). Exact uploaded source/test Git blob hashes match the locally checked files. Native repository checkout unavailable here (GitHub DNS failure), so actual fee-driven sizing, the twelve-trip integration, and Ruff remain pending owner verification. No repository pytest pass claimed for this candidate.
- Fee sensitivity is intentionally a constant per-path linear fee policy, not a time-varying fee rule or venue-specific minimum charge model. Full risk-day and roster coverage, broader combinations of faults, monetary missed-opportunity valuation, S1 comparability, real fee calibration and V0 evidence remain open. No historical/holdout data access, broker, demo or funded execution. No acceptance or permission change.

- Owner verification at `77f947485ba37ffcd502d8167b82c338d43d3b61`: **2 passed in 5.03s** using `.venv/bin/python -m pytest -q tests/v2/test_{fee_replay_report,multicycle_stress_report}.py --tb=short`. Ruff and `git diff --check 4aff4aa..HEAD` passed; all five stashes retained. This verifies the fixed-fee-per-path causal replay and its observed fee-driven sizing, not time-varying fee rules, actual venue charges or historical qualification.

## 1 January 2027 — B3a follow-through: matched multi-cycle stress (owner verified)

Parent `3b3f3cf19ac861a899ad25fb2e947535d801b9d9`. D5c and Batch E remain owner-verified. B3a partial; 8/15 cards accepted (53.3%), G01 draft, V0 unresolved.

- Add `tests/v2/test_multicycle_stress_report.py` using the existing registered two-cycle H1 fixture, scenario design, authenticated original gates, chain, terminal and study-criterion reports. Precommit three scenario paths across two adjacent 102-hour synthetic contract windows, with two complete round trips expected per window. Use the same raw input and opening-quote bindings; only modeled friction changes. BASE retains two steps, ADVERSE widens the spread, SEVERE widens the spread and halves the available two-step depth. The existing one-cycle scenario integration test is unchanged.
- Independently calculate expected USD trip nets from raw executable prices 111/100 and 121/114, 0.10 USD per tick per step, and 4 USD round-trip charges per step. Per window BASE expects -19.60, ADVERSE -20.40, SEVERE -10.20. Across both windows the expected nets are -39.20, -40.80, -20.40; the less negative severe result reflects reduced exposure, not evidence of a superior strategy. Require actual closed trips, costs, quantities, bound marks, reconciled cash, each path's own carried opening, four authenticated trips per path, exact paired net differences and short-fold insufficiency. Missing severe suffix must retain the first two losses and withhold the whole-path comparison; no monetary missed-opportunity estimate. Synthetic 102-hour fixture sessions do not establish complete risk-day coverage.
- The exact new test file compiled in isolated Python 3.13.5, 100-character line checks passed, independent hand-calculated Fraction vectors passed, and the uploaded blob matches `2b6ab44d174d6014cbdb18520cd38ad18974b627`. Native repository execution is unavailable in the sandbox (GitHub DNS unavailable for local checkout); no native pytest or Ruff pass is claimed for this candidate. Owner verification required: `.venv/bin/python -m pytest -q tests/v2/test_multicycle_stress_report.py tests/v2/test_scenario_inference_report.py --tb=short` plus Ruff and diff checks.
- This is a test-only addition; no risk, strategy, lifecycle, execution, accounting, resource-cap or legacy behavior change. Actual multi-cycle stress remains pending that verification. Causal changed-fee replay, monetary missed-opportunity valuation, wider combined faults, S1 comparability, full risk-day and roster evidence and real venue economics remain open. No external acquisition, holdout, broker, demo or funded access. No G01 qualification or formal acceptance change.

- Owner attempt at `a078a264d4cf9458db980baa8392618cd0064247` stopped at Ruff I001 (extra blank line after imports) before pytest, diff and stash checks. Remove only that blank line; no fixture expectations or runtime behavior changed. Focused owner verification remains pending.

- Owner verification at `4aff4aa4e32fb8816e3d7fd493a77ee79ea60196`: **2 passed in 3.75s** using `.venv/bin/python -m pytest -q tests/v2/test_{multicycle_stress_report,scenario_inference_report}.py --tb=short`. Ruff and `git diff --check 3b3f3cf..HEAD` passed; all five stashes retained. The matched three-scenario, six-window, twelve-trip fixture is now verified. This closes the specific within-window multi-cycle matched stress integration gap, not wider fault coverage, real-market qualification or formal B3a acceptance.

## 1 January 2027 — Batch E independent synthetic economics (owner verified)

Parent `963fd4048606630d9c947e5e985a5e4610f318ee`. N03/N04 independent diagnostic arithmetic and N08 research evidence (B3a). D5c owner verification: **42 passed in 6.18s**, Ruff and diff checks passed, five stashes retained. Eight of 15 cards accepted; B3a partial, G01 draft, V0 unresolved.

- Add `economic_statement.py` and `economic_feasibility.py` with no dependency on the native ledger, sizing gate or dispatch. Exact Fraction arithmetic and explicitly versioned synthetic direct linear P&L settlement (quote = P&L currency, settlement = account currency); distinct collateral and fee currencies. Require explicit direct FX pairs, effective and publication times, credit/debit sides and named rounding. Unsupported routes/rules or missing fixings withhold cash/capacity, rather than producing a zero. This is a retrospective statement oracle, not causal trading data: a late published fixing may resolve a statement only as of its availability. No guessed inverse or market rate.
- Independent FIFO reconstruction of open/partial/closed lots, resetting basis at each settlement and recognizing only the residual change on later exit. Aggregate at each posting, convert once per posting, preserve unrounded native and exact converted amounts, and apply declared signed-floor or symmetric half-away rounding. Marks are not postings; correction replaces a previously recorded effective fact without changing order/quantity identity or double-booking cash. Charge an explicit per-step/minimum rounded fee once per filled order; corrections and missing charge evidence are explicit. Fixed fee and rounding rules are invented test terms, not venue claims. FIFO is not presumed equivalent to native weighted basis for unequal partial entries; comparisons are restricted to common semantics.
- Exhaustively enumerate up to 256 allowed step sizes, without changing any study or runtime capacity cap. Compute adverse entry, stop legality and gap stress, adverse-side FX, notional, fees, initial and maintenance collateral under declared whole-ticket tiers, remaining free buffer, stressed equity and liquidation/maintenance thresholds. Enforce the existing 0.25% entry, 0.50% aggregate, 1x notional, 20% margin and strict daily/weekly/peak floors plus occupancy/liquidity, available margin and synthetic maintenance buffer. Report every failed constraint, maximum feasible size (including zero), and quantum-rounded minimum fresh-flat genesis equity for the minimum ticket and across the size domain. No binary-search assumption for discontinuous tiers; no inference that a current account can be funded to clear a halt. Oracle results never authorize entry or new currencies.
- Hand-calculated vectors: one and ten steps at invented USD/PKR 280 give exact 0.028 and 0.28 PKR; aggregate rounding differs from per-unit rounding. Distinct settlement and exit postings plus fees close a synthetic partial-fill account at 1084; corrected settlement closes at 1100, without changing conversion count. A 17-unit stressed risk requires 6800 units of genesis equity at the 0.25% entry ceiling; 6799 fails. A discontinuous tier rejects size 1 at a given balance but permits 2 and 3; exhaustive enumeration preserves that result. Equality at a loss or liquidation floor fails.
- Isolated Python 3.13.5: `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -m pytest -q tests/v2/test_economic_statement.py tests/v2/test_economic_feasibility.py --tb=short` **19 passed in 0.12s** using the exact candidate source/test files, without repository ledger/gate imports. All five new Python files compiled, 100-character line checks passed and uploaded Git blob hashes match the local files. Four native comparison cases in `tests/v2/test_economic_oracle_integration.py` compare long/short same-currency settlement and exhaustive size/reservation arithmetic on shared rules; not executed here. Repository integration, Ruff and owner diff/stash verification remain pending. Existing `feasibility.py`, accounting, risk, lifecycle, and historical evidence are unchanged.
- Limits: no authenticated real statement, real contract/currency authorization, arbitrary settlement/cross-currency cash-flow models, venue-specific tax/fee schedules, or actual maintenance/liquidation procedures established. Keep economic-feasibility qualification insufficient in D5c. S1 comparability, cross-session valuation, full roster and risk-day evidence, monetary missed-opportunity valuation, broader fault combinations, causal changed-fee replay and actual within-window multi-cycle matched stress remain open. No external data acquisition, holdout, broker, demo or funded access. No historical performance, formal build acceptance or permission change.

- Owner verification at `de911a940beb06cebae3c0d085b375449b8eca9d`: **26 passed in 0.19s** via `.venv/bin/python -m pytest -q tests/v2/test_economic_{statement,feasibility,oracle_integration}.py tests/v2/test_feasibility.py --tb=short` (19 new isolated arithmetic cases, four native integration comparisons, three existing feasibility cases). Ruff on changed Python paths and `git diff --check 963fd404..HEAD` passed. Fast-forward only; all five stashes retained. The independent synthetic oracle and shared-rule native comparisons are verified in the owner environment; actual venue economic qualification remains insufficient. No acceptance, execution or authorization change.

## 1 January 2027 — D5c authenticated study-criterion diagnostics (owner verified)

Parent `57365b5a83c7a9d585e9d03b66ae9106deee1194`. Owner D5b final verification at this revision: **31 passed in 4.08s**, Ruff and Git diff checks passed, all five stashes retained. B3a partial, eight of 15 cards accepted (53.3%), G01 draft, V0 unresolved.

- Derive window trip statistics from the independently reconciled archived flows, and count each actual mark reason from the bound original audit rows; check the artifact's breach counts and reconcile trips and net to the existing window performance. Verified idle paths have zero completed trips and no invented marks. Pool exact winning and losing net sums, R numerators, completed and winning trip counts, loss excess, holding time and mark reasons across authenticated windows instead of averaging ratios. No losing trips means profit factor undefined. Retain economic observations on reconciled failed or incomplete prefixes; no zero-fill for missing paths. A known chain halt remains an incident even if the original terminal evidence is missing, without claiming its economics.
- Add a read-only `study_criteria_report` over a fresh authenticated scenario report. Distinguish observed unmet conditions from insufficient evidence; expose the first failed and first insufficient criterion. Report the draft 200-trip count, 12-month historical coverage (not established by synthetic windows), positive expectancy and lower bounds, profit factor >1, leave-one-fold-out net, marked drawdown strictly below 5%, observed latch reasons, adverse net, adjacent-grid and paired risk-day coverage. Use a conservative explicitly labelled simpler-control dominance diagnostic (net no worse and drawdown no worse, one strictly better). Observed absence of latch reasons is not a full operational safety proof. Keep scope, missing paths and unavailable values explicit. List expected H1 strategy/scenario path coverage (12 BASE and 36 across scenarios; S1 comparability separate) without expanding the actual roster or capacity authorization.
- Historical duration, frozen protocol, independent sealed sample, operational safety, empirical cost calibration, causal changed-fee replay, combined fault evidence, monetary opportunity valuation and independent economic feasibility remain insufficient. Synthetic positive results never qualify or authorize holdout access. The diagnostic conventions do not change existing G01 requirements, execution, risk controls, capacity or permission.
- Isolated Python 3.13.5: **39 passed in 0.49s**, 12 new diagnostics cases plus the prior 27 D5a/D5b unit cases, using exact new module and test blobs, existing report arithmetic modules and copied strategy/evaluation/research definitions. Initial isolated fixture expected profit factor 6 instead of 16/3 for 16 of net wins and 3 of net losses; only the expectation was corrected. The three new Python files compile, line-length checks passed, and Git blob identities match the tested files. Original-store reader changes and existing repository fixtures extended for archived trip statistics, idle/failed evidence, multi-cycle BASE, missing recorded halt and the actual six-window scenario criterion report; these repository integration assertions and Ruff remain pending owner verification. Actual within-window matched multi-cycle stress and complete risk-day integration remain unverified.
- Proceed to E independent synthetic economic-feasibility oracle after focused verification. The remaining Batch D gaps, including S1 comparability, cross-session valuation, complete roster evidence, changed-fee replay, broader fault combinations and monetary missed-opportunity valuation, are not closed by criterion reporting. No historical profitability or formal acceptance claim.
- Owner verification at `963fd4048606630d9c947e5e985a5e4610f318ee`: **42 passed in 6.18s** via `.venv/bin/python -m pytest -q tests/v2/test_{study_criteria,window_report,continuous_report,linked_forward,scenario_inference_report}.py --tb=short`; Ruff on changed Python paths and `git diff --check 57365b5..HEAD` passed. Fast-forward only; all five stashes retained. This completes the focused D5c synthetic repository verification, not B3a acceptance or G01 qualification.

## 1 January 2027 — D5b matched continuous scenario inference (owner verified)

Parent `85e1a47a2698bd3742fa075ecdd71476a3fc2bab`. Owner D5a final verification at this revision: **32 passed in 4.42s**, Ruff and Git diff checks passed, all five stashes retained. B3a remains partial; eight of 15 cards accepted, G01 draft, V0 unresolved.

- Extend the preregistered BASE design with primary ADVERSE and SEVERE paths, explicit friction and short permission. Pin the entire scenario design in the chain template; require exact common forward window/capacity roster, registered cells, normalized economic/risk policy, simulator identities and distinct original stores. Only the verified simulator pin is normalized to its declared BASE equivalent for comparison; actual carried balances and account outcomes remain separate. Require monotonically worsening declared friction dimensions and matching original opening quote bindings, observation clocks and bid/ask, not matching later cash. Reuse D5a BASE reporting and D4b original-account verification rather than caller-supplied summaries. This remains a trusted-controller synthetic design; the quote-binding comparison is not an independent market-data oracle or trusted timestamp.
- Compare complete nonincident paths by signed whole-path net difference and paired exit-session mean difference, with no single-cycle limit. Keep failed and missing paths visible, without zero-filling, truncating to a common profitable suffix, or fabricating a monetary missed-opportunity value. Report separate paired daily net inference against the mathematical zero control, registered BASE controls and stress paths only when all scored risk days are complete, valued, nonoverlapping and match exact day boundaries; refuse partly scored days. Calendar grouping comes from the pinned policy. Use the existing exact 5/10/20-period within-fold block resampling, 10,000 draws, seed 4201. Short folds and incomplete calendars retain explicit insufficiency reasons. The risk-day bootstrap is a diagnostic convention, not a newly frozen release criterion.
- Report all four immediate S2 neighbors (12/36 channel at 2 ATR; 20 channel at 1.5/2.5 ATR), showing missing evidence and a three-of-four positive-net diagnostic only when all are available. Report fixed-observed-fill 1x/1.5x/2x fee arithmetic separately from causal stress replay and without replacing the original cash result. No strategy ranking or promotion.
- Isolated Python 3.13.5: **27 passed in 0.48s**, ten new scenario unit cases plus 17 D5a unit cases, using exact candidate source and test blobs, the existing continuous-performance and paired-inference modules and copied arithmetic/identity definitions for other dependencies. Exact arithmetic example: BASE six trips net 6, comparison three trips net -4, difference 10, six-session mean 5/3 and four-risk-day mean 5/2; intervals undefined because the folds are too short. All four candidate Python files compile, line-length check passed and uploaded Git blobs match local files. The six-window linked BASE/ADVERSE/SEVERE account integration fixture (two contract windows per path, original cash carry, missing stress suffix and changed design refusal) is authored but not executed here. Owner subsequently verified the focused repository integration at `57365b5a83c7a9d585e9d03b66ae9106deee1194`: **31 passed in 4.08s**, Ruff and Git diff checks passed, all five stashes retained. Actual within-window multi-cycle matched stress and complete risk-day integration remain unverified.
- D5 explicit study-criterion coverage remains open, including full declared strategy/scenario roster evidence, realistic fee-change replay, adequate independent sample, and S1 comparability. Cross-session valuation, monetary missed-opportunity valuation, broader fault combinations and E independent economic feasibility remain open. No change to execution, risk, capacity, holdout, existing acceptance or authorization. No historical profitability claim.

## 1 January 2027 — D5a authenticated BASE multi-fold inference (owner verified)

Parent `6bce5f19a8395e368065bff76af6c4886ef8db28`. Owner D4b final verification at this revision: **59 passed in 6.78s**, Ruff and Git diff checks passed, all five existing stashes retained. B3a partial, eight of 15 cards accepted (53.3%); G01 draft, V0 unresolved.

- Add `InferenceDesign` and `ScoredFold` with ordered, disjoint development windows, original input digests, exact precommitted scored session starts, S2(20,2) as primary and declared H1 controls. Bind the design digest into the chain template protocol before forward bindings. The common configuration pin includes parent protocol, source scope, original input, code tree, seed, simulator, calendar, environment, lock, report and cost pins and normalized book/policy. Remove only realized opening balance and run identity and the strategy/policy pins (actual policy is retained in normalized form). Require distinct original stores, unique matching registered cell without a retry parent, identical BASE window/capacity roster and D4b original-account authentication; no training cash or independently selected folds. This assumes the existing trusted local controller and independently retained chain tip, not a trusted third-party timestamp.
- Read the original D4b window/eligibility reports rather than supplied net summaries. Compare common feature/calendar/latency opportunity coverage. Include every predeclared scored idle session. Refuse excluded eligible sessions, submitted orders, trips or nonzero net; withhold estimates on incomplete or incident paths, missing possible observations and clipped or unvalued scored boundaries. Preserve original reconciled losses and unresolved evidence in the path rows. An independently computed primary-to-zero mathematical comparison is distinct from a registered flat-control account. Incomplete controls do not acquire a zero return.
- Use the existing exact G01 bootstrap and paired session bootstrap unchanged: 5/10/20-session moving blocks within each fold, 10,000 draws, seed 4201. Report separately net per completed trip and mean paired exit-session net difference against zero and declared controls. Keep undefined draws and short-fold reasons, complete path cash reconciliation, fold nets, leave-one-fold-out totals and positive-lower-bound sensitivity across all blocks. The synthetic two-fold arithmetic fixture has 40 sessions, 60 trips, net 80, expectancy 4/3, paired session mean 2, and leave-one-fold-out totals -40 and 120. Positive pooled intervals do not establish robustness or qualification.
- Isolated Python 3.13.5: **17 passed in 0.47s** on the exact new module/unit-test blobs, using existing SessionNet/bootstrap and paired-inference definitions copied into an isolated arithmetic harness. New module and both test files compiled; 100-character line checks passed and all three uploaded blob hashes match local files. The actual two-contract/two-fold S2 and flat-control linked-account fixture is authored but not executed here; it includes missing control evidence and changed-design refusal. Repository imports, integration, Ruff and local diff/stash verification remain pending. No full regression or historical performance claim.
- Owner verification at `1017903d10a7b10d8215da5862eccb8328b98ecd` stopped on Ruff B905 in the adjacent-fold ordering check before pytest, diff and stash verification. Pair equal-length adjacent slices with explicit `strict=True`; this preserves every previous comparison, including overlap refusal. No statistical, risk, or execution behavior change. Owner reran at `85e1a47a2698bd3742fa075ecdd71476a3fc2bab`: **32 passed in 4.42s**, Ruff and Git diff checks passed, all five stashes retained.

- Scope is BASE H1 exit-session inference only, not the full G01 comparison or acceptance. D5b still needs authenticated adverse/severe continuous comparisons (including multi-cycle paths), paired risk-day net comparisons, preregistered adjacent-grid and fee sensitivity and explicit study-criterion coverage. S1 comparability, cross-session valuation, monetary missed-opportunity valuation, broader fault combinations and E independent economic feasibility remain open. No simulator, execution, risk, roster capacity, terminal schema, holdout or authorization change. No ranking, release decision or historical profitability claim.

## 1 January 2027 — D4b continuous-account performance (owner verified)

Parent `5529f02088f52e8242d1551fa7c48282586ea634`. Owner D4a final verification at this revision: **25 passed in 1.39s**, Ruff and Git diff checks passed, all five stashes retained. The corrected expectation distinguishes a completed gap loss from a reconciled watchdog-halted loss; no runtime behavior or risk controls changed. B3a remains partial, eight of 15 cards accepted (53.3%), G01 draft, V0 open.

- Add a separate continuous-account report that resolves the pinned chain trace against original registered forward receipts, claims, gate checkpoints, carry records, configuration signatures and exact observed marks. Recompute cumulative cash, high-water, drawdown and recovery over the authenticated prefix. Keep independent fold reports separate; a matching strategy/scenario/profile tuple alone no longer establishes continuity. Preserve reconciled failed losses and withhold unresolved performance rather than assigning zero returns.
- H1 eligibility diagnostics replay the original bounded, digest-verified development observations against the pinned calendar and latency; no order dispatch. Separate observed potential eligibility from financial idle evidence and missing possible decisions. S1 eligibility and cross-session valuation remain unavailable where unsupported.
- Daily risk ratios require complete pinned risk days and a complete nonincident, gap-free path. Use exact daily fractions, sample standard deviation, downside deviation, explicit zero risk-free/target return, 252 periods/year and at least 20 days. These are descriptive diagnostic conventions, not frozen G01 qualification rules. Undefined denominators remain unavailable.
- Isolated Python 3.13.5: **10 passed in 0.05s** for new continuous metrics and eligibility tests; new integration fixtures compile but have not been executed here. Five new source/test blob hashes match the tested/authored local files. Full repository imports, focused linked-window integration and Ruff remain pending owner verification. No historical performance or formal acceptance claimed.
- Owner D4b verification at `01f431ed7ba0677f5e73000c579290195e028f5d`: Ruff passed; 58 passed, one failed in 6.16s. The failure is an older linked-forward fixture asserting complete shortfall `1/5` for a timer-driven scheduled closeout. The fixture and execution-cost/entry/run modules are byte-identical to the D4a parent. D2c and the existing partial scheduled-closeout regression explicitly retain unknown aggregate shortfall and missing exit decision components when the timer has no authenticated decision quote. Correct only the stale fixture: require two actual fills, entry spread arithmetic, unknown exit benchmark/shortfall, known arrival execution for both fills, exact coverage and known-component sums, and zero reconciliation residual; retain all original chain/mark/tamper assertions. No runtime or risk behavior changed. The original command stopped before diff/stash checks. Owner reran at `6bce5f19a8395e368065bff76af6c4886ef8db28`: **59 passed in 6.78s**, Ruff and diff checks passed, all five stashes retained.

- D5 authenticated multi-fold/paired inference and E independent economic feasibility remain open, as do monetary missed-opportunity valuation, broader fault combinations and authenticated multi-cycle stress comparisons. Cross-window risk-day grouping across gaps and S1 eligibility require further evidence. No risk, capacity, dispatch, holdout or external authorization change.

## Prior continuation — D4a authenticated window performance and descriptive loss tail (owner verified)

1 January 2027. Parent `11c427c041add9f7f28a815fb04febb83679fa0a`. Owner verified D3c at that revision: **55 tests passed in 2.09s**, Ruff and Git diff checks passed, all five stashes retained. Eight of 15 cards accepted; B3a partial, G01 draft, V0 open.

- Add a read-only `synthetic-window-performance-v1` consumer of the original registered terminal, prepared claim, gate identity and store checkpoint. Bind exact development input identity, source contract/scope and session/event calendar, without opening input files or the holdout. Verify the flat archive tail, independently reconstruct archived trip economics, compare bound mark evidence and the timed mark digest. Use original recorded marks, not a substituted closing-equity curve. Unresolved or unverified terminal economics stay unavailable; a reconciled flat halt retains its realized loss and failed status.
- Reconstruct exact signed gross, fees, net, turnover, long/short realized net, actual filled inventory time, quantity-step milliseconds and maximum owned position. Reconcile with terminal economics. Compute observed marked-equity extrema, drawdown amount/fraction and latest-high-water-to-observed-recovery duration within this window; include known flat opening and closing boundaries. This is sampled equity, not interpolation or proof of a continuous multi-fold account. Carried openings are identified and the diagnostic does not reset actual risk.
- Include every scheduled session slice in the window, including warmup, idle and submitted-but-unfilled cases, with known flat opening and closing equity and exact return fraction. Distinguish scheduled duration from exposure duration; no session-end equity imputation if an archived cycle crosses a session boundary. In that case retain reconciled window totals and observed drawdown but withhold period returns. Group risk days/weeks only when the pinned policy supplies period labels; report partial coverage and worst complete scheduled periods, never invent a UTC week. Keep exit-session P&L estimates separate.
- New descriptive loss-tail convention (not a frozen G01 threshold): largest ceil(5% * n) nonnegative full-session net losses, including genuine idle zeros, with explicit sample/tail counts and clipped-session exclusions. Withhold the tail mean for fewer than 100 full sessions (five tail observations minimum at 100). This does not establish a calibrated tail forecast, independence or release qualification.
- Isolated Python 3.13.5 evidence: **16 tests passed in 0.09s** against the exact new module and unit tests. The initial recovery-duration fixture incorrectly measured from the window start instead of the latest equal high-water mark; corrected the expectation and reran successfully. Test long/short arithmetic, fees, exposure, idle/unfilled sessions, weekly coverage, drawdown/recovery, boundary-crossing refusal, 99/100/101-session tail threshold, no-trade and malformed evidence. All three new files compile; 100-character line check passed and tested Git blob hashes match. Eight actual H1 integration cases are authored but not run here (winning/losing full and partial fills, holiday idle, flat halted loss, unresolved exposure, original-store/calendar/input tampering). Repository imports, integration and Ruff remain pending owner verification; no full regression or historical result claimed.
- Owner verification at `903d462c987ef345e5da91acd4c86bea2ab63c24`: 23 passed, one failed in 1.36s; repeat 23 passed, one failed in 1.33s. Ruff passed both times; the subsequent diff/stash checks were skipped by `set -e`. The failing assertion incorrectly expected FAILED from the existing gap fixture, whose canonical engine test explicitly expects COMPLETE with a reconciled stop loss. Loss beyond initial risk is not equivalent to a latched account halt. Correct only the integration fixture: independently assert receipt, flat state, halt status and performance-report outcome/reason for both completed gap loss and the established watchdog/silence flat halted loss. Preserve negative net and ledger reconciliation assertions for both. No production module or risk policy change. Corrected test compiled, 100-character line check passed and uploaded blob matched local candidate; focused owner rerun subsequently passed at `5529f02088f52e8242d1551fa7c48282586ea634`: 25 passed in 1.39s, Ruff and diff checks passed, all five stashes retained.
- Remaining D4: eligibility-specific session coverage, daily-return risk ratios with a frozen calendar/annualization, verified continuous-account drawdown and recovery across windows, cross-session boundary valuation where supported, and report aggregation. D5 authenticated pooled/paired inference and E independent economic feasibility/FX remain open. Broader combined stress and per-order opportunity-cost evidence are still incomplete. No execution, dispatch, risk, capacity, terminal format or authorization change.

## Prior continuation — D3c pinned displayed-depth and combined stress (owner verified)

1 January 2027. Parent `13fcef1be75680346962ecae7fec887761855725`. Owner verified D3b at that revision: **22 tests passed in 24.86s**, Ruff and Git diff checks passed, all five stashes retained. Eight of 15 cards accepted; B3a partial, G01 draft, V0 open.

- New read-only `synthetic-depth-report-v1` uses a terminal synthetic receipt and original prepared claim, unchanged original gate checkpoint, frozen execution profile, exact development partition digest, contract/scope and calendar. The active-attempt input API remains unchanged. Verify each original development file with the existing bounded content-addressed copy before decoding; forbid holdout digests and contract changes. The streaming merge binds original input arrival sequence, raw quote digest, receipt time and source to the stored quote ledger and scenario-adjusted before-fill mark. Reject unmatched evidence rather than silently reducing coverage. Only marked receipts supply exposure and pending depth observations; idle or missing store evidence is explicit.
- Distinguish absent displayed size, actual zero size, zero after model rounding, depth below nominal owned/pending quantity, and minimum known size. Report liquidation-side depth for both long and short, pending-side depth and confirmed-stop-touch depth separately, with unknown-mark counts and observed age. Count each matched before-mark once, not after marks or duplicate deliveries. Report input deliveries, recorded receipts and marked coverage; unrecorded deliveries include warmup and unused suffix, not automatically missed market updates. These are observation counts, not measured time at zero depth, execution eligibility, fill assumptions or venue-calibrated liquidity. No new cash attribution.
- Extend the existing registered four-cell latency study with a separate preregistered combined spread/latency/half-depth design. Compare the original two reference paths against the changed frictions on identical bytes, allowing order size to change with available capacity. Verify matched depth evidence from each original store in the combined fixture. Preserve signed whole-path net and unpriced opportunity cost; no attribution of the full difference to any single shock.
- Isolated Python 3.13.5 evidence: **15 tests passed in 0.07s** against the exact new depth diagnostic and unit tests with copied existing Friction definitions and synthetic receipts/marks. Compilation of the new diagnostic and test files and 100-character line checks passed; candidate blob hashes matched. Owner subsequently verified D3c at `11c427c041add9f7f28a815fb04febb83679fa0a`: 55 focused repository tests passed in 2.09s, Ruff and Git diff checks passed, all five stashes retained. Includes actual original and combined replay fixtures; no full regression or historical performance claim.
- Remaining D3 work: independently priced missed-order counterfactuals, broader outage/jitter/cancellation and margin shock combinations, and matched multi-cycle account paths. D4 marked daily/weekly, exposure/drawdown/recovery and tail statistics is the next major workstream. D5 authenticated pooling and E independent feasibility remain open. No new historical data, holdout, dispatch, risk, capacity, simulator or terminal schema change.

## Prior continuation — D3b original-store execution-fault diagnostics (owner verified)

1 January 2027. Parent `8078e98355fedf0143c9a76029c84940755d7613`. Owner verified D3a at that revision: **39 tests passed in 0.72s**, Ruff and Git diff checks passed; all five stashes retained. Eight of 15 cards accepted; B3a partial, G01 draft, V0 open.

- Existing checked fixtures already exercise price gaps, stale observations, vanished liquidity, cancellation/expiry races and partial stop fills. Add a separate read-only `synthetic-fault-report-v1` diagnostic rather than another simulator or an enlarged terminal artifact. Require the original synthetic registry receipt, immutable prepared claim, policy, gate identity and store checkpoint. Inspect SQLite using mode=ro; reconstruct archived cycles and the active suffix without double counting the last archived cycle. Unavailable store evidence is explicit; a changed store or substituted copy rejects.
- Recompute report-order inventory, filled quantities and confirmed stop levels. Keep a pending replacement distinct from a confirmed replacement. Report cancellation request-to-resolution and reduction-to-flat durations; expiry or a fill is not cancellation confirmation. Count unique actual fills received while cancellation is pending. Report stop trigger without fill, first subsequent stop fill and flat resolution; unresolved waits are right-censored at the last recorded clock, never given an invented end. Count watchdog audit events and observed ages, not independent outages. Raw depth is not retained in this original-store diagnostic; a blocked exit alone does not establish a measured liquidity shock.
- Exact signed stop-price deviations, adverse-only amounts and excess beyond the configured gap are separate from realized net and the already checked loss-over-initial-risk. They are not extra cash adjustments. Unresolved exposure, failed economics without reconciliation and absent observations never become a zero return; reconciled failed cash remains visible. Receipt-time measures are synthetic observations, not venue latency estimates.
- Isolated Python 3.13.5 run: **15 passed in 0.12s** against the actual diagnostic module using synthetic report objects and in-memory SQLite watchdog evidence. Compilation of the diagnostic, unit test and integration fixture files and 100-character line checks passed; tested blobs matched. Owner subsequently verified D3b at `13fcef1be75680346962ecae7fec887761855725`: 22 focused repository tests passed in 24.86s, including six H1 integration cases and repeated S1 original-store assertions; Ruff and Git diff checks passed, all five stashes retained.
- Remaining D3: raw-depth and missed-observation evidence, precommitted combined faults and comparable replay beyond the current narrow diagnostic. Monetary per-order opportunity cost remains unknown. D4/D5 and E remain open. No simulator, dispatch, capacity, terminal schema, risk limit or qualification change; no holdout or external access.

## Prior continuation — D3a preregistered matched stress diagnostics (owner verified)

1 January 2027. Parent `255c0dcb85f02eb7064bbed1ab732a43e5d1bc36`. Owner verified D2c at that revision: **63 tests passed in 26.28s**, Ruff and Git diff checks passed, all five stashes retained. Eight of 15 cards accepted; B3a partial, G01 draft, V0 open.

- New read-only `matched-stress-v1` binds the reference and shocked profiles, full Friction inputs and parent protocol before registration. Supports declared spread, latency, quote-age, residual and depth changes separately or in combination. Reject favorable offsets, equivalent depth rewrites and unchanged shocks. A new synthetic protocol pin is required; historical study plans are not rewritten.
- Reuse the bounded complete study matrix and its terminal/claim/predecessor verification. Compare every preregistered cell, not a selected favorable subset. Require same input digest, fold, phase, strategy, code, seed, policy and other pins, identical opening fixture hashes, fresh independent stores and matching checked model/permissions/calendar/schema. Compare only completed single-submission (or verified idle) paths; retain multi-cycle and failed/vetoed outcomes with insufficiency rather than invented zero returns. A reconciled flat protective halt may retain its actual net separately. No continuous-account or per-order counterfactual inference is claimed.
- Exact reference-minus-stressed whole-path net is signed; equal net does not prove identical execution. No monetary opportunity allocation to particular missed orders and no ledger cash adjustment. Missed quantities are retained separately. Existing execution/risk behavior, capacity and authorization remain unchanged.
- Isolated Python 3.13.5 run: **33 tests passed in 0.07s** with exact candidate diagnostic/test files, copied existing Friction and canonical serialization definitions and synthetic report/manifest fixtures. Compilation, line lengths and tested file Git blob hashes checked. Owner subsequently verified D3a at `8078e98355fedf0143c9a76029c84940755d7613`: 39 focused tests passed in 0.72s, including the four-cell actual H1 latency replay; Ruff and Git diff checks passed, five stashes retained. No full repository or historical performance claim.
- Next: exercise actual gap, missing liquidity, stale and cancellation-delay scenarios under precommitted assumptions; preserve failed risk paths and their classification. Per-order missed-opportunity pricing, daily/weekly and tail metrics, authenticated multi-fold statistics, FX/settlement and independent feasibility remain open.

## Prior continuation — D2c management exit and missed-entry evidence (owner verified)

1 January 2027. Parent `d4146f283d4542213ac1a1378f6be58e5be94c26`. Owner verified D2b at that revision: **40 tests passed in 50.80s**, Ruff and Git diff checks passed, all five stashes retained. Eight of 15 cards accepted; B3a partial, G01 draft, V0 open.

- Checked claims now bind `cost-attribution-v4`. The existing H1 management transaction records the exact accepted quote on which a frame-driven reduction is requested, only when its receipt, source age, identity and scenario-adjusted mark match. Archive reconstruction retains this reduction benchmark across partial exits. A genuine subsequent stop uses its own trigger, not the management quote. Timer reductions without an authenticated current quote remain unknown. Earlier attribution schemas retain their original interpretation.
- Definitively archived submitted orders report exact requested, filled and missed quantity steps, including partial, expired, rejected and cancelled entries. Reconcile counts and signed entry quantities against fill attribution and independently reconstruct requested quantities from the original store before successful publication. Expose the report in checked inventory and study reports. An idle path has no submitted quantity; an unresolved path cannot be a zero-miss observation. Monetary opportunity net is explicitly unknown whenever submitted quantity was missed; zero applies only when no submitted quantity was missed. Neither field adjusts ledger cash or claims missed profit. No estimate from a future best price, no retrospective alternative selection.
- Isolated Python 3.13.5 evidence: **24 tests passed in 0.08s** for exact candidate attribution and missed-entry modules with synthetic archive/report and in-memory SQLite fixtures. Compilation and 100-character line checks passed, and four tested blob hashes match. Owner subsequently verified D2c at `255c0dcb85f02eb7064bbed1ab732a43e5d1bc36`: 63 focused repository tests passed in 26.28s; Ruff and Git diff checks passed, all five stashes retained. No full repository regression claimed.
- Remaining economic work: precommitted comparable replay to price winning and losing missed opportunities (including risk-vetoed signals separately), FX/settlement feasibility, independent stress and tail reports, and authenticated multi-fold statistics. No change to simulator decisions, fill authority, risk policy, existing capacity limits, holdout or external execution authorization.

## Prior continuation — D2b quote-triggered exit benchmarks (owner verified)

1 January 2027. Parent `f519acbee6144437e0eece295814ce58491f2d12`. Owner verified D2a at that revision: **96 tests passed in 349.10s**, Ruff and Git diff checks passed; all five stashes retained. Eight of 15 cards accepted; B3a partial, G01 draft, V0 open.

- New checked claims bind `cost-attribution-v3`. An append-only audit event names the actual stop trigger or executable S1 target quote, cycle token, report sequence, source event and receipt times, and scenario-adjusted bid/ask. Record it inside the existing quote/report transaction; no change to the execution decision, fill, stop, reservation or risk policy. A zero-depth stop records the trigger even without a fill. All later stop fills for that owned exposure retain the first trigger, including after protection replacement supersession. Target benchmarks are per executable observation, not an invented resting-order arrival or an earlier target touch.
- Reconstruct benchmark events against archived report chronology and quote receipt/pre-fill mark identity. Reject mismatches, duplicate/orphan events and changing the benchmark across partial stops. Arithmetic accepts known exit spread, signed intervening movement and residual execution cost without debiting them again; timer/management reductions lacking a bound decision quote stay unknown. Preserve legacy v1/v2 attribution semantics and first-publication original-store checks. The event clock is captured by the trusted simulator, not a separately certified external timestamp.
- Isolated Python 3.13.5 evidence: **34 passed in 0.15s** (20 existing execution-cost cases plus 14 new cases), actual candidate module/tests using in-memory SQLite and synthetic archive/report fixtures. Compilation of those modules and line lengths checked; blob hashes matched. Owner subsequently verified D2b at `d4146f283d4542213ac1a1378f6be58e5be94c26`: 40 focused repository tests passed in 50.80s; Ruff and Git diff checks passed, all five stashes retained. This is not a full repository test or accepted milestone.
- Remaining D2: authentic timer/management decision observations where available, precommitted missed-execution opportunity estimates and independently supported FX separation. D3/D4/D5 and E retain their original scope. No holdout, external history, broker, capacity or qualification change.

## Prior continuation — D2a archived fill cost attribution (owner verified)

1 January 2027. Parent `13f1f29659015e2a1c7129633f7fdb047e691d43`. Owner verified D1 at that revision: **38 tests passed in 3.66s**, Ruff and Git diff checks passed, five stashes retained. Eight of 15 cards accepted; B3a partial, G01 draft, V0 open.

- The old explanation chose the immediately preceding quote for every exit, without proving it was a decision observation; it also mixed the raw decision spread with stressed arrival prices. New checked claims bind `cost-attribution-v2`. Entry benchmarks use the frozen scenario's outward-rounded spread on the verified snapshot. Each unique archived fill is linked to its report sequence, cycle token, actual price and receipt, with the stored pre-fill mark matched by quote identity and token. Report known components and coverage separately; retain unknown exit decision and missing arrival evidence rather than inventing a benchmark. Preserve old artifact interpretation.
- Independently reconstruct exact flat-to-flat gross and turnover from signed fill quantities and tick value; reconcile both with the existing statement, and show the actual cash residual. Fees stay in ledger economics once; no spread debit or opportunity-cost cash claim. The checked path is single-currency only; do not infer FX or venue-specific economics. Recompute v2 arithmetic on read and the actual archived attribution under the original store lock before first successful publication. No risk or simulator rules changed.
- Isolated Python 3.13.5 test run: **20 passed in 0.17s** with the exact new module/test blobs, using Python and in-memory SQLite with synthetic archive/report fixtures (not the full OMS). Compilation and new-file line-length checks passed. Owner subsequently verified D2a at `f519acbee6144437e0eece295814ce58491f2d12`: 96 focused repository tests passed in 349.10s; Ruff and Git diff checks passed, all five stashes retained. No full-suite or historical performance claim.
- D2b: bind authentic exit/stop/target benchmark events rather than treating all exit decisions as unknown; add predeclared missed-execution opportunity accounting and separate FX evidence where the independent oracle supports it. Full stress, daily/weekly marks, tail statistics and authenticated multi-fold reporting remain open.

## Prior continuation — D1 paired exit-session inference (owner verified)

1 January 2027. Parent `73c6b51be8035e8724b0872c240d046668a9865e`. C2 owner verification recorded below. Eight of 15 cards accepted; B3a partial, G01 draft, V0 open.

- Correct the old single-fold paired helper, which divided daily net differences by the larger trade count. The diagnostic now measures mean signed net difference per expected evaluation session. Keep strategy-specific per-trip expectancy unchanged.
- New `paired_session_bootstrap` requires explicit expected session starts by fold and both observed series. It resamples identical within-fold moving blocks of 5/10/20 sessions, 10,000 draws, seed 4201; exact arithmetic and nearest-rank endpoints. Idle sessions contribute zero when present. Missing observations (including jointly missing dates) and short folds have explicit insufficiency reasons; malformed ordering, duplicate dates, wrong-fold observations and inconsistent fold counts reject.
- Isolated Python 3.13.5 verification: 12 tests passed in 1.98s using the exact candidate estimator and wrapper, with unchanged evaluation value-type definitions and risk validation helper copied into a minimal harness. The independent direct-sampling oracle exercises all three block lengths. Candidate compilation and touched new-file line-length checks passed. Full checkout was unavailable in the isolated environment. Owner subsequently verified D1 at `13f1f29659015e2a1c7129633f7fdb047e691d43`: 38 focused tests passed in 3.66s; Ruff and Git diff checks passed, all five stashes retained. Not a full regression or B3a acceptance.
- Do not enable pooled or ranked reports from the current `confirmed_series` identity tuple alone. Bind actual registered artifacts and path continuity, expected calendar and comparable profiles first. Exit-session P&L is not marked daily equity; Batch D cost provenance, stress, tail reporting and authenticated report integration remain open. Preserve the 72-cell guard and per-cell caps.

## Prior continuation — bounded calendar lookup and dense S1 profile (C2 owner verified)

1 January 2027. Parent `20b2cdfb58b3e821d80e04a9b1b1192beb888071`. Owner C1 evidence: **85 controller tests passed in 14.82s** at `89e0835`; **9 profiling tests passed in 39.70s** at the parent after fixing the sampler. Ruff and diff checks passed and five stashes retained. Seven instrumented cells matched their uninstrumented terminal semantics. S1 (15,307 quotes) took 20.398s, with 10.359s inclusive decode time and 30,615 full calendar evaluations taking 1.111s. Measurements and pins in [31](31-b3a.md).

- Keep the immutable calendar and stateless execution timer as the oracle. Each decision stream and frozen S1 comparator retains one constant-state interval bounded by the next published boundary/delivery. Any clock outside that interval, including backwards queries, recomputes. No cached future state, global cache, disk schema or model pin changes.
- Candidate regression checks exact state equality around publication and coverage boundaries, overlapping and superseded releases, backward queries, independent consumers, and future-revision prefix invariance. Ordinary calendar-bound H1/S1 profiles compare full terminal semantics against the uncached path.
- Add a mechanical two-cycle S1 profile with 256 synthetic releases each having two revisions, one later closeout publication and one coverage row (514 total). Prepare its verified rotation snapshot outside the measured trial. The unchanged worker timeout, existing per-cell caps and 72-cell temporary controller stop remain. Profile stage counts now distinguish fewer full state evaluations; next-change calls include cache refreshes, not only execution timers. No optimization of decoding or removal of data validation.
- Owner C2 verification at `73c6b51be8035e8724b0872c240d046668a9865e`: 45 calendar/execution/S1 tests passed in 8.90s; 3 targeted resource profiles passed in 88.56s. Ruff and Git diff checks passed; all five stashes retained. Calendar caching preserved identical semantic results; ordinary S1 full calendar evaluations fell from 30,615 to 5. Dense repeated S1: 15,592 quotes, 514 calendar rows, two filled cycles; elapsed 24.334842017s, peak RSS 101,796 KiB, sampled peak disk 109,572,096 bytes. These are owner-reported synthetic observations, not a capacity guarantee. No full-roster extrapolation, chunking, strategy qualification or acceptance change. 8/15 accepted; B3a partial, G01 draft, V0 open.

## Prior continuation — observed resource envelopes and study-scale stop (verified focused paths)

1 January 2027. Parent `a14e2d9633d82057d3762bd2ffa3bee6b68a9b4a`. Owner verified B3: **183 passed in 65.17s**, Ruff and diff checks passed, five stashes retained. Eight of 15 cards accepted; B3a partial, G01 draft, V0 open.

- Temporary explicit multi-cell controller guard at 72 cells (the largest previously exercised legacy matrix, not a capacity guarantee). The registered matrix, walk and linked forward roster count the whole planned scope before execution/binding; completed prefixes cannot make a larger roster eligible. 576 H1 and 624 mixed cells remain blocked. Individual isolated trials and evidence inspection/recovery retain their original scope. No existing per-cell cap is raised.
- Observed serial resource envelopes distinguish maximum process RSS, retained-plus-transient sampled allocated disk and elapsed time. Validate exact measured input/manifest/semantic pins, one runtime identity, workload counts and the existing forecast bounds; no extrapolation, admission, chunking or qualification. Actual imported Python source digest and interpreter/SQLite/platform metadata are diagnostic, not full environment-lock attestation.
- Candidate profile tests add checked calendar H1, two-cycle H1 and a one-cycle event-bound S1 repeat-model fixture to existing long/short/trailing/idle cases. At `89e083508397c95eefd606442228155564ede7d4`, owner reported Ruff clean and 85 controller/capacity tests passed in 14.82s. Profiling failed seven cases at cross-process `/proc/<pid>/fd` access; the one same-process spool test passed. The sampler now runs in the worker, inspecting `/proc/self/fd` and deduplicating anonymous/unlinked replay file inodes. Missing descriptor evidence remains an error, not a silently lower peak. No elevated permissions or system settings changes. Sampling may miss short-lived files and adds overhead. New profiling verification pending; larger workloads and actual representative roster qualification remain open.

## Prior continuation — causal first-entry risk basis (verified focused paths)

1 January 2027. Parent `80701d75d6f3b389c21b1edac87efaad967cd2bc`. Owner verified B2: **181 passed in 15.12s**, Ruff and diff checks passed, all five stashes retained. Eight of 15 cards accepted; B3a partial, G01 draft, V0 open.

- Replace the B2 delayed-first-signal refusal with a deterministic risk-basis derivation from immutable anchored carry, actual verified decision time and flat cash. Apply before H1/S1 sizing, reconcile against the existing ledger and quote, validate again inside reservation and first-cycle dispatch/rebuild, and independently recompute in the archive. Preserve anchor control values and original claim digest; no new persistence schema. Only day/week bases can change; no automatic repair of wrong quote, cash, peak, flags or liquidity.
- Existing linked opening-snapshot helper uses the same calendar derivation. Caller-supplied quote selection and the fixture's quote evidence remain independently checked; no arbitrary snapshot substitution. Generic low-level reservation still cannot advance bases on its own.
- Candidate tests cover delayed first entry after idle/gain/loss, day-only/week resets, unchanged original carry, altered archive controls and substituted snapshot facts. Runtime and lint pending; no new pass count. Remaining broader registered path, calendar scalability and full roster capacity/economic/statistical work are not qualified.

## Prior continuation — idle risk-period continuity (verified focused paths)

1 January 2027. Parent `969021a84bf5d252361987a73aa56b12cd911a08`. Owner ran the B1 focused suite: **97 passed in 9.81s**; Ruff and diff check passed; five stashes retained. Eight of 15 cards accepted, B3a partial, G01 draft, V0 open.

- New same-contract idle carry uses the pinned idle store and verified calendar boundary to advance only applicable daily/weekly bases, preserving cash and historical peak. Refuse calendar metadata substitution, unknown opening sessions and unanchored calendar-bound execution. New explicit risk-calendar carry records bind an opening anchor to the actual next partition; v1/v2 storage and claim identities remain readable. The controller resolves from the destination partition, not the previous window's end in a holiday gap.
- If a first signal is delayed into a later risk period and would need a different base, the fixed-opening implementation refuses it rather than silently borrowing stale bases. General causal first-entry snapshots across arbitrary multi-period partitions remain open.
- New adjacent/gapped four-window gain/idle/loss tests verify exact accounting, unchanged same-day bases, day/week boundaries and tampering. A delayed first signal test distinguishes an unchanged valid basis from a stale profitable-period basis. Tests and lint pending. No new pass counts or acceptance claim.

## Prior continuation — cross-session flat proof and multi-roll path (verified focused paths)

1 January 2027. Parent `46fcad90290f09fdfab90906b6cc8b63181b150f`. Owner verified A3: **41 passed, 12 deselected in 33.29s; 70 passed in 61.36s; Ruff and diff check passed; five stashes retained.** Eight of 15 cards accepted; B3a partial, G01 draft, V0 open.

- Source inspection found that a causal rotation used the next decision time as the prior close time. The shared risk-baseline check also conflated subsequent idle quote/control clocks with the timestamp proving flat exposure. The candidate derives the actual reconciled closed-cycle proof and uses its terminal report time for same-contract day/week resets. The separate strict quote/control ordering and flat, halt, policy, ledger and reservation checks remain.
- Add checked long gain followed by short loss after a scheduled session boundary (adjacent/day and gapped/week variants), and a forward gain/idle/loss path across three distinct contracts, explicit expiry, exact cash, peak and duration reconciliation. These are deterministic synthetic price fixtures, not strategy performance.
- Candidate execution pending. No reproduced baseline failure or new test pass claimed. Same-contract idle-window baseline advancement and broader mixed-session paths, capacity and economic research remain open.

## Prior continuation — frozen S1 calendar and interruption evidence (verified focused paths)

1 January 2027. Parent `c1d00513b60882c844d5f0a9bffc408aee0ef856`. A2's local focused run passed **174 tests in 9.61s**. Ruff found one import-order issue plus a command-path typo; import order is corrected here, local lint verification pending. **8/15 accepted, B3a partial, G01 draft, V0 open.**

- Both first-only and repeated S1 bind the versioned synthetic calendar, with distinct simulator pins. Preserve original READY strategy parameters, stop and target; freeze the known entry horizon in the existing READY cutoff. A blocked READY is never revived. Publication, cancellation and flattening use the checked lifecycle clock. Terminal claims, inventory and study reporting distinguish event-bound runs from legacy runs.
- Calendar timer selection no longer evaluates a future as-of state: use already-published coverage/event boundaries or the next publication delivery. No full-roster cost claim.
- Candidate tests cover S1 known-cutoff closeout and blocked READY, H1 interruption before ACK/after partial cancellation/after cancel acknowledgement, and model-downgrade rejection. Local execution and lint are pending. The existing two-cycle S1 fixture now also runs with an event publication during partial exposure and checks rotation, inventory and prepared recovery. Broader calendar stress/recovery and remaining multi-session coverage remain to verify. No external execution or acceptance change.

## Prior continuation — checked H1 calendar clock (candidate)

1 January 2027. Parent `7bc949d208abf06b9b678139cfbba90cef441fc3`. A1's local focused run passed 127 tests in 5.02s; Ruff reported two import-only I001 failures (fixed in this candidate; verification pending). **8/15 accepted, B3a partial, G01 draft, V0 open.**

- Event-bound checked H1 uses its own simulator pin and registered calendar digest in the claim/terminal header. Entry expiry respects the known event/coverage horizon. The existing serialized timer clock processes effective calendar publications, flatten and coverage transitions before quote matching. Exact publication ties use the latest visible state.
- Keep the original authenticated session management deadline separate. A calendar closeout cancels pending risk and requests reduction against confirmed protection. Before ACK the obligation survives rescheduling until the deterministic ACK, then cancellation; no synthetic entry fill or reservation release at the publication. A post-latency executable quote is required for an exit. Unknown coverage conservatively requests risk reduction. Existing session/expiry/timeout precedence is preserved; no automatic reopening of a cancelled attempt.
- At event-bound H1 EOF the registered window supplies the terminal timer horizon, never a new quote. Missing exit liquidity remains unresolved. Candidate tests exercise calendar timer ties, pre-ACK and partial cancellation, reschedule, no liquidity, coverage and manifest mutation. Local tests and lint are pending. S1 event-bound execution, recovery-specific calendar fault tests, broader multi-session coverage and full roster admission remain open.

## Prior continuation — registered multi-event calendar (candidate)

1 January 2027. Published parent `d35172a214507c2416948196de992e695c571c43` preserves the previously local changes. **8/15 accepted, B3a partial, G01 draft, V0 open.**

- Extract the existing scheduled-event primitives into a dedicated immutable calendar module; retain compatibility imports. Add a versioned full-content pin, explicit published coverage, original IANA timezone, causal per-event revision selection and overlap-aware entry horizon. Registered H1 observation replay authenticates the optional event calendar before exposing quotes. Session and contract deadlines remain independent. The full future calendar pin does not enter causal feature identity.
- Candidate tests cover coverage gaps, boundary ties, overlapping events, publication/revision prefix invariance and registration mismatch. Local Python execution is pending; no new pass count is claimed.
- **Execution not enabled for event-bound attempts yet.** Next wire publication and flatten timers into the checked lifecycle, including cancellation of pending-only entries, reschedule while a position is open, coincident deadlines, missing executable quotes, recovery and terminal evidence. The existing management deadline binding must remain authenticated. S1 event-bound execution is explicitly unsupported pending integration. No roster replay or acceptance change.

## Prior continuation — forward budgets, recovery identity and calendar checks

1 January 2027. Detached HEAD `2c6c5a1bc0c8931ec1a733f8e8b9e9230f15410c` matched remote main. Local unpublished work, five stashes preserved. B3a partial, 8/15 accepted, G01 draft. [31](31-b3a.md) records separate focused runs and the four isolated H1 samples.

- Both H1 forward controllers require precommitted positive capacity fields on all forward windows. Earlier templates remain readable. Do not retrofit budgets into historical chains. New linked recovery requires the original claim, opening observation, side and predecessor. An overrun retains an incident and cannot yield a finished cash slot.
- A synthetic one-event schedule now covers publication and cutoff ties, ambiguous local time and rescheduling through pure H1 intents. It is not integrated into the checked execution clock.
- Next bind a versioned multi-event calendar to the research manifest and replay. Preserve the original session cutoff, reject incomplete coverage, cancel pending risk and supervise existing positions across reschedules, sparse quotes and coincident events. Test actual quote/timer behavior and exposure at each boundary. Do not infer a venue calendar or choose live leads. Multi-session and portfolio-scale admission remain open. No chunking or full roster run.

## Prior continuation — crash recovery and capacity edges

1 January 2027. Detached HEAD `2c6c5a1bc0c8931ec1a733f8e8b9e9230f15410c` matched GitHub main. Five stashes intact. Local edits only. 8/15 accepted, B3a partial, G01 draft.

- Unprepared recovery with an outbox restores conservative exposure and latches uncertainty. Seven synthetic S1 interruptions and two H1 replacement cases preserve committed reports. Actual process kills cover both sides of S1 prepared publication and an unconfirmed H1 stop. See [31](31-b3a.md) for test scopes and limits.
- Forecast and publication agree with exclusive byte limits. One isolated time-stop profile matched its uninstrumented counterpart except for the claim bound to separate files. No chunking or roster replay.
- An interrupted second-cycle full fill matched the uninterrupted reference, including the first archive. Next bind missing per-window capacity estimates before replay, measure transient disk peaks and broader path classes before any roster admission. Remaining [33](33-b3a-implementation-plan.md) calendar and multi-session requirements stay open. Keep S1 stops frozen.

## Prior continuation — prepared restart and direct finish

1 January 2027. Detached HEAD `2c6c5a1bc0c8931ec1a733f8e8b9e9230f15410c` matched GitHub main. Local unpublished edits, five stashes preserved. B3a partial, 8/15 accepted, G01 draft. New claims declare mark-v2. Complete results check the original store at first publication, including no-signal gates. [31](31-b3a.md) records 148 focused passes. Next inject repeated S1 interruptions at submit, partial fill and cancel, then stop replacement, timeout, final fill and archive. Compare durable protection and uncertainty before measuring roster capacity.

## Prior continuation — 1 January 2027

Detached HEAD matched GitHub main at `2c6c5a1bc0c8931ec1a733f8e8b9e9230f15410c`. Local B3a edits only. Terminal checks reconcile bound mark counts and reject malformed digests. Carry checks require the binding when paired v2 rows exist. See [31](31-b3a.md) for 94 focused passes including filled S1 transitions. Eight of 15 accepted. Next verify legacy v1-only replay and downgrade boundaries under restart before broader capacity work.

## Prior continuation — template bases, live carry, and an open hold

Parent `ffeb4a2d037a2d8bd718ba72be66efd2226e30eb`. **8/15 accepted. B3a partial. G01 draft.** The paths below are synthetic. They do not accept B3a or qualify a strategy. Five stashes were left untouched. No broker, holdout, demo or funded access. Not pushed.

- Terminal validation now checks nested decisions, cycles, marks, breach counts, and carry and archive digests. A boolean count is rejected. The artifact and the report share one loss-excess formula.
- A registered forward study runs the continuous controller. Each window still gets its registry when the opening cash is known. The chain keeps the template daily and weekly bases. A gate carry is stored beside them and does not replace them. A carry whose cash is not the opening is rejected.
- One checked hold fills, then a later bid of 50 exits on that quote before the twelve-bar stop. The gross is worse than -10. A late quote records an observation timeout while a reduce is outstanding and does not invent cash. A book with no bid size leaves the position unresolved. An interrupted fill still does not replay, and its last mark stays open.
- One filled twelve-bar cell measured 187 ms and 36,916 KiB process RSS. That figure is not an isolated cell. Using it as the per-cell cost admits 1 of 624 and does not replay the roster. Chunking stays off. About 1.4 GiB was available and swap was full.

Commands are in [31](31-b3a.md).

## Prior continuation — one controller for sessions and rolls

Parent `481778eb97ee0696f7e6d34ddab5368b87e10121`. **8/15 accepted. B3a partial. G01 draft.** The path below is synthetic. It does not accept B3a or qualify a strategy. Five stashes were left untouched. No broker, holdout, demo or funded access. Not pushed.

- `run_contracts` now carries a later session of the contract still open and a later contract on the same authenticated opening. The session clock is the carried gate clock. A roll still rewarms. A contract already left cannot be opened again. A failed terminal stops the sequence before the next factory runs.
- One checked account fills on the same session, the next day, the next week, and the rolled contract. The same session keeps both bases and the peak. The next day resets only the daily base. The week boundary resets both bases to the prior close and keeps the peak. The roll opens on the week session's closing cash and keeps those week-opening bases. It does not start a risk day.
- Each terminal residual is 0. The chain closes at the last cash and its peak stays at genesis. Its underwater duration equals the independent drawdown of the same marks. The session report net is that change from 100,000. Reports stay unqualified. The chain slots still store the template bases. The gate carry is the risk calendar.
- A silence halt does not open the next session. The halted gate rejects a later reserve. Authenticating that flat close returns a halted carry, and a gate opened from it also rejects reserve.
- The 624-cell roster was not started. About 0.7 GiB was available and swap was full. No combined suite was run. The gate-substitution regression recorded under 7fdc44e was fixed before f3739a6 and is not an open failure.

Commands are in [31](31-b3a.md).

## Prior continuation — post-roll fill and calendar bases

Parent `f3739a66af0c7aa7fd7270662db7fe1fd926f7e6`. **8/15 accepted. B3a partial. G01 draft.** The paths below are synthetic. They do not accept B3a or qualify a strategy. Five stashes were left untouched. No broker, holdout, demo or funded access. Not pushed.

- One contract fills on the twelve-bar stop, then fills again on the next risk day. The same-day opening keeps both bases. The next session resets the daily base to that closing cash and keeps the weekly base and the historical peak. The following contract rewarms, fills, and opens at the second closing cash. It keeps the daily base from the first close, the weekly base and the peak. It does not start a new risk day.
- Each terminal is reconciled. The cost residual is 0. The chain closes at the last terminal cash and its peak stays at genesis. The session report net is that change from 100,000. Both reports stay unqualified.
- An adverse hold marks the open position at the widened 109/112 book and then reconciles flat. The earlier abstentions are unchanged. The 624-cell roster was not started. The previously recorded gate-substitution regression is already fixed.

Commands are in [31](31-b3a.md).

## Prior continuation — one checked account

Parent `854fa899762508b35e1c74e173c690e40df9493c`. **8/15 accepted. B3a partial. G01 draft.** The account below is synthetic. It does not accept B3a or qualify a strategy. Five stashes were left untouched. No broker, holdout, demo or funded access. Not pushed.

- One chain carries a checked long time-stop and a checked short time-stop. The short book opens at the long's closing cash. Equality, chop and the holiday keep that cash and do not dispatch. The stale breakout expires. A missing hour and a half-hour session are refused before any reservation, and their slots keep the prior cash with those reasons. No slot uses the gap price.
- The next contract is a checked equality. It rewarms, does not enter, and opens at the short's closing cash. The historical peak and the daily and weekly bases stay put. The performance curve and the session report are unqualified, and the report net matches the cash change from genesis.
- The older projection is unchanged. The 624-cell roster was not started.

Commands are in [31](31-b3a.md).

## Prior continuation — checked abstentions

Parent `bc373bd15be42a264a7c544bd28898e8fb89a3d7`. **8/15 accepted. B3a partial. G01 draft.** The paths below are synthetic. They do not accept B3a or qualify a strategy. Five stashes were left untouched. No broker, holdout, demo or funded access. Not pushed.

- Equality closes on the prior 20-bar high and the checked stream does not dispatch. Chop closes strictly inside that band and does not dispatch. A scheduled holiday keeps the indicator count, lets the bar that spans the break expire, and does not fill the later close. A breakout whose bar is finalized only after that break expires instead of entering. An unresolved missing hour blocks the replay. A session shorter than one bar schedules nothing. None of these six opens an attempt.
- The long, short and stop-out fills from the parent remain the checked round trips. The older eleven-row projection is unchanged. The 624-cell roster was not started.

Commands are in [31](31-b3a.md).

## Prior continuation — checked short hold and protective stop

Parent `ed5d5ab9ef3e6572865c3f4ac62772c45a05b9c2`. **8/15 accepted. B3a partial. G01 draft.** The paths below are synthetic. They do not accept B3a or qualify a strategy. Five stashes were left untouched. No broker, holdout, demo or funded access. Not pushed.

- A checked short breakout sells and stays open across later hourly bars. The twelfth eligible hold exits with audit reason `time-stop`. The entry fill has a negative quantity. The attempt count stays 1.
- A checked long that trades through its stop exits with `STOP` before the twelfth bar. The management audit has neither `time-stop` nor `opposite-signal`. The live stop is inside the channel, so that reversal is not the projection's opposite-signal row.
- Equality, chop, gap, holiday, early close and stale remain ledger projections. The 624-cell roster was not started.

Commands are in [31](31-b3a.md).

## Prior continuation — checked twelve-bar hold

Parent `e59b4f5ae513d5242f3907afc50beb6dadece606`. **8/15 accepted. B3a partial. G01 draft.** The hold below is synthetic. It does not accept B3a or qualify a strategy. Five stashes were left untouched. No broker, holdout, demo or funded access. Not pushed.

- One checked H1 stream enters on the breakout and stays open across later hourly bars. The twelfth eligible hold exits through the order path. The audit reason is `time-stop`. The stream finishes flat. The attempt count stays 1.
- The fixture age for that stream is one bar plus the receipt offset. An hourly quote is then not an observation timeout. The default 10 ms age is unchanged, and the trailing fixture still uses one bar. Risk ceilings did not move.
- The other ten regime rows remain ledger projections. They are not this checked stream. The 624-cell roster was not started.

Commands are in [31](31-b3a.md).

## Prior continuation — one account across the regime catalog

Parent `05d90aa07a62ede965e2cf32e4ec2caf1bb34027`. **8/15 accepted. B3a partial. G01 draft.** The path below is synthetic. It does not accept B3a or qualify a strategy. Five stashes were left untouched. No broker, holdout, demo or funded access. Not pushed.

- All eleven declared regimes keep a decision slot. The row has no cash balance and does not dispatch. Long, short, reversal and trend produce bid/ask round trips. Equality, chop and no-breakout do not enter. A holiday and a price gap rewarm. An early close has no full bar. A late bar expires.
- Those decisions post onto one chain in order. Cash comes from the ledger projection. Idle slots keep the prior cash. The reversal slot closes lower than the slot before it. Skipping the second window is rejected. The curve stays unqualified.
- This projection is not the checked order manager. The registered linked-forward replay remains that path. The 624-cell roster was not started. About 0.9 GiB was available and swap was full.

Commands are in [31](31-b3a.md).

## Prior continuation — cost diagnosis, FX illustration, and roster stop

Parent `b00da01c4ac8d9ef4e6941b1d990c7b14de59e38`. **8/15 accepted. B3a partial. G01 draft.** The checks below are synthetic. They do not accept B3a, qualify a strategy, or enable a currency. Five stashes were left untouched. No broker, holdout, demo or funded access. Not pushed.

- A diagnosis recomputes a buy, a sell, one fee correction, a gap past initial risk, and a positive gross consumed by charges. An unfilled opportunity stays out of cash. Missing FX stays unknown. A nonzero cash residual is unreconciled. Headroom is absent when executable gross is nonpositive. Idle sessions remain in the account report.
- An unknown FX rule stays unsupported. A correction replaces one illustrated conversion instead of adding both. The same variation at settlement and at exit is unsupported. Two distinct cash flows convert once each. A whole-order fee floor can bind. None of this enables entry.
- The existing synthetic order's exhaustive size matches `capacity`. The gate currency check still rejects PKR against USD settlement.
- The 624-cell roster admits no cell while the per-cell memory cost is unmeasured. A budget with room for ten cells does not replay them and does not turn chunking on. Adjacent S2 stops are not promoted. About 1.1 GiB was available and swap was full, so the roster was not started.
- Multi-session paths are still clocks and strategy checks, not one filled account across those regimes. B3a is not accepted.

Commands are in [31](31-b3a.md).

## Prior continuation — stop replacement survives a process kill

Parent `58346308e4eb48162173c4206dff01752cb85a7e`. **8/15 accepted. B3a partial. G01 draft.** The recovery below is synthetic. It does not accept B3a or qualify a strategy. Five stashes were left untouched. No broker, holdout, demo or funded access. Not pushed.

- Checked H1 trailing protection commits one `REPLACE_REQUEST` and leaves the original stop in force. SIGKILL at that boundary, two calls to `Gate.recover`, and two reconciliations keep the same intent, attempt, fills, reports, management row and quote rows. The tighter stop is not installed. A later `reserve` of the stored order raises `halted`.
- The frozen S1 prefix still has no `REPLACE_REQUEST`. Its seven kill boundaries were checked again with the same durable comparison, not with the attempt count alone. Recovery leaves the outbox `UNKNOWN` and halted. Repeating recovery does not change that contained outbox.
- The 624-cell roster was not replayed. Multi-session account paths, the remaining FX statement cases and full-block uncertainty on a verified path are still open.

Commands are in [31](31-b3a.md).

## Prior continuation — causal entries, S1 kill, and cost evidence

Parent `b24cb6926f77dc7cdf8275604d9d0e6e28f94507`. **8/15 accepted. B3a partial. G01 draft.** The paths below are synthetic. They do not accept B3a or qualify a strategy. Five stashes were left untouched. No broker, holdout, demo or funded access. Not pushed.

- A later entry inside one registered window takes its snapshot from the live flat proof and the retained peak. Two closed round trips carried that account. An open second position is not carried.
- One base path and one adverse path keep separate cash. An idle window does not move the peak. A later contract rewarms and keeps the same peak. A stale predecessor is rejected. A halted window blocks the next slot.
- [V2-21](11-decisions.md) records the stricter floor equality. The 2d9c70f checkpoint still describes the earlier landing on 9,690 as allowed. The ceilings did not move.
- A closeout terminal now recomputes signed shortfall from the stored decision, arrival and fill quotes. The checked closeout shortfall is 1/5 and the reconciliation residual is 0. Older artifacts that have no attribution block still require an unknown shortfall.
- S1 was killed with SIGKILL after submit, partial, cancel, observation timeout, final fill, archive and prepared-result commits. Recovery halted the gate and did not add an attempt. This frozen S1 prefix does not commit a stop replacement.
- A forecast above the attempt cap does not bind a window. The 624-cell roster was not replayed. About 2 GiB was available, so the run stayed on the existing V2 suite and the legacy unit, integration and acceptance suites.

Commands and the cash trace are in [31](31-b3a.md).

## Prior continuation — chain, marks and the hard floor

Parent `2d9c70f9ec30c203bb867b6d16fc08a26e6119f4`. **8/15 accepted. B3a partial. G01 draft.** The floor, mark and forward-window checks below are synthetic. They do not accept B3a or qualify a strategy. Five stashes were left untouched. No broker, holdout, demo or funded access. Not pushed.

- Observed equity at exactly 95% of peak is through the hard floor. The same equality rejects a stressed reservation on the daily, weekly or hard floor. The previous reservation gate allowed that landing. [07](07-risk-and-monitoring.md) now states the stricter rule. Risk ceilings did not move.
- New marks are written as mark-v1 and mark-v2. mark-v1 is unchanged. mark-v2 carries the bases, position and both stop fields, and `verify_bound_marks` recomputes the breach list. Replacing that list fails. Old rows without mark-v2 stay readable and unbound.
- `run_linked_forward` binds a `ChainLog` window, builds the opening snapshot from the empty ledger and carried state, then runs the registered trial. A supplied cash figure that disagrees is rejected. One checked closeout carried its closing cash onto the chain. The curve stays unqualified. An open binding on a fresh gate can run once. A gate that already has an intent is not sent again.
- The terminal explanation records executable gross, explicit charges and unknown shortfall. It does not invent a midpoint fill.
- A rotation snapshot can be built from a closed archive and the decision quote. A second live entry inside one window was not replayed.

Focused commands and the cash trace are in [31](31-b3a.md). No combined regression.

## Prior continuation — five offline batches

Parent `e9317a401c0b7880ca1553be3f92792c19a9fc21`. **8/15 accepted. B3a partial. G01 draft.** Findings A1–A10 in [33](33-b3a-implementation-plan.md) were reproduced in source before editing. The five batches are implemented as additive contracts. They do not accept B3a, qualify a strategy, or enable a new currency. Five stashes were left untouched. No broker, holdout, demo or funded access.

- One-factor strategy and stress comparisons are separate from `control_comparison`. A mixed change is not attributed. The planning roster enumerates 624 logical cells and does not replay them. Only S2(20, 2) is primary.
- `terminal_class` is added to new artifacts. The stored reason string is unchanged, including `replay validation failed` for the 12 stressed profile-stop cells. An expected veto does not become zero P&L.
- mark-v1 still hashes `row[:-1]`. Changing only the reason list leaves that digest unchanged. `audit_mark_reasons` rejects the altered list when the floors are recomputed. Lifecycle audit bytes were not rewritten. The mark latch treats equality at 95% of peak as a breach; the entry gate allows equality and rejects 9,689.
- A chain log carries one forward account per strategy and scenario. Train cash cannot fund forward. Idle time and a later contract do not reset peak, daily base or weekly base. A halt blocks the next window and keeps the slot. Initial cash remains inside `Book.scope` and `Policy.key`.
- Checked H1 and S1 trials still consume explicit fixture snapshots. The new chain derives its own snapshot and can reject a supplied oracle. It is not yet the opening authority inside `prepare_trial`.
- Recovery boundaries forbid resend. Capacity above the existing caps stops. Chunking is not enabled. The cost worksheet can return unsupported and never enables entry.

Focused checks only. Commands and remaining gaps are in [31](31-b3a.md). No combined regression.

## Prior continuation — research and planning review

Reviewed local and GitHub main at `181201891568371d950cf7102d9bc577c2f37dfe`, clean at inspection with five stashes. Repository Python 3.11.16. This update changes documentation only. No test suite or strategy replay was run for this review. The earlier 1,264-test run and subsequent focused checks remain historical.

- [32 · What is worth building next?](32-v2-reassessment.md) records the source audit, competing systems, primary references, cost and venue constraints, and how to interpret the old one-fold fixture. All 72 referenced artifact hashes matched local files. Gross less fees reconciled to the closing cash change in all 54 filled cells. The 9 ms primary holding period cannot establish H1 performance.
- [33 · Implementation plan](33-b3a-implementation-plan.md) gives ten findings, five proposed batches and falsification cases. Begin with one-factor comparisons and common terminal verification. Next prove dynamically funded forward windows without weakening the exact policy binding. Keep separate paths for each strategy and stress case. Preserve S1 restart, multi-roll, stress, uncertainty, custody and capacity obligations.
- Retain the offline boundary. Contract terms, machine-trading approval, data rights, usable history, qualified costs and independent review are unresolved. No holdout, broker, demo or funded access. No acceptance change.

## Prior continuation — dated carry and destination identity

Baseline 56fcf30. **8/15 accepted (53.3%). B3a partial. G01 draft.**
Authenticated carried-risk-v2 pins the prior partition end and exact
destination book. Registered entry rejects overlap before replay,
including on the same contract and on idle windows. See [31](31-b3a.md).
Separate matrix accounts are still independent. Next address policy
preregistration for dynamically funded forward windows, S1 restart
parity and remaining stress cases. Preserve five stashes. Synthetic only.

## Prior continuation — realized excess loss and halted financial evidence

Baseline b8141d5. **8/15 accepted (53.3%). B3a partial. G01 draft.**
See [31](31-b3a.md) for distinct gap, depth, silence and latency cases.
A failed but reconciled flat trial retains its actual cash and trades
without entering forward interval calculations. Next address cross-fold
policy binding, causal roll continuity, S1 restart parity and combined shocks.
Preserve five stashes. No holdout, venue or funded execution.

## Prior continuation — evidence isolation and reproducible replay comparison

Baseline 547ddc9. **8/15 accepted (53.3%). B3a partial. G01 draft.**
See [31](31-b3a.md) for the eight-fold engineering probe, prepared-marker
partition veto and reproducibility evidence. The 32-cell probe is separate
from the prior 72-cell one-fold spread matrix. No combined test count.
Keep all five stashes and the holdout sealed. Next address dynamic
cross-fold policy binding without relaxing the pinned opening balance,
stress scenarios beyond spread and repeated S1 recovery parity.

## Prior continuation — financial reports and gate identity

Baseline 7fdc44e. **8/15 accepted (53.3%). B3a partial. G01 draft.**
Synthetic study reporting checks exact trip economics, idle sessions and
per-fold intervals. Forward accounts are independent. New claims bind
opening carry and original local gate. Old evidence remains readable but
cannot establish the new opening binding. See [31](31-b3a.md).

## Prior continuation — filled S1 rolls and H1 study matrix

Baseline 9138036. **8/15 accepted (53.3%). B3a partial. G01 draft.**
Three distinct synthetic S1 contracts filled and closed. H1 development
matrix covered 72 cells with 60 complete and 12 failed. See [31](31-b3a.md).
Next verify per-cell financial reporting and multiple folds. Keep holdout
sealed and preserve five stashes.

## Prior continuation — explicit synthetic expiry

Baseline f9a4e71. **8/15 accepted (53.3%). B3a partial. G01 draft.**
Checked H1 replay now covers explicit contract expiry for open, partial,
closed and no-signal cases. Earlier timers run without fabricated quotes.
See [31](31-b3a.md). Next verify filled S1 transitions and extend the
registered development study. Keep holdout sealed and preserve five stashes.

## Prior continuation — sequential contracts and interrupted claims

Baseline 807ab8ebf0bb1871959e6719d1f102f0b7360f47. **8/15 accepted
(53.3%). B3a partial. G01 draft.** See [31](31-b3a.md) for offline
contract transitions, local v2 claim recovery, receipt verification,
one H1 train/forward fold and hand-calculated synthetic marks.
Next expand registered studies across profiles, controls and folds.
Verify S1 filled contract transitions, explicit expiry events with open
positions, crash boundaries and independent evidence before acceptance.
Keep holdout sealed. Preserve all five stashes.

## Prior continuation — historical peak and recovery containment

Parent a1d8b7fdd48226ddfae06df6d42f2b9be68a9d54. **8/15 accepted
(53.3%). B3a partial. G01 draft.** A later epoch keeps the prior gate's
historical peak and halt. Equity 10,000 followed by 9,400 stays halted:
the hard floor remains 9,500 and is not replaced by 8,930. A new reservation
above that floor but close to it is vetoed by `drawdown_floor`. Three
successive filled forward epochs carry the same peak and the exact closing
cash; no deposit is introduced. Failed recovery leaves the gate halted.
A registered walk cell is terminal only when its claimed artifact matches
the registry tip. A placeholder artifact hash does not.
If the halt cannot be written, the session is quarantined and the database
stays unhalted. Same-contract continuations do not rewarm only because the
directory changed. External G01 evidence remains absent. B3a is not accepted.
Preserve five stashes.

## Prior continuation — carried filled epochs

Parent f02508221ce2c6cf2cb4aaafd5a971f64e3e4864. **8/15 accepted
(53.3%). B3a partial. G01 draft.** A checked closeout fills one trip. A
later forward epoch uses a separate ledger whose opening cash equals that
terminal cash. It also fills one trip. The note that the new peak baseline
equals the carried cash was incomplete: the prior peak was only metadata and
did not bind the next gate. That gap is corrected above. Preserve five stashes.

## Prior continuation — ordered multi-segment epochs

Parent b04f63667fe5dbd35f7f94580efae22d9237fbae. **8/15 accepted
(53.3%). B3a partial. G01 draft.** read_epoch accepts an ordered segment
tuple. One file still uses its historical digest. Two files keep their own
digests and reconstruct the same bars. A changed contract is rejected.
Preserve five stashes.

## Prior continuation — predicted stressed S1 reduction

Parent 40f025373ac964d754da6ae973793237ad2df34e. **8/15 accepted
(53.3%). B3a partial. G01 draft.** The checked fixture now applies the same
stressed-floor reduction as the lifecycle, using the reserved account
baselines. The registered spike reconciles and finishes REJECT with reason
halted. It is not qualified. A one-file digest stays unchanged. Preserve five
stashes.

## Prior continuation — stressed S1 disagreement

Parent 010ddaaea524d185548c2f5787d2557daa698dee. **8/15 accepted
(53.3%). B3a partial. G01 draft.** Read the stressed-floor entry at the end
of [31](31-b3a.md). A 4,000-dollar favorable spike latches stressed-floor
in the lifecycle audit. The independent fixture does not predict the
resulting reduction, so the registered result is REJECT and unresolved.
Restart remains halted and unknown. Do not turn that disagreement into a
reconciled halt. Three full cycles and M5 expiry remain as previously
verified. Multi-segment inputs, walk-forward orchestration, measured replay
and combined regression remain open. Continue those items. Preserve five
stashes.

## Prior continuation — three filled S1 cycles

Parent d627d4e0423ac9d78e16cd538c88662301b50165. **8/15 accepted (53.3%).
B3a partial. G01 draft.** Read the three-cycle entry at the end of
[31](31-b3a.md). Triggers 15301, 15586 and 15691 now archive three full
round trips. Cash, marks and inventory match reconcile_archive. This prefix
reaches TP2 before the next READY and emits no blocked READY, so both
counts are zero. Sixty-second heartbeats reach the original M5 expiry.
A late entry after the archive becomes unknown and cannot reconcile.
A 120-second silence still cancels before expiry. No stressed-floor fault,
multi-segment run, walk-forward orchestration, performance measurement,
combined regression or B3a acceptance. Continue item 2 below. Preserve five
stashes.

## Prior continuation — registered S1 lifecycle evidence

Parent 8e9612d4aa2969c51731faa8e270c138b6569bf1. **8/15 accepted (53.3%).
B3a partial. G01 draft.** Read the lifecycle entry at the end of
[31](31-b3a.md). A registered repeated stream now archives one partial cycle
and one full cycle. Their terminal cash, marks and inventory row match
reconcile_archive. This prefix has no occupied or blocked READY. A 120-second
silence cancels the working entry before its 300-second M5 expiry. The next
acknowledgement becomes unknown and cannot be reconciled. A lost first reply
stays REJECT. H1 results are unchanged. No three-cycle filled proof, combined
regression or B3a acceptance. Continue items 2–5 below. Preserve five stashes.

## Prior continuation — checked S1 terminal candidate

Parent 84611598672d395ad16bd9a1bbc64dd202f8d712. **8/15 accepted (53.3%).
B3a partial. G01 draft.** Read the checked S1 terminal entry at the end of
[31](31-b3a.md). prepare_s1_trial writes checked-s1-result-v1. The H1 schema
and prepare_trial remain separate. A partial stream is REJECT, not a clean
no-signal. A missing rotation account is retained as a failed result. One
registered repeated stream committed and exported through inventory. This is
not full-stream parity, a filled three-cycle proof, or B3a acceptance.
Blocked, ambiguous and post-cutoff READY values are rejected before rotation.
Stream-level occupied and blocked counts remain unverified. Continue partials,
expiry, late reports and unknown states, then items 2–5 below. Preserve all
five local stashes.

## Prior continuation — repeated S1 adversarial candidate

Parent 8f7e5baf3d3ab09d10d1fad926b4e3fd5fd49ea7. **8/15 accepted (53.3%).
B3a partial. G01 draft.** Read the adversarial repeated S1 entry at the end
of [31](31-b3a.md). checked-s1-repeat-v1 still has no dedicated terminal
result and is not accepted. The natural three-cycle fixture cancels three
unfilled entries; it is not three filled round trips. The older synthetic
tail remains the filled second-cycle evidence. Next, add a versioned S1
terminal result only for streams whose fills, cancellations, vetoes and
unfilled cycles are all retained. Do not reuse the H1 report. Continue items
2–5 below. Preserve all five local stashes.

## Prior continuation — repeated S1 offline candidate

Parent fdb4afe6beafb8dc68ee79e6d2ba679c0535da4b. **8/15 accepted (53.3%).
B3a partial. G01 draft.** Read the final repeated S1 entry in [31](31-b3a.md).
The explicit checked-s1-repeat-v1 path in trial_entry.open_first now supports
caller-driven rotation. A registered synthetic two-cycle test passed. No S1
terminal reporting or acceptance yet. First audit negative cases and replay
parity, then integrate dedicated terminal evidence. Continue items 2–5 below.
The prior first-only pin remains available. Preserve all five local stashes.

## Prior continuation — checked execution and evidence

Baseline 661fe61a6729af224ef4c68ddcf01b6c9d833cac. Thirteen implementation
increments through 52d3a4941a9450a7a76dfb6d142dae9b7b7d8644. **8/15 accepted
(53.3%). B3a partial. G01 draft.** No historical performance, authorized
venue, external orders, credentials, production work or holdout access.

- Recheck GitHub main, local edits and stash list before continuation.
  Five preserved stashes at handoff. Do not apply over published main.
- Native locked Python 3.11.16. At ae94183 the integrated V2 suite passed
  612 in 21.01s. Later increments used impact-based checks including 64
  reporting, 18 inventory and 113 S1/OMS checks. At the final source
  checkpoint Ruff passed across src/grog/v2 and tests/v2. The positive
  registered S1 test passed separately in 12.08s and 63 related checks
  passed in 12.50s. Counts overlap. No combined regression this batch.
  See [31](31-b3a.md) for exact commands, failures and fixes.
- Checked H1 entry point is trial_run.prepare_trial with a registered,
  active synthetic attempt, fresh dedicated gate, verified input, opening
  ledger, explicit fixture snapshots and checked-h1-v4 pin. Retain Prepared
  independently, then commit_trial. Retry only the exact prepared FINISH.
  Use read_receipt and export_inventory with artifacts. Preserve hidden
  claim files, registry, input manifest, output files and recovery tips.
  Interrupted attempts lacking a retained preparation require disarmed
  investigation. No blind resubmission, clearing claims or resetting data.
- trial_entry.open_first with checked=True and strategy=None is the bounded
  checked-s1-first-v1 path. See test_s1_order.py and test_trial_entry.py.
  Consume each step with match or eligible H1 rotation. A successful
  iterator alone is not a terminal result. Keep SL0, TP2, original M5
  expiry, multi-timeframe logic and 250 H1 warm-up. V1 unchanged.

### Next engineering work in order

1. Extend checked S1 to repeated fresh READY identities and independently
   verified per-cycle bindings. Preserve admission and rejection history,
   scheduled flatten, TP2, partial cancel and block/invalidation races.
   Integrate dedicated S1 terminal evidence only after full-stream parity.
   Do not use the H1-only report for a partial S1 cycle.
2. Independently verify stressed-floor, rejection, timeout and unknown
   paths. Exercise interrupted runs before preparation, late reports and
   recoverable disarmed restarts across every timer and transaction boundary.
   Errors that disagree with the fixture currently fail the trial. Preserve
   protection, avoid unconfirmed exits, retain negative evidence.
3. Integrate multi-segment and changing contracts, scheduled gaps, rewarm,
   purge, idle sessions, forward-fold high-water continuity and explicit
   cash-flow policy. Measure full replay CPU, memory, SQLite and archive
   scaling. Do not lift limits or relax risk to achieve throughput.
4. Complete registered walk-forward orchestration, all-cell stress and
   control comparisons, attribution, labelled uncertainty, daily marked
   evidence and reproducible reporting. Preserve every attempt and veto.
   Test only affected areas during development. At acceptance repeat
   resource preflight and full combined regression.
5. Independent holdout custody and retained tips, licensed point-in-time
   data, dates, instrument economics, calibrated latency/liquidity/costs
   and independent review remain outstanding. Never infer approval or
   freeze G01. B3b qualification and subsequent venue stages remain gated.

## Earlier checkpoint at 593ce2f — superseded below by subsequent increments

Published baseline c8200975984620137bf169d9abfde7085fab77e9. Verified runtime
tree at 593ce2f5045aaeb4315227b6a69ccc50d044d161 after 18 increments.
Locked CPython 3.11.16. From the checkout, .venv/bin/ruff check src/grog/v2
tests/v2 passed and .venv/bin/python -m pytest -q --tb=short tests/v2 passed
577 tests in 17.58s. git diff --check c820097..HEAD clean. Prior combined
regressions remain historical. Reserve a fresh combined run for acceptance.
The original staged rotation was preserved in an additional stash before
fast-forwarding. Four earlier stashes retained. Do not apply them over main.

**8/15 accepted (53.3%). B3a partial. G01 draft.** Read the current gates in
[31](31-b3a.md) and the increment evidence below them. No study performance,
external evidence, holdout access, real orders, demo authorization or approved
venue. Continue offline only. Check remote main and preserve new local work.

1. Start with trial_entry.open_first and tests/v2/test_trial_entry.py.
   The registered H1 stream dispatches the first eligible proposal and
   supports later rotation. The harness still supplies synthetic ACKs,
   account snapshots and view-derived proofs. Implement a separate causal
   simulated statement and acknowledgement source for complete runs. Use
   session._independent as a bounded reference, never certify a view against
   itself. Preserve latency, deduplication, pending reservations and stops.
2. Integrate management.supervise at actual timer and feature watermarks.
   Merge scheduled flatten, replacement and cancellation confirmations with
   expiry, watchdog, quote and report delivery. Enforce one matched or rotated
   observation before advancing. Reconcile unresolved EOF, missed receipts,
   partial positions, unknown outcomes, late reports and disarmed restarts.
   Bind trial progress to independently retained registry, archive and
   recovery_pin tips. Verify restart equivalence across transaction windows.
3. S1 candidates carry the original READY and live eligibility. Implement
   one-use OMS routing including cancellation on later block/invalidation,
   original M5 deadline and frozen exit semantics. Preserve legacy parameters,
   M5/M15/H1 and 250 H1 warm-up. No ranking of unmatched execution models.
4. Extend verified inputs across segments/contracts and test calendar gaps,
   idle sessions, rewarm and purge. Keep separately pinned risk periods and
   continuous high-water across folds. Validate accounting and marks against
   independent fixture expectations for every stress case. Measure full
   runtime and storage under the current archive limits before scaling.
5. Connect trial_inventory to retry-safe terminal artifacts and walk-forward
   reporting. Never turn iterator exhaustion, a registry COMPLETE label or
   arithmetic agreement into qualification. Keep all failed/aborted attempts.
   Collect external prerequisites only under separate authorization. Do not
   open holdout or freeze G01. B3b and venue milestones remain gated.

## Baseline and owner evidence

- Verified remote main before changes: 23ca7cb64db0a9ebcb8fbddfb1b0e22b74787b4d; tree 72ef71a2eaff488366142b1930dbd78949d192ad.
- D0 independently verified all 176 existing non-documentation paths identical to the V1 reset baseline and all 22 original documents archived with exact original blobs.
- Owner previously reported successful locked environment synchronization with CPython 3.11.16 and desktop extras. On continuation the owner reported `.venv/bin/ruff check src tests`: all checks passed; `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q -ra`: 883 passed in 428.25 seconds. No skips or failures reported in that summary.
- B0 regression evidence is owner-reported, not independently executed here. The subsequent local output confirmed HEAD 23ca7cb64db0a9ebcb8fbddfb1b0e22b74787b4d, Python 3.11.16 and documentation-only uncommitted changes. At that time available RAM was 4.3 GiB and swap was effectively full (680 KiB free of 4.0 GiB). B0 is accepted on that evidence; repeat resource preflight before combined regression. Native V2 prototype acceptance remains open.

## Reconciliation

- Published additive prototype: d25f3f1f56e1210f9f403223d8d0d39a30a8f17b (tree 4da86b03c4fca788a9b70b40df4848ab0fd1b98c).
- Astra documentation branch: docs/astra-t0-review at 0a08690572add7a1aba2d6983d67dcda72fddfd5 (tree 981e9ed6398300ad7b28a9a0b33ea9c0199b3b99); verified common parent 23ca7cb6. Astra's branch changes only documentation. A two-parent merge preserves both histories.
- Adopt the revised T0-first roadmap and G01 draft. CPython 3.13 and NautilusTrader were candidates at reconciliation; the completed T0 decision is in [25](25-t0-evaluation.md). SQLite rollback journal with synchronous FULL was the initial trial choice; evaluate EXTRA before integrated B2 acceptance. Exactly one execution authority is mandatory. No source, dependency, configuration, test or fixture changes were part of the reconciliation.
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

Historical sandbox limitation: full source lint, native locked Python 3.11 behavior and combined regression were not executed in that harness. Subsequently the owner reported exact main `677ce042e96499983deb9356dbd173b3c43b3ff4`, clean tree, Python 3.11.16, clean Ruff and 39/39 native focused tests. At that checkpoint combined regression was outstanding. See the subsequent run below. No strategy results, actual market data, venue authorization or profitability evidence.

## Historical T0 closure checklist (publication completed)

1. Main and both parent histories independently verified; `docs/astra-t0-review` preserved at `0a08690572add7a1aba2d6983d67dcda72fddfd5`. Exact current tree `e68b8acd1ea7a2dc43606cd3c7eac308e62f299a`. Owner-local sync, clean Ruff and focused 39 tests were reported at this baseline.
2. T0 isolated trial completed on CPython 3.13.15, NautilusTrader 1.231.0, SQLite 3.53.1; preserve its files, logs, failed cases, corrected harnesses and package lock outside the repository. See [25](25-t0-evaluation.md). Do not rerun completed experiments solely to record evidence.
3. Obtain owner approval for the docs-only decision and publish atomically against the exact reviewed baseline; verify changed paths, links, source/lock/test/archive blob invariance, commit parent and tree. The follow-up matched local HEAD and remote main, remote Astra and all three prototype blobs. The [inventory](25-t0-evaluation.md#sha-256-inventory) pins 95 retained files from this review forward. Original full-set authenticity remains unverified.
4. After publication, begin B1a with source characterization and explicit acceptance criteria. Reuse the candidate where proven; review metadata versus executable contract, time/availability, strict serialization and identity. No B1 acceptance until applicable B1 tests and combined regression pass.
5. Venue qualification remains a separate blocked external gate. No actual demo or funded orders. All current development is offline.

## Historical B1 local handoff — 2026-12-31

B1a and B1b synthetic engineering checks passed on the local candidate over e8ab3e3. Final Ruff clean, 121 focused and 1,004 combined tests passed with zero skips. [26](26-b1.md) records the measurement methods, failure cases, scope and limitations. No B1 commit or push. The subsequent offline acceptance is recorded below. Preserve the local diff. V0 remains blocked.

## Historical B1 review and B2a local work — 2026-12-31

B1 **accepted for offline N03 development** after checking all 14 files against the verified patch, original combined result, unchanged lock, source hashes and N01/N02 fixture evidence. This engineering decision grants no external authority. B1 remains unpublished and unstaged. Keep the B1 and B2a working changes. Obtain explicit approval before any publication.

[27](27-b2a.md) records the local synthetic N03 candidate and limits. Published baseline remains e8ab3e3. No B2b risk gate, OMS, venue connection or external orders.

B2a fixture checks passed. Ruff clean, 157 focused and 1,040 combined tests passed. See [27](27-b2a.md) for the test-file whitespace change during regression and final verification. Next card N04/B2b is offline only. Preserve both unpublished phases and keep external execution disabled.

## B2b offline handoff — 2026-12-31

B1 and B2a published together at `676d0b564ffb3b2f087b621d123703e832a1415b` after owner approval. [B2b N04](28-b2b.md) synthetic checks passed. Ruff clean, 230 focused and 1,113 combined tests passed. Standalone exhaustive sizing agreed across 40,000 cases. Next card B2c must handle partial/cancel/late events, unknown reconciliation, protection, restart and the full [crash matrix](22-chat-build.md). Preserve the initial entry-only evidence and the no-network boundary. No independent venue qualification or strategy results.

## B2c handoff — 2026-12-31

Base `89b7e2d57f6fc09a783d162dd2e0308fbdf3c963`. [29](29-b2c.md) records the N05/N06 synthetic lifecycle, failure cases and recovery results. Ruff clean, 42 lifecycle tests within 272 V2 tests and 1,155 combined passed. Five process windows, 50 restore comparisons and a SQLite quota fault were checked. Next is B2d, a headless offline session with a separately derived statement, mandatory startup recovery, operator controls, closure and no-network verification. No real venue data or orders. Preserve all prior gates.

## B2d handoff — 2026-12-31

[30](30-b2d.md) records N01–N07 offline session integration against `454dce2fc60eb623ac13c8192e9fa85a309134c6`. Both paths replayed with identical entries, full close, no residual reservation and disarmed restore. Ruff clean, 293 focused and 1,176 combined passed. Eight of 15 build cards complete. Next is B3a offline strategy controls, causal signal tests, immutable experiment registration and holdout isolation. Keep [G01](21-first-study.md) a draft until the missing instrument, dates, costs, data rights and independent review are available. No venue authorization, external orders, model services or production operations.

## B3a quote supervision

See [31](31-b3a.md) for marked peak and loss latches from c820097 (4 new and 112 related tests). Next is controlled reduction. Offline synthetic only, 8/15 accepted, G01 draft.

Controlled exits from e478b32 passed focused verification in [31](31-b3a.md). Next connect management proposals to OMS. Status unchanged.

Management adapter from 59eafb6 verified in [31](31-b3a.md). Next bind execution friction and partitions. B3a partial, G01 draft.

Execution profile and partition checks from 86eb1a9 passed 228 focused tests. See [31](31-b3a.md). Independent reconciliation and controller orchestration remain open.

Independent synthetic archive statement from 4d285e0 passed three focused tests in [31](31-b3a.md). Next bind registered attempts to replay and reporting.

Registered decision stream from d594e11 passed 63 focused tests. See [31](31-b3a.md). No G01 freeze or acceptance change.

First registered H1 dispatch from 9212d76 passed six synthetic checks in [31](31-b3a.md). Preserve the registered stream, supply independent ACK/proof and complete ongoing supervision before scoring.

Profiled recovery from 24eee83 requires separately retained store and report tips. Ruff clean, 546 V2 tests passed in 14.99s. See [31](31-b3a.md). No combined regression or acceptance claim.

Delayed profiled quotes from 3c8ef0a passed 74 focused tests. [31](31-b3a.md) records the exposure-change rejection boundary.

Verified duplicate receipts from 6f198ba now preserve the H1 execution timeline. [31](31-b3a.md) includes byte-cap, delivery and focused evidence.

Trial inventory from e807e2e passed 28 registry and reporting checks. [31](31-b3a.md) records scope and gaps.

Calendar-bound synthetic rotation from f04187c passed 152 focused tests. See [31](31-b3a.md). No rearm or inferred week boundaries.

Repeated registered H1 decisions from 5ce2c44 passed 44 focused tests. See [31](31-b3a.md) for fixture proof limitations.

S1 comparator eligibility from 5569353 passed 10 focused checks. Frozen V1 unchanged. See [31](31-b3a.md).

Profiled clock supervision from 9abf088 passed 64 focused checks. Dispatcher invocation remains required. See [31](31-b3a.md).

Registered expiry and freshness dispatch from 4daef0b passed 26 focused checks after fixing an obsolete flat timer. [31](31-b3a.md) preserves negative evidence.

Continuous stressed-floor revaluation from 61dfd5d passed 138 related tests. See [31](31-b3a.md) for changed reduction timing and negative evidence.

Accepted-stream consumption from 52c7012 passed 12 focused checks. Early closure and failed consumption cannot establish successful exhaustion. See [31](31-b3a.md).

Independent protected-order fixture statement from 661fe61 passed five tests in [31](31-b3a.md). Next integrate registered observations. B3a partial, G01 draft.

Checked H1 matching from 54c2855 now rotates on a quote-derived fixture proof. See [31](31-b3a.md) for pinning and limits. 15 trial-entry tests passed.

Checked timer integration from 579c699 passed 43 focused tests including scheduled closeout, watchdog, cancellation and archive cash. See [31](31-b3a.md).

Checked H1 management from 9838676 passed 54 focused tests. [31](31-b3a.md) records the pending replacement race.

Synthetic stop-trigger race from 7d77d66 passed 105 focused tests in [31](31-b3a.md). Current model pin checked-h1-v4.

Bounded registered H1 results from 993fbc6 passed 34 reporting and registry tests. [31](31-b3a.md) distinguishes synthetic completion from qualification.

Exact FINISH retry from 24382b3 passed 37 focused tests in [31](31-b3a.md). Retain Prepared independently before commit_trial.

Exclusive per-attempt claims from 022e33f passed 11 checks. Preserve hidden claim files alongside the original registry. See [31](31-b3a.md).

Independent marked-path comparison from 0c67146 now guards checked terminal reports. [31](31-b3a.md) records full-path comparison and the corrected duration vector.

Synthetic financial bridge and decision counts from ae94183 passed 64 focused tests after 612 integrated V2 tests on the parent. See [31](31-b3a.md).

Checked inventory from 5cf3f5a passed 18 focused tests. See [31](31-b3a.md) for partition-digest veto and reporting scope.

Frozen S1 order boundary from 2021734 passed 113 related tests. See [31](31-b3a.md). Registered S1 controller still open.

First registered S1 cycle from f4c9f7a verified separately plus 63 related tests. No repeat or ranking claim. See [31](31-b3a.md).

## Demo-first isolated paper engineering — 2027-01-02

See [37](37-local-paper-engine.md) for P1–P4 native evidence and the P5 consolidated synthetic CLI/process UAT candidate. Last reported native main `b59097b51bc679ff41a58d7fc25767f65be511d9`: Ruff clean, 61 focused tests passed; prior active control regression 141 passed on `7eaa516a`. Original logs and five stashes preserved. P5 verification is pending. These additive paper exercises are outside the formal G01 freeze/scoring path. 8/15 accepted, B3a partial, V0 open, G01 draft and B3b–B7 blocked. No external or funded activation. Do not interpret finite synthetic windows as a live-price paper trading service.

### P5 closure and next demo-first assignment — 2027-01-02

Owner-local `cb031b1b6af8ca352cb6a2000eacbc05a1f2319b`: Ruff PASS; 193 focused integrated tests passed in 62.92 s, clean main and unchanged ordered stash digest. Evidence: `~/data_drive/test-evidence/grog/p5.PBXDkN/pytest.log` (owner report, underlying local file not independently accessed here). P1–P5 bounded synthetic engineering verified, 5/5. No runtime changes in P5. See [37](37-local-paper-engine.md) for exact scope, limitations and M1–M4 dependency-ordered next plan. The next proposed source batch is provider-independent market observation ingress and cursor verification with local test data; no external adapter connection. The live-price-driven local paper runtime is not complete. Formal acceptance remains 8/15; V0, B3a/G01, B4–B7 and all authorization gates are unchanged. Real-money HOLD.

### M1 candidate — provider-independent local observation custody

See the M1 candidate entry in [37](37-local-paper-engine.md). New separate observation journal and focused tests, no external acquisition or execution route. Source candidate; native Ruff/pytest pending. P1–P5 remains 193/193 verified on its original revision; formal acceptance remains 8/15 and all external/funded gates unchanged. M2 depends on M1 verification and a causal incremental feature/simulation integration, not a relaxation of the research manifest.

### M2a candidate — incremental observation-to-decision path

See [37](37-local-paper-engine.md), M2a. Added incremental H1 projection using the M1 original cursor, existing exact features and pure strategy, as-of calendar/depth/reference vetoes, replay fence and callable no-quote health latch. Source-only diagnostic proposals; no new financial or order authority. M1 and M2a native focused verification pending. M2b (authenticated paper simulation/risk/OMS, scheduled watchdog) and M3/M4 remain open. P1–P5 original 193 PASS evidence and 8/15 formal acceptance unchanged; real-money HOLD.

### M2b1 candidate — local-paper first-entry admission

See [37](37-local-paper-engine.md). Original verified observation tail, explicit hypothetical economics, current decision proof and empty opening ledger feed the existing pure risk sizing/profile calculation; no gate mutation or dispatch. Strengthened M2a source availability and current-proposal fence. Native M1/M2a/M2b1 verification pending; M2b2 actual simulated lifecycle binding, continuous account, independent scheduled watchdog and persistent control remain open. Prior P1–P5 evidence preserved; formal acceptance 8/15, real-money HOLD.

### M2b1 verification boundary — tighter current-time freshness

Static review corrected the mismatch between ingress and economics freshness deadlines; see [37](37-local-paper-engine.md). Added focused counterexamples, including no-clock-advance assumptions and expiry-minus-latency. Connector main inspection and source-level checks only; no native PASS or workflow result. Consolidated M1–M2b1 local verification is required before admitting any market-driven simulated order into Gate/Lifecycle. 8/15 formal, prior P1–P5 evidence unchanged, real-money HOLD.

### M2b2 candidate — first checked local market-driven simulated cycle

Owner console at 1c0b761: consolidated M1–M2b1 native 357/357 PASS in 22.42s, Ruff PASS, clean main, five stashes retained; evidence path `~/data_drive/test-evidence/grog/m2.Xp3te7hk`. See [37](37-local-paper-engine.md). New typed local source binding and create-only explicitly armed one-cycle controller reuse Gate/Lifecycle/independent statement and timers with actual simulated fills and flat ledger publication. Native M2b2 verification pending; no continuous multi-cycle runtime, unattended supervisor, crash-gap reconciliation or external source gate yet. Formal 8/15; real-money HOLD.

### M2c candidate — bounded same-session cumulative paper account

See [37](37-local-paper-engine.md). Explicit bounded local series (single cycle default) with actual source-bound causal rotation through existing Gate/Lifecycle/archive, carried cash/bases/peak and independent statement/mark reconciliation. Original research routes still require their synthetic Manifest and reject local-bound stores. Cumulative terminal ledger and archive pins; fail-closed interruption, no automatic recovery or cross-session reset. M2b2/M2c focused native verification pending, no additional formal acceptance; 8/15 and real-money HOLD.

### M3a candidate — prepared terminal publication and operator recovery

Owner console at f18db012: **296/296 PASS** in 96.25s, targeted Ruff PASS, clean main and five stashes retained; evidence `~/data_drive/test-evidence/grog/m2c.qm5s6Ob2`. M2b2–M2c focused gate satisfied. See [37](37-local-paper-engine.md). M3a adds read-only local operator inspection, independent durable halt and lease-scoped interrupted-run containment, sealed terminal preparation and exact idempotent flat-publication repair. Never reconstruct independent evidence or restart trading. M3a native checks pending; M3b scheduled runtime/backpressure/drain and M4 authorized market source remain open. Formal acceptance 8/15; real-money HOLD.

### M3b candidate — bounded scheduled local runtime

See [37](37-local-paper-engine.md). Added an explicitly armed single-owner LOCAL_TEST supervisor with bounded validated inbox, monotonic pacing, independently scheduled no-quote checks, overrun/overload containment, bounded operator/EOF/runtime closeout drain and prepared flat publication. Existing M2 risk/OMS and M3a recovery reused. M3a/M3b consolidated native checks pending; independent process watchdog, actual clock/OS qualification and authorized market-data UAT not established. No provider or broker route, no rearm. Formal 8/15; real-money HOLD.

### M3c candidate — standalone pinned local-market launch and operator CLI

See [37](37-local-paper-engine.md) and [17](17-operations.md). New `python -m grog.v2.market_cli` preflight/start/status/halt/contain/recover command set, create-only input/release pins, explicit LOCAL_TEST arm, two bounded generated scenarios, cooperative signal closeout, original recovery APIs and focused tests. No legacy CLI replacement, live feed, service installation or auto-restart. M3a–M3c native focused gate and actual OS pacing smoke pending. Formal acceptance 8/15; real-money HOLD.

### M3 verified; M4a candidate — read-only source sample assessment

Owner-local `1e79f16`: Ruff PASS, **88/88 PASS** in 76.37s and both OS-paced local launch scenarios matched expected terminal/containment behavior. Evidence `~/data_drive/test-evidence/grog/m3.P6peTJjt` retained; see [37](37-local-paper-engine.md). M1–M3 bounded engineering verified. M4a adds read-only original quote/evidence review with pinned source/grid/quality constraints; no external admission. Native M4a tests and actual authorized sample remain outstanding. No source permission inferred from public data availability. Formal 8/15, real-money HOLD.

### M4b1 candidate — raw-first source capture

See [37](37-local-paper-engine.md). Added create-only finite capture, actual local UTC/monotonic receipt sampling (injected mode separately identified), original-byte durability before decoding, pinned source/documentation and raw-to-normalized review sealing. No provider acquisition or execution route. M4a/M4b1 focused native checks pending. A real authorized source/sample, verified mapping and actual operational paper clock/custody qualification remain outstanding. Formal 8/15; real-money HOLD.

### M4a–M4b1 verified; M4b2 source screening — 2027-01-02

Owner-local `6d3eb7c14a9103bd7b1158a45efd6bae48843337`: **27/27 focused pytest PASS in 0.25s**, Ruff PASS, clean main after the sample-directory fixture correction. GitHub main independently matched; no push workflow run returned for this SHA. Local logs/stashes not independently accessed in this review. See [37](37-local-paper-engine.md) for the dated source screening and exact limitations. Biquote is a no-signup indicative XAUUSD reference candidate, not a qualified execution feed (no native sequence/depth, lossy sampling, conditional upstream rights). No suitable authorized execution feed was established; no provider adapter, external admission, operational market clock or actual market UAT enabled. No new source/tests or runtime permissions changed. M4a–M4b1 focused engineering verified; M4b2–M4 UAT remain blocked on the source and independent evidence gates. Formal acceptance remains 8/15, V0 open, B3a partial, G01 draft and real-money HOLD. Preserve all existing history, evidence and five local stashes.

### I1 indicative model candidate — 2027-01-02

See [37](37-local-paper-engine.md) and [V2-23](11-decisions.md). Additive biquote REST reference decoder, raw-first capture wrapper and read-only separately pinned hypothetical-liquidity projection; no network, admission or OMS changes. Focused schema/negative-path tests authored, native execution pending. Original source facts remain unknown and unchanged; no actual source acquisition or market UAT claim. M4a–M4b1 27/27 owner-local evidence remains unchanged. Formal 8/15 and real-money HOLD.

### I2a indicative replay candidate — 2027-01-02

Add original-model-bound journal and create-only finite replay through existing simulated risk/OMS/independent ledger reconciliation. Separate MODELED/INDICATIVE_MODEL classification; no qualified-external or LOCAL_TEST retagging. Tests authored for fixture stop, idle, unresolved EOF, exact original source and recovery. Native execution pending. See [37](37-local-paper-engine.md); continuous multi-segment warm-up/custody, operational clock, source rights/sample, and actual market UAT remain outstanding. Formal 8/15; funded HOLD.

### I2b segmented indicative warmup candidate — 2027-01-02

Separate sealed multi-segment reference history from bounded active modeled receipts. Original ordered capture, evidence, session coverage and clock consistency checks; causal feature rebuild with history offset bound into replay identity; existing risk/OMS/ledger retained. Fixture tests authored for split 100-bar warmup, stop/reconciliation and adversarial segment boundaries. See [37](37-local-paper-engine.md). Consolidated native I1–I2b validation required before extending the operational path. Formal 8/15; funded HOLD.

### I1–I2b native verification; I3a probe candidate — 2027-01-02

Owner-local `53b4dc81fd9a27c5a734ce3da7ce2a52eca34a60`: Ruff PASS; **243/243 focused pytest PASS in 83.38s**, clean origin/main tracking, five stashes preserved. Evidence `~/data_drive/test-evidence/grog/indicative.iKTHd1`. GitHub baseline matched; local evidence not independently retrieved. I1–I2b bounded native regression verified. I3a adds a separately rights-acknowledged, bounded HTTPS XAUUSD reference probe, raw-first request/response custody and independent timing/linkage inspection. No actual network probe, source rights verdict or execution permission. Fixture regression authored, pending execution. See [37](37-local-paper-engine.md). Streaming, continuous financial supervision and actual market UAT remain open. Formal 8/15, real-money HOLD.

### I3b1 SignalR reference-stream transcript candidate — 2027-01-02

Add bounded raw-first XAUUSD stream capture, fixed read-only SignalR subscription, independent quote-silence/clock checks, ordered sealed segments and read-only diagnostics. Maintained optional websockets 16.0 client isolated from existing root dependencies. No actual connection or source rights verdict; direct endpoint/schema qualification, native I3a/I3b1 regression, independent process supervision, stream-to-model projection, continuous cross-session custody and market-driven execution UAT remain open. See [37](37-local-paper-engine.md). I1–I2b owner-local 243/243 PASS retained. No execution permissions or funded-state changes. Formal 8/15, real-money HOLD.

### I3a–I3b1 verified; I3b2 bridge candidate — 2027-01-02

Owner-local `7d0b53e76e813cf834604c808e12a603059a6cad`: Ruff PASS, **33/33 acquisition pytest PASS in 0.85s**, clean main, five stashes preserved; evidence `~/data_drive/test-evidence/grog/acquisition.U1GSJ6`. Original local files not independently retrieved. I3b2 adds strict sealed transcript projection to the existing offline indicative replay/history, first-received snapshot per source second; all original updates are quality-checked and retained. Actual stream freshness fields remain unconfirmed; missing fields veto. Sampled modeled results cannot qualify full-tick execution or G01. Native bridge regression, original data rights/schema, continuous operational supervision, full warmup and actual market UAT outstanding. See [37](37-local-paper-engine.md). Formal 8/15; funded HOLD.

### I3c1 cumulative indicative replay candidate — 2027-01-02

Bind explicit same-session maximum cycles into the indicative preflight/arm; reuse existing cumulative controller, risk and archive/ledger verification. Add pre-entry and active operator veto with checked closeout, no rearm or invented fill. Preserve original sealed model and default single-cycle path. Fixture tests authored for two-cycle carried accounting, bound pin, stop and EOF; I3b2/I3c1 native regression pending. No independent process or live acquisition-to-execution supervision, source rights/sample qualification, cross-session continuity or actual market UAT established. See [37](37-local-paper-engine.md). Formal 8/15, real-money HOLD.

### I3b2–I3c1 verified; I3c2 acquisition watchdog candidate — 2027-01-02

Owner-local `d25fbe7796e110461468db2b3eecd822876e3201`: Ruff PASS, **133/133 focused pytest PASS in 77.25s**, clean main, five stashes preserved; evidence `~/data_drive/test-evidence/grog/cumulative.wJSPdi`. GitHub baseline matched; original logs not separately retrieved. I3c2 adds one rights-acknowledged acquisition child with independent monotonic deadline, original plan snapshot, create-only launch/outcome evidence and parent transcript reinspection; native regression pending. No live financial supervision or source acquisition. Source rights and actual stream freshness schema remain unresolved; prioritize bounded actual qualification over more speculative integration. Cross-session continuity and actual market UAT outstanding. See [37](37-local-paper-engine.md). Formal 8/15, funded HOLD.

### I3c2 native verified — 2027-01-02

Owner-local `2ffff68cc996a0c58c58e0abd5340d4b5b94bdb9`: Ruff PASS, **28/28 acquisition tests PASS in 2.17s**, clean main, five stashes preserved; evidence `~/data_drive/test-evidence/grog/i3c2.AB8Efk24` (owner terminal report; original logs not independently retrieved). See [37](37-local-paper-engine.md). Bounded supervisor fixture verification complete; actual source rights, upstream identity and freshness-schema qualification remain the next gate. No additional runtime implementation or external access authorized by this result. Formal 8/15; funded HOLD.

### I4a source comparison and evidence gate — 2027-01-02

[37](37-local-paper-engine.md) records fresh primary-document screening of Biquote, FXCM data-only services, Dukascopy historical exports, Twelve Data and ForexFeed. Biquote remains the first conditional indicative reference candidate; FXCM is the next data-only inquiry, not a qualified fallback. Twelve Data has conflicting streaming bid/ask documentation; Dukascopy automated retention rights unresolved. No provider qualified, no new adapter, no account or subscription, no contact or quote acquisition. I4b requires original rights/identity/calendar/clock/schema evidence; I4c bounded supervised sample and strict model review; I4d warmup and operational paper UAT only after source-specific gates. Preserve I3c2 28/28 native evidence, existing market/risk admission and all external/funded restrictions. Formal 8/15; real-money HOLD.

### I4b1 supervised acquisition evidence inspection — candidate (2027-01-02)

[37](37-local-paper-engine.md) records the additive read-only complete-attempt inspector and tamper-refusal fixtures. Native targeted verification pending. Original I3c2 28/28 evidence remains valid at its original revision. Provider correspondence on hold; no quote acquisition, external orders, credentials or source admission. Rights/schema remain unresolved. Formal 8/15; real-money HOLD.

### I4b1 native verified — 2027-01-02

Owner-local `7267b066e91518f7ed7bf2a971299c3d10c134ad`: Ruff PASS, **34/34 focused acquisition and inspection tests PASS in 1.85s**, clean main. Evidence `~/data_drive/test-evidence/grog/i4b1.9gzbSyku` (owner terminal report; original logs not independently retrieved). See [37](37-local-paper-engine.md). Bounded acquisition evidence reinspection verified. No further synthetic repetition or speculative adapters needed for this milestone. I4b source evidence remains the dependency for I4c actual capture and I4d operational UAT. Provider correspondence on hold. Formal 8/15; V0 open; G01 draft; funded HOLD.

### I4h1 historical reference archive diagnostics — isolated verification (2027-01-02)

[37](37-local-paper-engine.md) records the owner-supplied December 2018 HistData XAUUSD archive: independently inspected 1,587,393 valid ordered bid/ask rows, zero volume throughout, 147 inter-row gaps greater than 60 s including closures; archive/CSV/status-report hashes retained. Separate pinned, bounded, read-only historical inspector and fixtures added; isolated Python 3.13.5 archive pass in 12.99s and 10/10 pytest PASS in 0.14s, with exact source/test blob match on GitHub. Native repository lint/regression pending. No raw data committed, no actual historical strategy performance claim, no fabricated source clocks/depth, no live admission, no contacts or external orders. December 2018 reserved for diagnostics, excluded from G01 evaluation/holdout. Historical reference replay design and live source evidence remain open. Formal 8/15; V0 open; G01 draft; funded HOLD.

### I4h2 descriptive historical H1 coverage — isolated verified (2027-01-02)

[37](37-local-paper-engine.md) records bounded optional UTC-hour bid/ask aggregation with later-event finalization, explicit per-hour gap threshold and ordered diagnostic digest. December 2018 original archive: 459 occupied hours, 387 pass at 60 s, 71 fail, one unfinalized, 236 empty hours; longest adjacent passing run 22. Independent Pandas results agree. This does not identify sessions or prove continuity; the 100-bar warmup can span verified scheduled sessions. Isolated 18/18 pytest PASS in 0.10s, exact source/test Git blobs verified; native Ruff/pytest pending. No raw data committed or strategy/financial authority changed. Source calendar/rights and separate historical-model assumptions remain required before replay. Formal 8/15; V0 open, G01 draft, funded HOLD.
