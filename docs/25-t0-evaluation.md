# T0 — completed offline technology evaluation and architecture decision

Date: 2026-12-31. Scope: synthetic, offline, isolated evaluation only. Verdict: **experiments completed; GROG-owned core selected; NautilusTrader rejected as runtime authority at the tested release.** This is an architecture decision, not B1/B2 acceptance, an edge claim or permission for external execution. The decision becomes operative only on owner-approved documentation publication. Preserve all trial evidence, including failed and superseded attempts.

## Baseline and provenance

- Reviewed GitHub main: `677ce042e96499983deb9356dbd173b3c43b3ff4`, tree `e68b8acd1ea7a2dc43606cd3c7eac308e62f299a`. Parents `d25f3f1f56e1210f9f403223d8d0d39a30a8f17b` (additive candidate) and `0a08690572add7a1aba2d6983d67dcda72fddfd5` (Astra review branch, retained). Independently checked through GitHub in decision review.
- Owner-reported B0: CPython 3.11.16, locked V1 environment including desktop extra, clean Ruff, 883 tests passed in 428.25 s. At reconciled main: clean local checkout, clean Ruff and 39/39 native focused V2 domain tests. Do not combine these separate runs into a claim of full integrated regression. Existing candidate source/test blob identities are recorded in [24](24-implementation-checkpoint.md) and rechecked against GitHub; full combined regression remains outstanding.
- Isolated T0 trial: `~/data_drive/avenor/grog-t0.VdOYlo63`; CPython 3.13.15 standard build, NautilusTrader 1.231.0, SQLite runtime 3.53.1, 14 compatible packages reported. Do not alter the V1 `.python-version`, `pyproject.toml`, `uv.lock`, legacy behavior or tests for T0. Keep the trial lock, scripts and raw output separately from the runtime package. No T0 dependency has been adopted in the repository.
- Evidence classification. The original review relied on terminal reports. The follow-up read the retained probes and logs, inspected the installed margin branch and hashed the artifacts below without executing the experiments. The prior register supplied one complete FX digest and partial hints. No separate original full manifest was available for comparison.

## T0 findings

| Test family | Result at tested release/configuration | Obligation for GROG |
|---|---|---|
| Replay determinism and future append invariance | PASS | Canonical event/state hashes and prefix invariance in actual B1/B2 runtime; no future information or retroactive fills. |
| Synthetic long and short cash/P&L | PASS for tested final balances | Independently reconcile intermediate balances, exposure and settlements, not just final equity. |
| FX conversion | PASS: final PKR 28,014,672, net PKR 14,672, closing FX 282.0 | Versioned tick/multiplier/currency/settlement and exact conversion, independently checked. |
| Partial fill / cancel race | PASS | Account each genuine fill once, preserve cumulative quantity and pending exposure; late fill after cancel is possible. |
| Stop gap | PASS for tested synthetic case | Model adverse executable price, not guaranteed stop fill price; verify protection and exit rules in actual venue before use. |
| Emergency halt | PASS for native HALTED behavior | Persistent independent halt and safe risk-reducing path; no strategy/direct-adapter bypass. |
| Identical duplicate fill delivery | PASS | Full payload identity/idempotence and restart-safe dedup. |
| Duplicate fill with conflicting price | PASS (conflict rejected) | Conflict is an incident, not silently discarded or treated as new fill. |
| Margin-account max-notional enforcement | FAIL: five contracts filled despite configured USD 100 limit | Risk gate must be independent of matching/adapter behavior, account and order aware, with no unauthorized send. |
| Daily variation margin | FAIL with tested native configuration, notwithstanding correct tested final long/short balances | Explicit contract-defined settlement cash flow and cost-basis/mark reset; no double counting settlement as realized gain again on close. Do not claim every possible framework configuration fails. |
| Aggregate fractional-cent fees | FAIL with tested native rounding | Retain exact accruals, apply documented aggregation and rounding boundary; reconcile actual assessed fees and cash, no unapproved per-fill rounding. |
| Fee-conflicting duplicate fill | FAIL: original USD 4 retained, corrected USD 7 silently discarded; subsequent genuine fill accepted | Quarantine conflict, reconcile and apply only an authoritative linked correction exactly once; preserve original fact. |
| Lost acknowledgement | FAIL: two queries, zero venue replies, native `OrderRejected(reason=UNKNOWN)` produced while original was SUBMITTED; rejection intercepted in probe, genuine fill followed | UNKNOWN is an uncertainty overlay, never definitive rejection; keep reservation, reconcile, no blind resend or terminal assumption. |
| Independent SQLite recovery | PASS 5/5 | Reuse exact fault cases against integrated ledger; atomic local transaction, deterministic rebuild, no duplicate application. Not physical power-loss certification. |
| Independent durable risk gate | PASS 50/50, zero unauthorized sends; one-use authorization; timeout no resend | Apply actual persisted authorization at sole dispatch boundary, across all exposure-increasing paths and crash/restart. Not integrated execution acceptance. |

