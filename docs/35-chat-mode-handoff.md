# 35 · GROG V2 Chat Mode handoff

2 January 2027 · Start here for each new chat. The [checkpoint](24-implementation-checkpoint.md) controls status. Use the [working register](36-gates-and-results.md) to see what is missing and [independent review](34-independent-r3c.md) to audit the last decision.

**Current demo-first work (2027-01-02):** P1–P5 bounded synthetic engineering verified, 193/193 native checks on `cb031b1`. Follow [37](37-local-paper-engine.md) for M1–M4. Actual market-data-driven local paper service remains open. Do not rerun P1–P5 only to refresh old evidence. Formal V0 and G01 feasibility remain separate pending gates; no external feed/order authority follows.

## Current continuation prompt

```text
Continue GROG V2 in mshahwaiz-ali/grog, local ~/data_drive/grog.
Read AGENTS.md and docs/00, 24, 37, 19, 03, 09, 17 and 36. Verify latest GitHub main.
P1-P5 bounded synthetic UAT verified (cb031b1, 193 PASS); do not duplicate these tests without a regression reason.
Continue M1 from docs/37: inspect existing domain, normalization, ingestion, cursor and clock primitives, then implement the smallest separate provider-independent observation ingress with local test data. No external feed connection, account, order adapter, credentials, holdout or real money. Do not retag reference/external quotes as SYNTHETIC or invent depth/fees. Reuse existing risk/OMS/accounting boundaries in later stages. Develop directly on GitHub main within owner-authorized offline scope; verify and publish only scoped changes without force pushes. Use focused local verification at coherent milestones; preserve all five stashes and prior evidence.
Milo leads implementation and internal verification. Distinguish native test evidence from independent acceptance; keep 8/15 formal, V0, G01 and B4-B7 gates unchanged. Explain Kya complete hua? Result kya tha? Kya blocked hai? Ab agla step kya hai? in simple Roman Urdu. No signup or external activity without separate authority.
```

## Historical formal-gate planning prompt (retained)

Use the following narrower read-only assignment only when working on V0/G01 evidence, not as the active offline paper implementation prompt.

## Paste into a new Chat Mode session for formal-gate review

```text
Continue GROG V2 in mshahwaiz-ali/grog, local ~/data_drive/grog. Act as coordinator and independent evidence reviewer. First tell me what files, branch and evidence you can actually see. Read AGENTS.md, docs/00, 24, 35, 36 and 34. Follow docs/22 card boundaries and the linked specialist docs. Use the latest dated verified checkpoint over old prompts. Preserve dirty files, untracked docs, all ordered stashes and earlier failed runs.

Start with the first unmet gate. At handoff it is V0 evidence review alongside G01 feasibility planning. Review existing material first. Complete every unblocked documentation and analysis step in scope. For missing information give one consolidated list of exact documents or decisions needed, who supplies them, and why. Draft only. If you lack local access, say what is unverified and give me one copyable local inspection block or a scoped Milo brief. Never claim a command ran without its output.

Show results in simple Roman Urdu with exact technical names and numbers. Separate engineering checks, synthetic P&L, historical out-of-sample results, shadow observations and demo fills. Give the first failed or missing criterion, evidence paths, risk state and next eligible action. Use the result and handoff templates in docs/36. Propose exact doc updates when read-only. Never count your recommendation as owner approval.

This is a planning and evidence-review handoff. No runtime edits, repeat regression, external contact, purchase, credentials, account or feed connection, holdout read, order, sharding, capacity change, tuning, commit or push. Later steps require their own authority. Stop dependent work at a real gate and continue independent work within scope.
```

**If the chat sees GitHub only**, unpublished local docs and evidence may be absent. Supply this guide, 36, 34 and the latest checkpoint excerpt as text or files. Share only redacted summaries. For a text-only chat start from the snapshot below and label it historical until checked locally.

## Establish the starting point

1. Compare the live tree with the last reviewed main c98d4b9bab56dcf8ff586ed10b231d4052d2ba6c. Local edits are expected. Record differences before deciding whether evidence still applies. A cached remote ref does not establish current GitHub state.
2. Check [22](22-chat-build.md), [10](10-roadmap.md), [19](19-module-disposition.md) and the current gate. The eight accepted cards are D0, B0, T0, B1a, B1b and B2a–B2d. V0 and B3a–B7 remain open. R3-C is an engineering review inside B3a. **8/15 measures accepted cards**, with no estimate of remaining calendar time or trading readiness.
3. Follow the sequence below. For each gate, record inputs, action, expected vs actual outcome and independent decision in [36](36-gates-and-results.md). Preserve old rows. Update 24 with the latest dated status when authorized. Link B3a evidence in [31](31-b3a.md). An unavailable original remains an exception.

