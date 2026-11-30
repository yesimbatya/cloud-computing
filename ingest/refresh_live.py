"""Bring the data up to today: new 8-K filings from SEC EDGAR and prices from Yahoo Finance.

Needs internet. Free: no API key, no account. The SEC only asks for a User-Agent that
names you and gives a contact email, and at most 10 requests per second.

    export SEC_USER_AGENT="Your Name your.email@example.com"
    python -m ingest.refresh_live --base data/edgar_20y --out data/live      # or: make refresh-data

Writes data/live/ in the same format as the base folder (filing_items, event_items,
prices, LABEL.txt, SNAPSHOT.json, companies.json). The model is unchanged: day 0 for a
new filing comes from core.day0.day0_from_timestamp, the function written for live filings.
The frozen data/edgar_20y results in the report stay as they are; the dashboard
reads data/live when it exists.
"""
from __future__ import annotations

import argparse
import json
import os
import time
import urllib.request
from pathlib import Path

import pandas as pd

from core.calendar import TradingCalendar
from core.day0 import day0_from_timestamp
from storage.files import load_filings, write_parquet

SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik}.json"
TICKERS = "https://www.sec.gov/files/company_tickers.json"
EXHIBITS_ITEM = "9.01"
MIN_GAP = 0.15  # seconds between SEC requests: well under the 10 per second limit


def _agent() -> str:
    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    if "@" not in ua:
        raise SystemExit('Set SEC_USER_AGENT to your name and email, e.g. SEC_USER_AGENT="Adil Student adil@example.com"')
    return ua


_last = [0.0]


def get_json(url: str, agent: str) -> dict:
    wait = _last[0] + MIN_GAP - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": agent, "Accept-Encoding": "identity"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                _last[0] = time.monotonic()
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and attempt < 3:
                time.sleep(2 ** attempt * 2)
                continue
            raise
    raise RuntimeError(f"gave up on {url}")


def parse_submissions(doc: dict, ticker: str, after: pd.Timestamp, item_codes: set[str]):
    """New 8-K filings from one company's submissions JSON.

    Returns (selected item rows, all substantive item rows). `acceptanceDateTime` is the
    SEC's acceptance time in UTC, the same reading scripts/fetch_edgar_dataset.py verified
    against EDGAR's index pages when it built data/edgar_20y.
    """
    recent = doc.get("filings", {}).get("recent", {})
    frame = pd.DataFrame({k: recent.get(k, []) for k in ["accessionNumber", "form", "acceptanceDateTime", "items"]})
    if frame.empty:
        return [], []
    frame = frame[frame.form == "8-K"]
    frame = frame.assign(accepted_at=pd.to_datetime(frame.acceptanceDateTime, utc=True))
    frame = frame[frame.accepted_at > after]
    selected, events = [], []
    cik = str(doc.get("cik", "")).zfill(10)
    for r in frame.itertuples():
        codes = [c.strip() for c in str(r.items or "").split(",") if c.strip() and c.strip() != EXHIBITS_ITEM]
        for c in codes:
            events.append({"accession_no": r.accessionNumber, "item_code": c})
            if c in item_codes:
                selected.append({"accession_no": r.accessionNumber, "cik": cik, "ticker": ticker, "item_code": c,
                                 "accepted_at": r.accepted_at, "multi_item": len(codes) > 1})
    return selected, events


def refresh(base: Path, out: Path, start_prices: str | None = None):
    agent = _agent()
    filings = load_filings(base / "filing_items.parquet")
    codes = set(filings.item_code.astype(str))
    known = filings.dropna(subset=["ticker"]).groupby("ticker").agg(cik=("cik", "first"), last=("accepted_at", "max"))
    names = {}
    try:
        for row in get_json(TICKERS, agent).values():
            names[str(row["ticker"]).upper()] = {"name": str(row["title"]).title(), "verified": True, "cik": str(row["cik_str"]).zfill(10)}
    except Exception as e:  # names are a nicety; keep going without them
        print(f"company names not refreshed: {e}")

    new_rows, new_events = [], []
    for tk, k in known.iterrows():
        doc = get_json(SUBMISSIONS.format(cik=str(k.cik).zfill(10)), agent)
        s, e = parse_submissions(doc, tk, k["last"], codes)
        new_rows += s
        new_events += e
        print(f"{tk}: {len(s)} new filing items")

    from ingest.download_data import download_prices
    tickers = sorted(known.index)
    end = pd.Timestamp.now(tz="UTC").normalize().tz_localize(None) + pd.Timedelta(days=1)
    prices = download_prices(tickers, start_prices or "2004-12-18", end)
    calendar = TradingCalendar(prices.loc[prices.ticker == "SPY", "date"])

    new = pd.DataFrame(new_rows, columns=["accession_no", "cik", "ticker", "item_code", "accepted_at", "multi_item"])
    new["day0"] = [day0_from_timestamp(a, calendar) for a in new.accepted_at]
    combined = pd.concat([filings, new], ignore_index=True).drop_duplicates(["accession_no", "item_code"], keep="first")
    events_base = pd.read_parquet(base / "event_items.parquet") if (base / "event_items.parquet").exists() else combined[["accession_no", "item_code"]]
    events = pd.concat([events_base, pd.DataFrame(new_events, columns=["accession_no", "item_code"])]).drop_duplicates()

    out.mkdir(parents=True, exist_ok=True)
    write_parquet(combined, out / "filing_items.parquet")
    write_parquet(events, out / "event_items.parquet")
    write_parquet(prices, out / "prices.parquet")
    (out / "companies.json").write_text(json.dumps({t: names[t] for t in tickers if t in names}, indent=2))
    last_price = prices.date.max().date()
    (out / "LABEL.txt").write_text(f"Real data: SEC 8-K filings 2005-01-01 to {pd.Timestamp.now().date()} (EDGAR), prices to {last_price}")
    (out / "SNAPSHOT.json").write_text(json.dumps({
        "refreshed_at": pd.Timestamp.now(tz="UTC").isoformat(), "base": str(base), "new_filing_items": len(new),
        "filing_source": "SEC EDGAR submissions API (data.sec.gov)", "price_source": "Yahoo Finance via yfinance, auto_adjust=True",
        "price_end": str(last_price), "tickers": tickers, "item_codes": sorted(codes)}, indent=2))
    print(f"wrote {out}: {len(new)} new filing items, prices to {last_price}")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--base", type=Path, default=Path("data/edgar_20y"))
    p.add_argument("--out", type=Path, default=Path("data/live"))
    a = p.parse_args(argv)
    refresh(a.base, a.out)


if __name__ == "__main__":
    main()
