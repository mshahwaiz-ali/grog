# Independent R3-C and B3a acceptance review · 2 January 2027

**R3-C PASS for bounded offline engineering. Historical provenance CONDITIONAL. B3a CONDITIONAL, partial. Recommend retaining 8/15.** R3-C is a review within B3a. Only the owner can change formal acceptance. No new runtime safety defect was demonstrated in the reviewed paths. The combined incident ended with unresolved exposure and must remain stopped. This review grants no execution or research permissions.

Reviewed clean main, local origin/main and GitHub main at c98d4b9bab56dcf8ff586ed10b231d4052d2ba6c, tree eeb7adc8607d67d00f29c423d792f33278637e9c. Scope follows AGENTS.md, [19 N08](19-module-disposition.md), [22](22-chat-build.md), [32](32-v2-reassessment.md) and [33](33-b3a-implementation-plan.md). Paths below start under ~/data_drive/ unless repository relative. The historical [24](24-implementation-checkpoint.md) and [31 original run index and digest crosswalk](31-b3a.md) remain intact.

## Findings in severity order

1. **High · FAIL for executing G01.** [21](21-first-study.md) requires a frozen study. The retained draft has no declared input metadata and no execution authority. Eight folds × train/forward × three scenarios × (nine S2 + EMA + momentum + flat + S1 + aligned H1) = 672. Even one complete fold needs 84. The 72 ceiling in research.py:28,67–71 and trial_study.py blocks both. Removing the companion still leaves 624 and changes comparison timing. No scientifically equivalent execution within the current ceiling is established.
2. **High · CONDITIONAL for qualification and operations.** V0 evidence and an approved protocol are missing. R3-B demonstrates containment of uncertainty. It does not demonstrate a flat position, physical power-loss durability, actual venue protection or permission to resume. Never retry the order from this state. No evidence supports historical performance, profitability or live readiness.
3. **Medium · CONDITIONAL for historical attribution.** R0/R2/O1 exceptions below limit exact historical claims. The earlier independent run's env names c913ae8, not the 917f98b index revision. Git diff shows only docs/24,31,33 between them. Treat 917f98b as documentation context. Missing transcripts cannot be restored by fresh passes. These exceptions do not contradict the independently verified R3 evidence.
4. **Low · PASS after environment correction.** My initial invocation omitted the documented source path. Both affected CLI subprocesses use Python -S. The import failed before the intended CLI assertions. Retrying with the source path resolved both. Keep that setting in any future isolated invocation. No runtime repair indicated.

## Original evidence decisions

All 19 file digests in 31's owner-local crosswalk matched the files in place, including failed and interrupted attempts. Compare individual runs only. Full SHA, tree, lock and file digests are retained in the review inventory below. Focused commit files matched Git objects. Their Git trees and lock bytes are independently derived, with no separate proof of the installed packages, exact invocation or exit status where wrappers omitted them.

| Requirement | Disposition and basis |
|---|---|
| R3 consolidated | PASS at c913ae8fe590abf48b21dec3091878b478c6778d only. grog-r3.CyGesC6s environment.log matches Git tree d5be42daca2c2541e82f68292632f24dd9b3e899 and uv.lock SHA-256 3f5c3fa3c512ed2776420a3c6abe1fb50d9d7856156c65ec13090a26d2506862. Python 3.11.16, Ruff 0.17.3 PASS. results.log has 2,055 passed, 19 optional PySide6 skips summed from grouped lines, zero failures, 1,778.33 s. time.log exit 0, wall 29m40.48s, max RSS 544,768 KiB. Free disk 146G to 144G and free inodes 13,778,764 to 13,757,025 are filesystem snapshots. Exclude grog-r3.hWb69ALc. |
| Prior independent two checks | PASS for c913ae8. test-evidence/grog/review.krPmTULb/{env,results,time,before,after} read and hashed. Cold CLI and synthetic seal refusal passed in 2.55 s, exit 0. Results SHA-256 727cd16ba2caf449bb7645a8c9d192644371cceb45c824ae5389a72919688b13. |
| R3-A | PASS b0de84b, r3a.SN0O8hKa, 26 passed, Ruff PASS. Six original torn-publication cases checked below. |
| R3-B | PASS 859378a, r3b-fix.lh8VRSa2, 1 passed, 26 deselected. Preserve a06a9c0 r3b.bDkoqLC8, 1 failed at cold comparison. Canonical wire comparison corrected in tests. No separate retained Ruff log in either B directory. |
| BASE integrity | PASS 8a9bd02, b3a-opening.sIu26Xwt and sbO2nTdK each 31 passed, one coverage set. fold_inference._matching_openings checks original quote pin, observation, time, bid/ask, uniqueness and coverage across BASE and scenario paths. Subsequent balances may diverge. |
| Matched economics | PASS f6c01c8, b3a-economic-fix.0Emqtb7E, 34 passed. Preserve 31f846f b3a-economic.liURAqkL Ruff-only failure. missed_opportunity checks identity and linear unrevised reference fees. fee_replay checks eligibility signatures on scoreable folds. No inference from missing coverage or counterfactual cash credit. |
| Revision boundary | PASS for the stated scopes. git diff c913ae8 HEAD -- src shows paired_operator plus the four comparative modules above including scenario_inference. f6c01c8 to review HEAD changed documentation only. No full HEAD regression claimed. |
| Stashes | PASS. Five ordered Git object IDs in before/after, SHA-256 0b1bf25f5cf4a1e8afbefd4c63718fe9183e75f92d67844ff2197be3c3c5ce22. Matches R3, earlier review, O1 U7pfQBvZ, R3-A/B and BASE/economic records checked. No inference about unrecorded R0 exit. |

