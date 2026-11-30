import math

import pandas as pd
import pytest

from core.stats import STATS_COLUMNS, item_stats


def cars(values, item="2.02", window=1, status="complete"):
    return pd.DataFrame({"item_code": item, "window_days": window, "car": values, "status": status})


def test_known_values():
    df = pd.concat([cars([0.01, -0.01, 0.03]), cars([0.5], status="pending")])
    row = item_stats(df).iloc[0]
    assert row["n"] == 3  # the pending row is excluded
    assert row["mean_car"] == pytest.approx(0.01)
    assert row["median_car"] == pytest.approx(0.01)
    assert row["mean_abs_car"] == pytest.approx(0.05 / 3)
    assert row["pct_positive"] == pytest.approx(2 / 3)
    # sd = 0.02, so t = 0.01 / (0.02 / sqrt(3))
    assert row["t_stat"] == pytest.approx(0.01 / (0.02 / math.sqrt(3)))
    assert bool(row["small_sample"]) is True


def test_thirty_filings_is_not_a_small_sample():
    row = item_stats(cars([0.01 * (i % 3) for i in range(30)])).iloc[0]
    assert bool(row["small_sample"]) is False


def test_one_filing_has_no_t_statistic():
    assert math.isnan(item_stats(cars([0.02])).iloc[0]["t_stat"])


def test_one_row_per_item_and_window():
    df = pd.concat([cars([0.01, 0.02]), cars([0.03], window=5), cars([0.04], item="5.02")])
    out = item_stats(df)
    assert list(out.columns) == STATS_COLUMNS
    assert len(out) == 3


def test_no_complete_rows_gives_empty_table():
    out = item_stats(cars([0.1], status="pending"))
    assert out.empty and list(out.columns) == STATS_COLUMNS
