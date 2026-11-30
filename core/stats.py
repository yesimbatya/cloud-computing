"""Summary statistics per 8-K item code and window, from complete CARs only."""
from __future__ import annotations

import math

import pandas as pd
import numpy as np

MIN_SAMPLE = 30
STATS_COLUMNS = [
    "item_code", "window_days", "n", "mean_car", "median_car",
    "mean_abs_car", "pct_positive", "t_stat", "small_sample", "std_error", "ci95_low", "ci95_high",
]


def item_stats(cars: pd.DataFrame) -> pd.DataFrame:
    """n, mean, median, mean of |CAR| (size of the move), share positive, t = mean / (sd / sqrt(n))."""
    done = cars[(cars["status"] == "complete") & np.isfinite(cars["car"].astype(float))]
    if "accession_no" in done:
        done = done.drop_duplicates()
        if done.duplicated(["accession_no", "item_code", "window_days"]).any():
            raise ValueError("conflicting CAR rows")
    rows = []
    for (code, window), g in done.groupby(["item_code", "window_days"], sort=True):
        v = g["car"].astype(float)
        n = len(v)
        mean = v.mean()
        sd = v.std(ddof=1) if n > 1 else float("nan")
        t = mean / (sd / math.sqrt(n)) if n > 1 and sd > 0 else float("nan")
        se = sd / math.sqrt(n) if n > 1 else float("nan")
        rows.append((code, int(window), n, mean, v.median(), v.abs().mean(), (v > 0).mean(), t, n < MIN_SAMPLE, se, mean - 1.96 * se, mean + 1.96 * se))
    return pd.DataFrame(rows, columns=STATS_COLUMNS)
