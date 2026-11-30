"""Day 0: the first trading day on which the market could react to a filing."""
from __future__ import annotations

import pandas as pd

from .calendar import TradingCalendar

NY = "America/New_York"
CLOSE_HOUR = 16  # regular session closes at 16:00 New York time


def _new_york(ts) -> pd.Timestamp:
    ts = pd.Timestamp(ts)
    if ts.tzinfo is None:
        raise ValueError("timestamp must carry a time zone")
    return ts.tz_convert(NY)


def _date(ts) -> pd.Timestamp:
    return _new_york(ts).tz_localize(None).normalize()


def day0_from_session(filed_during_session: bool, accepted_at, next_open, calendar: TradingCalendar):
    """Historical filings. Uses the dataset's own session fields instead of our time-zone logic.

    filed_during_session: True when the dataset says the filing arrived during regular trading hours.
    next_open: the dataset's `next_regular_session_open`.
    """
    if filed_during_session:
        return calendar.on_or_after(_date(accepted_at))
    return calendar.on_or_after(_date(next_open))


def day0_from_timestamp(accepted_at, calendar: TradingCalendar):
    """Live filings, where only an acceptance timestamp is available.

    Before 16:00 New York time on a trading day (including pre-market) -> that day.
    At or after the close, or on a non-trading day -> the next trading day.
    """
    local = _new_york(accepted_at)
    day = local.tz_localize(None).normalize()
    if calendar.is_trading_day(day) and local.hour < CLOSE_HOUR:
        return day
    return calendar.next_trading_day(day)