🟢 Read-only local checkout check

```bash
(
  set -e
  cd "$HOME/data_drive/grog"
  git status --short --branch
  git show -s --format='%H %T %s' HEAD
  git rev-parse origin/main
  git stash list --format='%H' | sha256sum
  git stash list --format='%H' | wc -l
  sha256sum uv.lock
)
```

Expected at review: five stashes, ordered digest 0b1bf25f5cf4a1e8afbefd4c63718fe9183e75f92d67844ff2197be3c3c5ce22. Investigate drift without resetting, popping or overwriting anything.

## Read the current results

Use the retained files. No app launch, broker login, new simulation or pytest run is needed.

🟢 Read-only local results check. Stop on a missing path or failed checksum. The native log is a saved review, not a fresh store verification.

```bash
(
  set -eu
  cd "$HOME/data_drive"
  E=test-evidence/grog
  R="$E/r3c.A2aTZvdB"
  (cd "$R" && sha256sum -c SHA256SUMS)
  for f in grog-r3.CyGesC6s/results.log \
    "$E/r3a.SN0O8hKa/pytest.log" "$E/r3b.bDkoqLC8/pytest.log" \
    "$E/r3b-fix.lh8VRSa2/pytest.log" "$E/b3a-opening.sIu26Xwt/pytest.log" \
    "$E/b3a-economic-fix.0Emqtb7E/pytest.log" "$R/results" "$R/retry.results"
  do
    printf '%s  ' "$f"
    tail -n 1 "$f"
  done
  grep -E '^(matrix |cell |freeze |done$)' "$R/native.log"
)
```

| What appears | How to read it |
|---|---|
| 2,055 passed and 19 skipped | Original c913ae8 regression. Optional desktop imports skipped. Later focused counts are separate. |
| 26 pass, 1 fail then 1 pass, 31 pass, 34 pass | R3-A, initial and corrected R3-B, BASE and economic tests. Match revisions and digests to 31. A duplicate BASE run adds no coverage. |
| 7 pass and 2 fail, then 2 pass | Independent review. Missing source path corrected for two CLI subprocesses. Nine distinct cases passed across invocations. |
| matrix | 72 attempts = 54 economic replays + 6 no-signal + 12 failed. Six adverse and six severe rejections. Never insert zero returns for failures. |
| First six cell lines | The separate filled-pair fixture. Fractions are exact closing cash and cumulative fees. H1 5000683/50 = 100,013.66, S1 2499842/25 = 99,993.68. Each started at 100,000. Net +13.66 and −6.32 already include fees 24 and 16. Do not subtract fees twice or choose a winner. |
| Later cells and freeze | Separate recovery fixtures can show FAILED by design. R3-B retained UNKNOWN with 924 native units reserved and no suffix execution. Containment passed while exposure remained unresolved. Both freeze records say blocked. |

The result block checks the review bundle. For original log authenticity compare SHA-256 against 31. For original SQLite and receipt reconciliation see 34. Keep R0/R2/O1 transcript gaps visible. If a path is absent, report unavailable and preserve the prior evidence level. No qualified historical, shadow, demo or funded return is available here.

## Follow the gates in order

### 1 · V0 and feasibility planning can proceed together

- **V0.** Fill the rows in 36 using [20](20-market-decision.md) and [16](16-execution-and-venues.md). Begin with one dated product and exact account scope. Use the existing unsent enquiry. Do not send it. Check the effective dates and distinguish data rights, demo automation and funded authority. Record unknowns explicitly.
- **Economics.** Reconcile one permitted statement independently through tick value, contract multiplier, platform quantity, settlement, FX timing, rounding, fees and closing cash. Check the minimum quantity against [07](07-risk-and-monitoring.md). Confirm the engine represents the actual currencies end to end. If unsupported, document the precise mismatch for a separately authorized repair. Reject an infeasible pairing.
- **Capacity.** Produce a decision memo with 8 folds × 2 phases × 3 scenarios × 14 roles = 672, including the aligned H1 companion. One fold needs 84. Current global ceiling 72. Keep blocked. Estimate actual attempts including shocks/retries, CPU time, RAM, disk, inodes and archive bounds. Specify proof of uninterrupted equivalence, deterministic recovery, one registry, carried risk and isolation before proposing any increase. The regression duration cannot price this study. No sharding. A smaller study requires its own preregistration and cannot qualify G01.

