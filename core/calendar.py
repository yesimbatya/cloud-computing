"""Trading days, taken from the dates on which the market index (SPY) has a price.

Weekends and market holidays are simply the dates that are missing, so no
holiday list is needed.
"""
from __future__ import annotations

import pandas as pd


def _day(value) -> pd.Timestamp:
    return pd.Timestamp(value).normalize()


class TradingCalendar:
    def __init__(self, dates):
        idx = pd.DatetimeIndex(pd.to_datetime(list(dates))).normalize()
        self._days = idx.unique().sort_values()

    @property
    def days(self) -> pd.DatetimeIndex:
        return self._days

    def is_trading_day(self, day) -> bool:
        return _day(day) in self._days

    def on_or_after(self, day):
        """The trading day itself, or the first one after it."""
        pos = self._days.searchsorted(_day(day), side="left")
        return self._days[pos] if pos < len(self._days) else None

    def next_trading_day(self, day):
        """The first trading day strictly after `day`."""
        pos = self._days.searchsorted(_day(day), side="right")
        return self._days[pos] if pos < len(self._days) else None

    def previous_trading_day(self, day):
        """The last trading day strictly before `day`."""
        pos = self._days.searchsorted(_day(day), side="left")
        return self._days[pos - 1] if pos > 0 else None

    def window(self, day0, k: int):
        """Trading days 0..k starting at day0, or None if the data ends first."""
        start = self._days.searchsorted(_day(day0), side="left")
        if start >= len(self._days) or self._days[start] != _day(day0):
            raise ValueError(f"day 0 must be a trading day, got {day0}")
        end = start + k
        if end >= len(self._days):
            return None
        return self._days[start : end + 1]
