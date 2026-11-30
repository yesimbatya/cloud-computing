# Method and data rules

This is the finance method behind every number in `results/edgar_20y/`. The code is in `core/`; the pandas runner and the Spark job both call the same functions.

## 1. Data

| | Source | Notes |
|---|---|---|
| Filings | SEC EDGAR submissions API (`data.sec.gov`), built by `scripts/fetch_edgar_dataset.py` | Form 8-K only; 8-K/A amendments excluded. One row per filing item. |
| Prices | Yahoo Finance through `yfinance`, `auto_adjust=True` | Daily adjusted close (splits and dividends), same basis for stocks and SPY |
| Market | SPY (S&P 500 ETF) | Defines both the market return and the trading calendar |
| Companies | 30 well-known companies across all sectors (the dashboard portfolio), plus the largest companies in the SEC's `company_tickers.json` up to 300 | Today's companies and today's tickers |

The snapshot in `data/edgar_20y/` was built on 15 Nov 2026: 300 companies with prices, 229 of them with 8-Ks (the other 71 are foreign issuers such as ASML, Toyota and Shell, which report events on Form 6-K, not 8-K), 60,792 filings, 77,715 filing items, 27 item codes, filings from 3 Jan 2005 (first day 0) to 13 Nov 2026, prices to 13 Nov 2026. `SNAPSHOT.json` records the counts per item code.

Item 9.01 (financial statements and exhibits) is attached to most filings and is not news by itself, so it is not counted as a kind of news. A filing that reports several items counts once in each of those item groups, and never twice in the same group. Every item of a filing receives the filing's reaction, so items that often arrive with results (2.02) partly carry an earnings effect: 22.9% of 7.01 filings and 36.7% of 2.05 filings also report 2.02. `bench/robustness.py` repeats the next-day statistics on single-item filings (`results/edgar_20y/robustness.csv`).

## 2. Day 0

The market can react to a filing only once it is public during trading hours.

1. EDGAR's `acceptanceDateTime` is in UTC. `fetch_edgar_dataset.py` checked this against the "Accepted" time on EDGAR's index pages (New York time) when it built the data; `SNAPSHOT.json` records `"acceptance_time_zone": "UTC"`.
2. The time is converted to New York time (`core/day0.py`, `day0_from_timestamp`):
   - accepted before 16:00 on a trading day, including pre-market: day 0 is that day;
   - accepted at or after 16:00, or on a weekend or holiday: day 0 is the next trading day.
3. Trading days are the dates on which SPY has a price, so weekends and holidays need no list.

Half-day closes (13:00) are treated as 16:00, so a filing accepted between 13:00 and 16:00 on a half-day gets that day as day 0, one day early (a few days a year). `day0_from_session` handles sources that already supply trading-session fields; it is kept and tested but not used for `data/edgar_20y`.

Example: Alphabet's results were accepted at 16:01 New York time on Wednesday 28 Oct 2026, after the close, so day 0 is Thursday 29 Oct 2026.

## 3. Reactions

For adjusted close $P_t$:

$$r_t = P_t / P_{t-1} - 1,\qquad AR_t = r^{stock}_t - r^{SPY}_t,\qquad CAR[0,k] = \sum_{t=0}^{k} AR_t$$

1. The CAR is a **sum** of daily abnormal returns, not a compounded return.
2. Windows: $k = 1$ ("next day", 2 trading days), $k = 5$ ("one week", 6 days) and $k = 20$ ("one month", 21 days).
3. Example: stock +3%, SPY +1% gives AR +2%; next day stock −1%, SPY −0.5% gives AR −0.5%; so CAR[0,1] = +1.5%.
4. A missing price makes that day's and the next day's return missing. Prices are never filled forward and returns never bridge a gap.

Every reaction gets a status, so nothing is dropped silently:

