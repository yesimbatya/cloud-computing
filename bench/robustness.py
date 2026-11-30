"""Checks on the batch results that do not reuse the pipeline's own code.

    python -m bench.robustness --data data/edgar_20y --results results/edgar_20y

1. Independent recomputation: CAR from raw adjusted closes with plain pandas, for a random sample
   of complete reactions, compared with the stored result.
2. Item overlap: how often each item code shares a filing with 2.02 (quarterly results).
3. Single-item filings: the next-day statistics again, using only filings that carry one item.
4. Company-clustered t-statistic next to the ordinary one, since filings by one company are not independent.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from core.stats import item_stats


def independent_check(prices: pd.DataFrame, cars: pd.DataFrame, n: int, seed: int) -> dict:
    close = prices.pivot(index="date", columns="ticker", values="adj_close").sort_index()
    ret = close.pct_change(fill_method=None)
    days = list(close.index)
    pos = {d: i for i, d in enumerate(days)}
    sample = cars[cars.status == "complete"].sample(n, random_state=seed)
    diffs = []
    for row in sample.itertuples():
        i = pos[pd.Timestamp(row.day0)]
        window = days[i:i + row.window_days + 1]
        own = (ret.loc[window, row.ticker] - ret.loc[window, "SPY"]).sum()
        diffs.append(abs(own - row.car))
    diffs = np.array(diffs)
    return {"checked": int(n), "seed": seed, "max_abs_difference": float(diffs.max()),
            "over_1e-9": int((diffs > 1e-9).sum())}


def clustered_t(g: pd.DataFrame) -> float:
    """Mean over its standard error, with errors clustered by company."""
    v = g.car.astype(float)
    resid = (v - v.mean()).groupby(g.ticker).sum()
    k, n = len(resid), len(v)
    if k < 2:
        return float("nan")
    se = np.sqrt((resid ** 2).sum() * k / (k - 1)) / n
    return float(v.mean() / se)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", type=Path, default=Path("data/edgar_20y"))
    p.add_argument("--results", type=Path, default=Path("results/edgar_20y"))
    p.add_argument("--sample", type=int, default=500)
    p.add_argument("--seed", type=int, default=1)
    args = p.parse_args(argv)

    filings = pd.read_parquet(args.data / "filing_items.parquet")
    prices = pd.read_parquet(args.data / "prices.parquet")[["date", "ticker", "adj_close"]]
    cars = pd.read_parquet(args.results / "pandas" / "car_results.parquet")

    check = independent_check(prices, cars, args.sample, args.seed)

    items = filings.groupby("accession_no").item_code.apply(frozenset)
    overlap = {}
    for code in sorted(filings.item_code.unique()):
        has = items[items.apply(lambda s: code in s)]
        overlap[code] = {"filings": int(len(has)),
                         "share_with_2.02": float(has.apply(lambda s: "2.02" in s and code != "2.02").mean())}

    single = set(items[items.apply(len) == 1].index)
    next_day = cars[cars.window_days == 1]
    full = item_stats(next_day).set_index("item_code")
    alone = item_stats(next_day[next_day.accession_no.isin(single)]).set_index("item_code")
    done = next_day[next_day.status == "complete"]
    rows = []
    for code in full.index:
        g = done[done.item_code == code]
        rows.append({
            "item_code": code,
            "n_all": int(full.loc[code, "n"]), "mean_all": full.loc[code, "mean_car"],
            "mean_abs_all": full.loc[code, "mean_abs_car"], "t_all": full.loc[code, "t_stat"],
            "t_clustered_by_company": clustered_t(g),
            "n_single_item": int(alone.loc[code, "n"]) if code in alone.index else 0,
            "mean_single_item": alone.loc[code, "mean_car"] if code in alone.index else np.nan,
            "mean_abs_single_item": alone.loc[code, "mean_abs_car"] if code in alone.index else np.nan,
            "share_with_2.02": overlap[code]["share_with_2.02"],
        })
    table = pd.DataFrame(rows)
    table.to_csv(args.results / "robustness.csv", index=False)
    out = {"independent_check": check, "single_item_filings": len(single), "filings": int(len(items))}
    (args.results / "robustness.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))
    print(table.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