## Independent native checks

Used immutable read-only SQLite opens, integrity checks, canonical event rehashing and direct file reads. Local consistency and reconstructed pins cannot establish independent custody before this review. These checks cover the following originals, without claiming exhaustive authentication of every disposable fixture.

- **PASS registry and stress** under grog-r3.CyGesC6s/full/test_synthetic_h1_matrix0. Matched 72 BEGIN keys and manifests to inventory, 72 unique FINISH outcomes and all 72 result hashes. Tip b658732d82b44e8ca2a33df569c9be74bb0e3ab565820ea85fe6934a9be8682c. BASE 22 replay + 2 idle. ADVERSE and SEVERE each 16 replay + 2 idle + 6 halted REJECT. Across the 54 economic records, gross less fees equals closing less opening. Each BASE replay net −7.80, both stressed cases −8.20 each. Equal realized stress results add no independent tail evidence. Six no-signal and twelve failed attempts stay distinct. No zero imputation or pooling. The failure reason “replay validation failed” alone cannot establish a specific veto cause.
- **PASS paired accounting** in the same full directory, test_filled_pair_carries_indep0/work against reinspection.json. Recomputed parent and six registry chains, receipt tips, claim and prepared artifact bindings. From archived reports, require flat signed steps per closed cycle, subtract signed steps × ticks / 100 and fees once, compare exact fractions with each proof. From separate 100,000 openings H1 closes at 99,989.60 → 100,024.06 → 100,013.66 (gross 37.66, fees 24). S1 closes at 100,000 → 99,993.68 → 99,993.68 (gross 9.68, fees 16). Final peaks 100,028.06 and 100,003.24, daily/weekly bases 100,000. These are synthetic accounting checks only.
- **PASS recovery** in temporary/grog/r3a.SN0O8hKa/tests/test_torn_checkpoint_publicati[0-5]/operator and both r3b directories under tests/test_combined_operational_reco0/operator. Checked final checkpoint pins against plan, chain and registries, plus retained torn prefix bytes and digest names. paired_operator._reconcile_checkpoint_record requires a matching prefix and syncs the directory before replacement. Corrected B checkpoint 003 SHA-256 8c4001c8eeeacf4f4fe8d99787c387fadcc04f4978c83888ebba3ea6b243eb08. H1 C1 carried 9,998,960 cents against peak/day/week 10,000,000, linked to C0. ACK, ENTRY, REPLACE_REQUEST, REDUCE, REPLACE_REJECTED. One attempt, UNKNOWN, 924 reserved in native units, uncertainty and halt latched, FAILED receipt, no 001-S1, later cells or result. Fresh combined test also checks competing writer refusal, stale halt, storage fault, preservation of original claim and stores, cold report equality and restart refusal. Injected faults have bounded scope.

## Provenance exceptions

- R0 **CONDITIONAL**. None of the three 24 transcript hashes matched regular files under 16 MiB at the inspected grog-* run roots or immediate review/scratch run roots. Preserve the recorded 179 failures and corrected 30 and 2,017 results as historical evidence. SQLite and child-exit causes remain unproven.
- R2 **PASS for draft bytes, CONDITIONAL for runs**. Both grog-r2.uMbFUIvA and grog-r2-final.w7XG0JVf retain tests/test_synthetic_freeze_record_r0/g01-synthetic-freeze.json. File SHA-256 8a0fca7accdd1f71886429a2b29559753459f017b00bbe92550d53db41f78887. Recomputed body digest 0a36fc9f2bb4884489b2530f65f2d0e472cfcf049ccae285e41b0fa640515a5c. 672 unique unregistered cells, blocked, draft, no execution, qualification or release. Initial lastfailed identifies the freeze test. Initial/final/grog-r2b.HYgGuzCu caches contain 3/1/3 node IDs. No standalone result logs established.
- O1 **CONDITIONAL**. grog-o.U7pfQBvZ has matching stash files and 31 cached node IDs. Neither these nor grog-o.CHuBjBxq prove 31 passes and 14 deselections. Keep owner attribution. No deletion inference.

