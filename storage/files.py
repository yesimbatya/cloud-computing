"""Read the prepared Parquet inputs with consistent column types."""
from __future__ import annotations

import pandas as pd

FILING_COLUMNS = ["accession_no", "cik", "ticker", "item_code", "accepted_at", "day0"]
PRICE_COLUMNS = ["date", "ticker", "adj_close"]


def normalize_filings(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["item_code"] = df["item_code"].astype(str)
    df["day0"] = pd.to_datetime(df["day0"]).dt.normalize()
    if "accepted_at" in df:
        df["accepted_at"] = pd.to_datetime(df["accepted_at"], utc=True)
    return df


def normalize_prices(df: pd.DataFrame) -> pd.DataFrame:
    df = df[PRICE_COLUMNS].copy()
    df["date"] = pd.to_datetime(df["date"]).dt.normalize()
    df["adj_close"] = df["adj_close"].astype(float)
    return df


def write_parquet(df: pd.DataFrame, path) -> None:
    """Spark cannot read nanosecond timestamps, so store times in microseconds."""
    df.to_parquet(path, index=False, coerce_timestamps="us", allow_truncated_timestamps=True)


def load_filings(path) -> pd.DataFrame:
    return normalize_filings(pd.read_parquet(path))


def load_prices(path, tickers=None) -> pd.DataFrame:
    filters = [("ticker", "in", list(tickers))] if tickers is not None else None
    return normalize_prices(pd.read_parquet(path, filters=filters))


def load_event_items(data_dir):
    """Item rows for the knowledge map only; they never add filings to the CAR calculation."""
    from pathlib import Path
    data_dir = Path(data_dir)
    path = data_dir / 'event_items.parquet'
    if path.exists():
        return pd.read_parquet(path), 'All substantive items in selected filings'
    return pd.read_parquet(data_dir / 'filing_items.parquet'), 'Selected analysis categories only'
