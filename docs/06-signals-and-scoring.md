# Strategy intents and decision gates

A signal is not a trade. Replace V1's READY/manual-action coupling for V2 while keeping legacy behavior and tests unchanged until deliberate migration.

## Intent contract

A pure strategy emits immutable proposed entry, exit or protective adjustment intents with strategy/version/parameter hash, instrument, decision event/time, input provenance, side, rationale, validity horizon, expected price reference, initial protection specification and required constraints. Strategy may suggest a risk budget but may not choose final quantity or submit orders. Stable intent identity derived from strategy instance, instrument, decision event and action. Same input replay must produce same intent; repeat delivery cannot duplicate exposure.

State: PROPOSED -> ELIGIBILITY_CHECK -> RISK_APPROVED/REJECTED -> ORDER_INTENT_PERSISTED -> execution lifecycle (see [16](16-execution-and-venues.md)). Other terminal states: EXPIRED, SUPERSEDED, NO_TRADE; UNKNOWN is not equivalent to rejected or expired if send might have occurred. Protective adjustment and risk-reducing exit are separate actions, not new entries. Risk owns limits and quantity, OMS owns order state, broker owns execution facts.

## Gates

Required, independently validated for new exposure: authorized mode and account; fresh reconciled account/orders/positions; venue/instrument allowed and tradable; data provenance/quality/clock/warm-up; actual execution quote, liquidity and spread; known fees, margin, FX and contract rules; strategy version eligible and time valid; calendar/session/expiry; no unresolved order or risk incident; size/exposure/reservation and drawdown limits; valid protective stop capability. Missing gate input fails closed. Do not silently reinterpret V1's nonblocking unknown spread/cost as a V2 permission.

A risk rejection has stable reason codes and audit values. Reevaluate only under explicit strategy rules, new causal event and still-valid intent; no blind re-send. The order subsystem must handle event duplicates and ambiguous responses. Stop/exit intents are prioritized on confirmed exposure; stale market data or halt must not cause abandonment of already verified broker-held stops.

## Scoring

No arbitrary indicator voting/confidence score is an order authorization. Rank candidate research by net out-of-sample results, risk, costs and robustness. Initial runtime decisions are deterministic rules plus binary gates. If a future calibrated statistical model emits probabilities or expected returns, verify calibration, uncertainty, cost-adjusted expected value and OOS improvement. A score never bypasses risk. No human override to force an entry outside policy.

## Interpretation of linked coverage

A checked window can have insufficient warm-up and zero decisions. Display that reason alongside coverage. Distinguish candidate observations, authorized submissions, missed execution and precommitted counterfactual value. Missing money stays unknown. Never turn a descriptive H1 minus S1 account difference into a rank, confidence score or dispatch authority.
