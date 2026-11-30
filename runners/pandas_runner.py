"""Single-process batch runner.

Two jobs: the correctness reference for the Spark job (check Q1) and the
baseline in experiment E1. It calls exactly the same core functions as Spark.

    python -m runners.pandas_runner --data data/sample --db
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

from core.pipeline import WINDOWS, compute_cars
from core.stats import item_stats
from storage.files import load_filings, load_prices, write_parquet, load_event_items


def run(data_dir: Path, windows=WINDOWS):
    filings = load_filings(data_dir / "filing_items.parquet")
    prices = load_prices(data_dir / "prices.parquet")
    cars = compute_cars(filings, prices, windows=windows)
    return cars, item_stats(cars)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("data/sample"))
    p.add_argument("--out", type=Path, help="write car_results/item_stats Parquet here")
    p.add_argument("--db", action="store_true", help="write results to PostgreSQL (DATABASE_URL)")
    p.add_argument("--label", default=None, help="data label shown in the app")
    args = p.parse_args(argv)

    start = time.perf_counter()
    cars, stats = run(args.data)
    seconds = time.perf_counter() - start
    print(f"pandas runner: {len(cars):,} CAR rows, {len(stats)} stat rows in {seconds:.2f} s")

    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        write_parquet(cars, args.out / "car_results.parquet")
        write_parquet(stats, args.out / "item_stats.parquet")
    if args.db:
        from runners.publish import publish

        events, scope = load_event_items(args.data)
        publish(cars, stats, args.label or _label(args.data), events=events, graph_scope=scope)


def _label(data_dir: Path) -> str:
    f = data_dir / "LABEL.txt"
    return f.read_text().strip() if f.exists() else str(data_dir)


if __name__ == "__main__":
    main()
