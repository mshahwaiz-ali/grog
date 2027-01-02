# 36 · GROG V2 gate register and results sheet

Use with [35 Chat Mode handoff](35-chat-mode-handoff.md). Initial snapshot 2 January 2027, reviewed main c98d4b9. Append dated updates with source references. Keep sensitive records outside Git. [24](24-implementation-checkpoint.md) remains the acceptance checkpoint.

## Current decision

| Item | Evidence now | Next action |
|---|---|---|
| Accepted scope | 8/15 through B2d | Preserve owner count until a dated owner decision |
| Local synthetic paper P1–P5 | Verified bounded engineering; 193 native checks on `cb031b1` | Continue [M1–M4](37-local-paper-engine.md) separately; no live-price service, qualification or external authority claimed |
| R3-C | Bounded engineering PASS, historical provenance conditional per [34](34-independent-r3c.md) | Attach original R0/R2/O1 transcripts by verified digest if recovered. Do not rerun to manufacture originals. |
| B3a | Mechanics passed, freeze absent | Resolve inputs and capacity, submit freeze for review |
| V0 | Open | Complete the register below |
| G01 | Draft, 672 required, 72 allowed | Hold. No approved increase, reduction or sharding |
| B3b–B7 | Blocked | No historical score, seal release, feed, demo or funded authorization inferred |

## V0 evidence request in one batch

First use existing permitted documents. The source column identifies who could substantiate a row. It grants no contact authority. Use [20](20-market-decision.md) for the unsent draft and [16](16-execution-and-venues.md) for the authorization boundary.

| ID | Evidence and source | Check before relying on it | Status |
|---|---|---|---|
| V1 | Owner scope and applicable official rules | Residency, account type, exact venue, current eligibility and licence | UNKNOWN |
| V2 | Exchange and verified broker written terms | Exact product, account and isolated automated demo applicability, restrictions and expiry | UNKNOWN |
| V3 | Exchange contract and broker platform mapping | Dated series, multiplier, quoted units, minimum ticket/step, tick, expiry, hours, limits, permitted sides | UNKNOWN |
| V4 | Broker fee schedule, margin rules and redacted worked statement | Minimum fees, taxes, conversion, rounding, settlement, collateral, liquidation and cash reconciliation | UNKNOWN |
| V5 | Broker interface and protection specification | Unique IDs, partials, stop survival, disconnect, cancellation, history, recovery and emergency support | UNKNOWN |
| V6 | Data provider licence and sample rights | Permission to store, replay and retain quote depth, sequence, event and receipt times | UNKNOWN |
| V7 | Authorized sample and calendar provenance | Normal, volatile and expiry sessions, gaps, crossed quotes, spread and depth tails, publication times and history coverage | UNKNOWN |
| V8 | Independent worksheet and owner-approved study assumptions | Smallest legal quantity fits all limits, engine supports the documented economics, statement reconciles | BLOCKED by missing terms |

Append one line per source or decision. Record issuer, verified channel, effective and expiry dates, product, environment, scope, redacted evidence alias, SHA-256, reviewer, outcome and recheck trigger. Public examples cannot establish account-specific rights. Changed terms reopen affected rows.

### Minimum-ticket worksheet

1. Record currency and unit for each field. Enter quantity, step, multiplier, tick size, executable entry/exit, signed direction, dated settlement and FX rules. Keep unknown fields unknown.
2. Recompute one tick and one complete trade at the smallest valid ticket. Apply conversion and rounding at the documented stage. Separate realized P&L, variation already settled, fees, taxes and external cash flows. Compare each posting and closing cash to the independent statement. Explain every residual.
3. Compute adverse entry to legal stop plus gap, costs and conservative FX. Check [07](07-risk-and-monitoring.md) including 0.25% stressed entry, 0.50% aggregate, one entry or position, daily 1%, weekly 2%, persistent peak drawdown 5%, margin 20% plus buffer and all remaining constraints. Landing on a loss floor blocks. Never round up an unaffordable size.
4. Report minimum quantity, largest supported feasible quantity or unknown, binding constraint, evidence IDs and PASS / FAIL / INSUFFICIENT. A zero feasible quantity rejects this pairing. Unsupported rules keep the gate blocked.

### Capacity decision for the owner

