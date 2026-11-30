"""Check Q1: the Spark job gives exactly the same numbers as the pandas reference."""
import pandas as pd
import pytest

from core.pipeline import compute_cars
from core.stats import item_stats
from runners.spark_batch import run
from scripts.make_sample_data import make
from storage.files import write_parquet
from tests.unit.test_pipeline import filings as golden_filings
from tests.unit.test_pipeline import prices as golden_prices

pytestmark = pytest.mark.integration
KEY = ["accession_no", "item_code", "window_days"]


def _write(tmp_path, filings, prices):
    write_parquet(filings, tmp_path / "filing_items.parquet")
    write_parquet(prices, tmp_path / "prices.parquet")


def _tidy(df: pd.DataFrame) -> pd.DataFrame:
    df = df.assign(day0=pd.to_datetime(df["day0"]).astype("datetime64[ns]"), drop_reason=df["drop_reason"].astype(object))
    df["drop_reason"] = df["drop_reason"].where(df["drop_reason"].notna(), None)  # None and NaN both mean "no reason"
    return df.sort_values(KEY).reset_index(drop=True)


def _same(spark_df: pd.DataFrame, pandas_df: pd.DataFrame):
    a, b = _tidy(spark_df), _tidy(pandas_df)
    pd.testing.assert_frame_equal(a, b, check_dtype=False, check_exact=False, rtol=1e-9)


def test_golden_fixture_matches_pandas(spark, tmp_path):
    _write(tmp_path, golden_filings(), golden_prices())
    cars, _ = run(spark, tmp_path, windows=(1, 2))
    _same(cars.toPandas(), compute_cars(golden_filings(), golden_prices(), windows=(1, 2)))


def test_sample_data_matches_pandas(spark, tmp_path):
    filings, prices = make(n_filings=400)
    _write(tmp_path, filings, prices)
    cars, stats = run(spark, tmp_path)
    expected = compute_cars(filings, prices)
    _same(cars.toPandas(), expected)

    got = stats.toPandas().sort_values(["item_code", "window_days"]).reset_index(drop=True)
    want = item_stats(expected).sort_values(["item_code", "window_days"]).reset_index(drop=True)
    pd.testing.assert_frame_equal(got, want, check_dtype=False, check_exact=False, rtol=1e-9)
