"""Speed layer: turn incoming filings into alerts using precomputed statistics.

No state and no future prices: an alert only needs the history for its item code.
"""
from __future__ import annotations

import pandas as pd

HEADLINE_WINDOW = 5  # about one trading week
STAT_FIELDS = ["n", "mean_car", "mean_abs_car", "t_stat", "small_sample"]
ALERT_COLUMNS = [
    "accession_no", "item_code", "ticker", "accepted_at", "sent_at", "processed_at", "latency_ms",
    *STAT_FIELDS,
]


def build_alerts(messages: pd.DataFrame, stats: pd.DataFrame, processed_at, window=HEADLINE_WINDOW):
    messages = messages.copy()
    for field in ["accession_no", "item_code", "ticker", "accepted_at", "sent_at"]:
        if field not in messages or messages[field].isna().any() or messages[field].astype(str).str.strip().eq("").any():
            raise ValueError(f"invalid message field: {field}")
    messages = messages.drop_duplicates(["accession_no", "item_code"])
    if stats.empty:
        stats = pd.DataFrame(columns=["item_code", "window_days", *STAT_FIELDS])
    history = stats.loc[stats["window_days"] == window, ["item_code", *STAT_FIELDS]]
    out = messages.merge(history, on="item_code", how="left", validate="many_to_one")
    out["n"] = out["n"].fillna(0).astype(int)
    out["small_sample"] = out["small_sample"].astype("boolean").fillna(True).astype(bool)
    out["accepted_at"] = pd.to_datetime(out["accepted_at"], utc=True)
    out["sent_at"] = pd.to_datetime(out["sent_at"], utc=True)
    out["processed_at"] = pd.Timestamp(processed_at)
    out["latency_ms"] = (out["processed_at"] - out["sent_at"]).dt.total_seconds() * 1000
    return out[ALERT_COLUMNS]
