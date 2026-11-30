import pandas as pd
import pytest

from core.calendar import TradingCalendar
from core.day0 import day0_from_session, day0_from_timestamp

NY = "America/New_York"
DATES = ["2024-07-01", "2024-07-02", "2024-07-03", "2024-07-05", "2024-07-08", "2024-07-09"]


@pytest.fixture
def cal():
    return TradingCalendar(DATES)


def ny(s):
    return pd.Timestamp(s, tz=NY)


# --- historical filings: use the dataset's session fields -------------------

def test_filed_during_session_is_same_day(cal):
    d = day0_from_session(True, ny("2024-07-02 11:00"), ny("2024-07-03 09:30"), cal)
    assert d == pd.Timestamp("2024-07-02")


def test_filed_after_close_uses_next_open(cal):
    d = day0_from_session(False, ny("2024-07-02 17:30"), ny("2024-07-03 09:30"), cal)
    assert d == pd.Timestamp("2024-07-03")


def test_friday_after_close_is_monday(cal):
    d = day0_from_session(False, ny("2024-07-05 16:30"), ny("2024-07-08 09:30"), cal)
    assert d == pd.Timestamp("2024-07-08")


def test_eve_of_holiday_is_first_day_after_holiday(cal):
    d = day0_from_session(False, ny("2024-07-03 18:00"), ny("2024-07-05 09:30"), cal)
    assert d == pd.Timestamp("2024-07-05")


def test_next_open_given_in_utc(cal):
    d = day0_from_session(False, ny("2024-07-02 17:30"), pd.Timestamp("2024-07-03 13:30", tz="UTC"), cal)
    assert d == pd.Timestamp("2024-07-03")


def test_next_open_on_a_non_trading_day_snaps_forward(cal):
    d = day0_from_session(False, ny("2024-07-05 17:00"), ny("2024-07-06 09:30"), cal)
    assert d == pd.Timestamp("2024-07-08")


# --- live filings: only an acceptance timestamp is available ----------------

def test_timestamp_during_hours_is_same_day(cal):
    assert day0_from_timestamp(ny("2024-07-02 11:00"), cal) == pd.Timestamp("2024-07-02")


def test_timestamp_before_open_is_same_day(cal):
    assert day0_from_timestamp(ny("2024-07-02 07:00"), cal) == pd.Timestamp("2024-07-02")


def test_timestamp_at_close_counts_as_after_close(cal):
    assert day0_from_timestamp(ny("2024-07-02 16:00"), cal) == pd.Timestamp("2024-07-03")


def test_timestamp_on_weekend_is_monday(cal):
    assert day0_from_timestamp(ny("2024-07-06 10:00"), cal) == pd.Timestamp("2024-07-08")


def test_timestamp_in_utc_is_converted_to_new_york(cal):
    # 21:00 UTC = 17:00 New York time (summer), after the close.
    assert day0_from_timestamp(pd.Timestamp("2024-07-02 21:00", tz="UTC"), cal) == pd.Timestamp("2024-07-03")


def test_timestamp_without_time_zone_is_rejected(cal):
    with pytest.raises(ValueError):
        day0_from_timestamp(pd.Timestamp("2024-07-02 11:00"), cal)
