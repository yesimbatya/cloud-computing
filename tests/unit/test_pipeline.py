"""Golden fixture for check Q1: every expected number here was worked out by hand.

Prices (adjusted close):
            Jul-01  Jul-02  Jul-03  Jul-05  Jul-08  Jul-09
    SPY     100     101     101     101     101     101      returns: +1%, 0, 0, 0, 0
    AAA      50      51.5    51.5    52.53   52.53   52.53   returns: +3%, 0, +2%, 0, 0
    BBB       0.9     0.9     0.9     0.9     0.9     0.9    (penny stock)
    (CCC has no prices at all)

AAA abnormal returns: Jul-02 +2%, Jul-03 0, Jul-05 +2%, Jul-08 0, Jul-09 0.
F1 (AAA, day 0 = Jul-02): CAR[0,1] = 2% + 0 = 2%;  CAR[0,2] = 2% + 0 + 2% = 4%.
F4 (AAA, day 0 = Jul-08): CAR[0,1] = 0;  CAR[0,2] needs Jul-10, which is not in the data -> pending.
"""
import pandas as pd
import pytest

from core.pipeline import RESULT_COLUMNS, compute_cars

DATES = ["2024-07-01", "2024-07-02", "2024-07-03", "2024-07-05", "2024-07-08", "2024-07-09"]
CLOSES = {
    "SPY": [100, 101, 101, 101, 101, 101],
    "AAA": [50, 51.5, 51.5, 52.53, 52.53, 52.53],
    "BBB": [0.9] * 6,
}


def prices():
    rows = [(pd.Timestamp(d), t, float(p)) for t, ps in CLOSES.items() for d, p in zip(DATES, ps)]
    return pd.DataFrame(rows, columns=["date", "ticker", "adj_close"])


def filings():
    return pd.DataFrame(
        [
            ("F1", "2.02", "AAA", "2024-07-02"),
            ("F2", "5.02", "BBB", "2024-07-02"),
            ("F3", "1.01", "CCC", "2024-07-02"),
            ("F4", "1.01", "AAA", "2024-07-08"),
            ("F5", "1.01", None, "2024-07-02"),
        ],
        columns=["accession_no", "item_code", "ticker", "day0"],
    ).assign(day0=lambda d: pd.to_datetime(d.day0))


@pytest.fixture
def result():
    return compute_cars(filings(), prices(), windows=(1, 2)).set_index(["accession_no", "window_days"])


def test_output_columns():
    out = compute_cars(filings(), prices(), windows=(1,))
    assert list(out.columns) == RESULT_COLUMNS


def test_golden_values(result):
    assert result.loc[("F1", 1), "car"] == pytest.approx(0.02)
    assert result.loc[("F1", 2), "car"] == pytest.approx(0.04)
    assert result.loc[("F4", 1), "car"] == pytest.approx(0.0)


def test_statuses_and_reasons(result):
    assert result.loc[("F1", 2), "status"] == "complete"
    assert result.loc[("F4", 2), "status"] == "pending"
    assert result.loc[("F2", 1), "drop_reason"] == "penny_stock"
    assert result.loc[("F3", 1), "drop_reason"] == "missing_price"


def test_filing_without_ticker_is_left_out(result):
    # Unmapped filings are counted by the data-preparation step, not here.
    assert "F5" not in result.index.get_level_values(0)


def test_every_filing_with_a_ticker_gets_one_row_per_window(result):
    assert len(result) == 4 * 2
