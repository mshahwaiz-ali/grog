# Research reference register

Research reset 2026-12-31. Sources support feasibility or hypotheses, not GROG profitability. Recheck dated legal rules, contracts, software versions and commercial terms before implementation or release. No external dataset or broker credentials were acquired during the reset.

## Venue and regulatory primary sources

- State Bank of Pakistan, EPD Circular Letter No. 08 of 2022, 18 May 2022, offshore forex/margin/CFD trading platforms: https://www.sbp.org.pk/epd/2022/FECL8.htm . Read the operative circular and applicable Foreign Exchange Regulation Act provisions; no offshore funding workaround.
- Securities and Exchange Commission of Pakistan, public warnings regarding unauthorized online trading platforms, April 2025: https://www.secp.gov.pk/ (press releases and licensed entity registers). Confirm current rules and exact broker legal identity independently.
- Pakistan Mercantile Exchange, contract specifications, broker information and trading resources: https://www.pmex.com.pk/ ; demo terminal portal https://demotrade.pmex.com.pk/ . Obtain current gold contract specifications, account and automation permissions, execution and fee rules directly. Existence of demo portal does not prove authorized EA/API access.
- CME gold contract reference: https://www.cmegroup.com/markets/metals/precious/gold.html ; contract specifications illustrate instrument-specific economics, not PMEX or Pakistan eligibility.

## Technology primary sources

- MetaTrader 5 Linux installation: https://www.metatrader5.com/en/terminal/help/startworking/install_linux ; official Python terminal integration: https://www.mql5.com/en/docs/python_metatrader5 ; order handling: https://www.mql5.com/en/docs/trading/ordersend and https://www.mql5.com/en/docs/event_handlers/ontradetransaction . OrderSend acceptance is not proof of fill. The MT5 Python package distribution must be checked for host/platform support: https://pypi.org/project/MetaTrader5/ .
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
