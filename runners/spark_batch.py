"""Batch layer on Spark: CAR for every filing, then statistics per item code.

Spark groups filings and prices by ticker (cogroup) and runs the same
`cars_for_ticker` function as the pandas runner on each group.

    python -m runners.spark_batch --data data/sample --cores 4 --db
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import pandas as pd
from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from core.pipeline import WINDOWS, cars_for_ticker, market_returns
from core.stats import item_stats
from storage.files import load_event_items, load_prices, normalize_filings, normalize_prices

CAR_SCHEMA = (
    "accession_no string, item_code string, ticker string, day0 date, window_days int, "
    "car double, status string, drop_reason string"
)
STATS_SCHEMA = (
    "item_code string, window_days int, n long, mean_car double, median_car double, "
    "mean_abs_car double, pct_positive double, t_stat double, small_sample boolean, std_error double, ci95_low double, ci95_high double"
)


def build_spark(cores: int, partitions: int) -> SparkSession:
    return (
        SparkSession.builder.master(f"local[{cores}]")
        .appName("impact-batch")
        .config("spark.sql.shuffle.partitions", partitions)
        .config("spark.sql.execution.arrow.pyspark.enabled", "true")
        .config("spark.ui.showConsoleProgress", "false")
        .getOrCreate()
    )


def run(spark: SparkSession, data_dir: Path, windows=WINDOWS):
    """Returns Spark DataFrames (car_results, item_stats). Nothing runs until an action."""
    market = load_prices(data_dir / "prices.parquet", tickers=["SPY"])
    market_ret, calendar = market_returns(market)  # small: shipped to every task

    filings = spark.read.parquet(str(data_dir / "filing_items.parquet")).where(F.col("ticker").isNotNull())
    prices = spark.read.parquet(str(data_dir / "prices.parquet")).select("date", "ticker", "adj_close")

    def per_ticker(f_pdf: pd.DataFrame, p_pdf: pd.DataFrame) -> pd.DataFrame:
        if f_pdf.empty:
            return pd.DataFrame(columns=CAR_SCHEMA_COLUMNS)
        out = cars_for_ticker(normalize_filings(f_pdf), normalize_prices(p_pdf), market_ret, calendar, windows)
        out["day0"] = pd.to_datetime(out["day0"]).dt.date
        return out

    cars = (
        filings.groupBy("ticker")
        .cogroup(prices.groupBy("ticker"))
        .applyInPandas(per_ticker, schema=CAR_SCHEMA)
    )
    stats = cars.groupBy("item_code", "window_days").applyInPandas(item_stats, schema=STATS_SCHEMA)
    return cars, stats


CAR_SCHEMA_COLUMNS = [c.split()[0] for c in CAR_SCHEMA.split(", ")]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("data/sample"))
    p.add_argument("--out", type=Path, default=Path("data/output"))
    p.add_argument("--cores", type=int, default=2)
    p.add_argument("--partitions", type=int, default=16)
    p.add_argument("--db", action="store_true", help="also load the results into PostgreSQL")
    p.add_argument("--label", default=None)
    args = p.parse_args(argv)

    spark = build_spark(args.cores, args.partitions)
    start = time.perf_counter()
    cars, stats = run(spark, args.data)
    cars = cars.cache()
    cars.write.mode("overwrite").parquet(str(args.out / "car_results"))
    stats.write.mode("overwrite").parquet(str(args.out / "item_stats"))
    seconds = time.perf_counter() - start
    print(f"spark batch: {cars.count():,} CAR rows in {seconds:.2f} s on {args.cores} cores")
    spark.stop()

    if args.db:
        from runners.pandas_runner import _label
        from runners.publish import publish

        events, scope = load_event_items(args.data)
        publish(
            pd.read_parquet(args.out / "car_results"),
            pd.read_parquet(args.out / "item_stats"),
            args.label or _label(args.data), events=events, graph_scope=scope,
        )


if __name__ == "__main__":
    main()
