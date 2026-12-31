# Independent account risk, sizing and protection

Capital preservation is a design constraint, not a guarantee. Gap, liquidity, operational and liquidation risks can exceed stops and intended limits.

## Inputs and calculations

Use broker-authoritative equity, balance, available margin, currency, open orders/positions and instrument contract metadata with freshness and reconciliation checks. Equity includes unrealized mark-to-close P&L and actual fees; use closeable bid/ask, not mid, and documented settlement/FX. Keep distinct realized, unrealized, reserved and stressed risk. When data or currency conversion is unavailable, block new exposure.

For a proposed order, calculate conservative adverse entry price including allowed slippage; compute loss at protective stop with adverse gap/slippage stress, round-trip fees/taxes and conservative FX using contract multiplier or documented venue profit calculation. If cash risk per quantity unit L is positive and valid, quantity candidate is floor-to-venue-step(B/L), where B is the minimum of per-trade equity budget, remaining aggregate open/pending stressed risk budget and remaining daily/weekly/hard drawdown allowance. Then cap by notional, margin, free cash buffer, available liquidity, max order quantity, and venue limits. Recompute all constraints at the final rounded price and size. Reject below minimum size rather than rounding up. Record monetary units and assumptions. Risk budget is reserved atomically with the persisted order intent and released/recomputed only on definitive order/position events; pending orders and partial fills count. Do not assume stop-loss equals exact loss or hedge offsets eliminate risk.

## Proposed initial demo ceilings (engineering hypotheses)

These are conservative defaults for research and demo engineering, not suitability advice or approved real-account limits. Require explicit versioned policy and actual contract/size feasibility before arming. Changes are preregistered; no relaxing on losses or after holdout review.

| Limit | Initial ceiling |
|---|---|
| Stressed planned risk per new position | 0.25% of reconciled equity |
| Aggregate stressed open plus pending risk | 0.50% of equity |
| Concurrent exposure | One position or entry pending; protective/exit orders excluded from entry count but monitored |
| Daily equity loss from cash-flow-adjusted session start | 1% |
| Weekly equity loss from cash-flow-adjusted week start | 2% |
| Hard peak-to-current equity drawdown | 5%, persistent halt |
| Margin utilization | At most 20% of equity, plus documented broker buffer |
| Gross notional / equity | At most 1x initially; if minimum contract cannot fit, no trade |

Use venue-defined session and week boundaries, explicit timezone/calendar, high-water equity adjusted for external cash flows, conservative actual fill stress. Missing equity baseline/mark/time halts new risk. Breach stops new exposure, cancels confirmed entry orders and initiates the verified risk-reduction procedure for owned exposure; a stop cannot guarantee the numerical ceiling. Daily/weekly reset only after correct reconciliation and applicable boundary; hard drawdown remains latched until independent review and explicit rearm (no automatic reset).

## Position management

Initial protection must be verified on actual filled quantity, preferably native server-held stop or native bracket if supported and tested. If atomic bracket unavailable, measure the post-fill protection gap; demo approval requires a bounded procedure and verified flatten path, otherwise do not enter. Monitor protective order IDs, quantity, status, venue distance/price constraints and modification acknowledgement. Never widen a stop merely to postpone loss. A pending replace is not confirmed new protection. Recompute after slippage/partial fills; if limits exceeded, reduce or exit confirmed position safely. Never use an unverified opposite order as a universal flatten operation; respect netting/hedging mode and broker semantics.

No martingale, grid loss recovery, loss-triggered risk escalation, averaging into losers or hidden unbounded stops. Volatility scaling may reduce risk; it cannot exceed ceilings. No planned overnight/expiry carry initially. Margin calls and disconnects are incident states.

## Circuit breakers

Persistent halt on unknown order/account state, external activity in dedicated account, stale/invalid execution data, sequence/clock fault, abnormal spread/liquidity, rejected/missing protection, repeated broker faults, risk breach, storage failure or lease loss. Halt new risk is distinct from cancelling entry orders and controlled flatten. Preserve broker-held protection. If position or order state is unknown, reconcile before retry or liquidation; do not create opposite exposure. Escalate inability to reduce risk; have an independently tested broker manual emergency route. Risk events and operator actions are append-only with audit reasons. See [execution](16-execution-and-venues.md) and [operations](17-operations.md).

## Epoch opening

Account genesis is an empty ledger whose equity, daily baseline, weekly baseline and peak are the opening cash. A later epoch is not genesis. `authenticate_opening` requires the registry tip, the claimed terminal artifact and the prior risk store. A result dictionary, a different account or currency, an overlapping different contract, a deposit or withdrawal, a stale halt, an altered archive, or an open position is rejected. G01 synthetic epochs assume no external cash flow.

The next gate stores the historical peak. Equity already through 95% of that peak opens halted and cannot reserve. Equality is through the floor: equity at exactly 95% of the retained peak is halted, and the same equality rule applies to the 1% daily floor and the 2% weekly floor. A new reservation whose stressed result lands on a floor is rejected. Observed marks use that predicate. Daily and weekly baselines change only when `baseline_pair` sees a later session on the same contract's risk calendar. A verified no-signal epoch can advance those bases from unchanged cash; no missing session or changed metadata can authorize a reset. New explicitly calendar-bound carries bind their risk anchor to the destination partition's start (`carried-risk-v3`). Legacy records remain readable; an unanchored calendar-bound carry cannot authorize a new checked partition. At the first checked signal, derive the applicable day/week bases from the immutable opening carry and the actual decision clock, using only verified flat cash. Reservation, dispatch and archive replay independently validate that derived pair; original cash, peak, quote evidence and risk limits remain bound. Generic low-level reservation does not become a calendar-replay authority. A new directory, forward fold, or contract does not clear a hard halt or replace the peak with the new cash.

Recovery commits the halt before reconstruction. A validation or rollback failure leaves that halt in place. If the halt itself cannot be stored, the session file is quarantined and the failed write is not treated as persisted. There is no automatic rearm.

## Sizing and loss-budget clarification

At the decision instant use one reconciled current equity snapshot and consistent stressed valuation horizon. Evaluate the proposed final rounded quantity together with all existing positions and working/pending/unknown orders. The stressed post-scenario equity must respect cash-flow-adjusted daily, weekly and peak drawdown floors; do not subtract the same unrealized loss again if it is already included in current marked equity. Pending exposure and reserved risk remain charged until authoritative cancellation, rejection, expiry or fills/reconciliation. Apply actual venue account exposure limits, collateral/margin calculation and the stricter policy ceiling; a fully collateralized account may make the current 20% margin ceiling infeasible. Reject rather than loosen the cap or round quantity up. Account-specific fee floors and price/quantity units must be validated using authoritative statements. No generic XAUUSD lot assumptions. These are proposed constraints, not an assessment of suitable investment size.

The T0 native margin-account veto failure reinforces an independent GROG-owned gate: no exposure-increasing dispatch without an unexpired one-use persisted approval bound to the immutable request, account, mode and reservation. Consume authorization durably before attempting send; crash or timeout thereafter requires reconciliation, not automatic renewal. Verify no unauthorized dispatch across races, mismatched identity, stale state and restart. See [25](25-t0-evaluation.md).