### 2 · B3a closes only with an approved feasible freeze

Use [21](21-first-study.md) and [33](33-b3a-implementation-plan.md). Keep the causal strategy, no-send, seal-refusal and registry evidence in 34. Pin code, tree, lock, installed environment, config, licensed input manifests, cleaning, UTC windows, series switches, point-in-time calendar, costs, risk, simulation, reporting, seeds and reviewer. Declare every control, failed attempt policy, predecessor and exclusion before scoring. Only S2(20,2) is confirmatory. Resolve capacity first. Submit the immutable freeze and acceptance evidence for independent review and owner decision. Never mark the synthetic draft frozen.

### 3 · B3b historical evaluation and separate seal decision

Only after the preceding gates, V0-quality data/economics and distinct historical authorization. No ready-to-run qualifying command is asserted here. Have Milo verify the actual entry point and report schema against the approved revision before execution.

1. Verify manifests and licensed coverage. Use G01's proposed 48 months, rolling 12 months train then three forward, eight nonoverlapping forward quarters in months 13–36. Keep months 37–48 sealed. Freeze purge, embargo, warm-up and roll treatment first.
2. Fit costs only on past observations. Carry each forward account from its actual predecessor, including idle sessions, peaks, halts and losses. Never fund it from training. Reconcile the roster, every terminal receipt and all failed attempts before inference.
3. Complete the scorecard in 36. If a gate fails, record rejection. If evidence is missing, record insufficiency. Both stop promotion. Never seek a replacement winner.
4. Only after forward success and separate independent release, evaluate the sealed year once for the frozen primary and predetermined controls. Retain a signed access log. Apply the same sample and performance gates independently. No pooling, tuning or resealing used data.

### 4 · B4 through B7 are separate decisions

| Gate | Work after specific approval | Exit evidence or stop |
|---|---|---|
| B4 shadow | Eligible study, operator controls, approved read-only feed. Capture and replay decisions with no send route. | Explain gaps, drift, virtual fills, latency and recovery against frozen tolerances. Unexplained deviations block. |
| B5 isolated demo | Require written Exchange and broker scope for that account, B4, explicit owner authorization and verified demo arming. | Prove identity refusal, minimum-size lifecycle, protection, cancel, close, crash matrix in 22 and exact statement match. Unknown outcomes stop exposure. |
| B6 autonomous demo | Separate approval, frozen strategy, adapter and policy. | At least 60 actual trading days AND 100 reconciled completed trips, all [08](08-validation.md) gates, cost tolerances, incident drills, restore and independent review. No forced trades. Requalify changes. |
| B7 decision only | Assemble current eligibility, funded-specific risk policy, evidence hashes, independent verdict and owner decision. | Record defer, reject or separately approved release decision. No automatic activation. |

At any stage, follow [17](17-operations.md) for incidents. Stop new exposure, preserve protection and originals, reconcile authoritative state, never resend on timeout. An honest rejection can finish a study. It does not unlock the next stage.

## Hand work to Milo

```text
Current assignment: V0 evidence gap register and G01 feasibility memo only.
Read AGENTS.md and docs/35, 36, 24, 34, 20, 21 and 33. Compare the live checkout with the reviewed baseline. Reuse existing evidence. Fill only supported rows and label every unknown. Give one minimum-ticket reconciliation if authoritative inputs exist, otherwise show the missing fields. Explain the 672/72 shortfall, resource evidence and decision options. Return the docs/36 handoff. No implementation, repeated suite, execution, external access, capacity change, publication or approval by inference.
```

For later authorized engineering, replace the assignment with exactly one eligible card and its approved scope. Reuse the locked environment and fresh dedicated directories under ~/data_drive/temporary/grog and ~/data_drive/test-evidence/grog. Never reuse pytest base directories. Set PYTHONPATH to the checkout's src for isolated CLI tests. Record targeted tests and touched-file checks. Reserve full regression for justified milestone verification. Keep private records outside Git.
