# Research reference register

Research reset 2026-12-31. Sources support feasibility or hypotheses, not GROG profitability. Recheck dated legal rules, contracts, software versions and commercial terms before implementation or release. No external dataset or broker credentials were acquired during the reset.

## Venue and regulatory primary sources

- State Bank of Pakistan, EPD Circular Letter No. 08 of 2022, 18 May 2022, offshore forex/margin/CFD trading platforms: https://archive.sbp.org.pk/epd/2022/FECL8.htm . Read the operative circular and applicable Foreign Exchange Regulation Act provisions; no offshore funding workaround.
- Securities and Exchange Commission of Pakistan, public warnings regarding unauthorized online trading platforms, April 2025: https://www.secp.gov.pk/ (press releases and licensed entity registers). Confirm current rules and exact broker legal identity independently.
- Pakistan Mercantile Exchange, contract specifications, broker information and trading resources: https://www.pmex.com.pk/ ; demo terminal portal https://demotrade.pmex.com.pk/ . Obtain current gold contract specifications, account and automation permissions, execution and fee rules directly. Existence of demo portal does not prove authorized EA/API access.
- CME gold contract reference: https://www.cmegroup.com/markets/metals/precious/gold.html ; contract specifications illustrate instrument-specific economics, not PMEX or Pakistan eligibility.

## Technology primary sources

- MetaTrader 5 Linux installation: https://www.metatrader5.com/en/terminal/help/start_advanced/install_linux ; official Python terminal integration: https://www.mql5.com/en/docs/python_metatrader5 ; order handling: https://www.mql5.com/en/docs/trading/ordersend and https://www.mql5.com/en/docs/event_handlers/ontradetransaction . OrderSend acceptance is not proof of fill. The MT5 Python package distribution must be checked for host/platform support: https://pypi.org/project/MetaTrader5/ .
- cTrader Open API: https://help.ctrader.com/open-api/ ; account authentication: https://help.ctrader.com/open-api/account-authentication/ . Technical alternative, not a venue endorsement.
- OANDA REST v20 documentation: https://developer.oanda.com/rest-live-v20/introduction/ . Practice and live separation, pricing and transaction streams are useful references; no Pakistan eligibility established.
- Interactive Brokers API: https://www.interactivebrokers.com/campus/ibkr-api-page/twsapi-doc/ . Gateway and broker connectivity example; no permission or eligibility assumed.
- NautilusTrader documentation: https://nautilustrader.io/docs/latest/ ; LEAN: https://www.quantconnect.com/docs/v2/ and https://github.com/QuantConnect/Lean . Event-driven simulation, execution and reality-model references; PMEX integration not verified.
- Research stack: https://numpy.org/doc/ ; https://docs.pola.rs/ ; https://parquet.apache.org/ ; https://sqlite.org/wal.html ; https://docs.astral.sh/uv/ ; https://docs.pytest.org/ ; https://docs.astral.sh/ruff/ .
- Time series splits: https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html . Gap is not automatically a complete purging/embargo implementation.

## Research and economic sources

- Moskowitz, Ooi, Pedersen (2012), Time Series Momentum, Journal of Financial Economics 104(2), 228–250, https://doi.org/10.1016/j.jfineco.2011.11.003 . Broad futures evidence, not proof of short-horizon single-gold profitability.
- Bailey, Borwein, López de Prado, Zhu, The Probability of Backtest Overfitting, https://doi.org/10.21314/JCF.2016.322 ; Bailey and López de Prado, The Deflated Sharpe Ratio, https://doi.org/10.3905/jpm.2014.40.5.094 . Multiple testing and non-normal return cautions; report limitations.
- Moreira and Muir (2017), Volatility-Managed Portfolios, Journal of Finance, https://doi.org/10.1111/jofi.12513 . Motivation for volatility scaling research, not a guarantee of gold performance.
- World Gold Council research and Gold Return Attribution Model: https://www.gold.org/goldhub/research ; contextual vendor/industry research, not executable alpha validation.
- Federal Reserve FOMC calendars: https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm ; BLS release schedule: https://www.bls.gov/schedule/ ; FRED real yields https://fred.stlouisfed.org/series/DFII10 ; broad dollar https://fred.stlouisfed.org/series/DTWEXBGS ; vintage data https://alfred.stlouisfed.org/ . Use point-in-time release availability, not revised observations.
- Commercial marketplace examples and claims: https://www.mql5.com/en/market/mt5/expert ; see 13. Vendor descriptions are not independent performance evidence.

The earlier source register is preserved at https://github.com/mshahwaiz-ali/grog/blob/060fc328b7dfe431a768a94e079eb3316b4d9873/docs/12-references.md . Additional literature and exact product/provider snapshots must be captured in a research manifest before claims are used as implementation acceptance evidence.

