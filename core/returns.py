"""Daily returns and market-adjusted (abnormal) returns."""
from __future__ import annotations

import pandas as pd


def daily_returns(prices: pd.Series) -> pd.Series:
    """r(t) = P(t) / P(t-1) - 1. The first day has no return; a missing price gives a missing return."""
    s = prices.sort_index().astype(float)
    return (s / s.shift(1) - 1).iloc[1:]


def abnormal_returns(stock: pd.Series, market: pd.Series) -> pd.Series:
    """AR(t) = stock return - market return, on dates where the market has a return."""
    common = stock.index.intersection(market.index)
    return stock.loc[common] - market.loc[common]
