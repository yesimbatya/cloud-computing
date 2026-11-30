"""Cumulative abnormal return (CAR) for one filing and one window."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .calendar import TradingCalendar

COMPLETE, PENDING, DROPPED = "complete", "pending", "dropped"
MIN_PRICE = 1.0  # stocks under $1 on the day before day 0 are excluded


@dataclass(frozen=True)
class CarResult:
    value: float | None
    status: str
    drop_reason: str | None = None


def car(ar: pd.Series, day0, window: int, calendar: TradingCalendar, prev_close) -> CarResult:
    """CAR[0, window] = sum of abnormal returns over trading days 0..window.

    complete: every day in the window has an abnormal return.
    pending:  the window ends after the last date we have prices for (filled in at a later refresh).
    dropped:  no day 0, a missing price, or a penny stock.
    """
    if day0 is None or pd.isna(day0):
        return CarResult(None, DROPPED, "no_day0")
    if prev_close is None or pd.isna(prev_close):
        return CarResult(None, DROPPED, "missing_price")
    if prev_close < MIN_PRICE:
        return CarResult(None, DROPPED, "penny_stock")
    days = calendar.window(day0, window)
    if days is None:
        return CarResult(None, PENDING)
    values = ar.reindex(days)
    if values.isna().any():
        return CarResult(None, DROPPED, "missing_price")
    return CarResult(float(values.sum()), COMPLETE)
