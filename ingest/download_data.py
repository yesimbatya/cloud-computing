"""Download daily adjusted closing prices from Yahoo Finance (used by fetch_edgar_dataset and refresh_live)."""
from __future__ import annotations

import time

import pandas as pd


def download_prices(tickers, start, end, chunk=200) -> pd.DataFrame:
    import yfinance as yf

    frames = []
    tickers = sorted(set(tickers) | {"SPY"})
    for i in range(0, len(tickers), chunk):
        batch = tickers[i : i + chunk]
        data = yf.download(batch, start=start, end=end, auto_adjust=True, progress=False, threads=True)["Close"]
        if isinstance(data, pd.Series):
            data = data.to_frame(batch[0])
        long = data.stack().rename("adj_close").reset_index()
        long.columns = ["date", "ticker", "adj_close"]
        frames.append(long)
        time.sleep(2)
    return pd.concat(frames, ignore_index=True)