Independently corroborated margin failure: [NautilusTrader v1.231.0 risk engine, lines 691–692](https://github.com/nautechsystems/nautilus_trader/blob/v1.231.0/nautilus_trader/risk/engine.pyx#L691-L692) returns true early for margin accounts in the tested risk path. This is version/path-specific, not a claim that all framework risk checks or future releases are defective. No verified PMEX adapter exists in this evaluation.

## Resource evidence

Owner-host sequential synthetic probes, with exact matching output digest between reference and native paths for each run, no observed swap growth. Targets in [23](23-technology.md) were engineering budgets, not real capacity estimates.

| Events | Reference events/s | Native events/s | Reference peak RSS MiB | Native peak RSS MiB | Reference/native within-batch p99 gap upper bound |
|---:|---:|---:|---:|---:|---|
| 100,000 | 1,222,924 | 90,144 | 16.4 | 434.2 | 2 / 20 microseconds |
| 1,000,000 | 1,167,748 | 88,656 | 16.5 | 434.7 | 2 / 20 microseconds |

Both native streaming runs were below the 1 GiB trial budget. The 1m lightweight reference probe achieved approximately 13.2x throughput and 26.3x lower peak RSS than the native probe, but is not feature-equivalent to a complete event, order, risk, ledger and matching runtime. Callback gap is not end-to-end order latency; no real feed, disk-commit, burst or broker latency certification. Do not extrapolate these results to production capacity, a complete custom engine or strategy profitability. Settlement peak about 439 MiB; duplicate-correction probe about 436 MiB; risk probe about 20.5 MiB. Logged in-process startup (reference/native) was 16.720/586.512 ms at 100k and 13.164/514.864 ms at 1m. These single observations exclude interpreter launch. Exact percentiles and controlled cold starts remain unmeasured.

## Evidence register (retained, do not delete)

Read-only inventory on 2026-12-31 covers 95 files outside the disposable environment, including 13 scripts with inline fixtures, 20 logs, requirements input and lock, 50 risk databases and ten recovery databases. SQLite integrity checks returned ok for all 60 immutable read-only snapshots. Structural integrity cannot establish business correctness or historical authenticity. The FX script matches the previously recorded full digest. Lock, accounting, lifecycle, recovery, risk, stream script and 100k log hints match the corresponding entries below.

- First, repeat and future gap logs contain equal result objects. SHA-256 over each UTF-8 JSON object serialized with sorted keys, compact separators and no trailing newline is `4f997ddde42c442476cbaede4c79ff739cbc90e379aa7659bc2f13ec6d1f8de8`, consistent with the reported prefix. Timing lines differ. This checks the emitted summary only.
- Accounting closes at 100052 and 99917.62. The race closes at 100078. Stop-gap closes at 99772. Both settlement logs explicitly fail daily cash despite matching final cash. At rate 0.015 the logged full and split fees are both 0.04 versus aggregate 0.03.
- Original duplicate probe failed to parse. Only the corrected run supports the verdicts. Price conflict left observed state unchanged with a native error. Fee conflict was classified as duplicate. Neither demonstrates durable conflict handling.
- Risk logs show 45 zero-send cases and five single simulated sends including timeout. The probe allows only one approval row. Extend integrated tests to competing reservations, concurrent consumption and protection during uncertainty. Recovery before send conservatively retains all five units even with zero observed sends. After send and both recovery interruptions, two units filled and three remain reserved under UNKNOWN.
- Each streaming pair agrees with its logged expected digest. The two scripts are byte-identical. No independent raw market fixture or venue evidence is implied.

### SHA-256 inventory

Relative to the trial root, sorted by path. Hash of the following UTF-8 list with LF endings including the last LF is `68d093a0cb07993f8302e214ac1cdd48a7f5144a0eb73ea805f929416b666715`. Preserve raw files locally. Investigate drift before relying on a changed case.

```text
2cb144c3f215c01504fc389e2387eb130c81766ec6d950f41ac6bf2a77708aa0  accounting.2og5Km8Z/accounting_probe.py
a78c549ea7e36820012d3d1ae790545a57c259224943f542ce5971b18cb0c64c  accounting.2og5Km8Z/long.log
4c45c8a943e1e6c76c5d941450a171c64fd09c96305a6148c431482501b1ef9f  accounting.2og5Km8Z/short.log
17700b57294fb7c94313be83b37d850156b23c772cd925578dc9885beb03b38c  duplicate-fixed.FlVM87B9/duplicate_probe.py
cf7b4fe744fbdd990df173d85059e46a370e4b991a8304a93be1065587963d03  duplicate-fixed.FlVM87B9/result.log
56c90fb698c616dcd4cc35004b214f41c70aa7ea8ef5090037de5e3d4b776336  duplicate.icGO79xj/duplicate_probe.py
7e3230bd195cc02d49522cf2e9a5785630aa283d786f6e1a249d41add9c1208a  duplicate.icGO79xj/result.log
6f4448e94531ff7edae10504a92bf34caa7e7e6226a3c4487190fdf67ca99689  fx.7zl4WAS5/fx.log
95c5326dd668bad0de490d89b788abf3229f671fab3fd8213cd39a2b32b069f1  fx.7zl4WAS5/fx_probe.py
557ec9bc01f1e7e21a3b56ba04255ad9f52f1262ed11cb5196e1d4dedc57fb7e  gap-replay.P3nvReYA/first.log
5a896455d41bbcac7095197e0e1a560ccee78034b026c65318ca51bf98b754fb  gap-replay.P3nvReYA/future.log
9eedaae3f6cb7622945f5be82b2b7ccc4e804ec46ab5b5e936d6defba296d5f7  gap-replay.P3nvReYA/gap_probe.py
bf43373dbb582eb4b1bcc5de5d09ab0729cc4a391556154bb72c71cde26f884a  gap-replay.P3nvReYA/repeat.log
990777a0f24d02e6d1342585acebf274405da1e9fe5ffcebce8881534ec776a8  lifecycle.ZSUCEULw/lifecycle_probe.py
16dfaf05ad807b2c87ae77418a3ef760dd11b342490e71f87cec3d16dc13bc61  lifecycle.ZSUCEULw/race.log
9ada0b1a30eccd8b350ee4ab4c5be275795da5a3eabaf9c6feb1995db85661eb  lifecycle.ZSUCEULw/veto.log
ec41e496d569399ac8dfc913768373afa53daa7241826cab7f9269a84d298cf7  lost-ack.bJsRtfQh/lost_ack_probe.py
6fcca05efce137cd2644f3c759a1a4069cd4703ba5351f933f1aa737e7bfb832  lost-ack.bJsRtfQh/result.log
ec7ca8851e605380c583f888b6d9212290a000ce06c2ed2a929497dd5ad5d8fe  recovery.qzK0CviH/after_recovery/local.db
9282012c35d2be52c922583790aa46322ae6772fcebd5731c4d4ac840199ffb4  recovery.qzK0CviH/after_recovery/venue.db
296a6e1c56ca868a5c9e10d5057879f9c87bf5ffa7a0b49db97c391c783ae8dc  recovery.qzK0CviH/after_send/local.db
9282012c35d2be52c922583790aa46322ae6772fcebd5731c4d4ac840199ffb4  recovery.qzK0CviH/after_send/venue.db
5668bf027d10c8f5cdf0ddc3b7abbf44d6d4bd128bd191ee047ee864d4d38edb  recovery.qzK0CviH/before_commit/local.db
b937542acb8e2427a398d99235493138811a30e0d29e0390298a9363297104ce  recovery.qzK0CviH/before_commit/venue.db
49c8428013fbf437083219e1d58c99c7093fc0436bed2e783d54da670f41967b  recovery.qzK0CviH/before_send/local.db
b937542acb8e2427a398d99235493138811a30e0d29e0390298a9363297104ce  recovery.qzK0CviH/before_send/venue.db
296a6e1c56ca868a5c9e10d5057879f9c87bf5ffa7a0b49db97c391c783ae8dc  recovery.qzK0CviH/mid_recovery/local.db
9282012c35d2be52c922583790aa46322ae6772fcebd5731c4d4ac840199ffb4  recovery.qzK0CviH/mid_recovery/venue.db
025265d166306c7c3733273a06eaaaff5df01391fbc164156ba2f6c30474b0eb  recovery.qzK0CviH/recovery_probe.py
3377ca8b4f2678ed3fe0c4acdca8c0259cce4686f4ec848918e6afc8b8c674cc  recovery.qzK0CviH/result.log
13e101b562fcb65dc36ab3b0d2cdf0759a2cd915eccbf11971d7ebe8df5e34f6  requirements.in
43090c497593fdca773a11c3e5ed0e64226d2f08a04b1ddfc144e0976383f1f1  requirements.lock
a8643974514daf436c432fcf5c4170e81b00908ad86b98f992eb34bc0bec0205  risk-gate.jhOIPbpY/result.log
2bcc7551512e547b9c1fc24e3e95541a885c1abc884bf39731540cc48c2b66d2  risk-gate.jhOIPbpY/risk_cases/account.sqlite3
1d3443c05fa88be9b98d83cb33deb3680777dc1c3df2d0f1dfd724e1b60a6a4a  risk-gate.jhOIPbpY/risk_cases/aggregate_risk.sqlite3
c511564f75e4b43d6d537a970bba67b2fb543896159d18917911acbde03c6b71  risk-gate.jhOIPbpY/risk_cases/approval_write_failure.sqlite3
e291d329c1ecf2332b33141476122a7422016cf449a75309936a831e75e1a96d  risk-gate.jhOIPbpY/risk_cases/authorized_long_once.sqlite3
ebdbbf98bdff8a445db3ab4466dc7fd72f045dd729564f312218280d6640ebe8  risk-gate.jhOIPbpY/risk_cases/authorized_short_once.sqlite3
f24820935b55c5029a484be639761a0c6b8077486c6f4e132020efc55d406e99  risk-gate.jhOIPbpY/risk_cases/changed_state.sqlite3
69dbdc93dc0d190a3d1711c615f39406e45698d2c20862b8696765d99f9a8625  risk-gate.jhOIPbpY/risk_cases/daily_floor.sqlite3
af0b9052a06c43f693ebf8c9b80a0da9d29dfa74d2bf7d4af00552832fd5a7a0  risk-gate.jhOIPbpY/risk_cases/disarmed.sqlite3
c95b04aa1ebf5db19147c3cc104661fdefe341cd3fe7fc377f0ce2c32be3daba  risk-gate.jhOIPbpY/risk_cases/dispatch_write_failure.sqlite3
952f28a44150fa206bacabc770ee30c48065d2ae07625a9bb10a7ad201cb6902  risk-gate.jhOIPbpY/risk_cases/drawdown_floor.sqlite3
62d7f580161db7a96518a3a0635ba0ec6fd2e6ab62cbf265a0858272a3ded226  risk-gate.jhOIPbpY/risk_cases/existing_exposure.sqlite3
d7b4756f0ad4ec777c5c4c11dcf2c9f19d0c0e71be6addcf0e9128b8e29b8c11  risk-gate.jhOIPbpY/risk_cases/expired_at_send.sqlite3
2bcc7551512e547b9c1fc24e3e95541a885c1abc884bf39731540cc48c2b66d2  risk-gate.jhOIPbpY/risk_cases/expiry.sqlite3
3345219f5321a600a1380719388dd8a8395f15c30b98645934394e6f9c77c5b0  risk-gate.jhOIPbpY/risk_cases/future_account.sqlite3
bbdb951bda50a054b25d41631879e40f1572f1a35b15691aa6c8e40bef6306b0  risk-gate.jhOIPbpY/risk_cases/halted.sqlite3
2bcc7551512e547b9c1fc24e3e95541a885c1abc884bf39731540cc48c2b66d2  risk-gate.jhOIPbpY/risk_cases/instrument.sqlite3
114a92077d39c5bc6aa53a15c12002fe0580ad7e39414cc5e1bd28affad82e9c  risk-gate.jhOIPbpY/risk_cases/lease_lost.sqlite3
b4ac2ea0cd2757574168a423169b6141b627d01452f264797cad006b169dc7f0  risk-gate.jhOIPbpY/risk_cases/liquidity.sqlite3
324bb38fb1cd2fe526a27bedf1e0fc71061f8ed8ed9701c97385f49ca6960360  risk-gate.jhOIPbpY/risk_cases/margin_available.sqlite3
f3baa16c62403b7d19485fdac10ce151f7177abcca3dfc8a71e7a06666e15026  risk-gate.jhOIPbpY/risk_cases/margin_cap.sqlite3
e0d2947014637b831a6dead4f4f5e5cdb6b135274df330c6eef1e7fbac477e2a  risk-gate.jhOIPbpY/risk_cases/missing_equity.sqlite3
2bcc7551512e547b9c1fc24e3e95541a885c1abc884bf39731540cc48c2b66d2  risk-gate.jhOIPbpY/risk_cases/mode.sqlite3
2bcc7551512e547b9c1fc24e3e95541a885c1abc884bf39731540cc48c2b66d2  risk-gate.jhOIPbpY/risk_cases/no_approval.sqlite3
2bcc7551512e547b9c1fc24e3e95541a885c1abc884bf39731540cc48c2b66d2  risk-gate.jhOIPbpY/risk_cases/notional.sqlite3
2bcc7551512e547b9c1fc24e3e95541a885c1abc884bf39731540cc48c2b66d2  risk-gate.jhOIPbpY/risk_cases/notional_above_ceiling.sqlite3
c2f9efaa782737871a821e4f98bafbb2ccfdf851a2223e4e954c9477b835879d  risk-gate.jhOIPbpY/risk_cases/notional_exact_ceiling.sqlite3
2bcc7551512e547b9c1fc24e3e95541a885c1abc884bf39731540cc48c2b66d2  risk-gate.jhOIPbpY/risk_cases/per_entry_above_ceiling.sqlite3
acdc148af244f8a689ee880219caa1ae8d3dda3ea521e58e2e605a55b6434f81  risk-gate.jhOIPbpY/risk_cases/per_entry_exact_ceiling.sqlite3
2bcc7551512e547b9c1fc24e3e95541a885c1abc884bf39731540cc48c2b66d2  risk-gate.jhOIPbpY/risk_cases/per_entry_risk.sqlite3
72dafcfa0e0eaf3fcc4107ac4d40d8febafe88e07a6c8bff8790a48ccc009106  risk-gate.jhOIPbpY/risk_cases/protection_missing.sqlite3
2bcc7551512e547b9c1fc24e3e95541a885c1abc884bf39731540cc48c2b66d2  risk-gate.jhOIPbpY/risk_cases/quantity_bool.sqlite3
2bcc7551512e547b9c1fc24e3e95541a885c1abc884bf39731540cc48c2b66d2  risk-gate.jhOIPbpY/risk_cases/quantity_float.sqlite3
2bcc7551512e547b9c1fc24e3e95541a885c1abc884bf39731540cc48c2b66d2  risk-gate.jhOIPbpY/risk_cases/quantity_zero.sqlite3
bd0919bd8d4e3d41a11d2ebc30fbd65e40a593f6930c677b44f3fec2a4bb553a  risk-gate.jhOIPbpY/risk_cases/reservation_mismatch.sqlite3
267cd61711e8b8a49a5350dafefa471806729a17b0675442a46af6f540e0207a  risk-gate.jhOIPbpY/risk_cases/stale_account.sqlite3
c3d2ddc9e25861edadeb3637067cd0ee132e42cd0d08242750886923331a5ce7  risk-gate.jhOIPbpY/risk_cases/stale_at_send.sqlite3
e541eb1cda62366665f22eea5352d135afcf9ee81545add59036ea5292c99670  risk-gate.jhOIPbpY/risk_cases/stale_quote.sqlite3
2bcc7551512e547b9c1fc24e3e95541a885c1abc884bf39731540cc48c2b66d2  risk-gate.jhOIPbpY/risk_cases/stop_direction.sqlite3
c3d2ddc9e25861edadeb3637067cd0ee132e42cd0d08242750886923331a5ce7  risk-gate.jhOIPbpY/risk_cases/tamper_account.sqlite3
c3d2ddc9e25861edadeb3637067cd0ee132e42cd0d08242750886923331a5ce7  risk-gate.jhOIPbpY/risk_cases/tamper_adverse_entry.sqlite3
c3d2ddc9e25861edadeb3637067cd0ee132e42cd0d08242750886923331a5ce7  risk-gate.jhOIPbpY/risk_cases/tamper_expiry.sqlite3
c3d2ddc9e25861edadeb3637067cd0ee132e42cd0d08242750886923331a5ce7  risk-gate.jhOIPbpY/risk_cases/tamper_instrument.sqlite3
c3d2ddc9e25861edadeb3637067cd0ee132e42cd0d08242750886923331a5ce7  risk-gate.jhOIPbpY/risk_cases/tamper_intent.sqlite3
c3d2ddc9e25861edadeb3637067cd0ee132e42cd0d08242750886923331a5ce7  risk-gate.jhOIPbpY/risk_cases/tamper_mode.sqlite3
c3d2ddc9e25861edadeb3637067cd0ee132e42cd0d08242750886923331a5ce7  risk-gate.jhOIPbpY/risk_cases/tamper_quantity.sqlite3
c3d2ddc9e25861edadeb3637067cd0ee132e42cd0d08242750886923331a5ce7  risk-gate.jhOIPbpY/risk_cases/tamper_side.sqlite3
c3d2ddc9e25861edadeb3637067cd0ee132e42cd0d08242750886923331a5ce7  risk-gate.jhOIPbpY/risk_cases/tamper_stop.sqlite3
e291d329c1ecf2332b33141476122a7422016cf449a75309936a831e75e1a96d  risk-gate.jhOIPbpY/risk_cases/timeout_no_resend.sqlite3
f4de5298f101106e155c4e150e8198619e5a096409b37bf600a1145633ccc86a  risk-gate.jhOIPbpY/risk_cases/unreconciled.sqlite3
b819039fbbbe3751311961ea93da3140e97c98c38d1bc47202483460bd90cd50  risk-gate.jhOIPbpY/risk_cases/weekly_floor.sqlite3
523ce77179e78925b7ca208cc7b7f5eaee2fea0a77a7839b7958afcaf28bfbd6  risk-gate.jhOIPbpY/risk_probe.py
57768c3ee2a30b0b8c97e060155bc3e90ecd4af83bc59ba9d4150145e9b4cdd0  risk-halt.iLowFEfw/halt.log
c613711fff7b2751167416ca7e088e55f0b133959f59525423bf5bea1b15928e  risk-halt.iLowFEfw/halt_probe.py
fc151393953cd2f4f79c329e191f6bcf2966acc26c4ed8a18c9d99f821eaa5f4  settlement.8QDHelux/long.log
36ee612e6d8b62fe851eefa9ad0c637f9cce97997dfc2e4b50b5d10572c19a5c  settlement.8QDHelux/settlement_probe.py
be1368fd09cc3fe064cde02937f69a13e615d424237d401193a522a78f353fd9  settlement.8QDHelux/short.log
c31f43a20ede7dfccb14533aeec358ba8c29d2aca34470339e2e611ae218d758  streaming-million.zEVA7xTD/native.log
16ab509b68f3cc3b4050ed3647a8acdbe58aab7466caa1822c7f88f7af9ef3a2  streaming-million.zEVA7xTD/reference.log
88bc85c6c0dfdeec8b205ce63ce973b8dea47d492ddd2d27687f7771bdf3b62f  streaming-million.zEVA7xTD/stream_probe.py
a1192d3f873dd8fc8badb9cf150f75010fbbef978acc4392d4acff42ee3c2d40  streaming.IiZZREtw/native.log
53d8cf2a2c77fda936af493081b0d2a5b282129cf811324930632aefabde0f90  streaming.IiZZREtw/reference.log
88bc85c6c0dfdeec8b205ce63ce973b8dea47d492ddd2d27687f7771bdf3b62f  streaming.IiZZREtw/stream_probe.py
```

## Decision and tradeoffs

1. GROG owns the event loop, risk, reservations, authorization, OMS, order lifecycle and accounting projections. All entry/exit/modify/cancel commands follow the single controlled dispatcher; strategies only emit pure versioned intents. No second ledger, shadow order authority or direct broker client. External broker facts would be authoritative after venue qualification; synthetic facts stay in isolated simulator state. The independent oracle checks the core; it does not become a second production engine.
2. Adopt the minimal Python modular monolith. A native framework would still require an independent gate, reconciliation and exact accounting overrides for the tested gaps. Adding dual authoritative state or a core fork would increase maintenance and failure modes. Implement only the required single-account/single-instrument lifecycle. Native framework may be used offline for comparisons of supported behavior, not as the sole oracle. LEAN, Rust/C++ and other alternatives require new objective evidence (correctness, measured resource need, supported route and maintenance value). The maintenance cost of the custom core is real; independent fixtures, contract tests, bounded scope and explicit failure gates are mandatory.
3. Keep V1 Python 3.11.16 and lock untouched. Target standard CPython 3.13 for V2 after clean integrated lock and regression qualification; 3.13 was the completed trial and has longer scheduled security support than 3.11 (October 2029 vs October 2027, [Python version schedule](https://devguide.python.org/versions/)). 3.14/3.15 were not evaluated in T0; no claim of inferiority. No need for 3.13-only syntax in reusable B1 code. Review supported runtime/patch version again at qualification; never change system Python or migrate legacy environment just to adopt the target.
4. Use exact integer ticks, quantity steps and Decimal arithmetic with explicit rounding context/policy, exact fee accrual and final monetary units. No floating-point accounting or assumed generic XAUUSD lots. SQL integer bounds and Decimal normalization bounds are engineering limits, not venue specification. Separate contract grid normalization from fully qualified economic metadata. Store immutable facts and derived, rebuildable projections; append corrections rather than rewrite facts. Model cash, variation margin, realized/unrealized P&L, fees, FX, collateral/margin and reservations distinctly.
5. Select SQLite on local storage, one writer, explicit durable transactions, initially rollback journal with FULL as tested. SQLite [atomic commit](https://sqlite.org/atomiccommit.html) and [synchronous PRAGMA](https://sqlite.org/pragma.html#pragma_synchronous) distinguish crash consistency from last-commit durability under power loss in DELETE mode. Evaluate EXTRA and filesystem/storage assumptions before B2 acceptance. Do not infer atomicity across DB and future venue; use durable outbox plus reconciliation. WAL only with measured need, verified fix and checkpoint/restore evidence; preserve existing V1 WAL settings and database.
6. Use uv/pytest/Ruff and stdlib primitives first. NumPy, Polars and Parquet are conditional offline tools: no new dependency until representative data/measurement demonstrates value and exact round-trip, memory, installation and provenance checks pass. No Redis, Docker/Kubernetes, distributed services, GUI, GPU or mandatory cloud in initial scope. No AI API, LLM or agent requirement or integration. Offline statistical ML may be a separately preregistered future research hypothesis with sufficient data and incremental OOS evidence, never the order authority. Do not add technology for novelty.

## Integrated acceptance obligations

**B1a:** Reuse `src/grog/v2/domain.py` rather than redesign proven immutable IDs/grid/event stamp/quote/hash/arrival cursor. Verify existing 39 tests on exact source (prior native pass retained); characterize and extend only where necessary. Add strict persisted-record decoder/schema evolution, verified raw hash lineage, distinct source and arrival clocks/availability, conflict quarantine and full versioned contract/calendar/economic metadata boundaries. Reject incomplete executable identity; stream role alone grants no authority. Keep B1.1's exact grids, int64 bounds and context-independent conversion; confirm bounds against future actual contract. No risk/OMS implementation until B1 milestones qualify. No lock change or legacy UI retirement under this documentation task.

**B1b:** Bounded streaming import, durable event identity/cursor/checkpoint and causal closed-bar projection; same-time, out-of-order, gaps, raw/normalized hash, restart and append-future invariance; quarantine contradictory clocks, no fabricated quotes. Measure representative resource use. Complete combined legacy/V2 regression and explicit acceptance before B2.

**B2a:** Independent golden vectors for all prior native positive and negative accounting scenarios, including two contracts/different tick values, long/short, partial fills, exact aggregate fees, authoritative linked fee correction, FX and daily variation margin. Verify conservation and statement projection at every step, including intermediate settlement and close without double counting. Reject missing economics. Do not silently accept a final balance that masks incorrect interim risk.

**B2b:** Atomic reservation + immutable intent + authorization + outbox. Check current mode/account/instrument/side/quantity/expiry/request/policy binding and freshness immediately before dispatch. Consume approval once durably; ambiguous attempted sends enter UNKNOWN and retain budget. Independent veto for margin/notional and all policy limits, races and stale/unknown state; retain protection and halt policy. Prove zero unauthorized sends through actual integrated paths; use all prior 50 risk vectors.

**B2c/B2d:** Sole simulated execution port, deterministic virtual clock/fills, partial/cancel/late/stop-gap/protection paths; full normalized payload equality versus economic conflicts; reconciliation of missing/reordered/duplicate events, no timeout-to-terminal inference. Crash matrix in [22](22-chat-build.md), process/disk/lease failure, consistent backup/restore, rearm gate, one writer, explicit recovery after send without response. Replay ledger and projections exactly; verify all five recovery cases in integrated system, measure transaction cost and storage durability. No external order capability. No claim of physical power-loss certification without evidence.

## Publication and subsequent gates

Publish only an atomic docs-only change against the reviewed exact main after explicit owner approval. Verify current ref, parent, tree, changed paths, relative links, document consistency, unchanged source/tests/dependencies/config/archives and B1.1 blobs. Do not force-push or remove the Astra branch. No new experiments, dependency adoption or source changes authorized by publication. Recheck the retained inventory before publication. No rerun by default. Update checkpoint with verified facts only. After publication start B1a in a fresh context if necessary; keep scope offline and record explicit acceptance, not merely passing tests. G01 [21](21-first-study.md) remains the unmodified draft; no parameter optimization or performance qualification implied.

V0 and external mode gates remain separate and blocked: no broker connections, order submissions (including external demo), credentials, production changes or funded use. [16](16-execution-and-venues.md) requires current written Exchange/broker automation permission and exact account/venue qualification before any external automated order. No strategy edge or profitability claim. Reopen a technology selection only on new material evidence, not to repeat already completed comparisons.
