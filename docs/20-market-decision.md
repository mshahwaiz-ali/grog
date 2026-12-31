# 20 · Which gold engine is worth building?

**Decision for the owner** — Keep GROG and its Git history. Build the order and accounting path separately from the signal application. First prove that one realistic trade can be priced, protected and reconciled. Then ask whether repeating a simple rule earns enough after costs. Spend nothing on a GUI, commercial robot or live integration at this stage.

## Feasibility checkpoint at 1812018

The historical USD Gold terms introduce a USD quote and PKR cash settlement. Existing V2 entry restrictions cannot represent that combination end to end. [32](32-v2-reassessment.md) traces the constraints and a one-tick conversion example. Require dated terms, a broker quantity mapping and a reproducible statement before declaring even the minimum ticket affordable. Use the independent synthetic worksheet in [33](33-b3a-implementation-plan.md) for development only. No enquiry has been sent in this review.

## Historical repository snapshot at 23ca7cb

Local main and GitHub HEAD/main matched at 23ca7cb64db0a9ebcb8fbddfb1b0e22b74787b4d before this edit. Git shows no src or tests diff from the V1 baseline 060fc32. The previous rewrite already establishes V2. [Settings](../src/grog/settings.py) rejects execution and [replay](../src/grog/replay/runner.py) uses S1 with ordered ticks and indeterminate gaps. Keep those as regression evidence. Switching a flag or treating an S1 result as a broker fill would invalidate the comparison.

| Reuse after characterization | Build behind a separate boundary | Exclude from the new runtime |
|---|---|---|
| Tick ordering, input validation, gap fixtures, deterministic S1 comparison | Contract and calendar versions, balance and margin ledger, reservations, simulator, reconciliation, demo-only adapter | Desktop/dashboard, manual signal workflow, vendor rankings, unrestricted order or LLM tools |

Use [19](19-module-disposition.md) for every path. Test that a clean headless install works without UI imports, retain old safety tests and obtain owner approval before physical retirement. If V1 imports block isolation, isolate a package first. A fresh repository would discard useful regression history without resolving the hardest unknowns.

## Market check · 2026-12-31

The following are public descriptions. No seller statements, product binaries, returns or broker access were independently validated. The sample illustrates approaches and cannot estimate market share.

| Evidence reviewed | Practical lesson | Test that could change our decision |
|---|---|---|
| [Gold Breakout 15M](https://www.mql5.com/en/market/product/203679) describes an overnight range, stop entries and session exit | Session timing and order mechanics are separable. Our H1 rolling breakout avoids simultaneous opposing stops. | Only after the first study, test session dependence with venue calendars. A two-sided design needs cancel-race evidence for both sides filling. |
| [Gold Mean Reversion Scalper](https://www.mql5.com/en/market/product/165307) describes short-term XAUUSD reversion and ATR stops | A different hypothesis can lose exactly when breakouts work. Short horizons make spread costs especially important. | Separate study only. Reject if a trend shock or executable spreads remove the edge. Never average into losses. |
| [LEAN reality models](https://www.quantconnect.com/docs/v2/writing-algorithms/reality-modeling/key-concepts) separate trading frictions and assume liquid defaults | Keep fills, fees, slippage and capacity replaceable. | Compare identical events at observed and stressed depth. No extrapolation to an unobserved size. |
| [Nautilus reconciliation](https://nautilustrader.io/docs/latest/concepts/execution/reconciliation/) handles external execution state | Broker history and open state must survive a local restart. | Inject a lost reply followed by a partial fill during restart. Any duplicate or excess exposure blocks demo. |

Neither XAUUSD listing establishes transferable performance on an expiring futures contract. No evidence here ranks the robots or establishes an optimal timeframe. Preserve [earlier research](13-competitor-research.md) as background. First decision uses [the controlled study](21-first-study.md).

## V0 · Make one instrument feasible before buying data

Pakistan residency is a planning assumption to confirm. [SBP advisory](https://www.sbp.org.pk/assets/documents/press-release/Pr-18-May-2022.pdf) warns residents about offshore FX, margin and CFD platforms. [SECP warning](https://www.secp.gov.pk/wp-content/uploads/2025/12/Press-Release-SECP-Warns-Public-against-Fraudulent-Trading-Platforms-Impersonating-Licensed-Brokers.pdf) supports independent identity checks. [PMEX rule book p.28](https://pmex.com.pk/wp-content/uploads/2025/04/PMEX-Rule-Book.pdf#page=28) lists machine trading without prior Exchange authorization and approval. [PMEX product page](https://pmex.com.pk/products/metal/gold-milli-ounce/) describes cash-settled milli-ounce products. Investigate one USD gold series. Confirm current rules, amendments and account applicability directly. These public sources do not clear any account. Require written demo scope even if a terminal exposes automation.

**Unsent enquiry for the Exchange and independently verified broker**

> I am evaluating a personal automated strategy for a dedicated simulated account only. Which current USD gold milli-ounce series and account types are eligible? Please provide the applicable machine-trading rules, approval procedure and written scope for unattended demo use, including any separate Exchange consent. Which supported interface allows order IDs, partial-fill history, protective stops surviving disconnection, cancel/replace status and statement export? Please provide current specifications, trading and expiry calendars, price limits, margin and liquidation rules, settlement FX methodology, fees and taxes with a worked statement. Can I retain bid/ask history, sizes, sequence and receipt timestamps for private replay? What differs between demo and funded environments? Please identify support and emergency dealing procedures.

Record one row per answer with issuer, verified channel, effective and expiry dates, environment, product/account scope, redacted evidence location and hash, reviewer, verdict and recheck trigger. Keep raw private records outside Git. All rows initially UNKNOWN.

| Missing evidence | Consequence |
|---|---|
| Residency, current licence, permission or supported route | Offline only until cleared. Do not infer demo or funded consent. |
| Lawful data rights, exchange quotes, session history or fees | Synthetic engineering only or labelled reference research with rights. No qualifying P&L. |
| Minimum quantity, FX, margin, tick value or cost exceeds risk capacity | Reject the account/contract pairing. Do not round up or widen limits. |
| Independent protection, reconciliation, account isolation or emergency route unavailable | Reject unattended execution even after a good backtest. |

Before committing to a feed, reproduce a dated one-unit statement including settlement rounding, then inspect one normal session, a volatile session and expiry for crossed quotes, missing sequences, spread tails, size and hours. Report coverage by session. A sample enables feasibility review only. Reopen V0 on any terms or contract change.