| Status | Meaning | Count in `data/edgar_20y` |
|---|---|---|
| complete | every day in the window has an abnormal return | 229,761 |
| pending | the window ends after the last price date; a later refresh completes it | 477 |
| dropped | no day 0, a missing price in the window (2,160), or the stock closed under $1 the day before day 0 (747) | 2,907 |

The $1 rule uses the adjusted close, so a stock that later split many times can be excluded in its early years.

## 4. Statistics (the yardstick)

`core/stats.py` summarises complete reactions per item code and window (27 × 3 = 81 rows):

1. $n$, mean CAR (direction), median, mean $|CAR|$ (size of the move), share positive;
2. standard error $s/\sqrt{n}$, a normal-approximation 95% interval $\bar{x} \pm 1.96\,s/\sqrt{n}$, and $t = \bar{x}/(s/\sqrt{n})$;
3. groups with $n < 30$ are flagged as small samples (21 of 81).

The intervals assume independent cases. Filings by the same company, or in the same week, overlap, so the intervals are too narrow. `robustness.csv` also gives $t$ with standard errors clustered by company: for results filings 5.8 instead of 7.4. A $t$-value is not a forecast.

## 5. What the dashboard shows

1. **Usual move** for a kind of news: the median $|CAR[0,5]|$ of past cases (3.5% for results filings). The median is used on screen because one extreme case cannot distort it; the report's tables use the mean $|CAR|$ from the statistics table.
2. **How unusual a move is:** the share of past cases of the same kind with a smaller $|CAR|$ in the same window. Example: Alphabet's results were accepted at 16:01 New York time on 28 Oct 2026, so day 0 is 29 Oct; its CAR[0,1] of −11.9% (known after the close on 30 Oct) was larger in size than 95% of the 18,046 earlier results filings whose one-month window had finished by 30 Oct.
3. **Filing titles:** results filings are labelled with the month they were reported (for example "reported Oct 2026"), not a fiscal quarter, because fiscal years differ by company.
4. **No look-ahead:** for a chosen date, past cases include only filings whose one-month window had finished by that date, and a filing's own reaction uses prices only up to that date. A test checks this.

## 6. Raw price changes vs market-adjusted (Q3)

`python -m bench.raw_vs_adjusted` reruns the same pipeline with SPY held flat, which gives raw price changes, and compares them with the adjusted results (`results/edgar_20y/raw_vs_adjusted.csv`):

1. Over one month, raw changes overstate the average reaction about 2 to 6 times for the eight largest kinds of news, and show the stock rising after 59–60% of filings, against 50–54% after adjustment. The difference is the market's general rise from 2005 to 2026.
2. The raw mean exceeds the adjusted mean by 0.8–1.4 percentage points for each of these kinds, close to SPY's average one-month return over the period (1.0%).
3. The spread (standard deviation) is lower after adjustment in 72 of the 81 groups, and in all 24 groups with at least 1,000 cases. This is largely expected, since stocks move with the market.

## 7. Published context

Lerman and Livnat, *The new Form 8-K disclosures*, Review of Accounting Studies 15 (2010), doi:10.1007/s11142-009-9114-7, find abnormal trading volume and return volatility around 8-K items after the SEC's 2004 rule change. Our finding that results filings (2.02) move prices most is consistent with this. Our sample, one-for-one market adjustment and windows differ from theirs, so this is consistency, not a replication.

## 8. Limitations

1. **Survivorship bias:** today's 300 large companies and today's tickers.
2. **Market-adjusted return model:** every stock is assumed to move one-for-one with SPY (no per-stock market model is estimated).
3. **Daily prices:** filings at 16:05 and 08:00 the next morning share a day 0; intraday reactions are invisible.
4. **Kind of news only:** the filing text is not read, so item 5.02 mixes planned retirements and sudden dismissals.
5. **Overlapping cases:** see section 4.
6. **No causal claim:** a move after a filing is not proof that the filing caused it.
7. **Ranking ignores each stock's own volatility:** every move is ranked against all companies, although a megacap's normal moves are smaller.
