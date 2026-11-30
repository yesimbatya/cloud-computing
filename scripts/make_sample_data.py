"""Generate a SYNTHETIC sample dataset for tests and an offline demo.

These are made-up companies (SYN01...) and simulated prices. They let the
whole pipeline run without internet. They are NOT real market results and
must never be presented as findings. Real data: scripts/fetch_edgar_dataset.py.

    python scripts/make_sample_data.py --out data/sample
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

from core.calendar import TradingCalendar
from core.day0 import day0_from_timestamp
from storage.files import write_parquet

# Simulated reaction on day 0 (mean, standard deviation). Day 1 adds a smaller echo.
EFFECTS = {
    "2.02": (0.000, 0.045),   # earnings: big moves, either direction
    "5.02": (-0.006, 0.025),  # executive change: slightly negative
    "1.01": (0.008, 0.020),   # material agreement: slightly positive
    "8.01": (0.000, 0.010),   # other events: small
    "7.01": (0.001, 0.008),
    "1.05": (-0.020, 0.030),  # cybersecurity incident: rare, negative
}
MIX = {"2.02": 0.35, "5.02": 0.20, "1.01": 0.20, "8.01": 0.15, "7.01": 0.08, "1.05": 0.02}


def make(seed=7, start="2023-01-03", end="2024-12-31", n_tickers=40, n_filings=1500):
    rng = np.random.default_rng(seed)
    holidays = USFederalHolidayCalendar().holidays(start, end)
    days = pd.bdate_range(start, end).difference(holidays)
    cal = TradingCalendar(days)
    tickers = [f"SYN{i:02d}" for i in range(1, n_tickers + 1)]

    market_ret = rng.normal(0.0004, 0.010, len(days))
    beta = rng.uniform(0.7, 1.3, n_tickers)
    rets = beta[None, :] * market_ret[:, None] + rng.normal(0, 0.015, (len(days), n_tickers))

    filings = []
    codes, weights = list(MIX), list(MIX.values())
    for i in range(n_filings):
        t = rng.integers(n_tickers)
        day = days[rng.integers(len(days))]
        r = rng.random()  # 15% pre-market, 35% during the session, 50% after the close
        hour = rng.uniform(6, 9.4) if r < 0.15 else rng.uniform(9.6, 15.9) if r < 0.5 else rng.uniform(16.1, 21)
        accepted = (day + pd.Timedelta(hours=hour)).tz_localize("America/New_York").tz_convert("UTC")
        code = rng.choice(codes, p=weights)
        d0 = day0_from_timestamp(accepted, cal)
        if d0 is not None:
            pos = days.get_loc(d0)
            mean, sd = EFFECTS[code]
            shock = rng.normal(mean, sd)
            rets[pos, t] += shock
            if pos + 1 < len(days):
                rets[pos + 1, t] += 0.3 * shock
        acc = f"SYN-{i:06d}"
        unmapped = rng.random() < 0.03
        filings.append((acc, f"{t + 1:010d}", None if unmapped else tickers[t], code, accepted, d0, False))
        if code == "2.02" and rng.random() < 0.5:  # earnings often come with exhibits
            filings.append((acc, f"{t + 1:010d}", None if unmapped else tickers[t], "9.01", accepted, d0, False))

    start_px = rng.uniform(10, 200, n_tickers)
    start_px[0] = 0.8  # SYN01 is a penny stock: its filings must be dropped
    closes = start_px * np.cumprod(1 + rets, axis=0)
    spy = 400 * np.cumprod(1 + market_ret)
    prices = pd.DataFrame(closes, index=days, columns=tickers)
    prices.iloc[100:110, 1] = np.nan  # SYN02 has a 10-day gap: filings over it are dropped
    prices["SPY"] = spy
    prices = prices.stack().rename("adj_close").rename_axis(["date", "ticker"]).reset_index()

    cols = ["accession_no", "cik", "ticker", "item_code", "accepted_at", "day0", "multi_item"]
    filing_items = pd.DataFrame(filings, columns=cols)
    filing_items = filing_items[filing_items["item_code"] != "9.01"].reset_index(drop=True)
    return filing_items, prices


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("data/sample"))
    p.add_argument("--filings", type=int, default=1500)
    p.add_argument("--seed", type=int, default=7)
    args = p.parse_args(argv)
    filing_items, prices = make(seed=args.seed, n_filings=args.filings)
    args.out.mkdir(parents=True, exist_ok=True)
    write_parquet(filing_items, args.out / "filing_items.parquet")
    write_parquet(prices, args.out / "prices.parquet")
    (args.out / "LABEL.txt").write_text("SYNTHETIC sample data (scripts/make_sample_data.py) - not real market results")
    print(f"wrote {len(filing_items):,} filing items and {len(prices):,} price rows to {args.out}")


if __name__ == "__main__":
    main()