## Primary evidence rechecked 2026-12-31

- SBP advisory dated 18 May 2022: https://www.sbp.org.pk/assets/documents/press-release/Pr-18-May-2022.pdf . The archived circular URL above is accessible; do not conflate issue date or banking instructions with a blanket permission for offshore trading.
- SECP warning, 9 April 2025: https://www.secp.gov.pk/media-center/press-releases/secp-cautions-public-against-illegal-offshore-trading-and-investment-platforms/ .
- PMEX Rule Book, published PDF, clause 5.15(f), printed page 27: https://pmex.com.pk/wp-content/uploads/2025/04/PMEX-Rule-Book.pdf#page=28 . Prior Exchange authorization and approval required for machine trading. Confirm current operative version and account/environment applicability. Clause 5.14/5.18 also address credential responsibility and binding technology requirements.
- PMEX MT5 web/demo announcement dated 7 May 2024: https://pmex.com.pk/wp-content/uploads/2024/05/PMEX-Notification-No.21-Introducing-Trading-in-PMEX-through-Web-Browsers.pdf . Official support: support@pmex.com.pk. Vendor account of MT5 migration: https://www.metaquotes.net/en/company/news/5263 and https://www.metaquotes.net/en/company/news/5334 . Neither proves individual EA approval.
- PMEX USD gold milli-ounce product: https://pmex.com.pk/products/metal/gold-milli-ounce/ ; published historical contract sheet https://pmex.com.pk/wp-content/uploads/2019/09/PMEX-USD-Gold-Futures-Contract.pdf ; PKR settlement and USD price quotation require separate accounting. The product FAQ and older PDF differ on expiry-day closing time; do not hardcode either. Compare distinct milli-tola product https://www.pmex.com.pk/wp-content/uploads/2019/09/PMEX-Milli-Tola-Gold-Futures-Contract-Specifications-1-1.pdf (physical delivery/short restrictions in published sheet).
- PMEX broker directory https://pmex.com.pk/become-a-trader/ ; dated registered broker list https://pmex.com.pk/wp-content/uploads/2026/05/PMEX-Licensed-Futures-Brokers-with-SECP-18-05-2026.pdf (not a current license certification). Sahulat account pages https://pmex.com.pk/sahulat-account/ and https://pmex.com.pk/pulse/sahulat-account-a-structured-entry-into-regulated-futures-trading/ disagree on numerical cap; verify before use.
- MetaTrader5 Python wheels: https://pypi.org/project/metatrader5/ ; inspected release 5.0.6231 lists Windows x86-64 wheels. Official event docs https://www.mql5.com/en/docs/event_handlers/ontradetransaction and https://www.mql5.com/en/docs/trading/ordersend justify callback ordering, bounded handler and reconciliation tests. cTrader official https://help.ctrader.com/open-api/ documents demo/live and request limits, not Pakistan eligibility.
- NautilusTrader https://nautilustrader.io/docs/latest/concepts/backtesting/ and https://nautilustrader.io/docs/latest/concepts/execution/reconciliation/ ; LEAN https://www.quantconnect.com/docs/v2/writing-algorithms/reality-modeling/key-concepts and https://www.quantconnect.com/docs/v2/writing-algorithms/reality-modeling/trade-fills/key-concepts . Verify actual versions/licensing before adoption.
- Xiaoye Jin (2022), Performance of intraday technical trading in China's gold market, J. Int. Financial Markets, Institutions and Money 76, 101481, https://doi.org/10.1016/j.intfin.2021.101481 ; abstract covers 5-min Shanghai futures data 2018–2021 and warns that persistent OOS technical-rule profits are difficult after costs and data-snooping controls. This is a relevant negative result, not a universal impossibility theorem.
- Momentum paper https://doi.org/10.1016/j.jfineco.2011.11.003 studies multi-asset futures and horizons of one to twelve months, not H1 gold. Volatility management working paper https://www.nber.org/papers/w22208 motivates risk scaling. PBO published evidence https://escholarship.org/uc/item/4w1110bb and DSR https://ssrn.com/abstract=2460551 explain selection bias and uncertainty. WGC GRAM https://www.gold.org/goldhub/tools/gold-return-attribution-model is contextual weekly/monthly attribution rather than a trading predictor.
- Data access candidates: see [03](03-market-data.md). Named commercial product sources: see [13](13-competitor-research.md).

Evidence limitation: PDF-indexed text was retrieved for PMEX rulebook/contract/notice and SBP advisory; direct PDF retrieval and screenshot inspection were unavailable in the research environment. Confirm original current documents directly with the issuer before release. No authenticated platform, datasets, product binaries or broker statements were obtained.

See [the follow-up market check](20-market-decision.md) for direct seller, regulator, exchange and engineering links. Public descriptions establish neither performance nor permission.
