"""Q3: does removing the market's move matter? Raw price changes vs market-adjusted CARs, per item code and window.

    python -m bench.raw_vs_adjusted --data data/edgar_20y --out results/edgar_20y/raw_vs_adjusted.csv

The raw run reuses the unchanged pipeline with SPY's price held flat, so the market return is zero and
each "abnormal" return is the stock's own return. Calendar, day 0 and exclusions are identical.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from core.pipeline import compute_cars
from core.stats import item_stats


def summary(cars):
    s = item_stats(cars)
    s["sd"] = s.std_error * np.sqrt(s.n)
    return s[["item_code", "window_days", "n", "mean_car", "mean_abs_car", "pct_positive", "sd"]]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", type=Path, default=Path("data/edgar_20y"))
    p.add_argument("--out", type=Path, default=Path("results/edgar_20y/raw_vs_adjusted.csv"))
    args = p.parse_args(argv)
    filings = pd.read_parquet(args.data / "filing_items.parquet")
    prices = pd.read_parquet(args.data / "prices.parquet")[["date", "ticker", "adj_close"]]
    flat = prices.copy()
    flat.loc[flat.ticker == "SPY", "adj_close"] = 100.0
    adjusted, raw = summary(compute_cars(filings, prices)), summary(compute_cars(filings, flat))
    both = raw.merge(adjusted, on=["item_code", "window_days"], suffixes=("_raw", "_adjusted"))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    both.to_csv(args.out, index=False)
    big = both[both.n_adjusted >= 1000]
    month = both[(both.window_days == 20) & (both.n_adjusted >= 1000)]
    print(json.dumps({
        "groups": len(both),
        "sd_lower_after_adjustment": int((both.sd_adjusted < both.sd_raw).sum()),
        "groups_with_n_at_least_1000": len(big),
        "of_those_sd_lower": int((big.sd_adjusted < big.sd_raw).sum()),
        "one_month_raw_over_adjusted_mean": [round(float(x), 2) for x in (month.mean_car_raw / month.mean_car_adjusted)],
        "one_month_share_rose_raw": [round(float(x) * 100, 1) for x in month.pct_positive_raw],
        "one_month_share_rose_adjusted": [round(float(x) * 100, 1) for x in month.pct_positive_adjusted],
    }, indent=2))


if __name__ == "__main__":
    main()
