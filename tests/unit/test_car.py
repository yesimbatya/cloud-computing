import pandas as pd
import pytest

from core.calendar import TradingCalendar
from core.car import COMPLETE, DROPPED, PENDING, car

DATES = ["2024-07-01", "2024-07-02", "2024-07-03", "2024-07-05", "2024-07-08", "2024-07-09"]
CAL = TradingCalendar(DATES)
D = CAL.days


def test_worked_example_from_the_deck():
    # Day 0: stock +3.0%, market +1.0% -> AR +2.0%. Day 1: -1.0% vs -0.5% -> AR -0.5%.
    ar = pd.Series([0.020, -0.005], index=D[1:3])
    result = car(ar, day0=D[1], window=1, calendar=CAL, prev_close=50.0)
    assert result.status == COMPLETE
    assert result.value == pytest.approx(0.015)
    assert result.drop_reason is None


def test_window_ending_after_last_price_date_is_pending():
    ar = pd.Series(0.01, index=D)
    result = car(ar, day0=D[4], window=5, calendar=CAL, prev_close=50.0)
    assert result.status == PENDING
    assert result.value is None


def test_missing_abnormal_return_inside_window_is_dropped():
    ar = pd.Series([0.02], index=D[1:2])  # day 1 missing
    result = car(ar, day0=D[1], window=1, calendar=CAL, prev_close=50.0)
    assert (result.status, result.drop_reason) == (DROPPED, "missing_price")


def test_penny_stock_is_dropped():
    ar = pd.Series(0.01, index=D)
    result = car(ar, day0=D[1], window=1, calendar=CAL, prev_close=0.80)
    assert (result.status, result.drop_reason) == (DROPPED, "penny_stock")


def test_missing_price_before_day0_is_dropped():
    ar = pd.Series(0.01, index=D)
    result = car(ar, day0=D[1], window=1, calendar=CAL, prev_close=None)
    assert (result.status, result.drop_reason) == (DROPPED, "missing_price")


def test_missing_day0_is_dropped():
    result = car(pd.Series(dtype=float), day0=None, window=1, calendar=CAL, prev_close=50.0)
    assert (result.status, result.drop_reason) == (DROPPED, "no_day0")
