"""Turn the dataset's raw tables (already renamed to our column names) into `filing_items`.

Inputs:
    filings: accession_no, cik, accepted_at (UTC), during_session (bool), next_open (UTC)
    items:   accession_no, item_code
    tickers: cik, ticker, valid_from   (one row per ticker a company has used)
Output: one row per filing item, plus a coverage count for the report.
"""
from __future__ import annotations

import pandas as pd

from .calendar import TradingCalendar
from .day0 import day0_from_session

EXHIBITS_ITEM = "9.01"  # attached to most filings; not an event by itself


def _ticker_on_filing_date(filings: pd.DataFrame, tickers: pd.DataFrame) -> pd.Series:
    def cik(values):
        v = values.astype("string").str.strip().str.replace(r"\.0$", "", regex=True)
        if not v.dropna().str.fullmatch(r"[0-9]{1,10}").all():
            raise ValueError("invalid CIK")
        return v.str.zfill(10)
    left = filings[["accession_no", "cik", "accepted_at"]].copy()
    left["cik"] = cik(left.cik)
    left["accepted_at"] = pd.to_datetime(left.accepted_at, utc=True).dt.as_unit("us")
    right = tickers.copy()
    right["cik"] = cik(right.cik)
    right["ticker"] = right.ticker.astype("string").str.strip().replace("", pd.NA)
    right = right.dropna(subset=["ticker", "cik"]).drop_duplicates()
    # A null start is an open interval, not evidence of historical symbol coverage.
    right["valid_from"] = pd.to_datetime(right.valid_from, utc=True).fillna(pd.Timestamp("1900-01-01", tz="UTC"))
    right["valid_from"] = right.valid_from.dt.as_unit("us")
    conflicts = right.groupby(["cik", "valid_from"]).ticker.nunique()
    if (conflicts > 1).any():
        raise ValueError("ambiguous ticker mapping for CIK/date")
    # Name-history rows can share a start and ticker; keep their latest expiry.
    if "valid_to" in right:
        right["valid_to"] = pd.to_datetime(right.valid_to, utc=True)
        right = right.sort_values("valid_to", na_position="last")
    right = right.drop_duplicates(["cik", "valid_from"], keep="last")
    merged = pd.merge_asof(left.sort_values("accepted_at"), right.sort_values("valid_from"),
                           left_on="accepted_at", right_on="valid_from", by="cik", direction="backward")
    if "valid_to" in merged:
        # Inclusive validity dates; expiry after the complete final UTC date.
        expiry = pd.to_datetime(merged.valid_to, utc=True) + pd.Timedelta(days=1)
        merged.loc[expiry.notna() & (merged.accepted_at >= expiry), "ticker"] = pd.NA
    return merged.set_index("accession_no")["ticker"]


def prepare(filings: pd.DataFrame, items: pd.DataFrame, tickers: pd.DataFrame, calendar: TradingCalendar):
    filings = filings.drop_duplicates().copy()
    if filings.accession_no.duplicated().any():
        raise ValueError("conflicting accession rows")
    items = items.drop_duplicates(["accession_no", "item_code"]).copy()
    filings["day0"] = [
        day0_from_session(bool(s), a, n, calendar)
        for s, a, n in zip(filings["during_session"], filings["accepted_at"], filings["next_open"])
    ]
    filings["ticker"] = filings["accession_no"].map(_ticker_on_filing_date(filings, tickers))

    items = items.assign(item_code=items["item_code"].astype(str))
    events = items[items["item_code"] != EXHIBITS_ITEM].groupby("accession_no").size()
    items["multi_item"] = items["accession_no"].map(events).fillna(0) > 1

    out = items.merge(
        filings[["accession_no", "cik", "ticker", "accepted_at", "day0"]], on="accession_no", how="inner"
    )
    out["day0"] = pd.to_datetime(out["day0"])
    coverage = {
        "filings": int(filings["accession_no"].nunique()),
        "filings_with_ticker": int(filings.loc[filings["ticker"].notna(), "accession_no"].nunique()),
    }
    return out[["accession_no", "cik", "ticker", "item_code", "accepted_at", "day0", "multi_item"]], coverage
