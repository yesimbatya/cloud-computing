import pandas as pd
import pytest

from core.calendar import TradingCalendar

# Week of 1 July 2024. Thursday 4 July is a US market holiday, so it is missing
# from the SPY dates, exactly as it would be in real data.
DATES = ["2024-07-01", "2024-07-02", "2024-07-03", "2024-07-05", "2024-07-08", "2024-07-09"]


def ts(s):
    return pd.Timestamp(s)


@pytest.fixture
def cal():
    return TradingCalendar(DATES)


def test_is_trading_day(cal):
    assert cal.is_trading_day(ts("2024-07-03"))
    assert not cal.is_trading_day(ts("2024-07-04"))  # holiday
    assert not cal.is_trading_day(ts("2024-07-06"))  # Saturday


def test_next_trading_day_skips_holiday(cal):
    assert cal.next_trading_day(ts("2024-07-03")) == ts("2024-07-05")


def test_next_trading_day_skips_weekend(cal):
    assert cal.next_trading_day(ts("2024-07-05")) == ts("2024-07-08")


def test_next_trading_day_past_end_is_none(cal):
    assert cal.next_trading_day(ts("2024-07-09")) is None


def test_on_or_after_keeps_a_trading_day(cal):
    assert cal.on_or_after(ts("2024-07-02")) == ts("2024-07-02")
    assert cal.on_or_after(ts("2024-07-06")) == ts("2024-07-08")


def test_previous_trading_day(cal):
    assert cal.previous_trading_day(ts("2024-07-05")) == ts("2024-07-03")
    assert cal.previous_trading_day(ts("2024-07-01")) is None


def test_window_returns_k_plus_one_trading_days(cal):
    assert list(cal.window(ts("2024-07-03"), 2)) == [ts("2024-07-03"), ts("2024-07-05"), ts("2024-07-08")]


def test_window_past_end_of_calendar_is_none(cal):
    assert cal.window(ts("2024-07-08"), 5) is None


def test_window_must_start_on_a_trading_day(cal):
    with pytest.raises(ValueError):
        cal.window(ts("2024-07-04"), 1)


def test_input_order_and_duplicates_do_not_matter():
    cal = TradingCalendar(["2024-07-03", "2024-07-01", "2024-07-03", "2024-07-02"])
    assert list(cal.days) == [ts("2024-07-01"), ts("2024-07-02"), ts("2024-07-03")]
