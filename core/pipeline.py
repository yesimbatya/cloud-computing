"""Turn filings and prices into CAR rows. Pure pandas: no Spark, no files, no database.

`cars_for_ticker` is the function Spark runs for each ticker (applyInPandas),
and `compute_cars` runs the same function in a single process.
"""
from __future__ import annotations

import pandas as pd

from .calendar import TradingCalendar
from .car import car
from .returns import abnormal_returns, daily_returns

MARKET_TICKER = "SPY"
WINDOWS = (1, 5, 20)
RESULT_COLUMNS = ["accession_no", "item_code", "ticker", "day0", "window_days", "car", "status", "drop_reason"]


def market_returns(prices: pd.DataFrame, market_ticker: str = MARKET_TICKER):
    """Market returns and the trading calendar, both from the market index's prices."""
    market = prices[prices["ticker"] == market_ticker].set_index("date")["adj_close"]
    calendar = TradingCalendar(market.index)
    return daily_returns(market.reindex(calendar.days)), calendar


def cars_for_ticker(
    filings: pd.DataFrame,
    stock_prices: pd.DataFrame,
    market_ret: pd.Series,
    calendar: TradingCalendar,
    windows=WINDOWS,
) -> pd.DataFrame:
    """CAR rows for every filing of one ticker."""
    filings = filings.drop_duplicates()
    if filings.duplicated(["accession_no", "item_code"]).any():
        raise ValueError("conflicting filing item identity")
    stock_prices = validate_prices(stock_prices)
    close = stock_prices.set_index("date")["adj_close"].astype(float)
    close = close[~close.index.duplicated()].reindex(calendar.days)
    ar = abnormal_returns(daily_returns(close), market_ret)

    rows = []
    for f in filings.itertuples(index=False):
        day0 = None if pd.isna(f.day0) else pd.Timestamp(f.day0)
        prev_day = calendar.previous_trading_day(day0) if day0 is not None else None
        prev_close = close.get(prev_day) if prev_day is not None else None
        for k in windows:
            r = car(ar, day0, k, calendar, prev_close)
            rows.append((f.accession_no, f.item_code, f.ticker, day0, k, r.value, r.status, r.drop_reason))
    out = pd.DataFrame(rows, columns=RESULT_COLUMNS)
    out["car"] = out["car"].astype(float)  # missing CAR is NaN, as in Spark
    return out


def compute_cars(filings: pd.DataFrame, prices: pd.DataFrame, market_ticker=MARKET_TICKER, windows=WINDOWS):
    """Single-process version of the batch job. Filings without a ticker are left out."""
    filings = filings.drop_duplicates()
    if filings.duplicated(["accession_no", "item_code"]).any():
        raise ValueError("conflicting filing item identity")
    prices = validate_prices(prices)
    market_ret, calendar = market_returns(prices, market_ticker)
    price_groups = {t: g for t, g in prices.groupby("ticker")}
    empty = prices.iloc[0:0]
    parts = [
        cars_for_ticker(group, price_groups.get(ticker, empty), market_ret, calendar, windows)
        for ticker, group in filings.dropna(subset=["ticker"]).groupby("ticker", sort=False)
    ]
    if not parts:
        return pd.DataFrame(columns=RESULT_COLUMNS)
    return pd.concat(parts, ignore_index=True)


def validate_prices(prices):
    prices = prices.drop_duplicates()
    if prices.duplicated(["ticker", "date"]).any():
        raise ValueError("conflicting price rows for ticker/date")
    import numpy as np
    valid = prices.adj_close.dropna().astype(float)
    if ((valid <= 0) | ~np.isfinite(valid)).any():
        raise ValueError("price must be finite and positive")
    return prices