## Contract and next decision

**PASS for B3a mechanics** under 22. strategy.py Rule, decide and manage emit intent decisions for flat, S2, EMA and momentum. s1_replay and s1_order translate frozen S1 readiness into risk inputs. No strategy send authority found. Registry attempts and future-partition refusal verified synthetically. **FAIL for the required freeze**, hence partial B3a. N08 spans B3a and B3b. Historical success and opening a seal are not prerequisites for testing mechanics.

**PASS for conservative classification.** study_criteria.py:177–193 explicitly emits insufficient for nine rows. Other coverage rows can independently be insufficient. Each remains justified.

| Criteria | Missing evidence |
|---|---|
| s1_comparability | Same-study aligned paths or documented exclusions |
| fee_replay | Same-study causal resizing and charges |
| combined_faults | Preregistered severe combinations across that study |
| monetary_opportunity | Matched preregistered counterfactual coverage |
| venue_cost_calibration | Empirical executable costs, depth and latency |
| economic_feasibility | Authoritative minimum ticket, FX, collateral and statement reconciliation |
| operational_safety_review | Study-specific lifecycle and protection qualification beyond this synthetic review |
| frozen_protocol | Approved feasible design, real source, environment, input and calendar pins |
| sealed_sample | Independent one-time release and evidence only after forward success |

**Next eligible milestone is V0 evidence review alongside the owner’s G01 feasibility decision.** [20](20-market-decision.md) and 33 correctly separate evidence, permissions and execution. Milo should record dated rights, instrument and account terms, executable sample quality, protection and fees when supplied. Reconcile a one-unit statement through settlement and FX, then reject an unaffordable minimum ticket. Draft enquiries only. No further operator features or repeat regressions to close missing originals. Attach originals by digest if recovered.

Keep G01 blocked. Only after separate approval consider a capacity proposal covering the whole roster, additional shocks and retries, preflight time, memory, disk, inodes and archive limits, with deterministic equivalence, continuous risk, atomic recovery and complete attempt accounting. No sharding or silent reduction. A smaller hypothesis requires a separately approved preregistration and cannot count as G01. Preserve S2(20,2), controls, common dates, 5/10/20-session blocks within folds, 10,000 draws, seed 4201, risk limits and seal isolation.

**PASS for roadmap definitions, CONDITIONAL for progression.** B3b waits for accepted freeze, V0-quality rights and economics, feasible capacity and separate history authorization. Apply 08/21 forward gates before any independently authorized single seal opening. B4 requires eligible results, approved read-only feed and operational controls. B5 requires separate isolated demo approval, written Exchange and broker scope, verified identity, arming and protection. B6 requires separate approval, both 60 actual trading days and 100 reconciled trips plus 08 and independent review. B7 is a separate funded decision with current eligibility, funded risk policy and explicit release. No gate advanced.

## Fresh checks and reproducibility

Evidence E = ~/data_drive/test-evidence/grog/r3c.A2aTZvdB and scratch T = ~/data_drive/temporary/grog/r3c.A2aTZvdB. Python 3.11.16. Exact arguments in E/time and E/retry.time. Historical command record only. Never reuse existing pytest base directories.

⚠️ State-changing synthetic test commands, already executed with TMPDIR=$T and PYTHONDONTWRITEBYTECODE=1

```bash
.venv/bin/python -m pytest -q -p no:cacheprovider --basetemp="$T/tests" tests/v2/test_paired_operator.py::test_cold_cli_start_and_checked_inspection tests/v2/test_research_input.py::test_segments_drive_decisions_walk_and_reject_holdout tests/v2/test_paired_operator.py::test_torn_checkpoint_publication_reconciles_original_link tests/v2/test_paired_operator.py::test_combined_operational_recovery_preserves_carried_risk
PYTHONPATH="$PWD/src" .venv/bin/python -m pytest -q -p no:cacheprovider --basetemp="$T/retry" tests/v2/test_paired_operator.py::test_cold_cli_start_and_checked_inspection tests/v2/test_paired_operator.py::test_combined_operational_recovery_preserves_carried_risk
```

First 7 passed and 2 import failures, 31.05 s wall, 108,844 KiB max RSS. Retry 2 passed, 50.09 s wall, 107,700 KiB. Nine distinct cases passed across runs. Retained scratch 62 MiB, 353 filesystem entries. No real holdout reads, venue activity or full regression.

🟢 Read-only verification from repository root

```bash
python3 -B "$E/verify.py"
git diff --check
git stash list --format=%H | sha256sum
```

Verifier completed without assertion failures. E/SHA256SUMS binds the review files including native.log SHA-256 0ab1c5121a5ae1880a2e59485f8c61465ead886fb4e6b7efe3ce1fe8cd5960eb. This is a local review inventory, without external notarization.