Default **HOLD**. Record measured workload, projected attempts and overhead, peak memory, disk and inode margins, failure/recovery evidence, exact proposed scope and reviewer. Options are to stay blocked, separately authorize investigation of increased capacity, or define a different preregistered study. Approval to investigate does not change the cap. No current option authorizes a run.

## How to read a future study result

Start with the evidence class, period, currency, strategy version, first unmet gate and safety status. If these are missing, request the underlying report. Do not use the synthetic numbers in 35 as a performance baseline.

| Report separately by phase, fold and scenario | Required fields |
|---|---|
| Coverage | Planned, registered, completed, idle, failed, unresolved, blocked, missing, retries and exclusions with reasons. Distinguish attempts from unique cells. |
| Activity | Eligible sessions and bars, signals, veto reasons, submissions, unfilled, partials, completed trips and open positions |
| Money | Opening cash, realized gross, fees, FX, funding, settlement, closing cash, change in unrealized value and marked equity. Count each posting once. |
| Performance | Net per completed trip, 95% interval, net profit factor, paired daily differences, turnover, drawdown depth/duration, worst day/week and stress overshoots |
| Integrity | Code, config, data, calendar and lock hashes, registry and receipt tips, independent reconciliation, incidents and seal log |

Net per trip = attributable net divided by completed trips. With zero trips report undefined. Example in synthetic units: 60 wins of 1 and 40 losses of 1.25 give gross +10. Costs of 0.12 per trip make net −2 and expectancy −0.02. The win rate alone cannot pass the gate.

### G01 scorecard to fill only from authorized reports

All rows currently **UNEVALUATED**. Use [08](08-validation.md) and [21](21-first-study.md) in full. For each row append observed value, source, reviewer and verdict. Do not substitute a lower threshold after seeing outcomes.

- [ ] Original manifests, causal execution, complete attempts, no leakage, no unresolved safety breach. Explain exclusions and preserve uncertain outcomes.
- [ ] Forward evidence across multiple folds, at least 12 months and 200 completed trips. Include idle sessions. Preserve the eight planned quarters.
- [ ] Positive net expectancy, dependence-aware 95% lower bound above zero and net profit factor above 1. Resample contiguous session blocks within folds, 10,000 draws, seed 4201, lengths 5, 10 and 20. Pair common session selections. Undefined or unstable signs block acceptance.
- [ ] Base and controls reported on matched dates. Positive aggregate after dropping each quarter and positive development base net for at least three of four immediate neighbours. Defer if a simpler control dominates on net and drawdown.
- [ ] Positive adverse net at 1.5× spread with empirical tails. At 2× severe stress verify risk compliance under independent and combined faults. Record excess loss. No double-counted spread or slippage.
- [ ] All nine insufficient criteria from 34 explicitly tracked. Separate same-study S1 comparison, causal fees, combined faults and missed opportunity from venue calibration, minimum-ticket feasibility, operational review, protocol freeze and sealed evidence. A separate fixture cannot clear a row. The sealed row stays pending through forward review.
- [ ] Only following authorized release, independently score the sealed 12 months and 200 trips with the same gates and four reporting quarters. Never pool samples. Log access, controls and all outcomes.

**Decision rule.** Record REJECT for a demonstrated disqualifying failure. Record INSUFFICIENT for missing or inconclusive evidence and identify the missing item. Keep both visible if both occur. Only a complete qualifying result can be ELIGIBLE FOR SHADOW REVIEW. Eligibility confers no operational authority.

## End every chat with this update

```text
Date / card / inspected revision / local changes / remote verification:
Evidence class and scope actually inspected:
Expected result → observed result, units and period:
Commands, exit statuses, passes / failures / skips, evidence paths and hashes:
Cash / fees / marked equity / drawdown / attempts / unresolved exposure:
First failed or missing requirement and its impact:
Recommendation / independent reviewer / actual owner decision and date:
Accepted count before → after, with supporting decision:
Preserved state, incident handling or rollback if applicable:
Next eligible action / who owns it / exact evidence or approval needed:
Still prohibited:
```

Use “not applicable” for irrelevant fields and “unverified” for missing evidence. For an owner-facing summary lead with “Kya complete hua?”, “Result kya tha?”, “Kya blocked hai?” and “Ab agla step kya hai?”.
