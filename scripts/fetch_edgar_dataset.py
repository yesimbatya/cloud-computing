"""Build a 20-year dataset straight from SEC EDGAR (filings) and Yahoo Finance (prices).

Run on a computer with normal internet. Free: no API key, no account. The SEC only asks for a
User-Agent with your name and email, and at most 10 requests per second (this script uses ~6).

    pip install pandas pyarrow yfinance
    python -m scripts.fetch_edgar_dataset --ua "Your Name your.email@example.com"

Output: data/edgar_20y/ with the files the pipeline reads (filing_items, event_items,
prices, LABEL.txt, SNAPSHOT.json) plus companies.json (real names and industries from EDGAR).
Every SEC response is cached in data/_edgar_cache, so a second run is fast and can resume.

Which companies:
  1. PORTFOLIO below: well-known companies across every sector, shown in the dashboard.
  2. The first --universe companies in the SEC's company_tickers.json (it lists the largest
     companies first), used only to give each kind of event many real past cases.
The model is unchanged: day 0 comes from core.day0.day0_from_timestamp, and the batch layer
(runners.pandas_runner / runners.spark_batch) computes every CAR from these files as before.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

PORTFOLIO = {
    # ticker: sector shown in the app (EDGAR's own industry text is kept as well)
    "AAPL": "Technology", "MSFT": "Technology", "NVDA": "Technology",
    "GOOGL": "Communication", "META": "Communication", "NFLX": "Communication", "DIS": "Communication",
    "AMZN": "Consumer", "TSLA": "Consumer", "NKE": "Consumer", "MCD": "Consumer", "SBUX": "Consumer",
    "WMT": "Consumer staples", "KO": "Consumer staples", "PG": "Consumer staples", "KHC": "Consumer staples",
    "JNJ": "Health care", "PFE": "Health care", "UNH": "Health care",
    "JPM": "Financials", "GS": "Financials", "V": "Financials",
    "XOM": "Energy", "CVX": "Energy",
    "BA": "Industrials", "CAT": "Industrials", "DAL": "Industrials",
    "NEE": "Utilities", "AMT": "Real estate", "LIN": "Materials",
}
FIRST_DAY = "2005-01-01"
EXHIBITS = "9.01"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUB_URL = "https://data.sec.gov/submissions/{name}"
GAP = 0.17  # seconds between SEC requests (about 6 per second)


class Edgar:
    def __init__(self, ua: str, cache: Path):
        if "@" not in ua:
            raise SystemExit('Pass --ua "Your Name your.email@example.com" (the SEC asks for a contact email).')
        self.ua, self.cache, self.last = ua, cache, 0.0
        cache.mkdir(parents=True, exist_ok=True)

    def get(self, url: str, as_json=True, use_cache=True):
        key = self.cache / (hashlib.sha1(url.encode()).hexdigest() + (".json" if as_json else ".html"))
        if use_cache and key.exists():
            text = key.read_text(encoding="utf-8")
            return json.loads(text) if as_json else text
        for attempt in range(5):
            wait = self.last + GAP - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            req = urllib.request.Request(url, headers={"User-Agent": self.ua, "Accept-Encoding": "identity"})
            try:
                with urllib.request.urlopen(req, timeout=40) as r:
                    text = r.read().decode("utf-8", "replace")
                self.last = time.monotonic()
                key.write_text(text, encoding="utf-8")
                return json.loads(text) if as_json else text
            except urllib.error.HTTPError as e:
                self.last = time.monotonic()
                if e.code == 404:
                    return None
                if e.code in (403, 429, 500, 503) and attempt < 4:
                    time.sleep(3 * 2 ** attempt)
                    continue
                raise
            except (urllib.error.URLError, TimeoutError):
                if attempt < 4:
                    time.sleep(3 * 2 ** attempt)
                    continue
                raise


def sector_from_sic(sic) -> str:
    """Broad sector from the SEC's SIC code (rough, for companies outside the portfolio)."""
    try:
        s = int(sic)
    except (TypeError, ValueError):
        return "Other"
    for lo, hi, name in [(1300, 1399, "Energy"), (2900, 2999, "Energy"), (1000, 1499, "Materials"), (2000, 2199, "Consumer staples"),
                         (2830, 2836, "Health care"), (3841, 3851, "Health care"), (8000, 8099, "Health care"), (2800, 2899, "Materials"),
                         (3570, 3579, "Technology"), (3660, 3679, "Technology"), (7370, 7379, "Technology"), (3710, 3716, "Consumer"),
                         (3720, 3729, "Industrials"), (4500, 4599, "Industrials"), (4800, 4899, "Communication"), (4900, 4999, "Utilities"),
                         (6798, 6798, "Real estate"), (6500, 6599, "Real estate"), (6000, 6799, "Financials"), (5000, 5999, "Consumer"),
                         (7800, 7899, "Communication"), (1500, 3999, "Industrials"), (4000, 4799, "Industrials"), (7000, 8999, "Industrials")]:
        if lo <= s <= hi:
            return name
    return "Other"


def eight_ks(pages, ticker: str, cik: str):
    """8-K rows (one per item) from the 'recent' block and the older pages of a submissions file."""
    rows = []
    for p in pages:
        if not p:
            continue
        df = pd.DataFrame({k: p.get(k, []) for k in ["accessionNumber", "form", "filingDate", "acceptanceDateTime", "items"]})
        df = df[(df.form == "8-K") & (df.filingDate >= FIRST_DAY)]
        for r in df.itertuples():
            codes = [c.strip() for c in str(r.items or "").split(",") if c.strip()]
            subst = [c for c in codes if c != EXHIBITS]
            for c in subst:
                rows.append((r.accessionNumber, cik, ticker, c, r.acceptanceDateTime, r.filingDate, len(subst) > 1))
    return rows


def acceptance_is_eastern(edgar: Edgar, samples) -> bool:
    """Compare the JSON acceptance time with the 'Accepted' time on EDGAR's index page (which is New York time)."""
    votes = []
    for cik, acc, raw in samples:
        html = edgar.get(f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{acc}-index.htm", as_json=False)
        m = re.search(r"Accepted</div>\s*<div class=\"info\">([0-9-]+ [0-9:]+)</div>", html or "")
        if not m:
            continue
        page = pd.Timestamp(m.group(1))
        js = pd.Timestamp(raw.replace("Z", "").replace(".000", ""))
        votes.append(abs((page - js).total_seconds()) < 120)
    if not votes:
        print("could not verify the acceptance time zone; assuming New York time")
        return True
    print(f"acceptance time check: {sum(votes)}/{len(votes)} samples match EDGAR's New York time")
    return sum(votes) * 2 >= len(votes)


def build(ua: str, out: Path, universe: int, cache: Path):
    from core.calendar import TradingCalendar
    from core.day0 import day0_from_timestamp
    from ingest.download_data import download_prices
    from storage.files import write_parquet

    edgar = Edgar(ua, cache)
    listing = edgar.get(TICKERS_URL, use_cache=False)
    by_ticker = {}
    for row in listing.values():
        by_ticker.setdefault(str(row["ticker"]).upper().replace(".", "-"), (str(row["cik_str"]).zfill(10), row["title"]))
    wanted, seen = [], set()
    for tk in list(PORTFOLIO) + [str(r["ticker"]).upper().replace(".", "-") for r in listing.values()]:
        if tk in by_ticker and by_ticker[tk][0] not in seen:
            wanted.append(tk)
            seen.add(by_ticker[tk][0])
        if len(wanted) >= len(PORTFOLIO) + universe:
            break
    missing = [t for t in PORTFOLIO if t not in by_ticker]
    if missing:
        print("not in the SEC ticker list (skipped):", missing)
    print(f"{len(wanted)} companies; first non-portfolio ones: {[t for t in wanted if t not in PORTFOLIO][:15]}")

    rows, meta = [], {}
    for i, tk in enumerate(wanted, 1):
        cik = by_ticker[tk][0]
        sub = edgar.get(SUB_URL.format(name=f"CIK{cik}.json"))
        if not sub:
            continue
        pages = [sub.get("filings", {}).get("recent", {})]
        for f in sub.get("filings", {}).get("files", []):
            if f.get("filingTo", "9999") >= FIRST_DAY:
                pages.append(edgar.get(SUB_URL.format(name=f["name"])))
        found = eight_ks(pages, tk, cik)
        rows += found
        meta[tk] = {"name": sub.get("name") or by_ticker[tk][1], "industry": (sub.get("sicDescription") or "").title(),
                    "sector": PORTFOLIO.get(tk) or sector_from_sic(sub.get("sic")), "sic": sub.get("sic"), "cik": cik,
                    "portfolio": tk in PORTFOLIO, "verified": True}
        if i % 10 == 0 or tk in PORTFOLIO:
            print(f"[{i}/{len(wanted)}] {tk:6} {meta[tk]['name'][:40]:40} {len({r[0] for r in found})} 8-Ks")

    raw = pd.DataFrame(rows, columns=["accession_no", "cik", "ticker", "item_code", "accepted_raw", "filing_date", "multi_item"])
    sample = raw.drop_duplicates("accession_no").sample(min(6, raw.accession_no.nunique()), random_state=1)
    eastern = acceptance_is_eastern(edgar, list(zip(sample.cik, sample.accession_no, sample.accepted_raw)))
    local = pd.to_datetime(raw.accepted_raw.str.replace("Z", "", regex=False).str.replace(".000", "", regex=False))
    raw["accepted_at"] = local.dt.tz_localize("America/New_York", ambiguous="NaT", nonexistent="shift_forward").dt.tz_convert("UTC") if eastern else local.dt.tz_localize("UTC")
    raw = raw.dropna(subset=["accepted_at"])

    tickers = sorted(meta)
    start = pd.Timestamp(FIRST_DAY) - pd.Timedelta(days=14)
    end = pd.Timestamp.now().normalize() + pd.Timedelta(days=1)
    print(f"downloading prices for {len(tickers)} tickers + SPY from Yahoo Finance…")
    prices = download_prices(tickers, start, end, chunk=50)
    prices = prices.dropna(subset=["adj_close"])
    calendar = TradingCalendar(prices.loc[prices.ticker == "SPY", "date"])
    first_acc = raw.drop_duplicates("accession_no").set_index("accession_no").accepted_at
    day0 = {a: day0_from_timestamp(t, calendar) for a, t in first_acc.items()}
    raw["day0"] = raw.accession_no.map(day0)
    events = raw[["accession_no", "item_code"]].drop_duplicates()
    filing_items = raw[["accession_no", "cik", "ticker", "item_code", "accepted_at", "day0", "multi_item"]].dropna(subset=["day0"])

    out.mkdir(parents=True, exist_ok=True)
    write_parquet(filing_items, out / "filing_items.parquet")
    write_parquet(events, out / "event_items.parquet")
    write_parquet(prices, out / "prices.parquet")
    (out / "companies.json").write_text(json.dumps({**meta, "_default_portfolio": [t for t in PORTFOLIO if t in meta]}, indent=1))
    label = f"Real data: SEC EDGAR 8-K filings {FIRST_DAY} to {pd.Timestamp.now().date()}, {len(tickers)} companies; Yahoo prices to {prices.date.max().date()}"
    (out / "LABEL.txt").write_text(label)
    (out / "SNAPSHOT.json").write_text(json.dumps({
        "built_at": pd.Timestamp.now(tz="UTC").isoformat(), "start": FIRST_DAY, "end": str(pd.Timestamp.now(tz="UTC").date()),
        "filing_source": "SEC EDGAR submissions API (data.sec.gov)",
        "price_source": "Yahoo Finance via yfinance, auto_adjust=True", "acceptance_time_zone": "America/New_York" if eastern else "UTC",
        "companies": len(tickers), "portfolio": [t for t in PORTFOLIO if t in meta], "filings": int(filing_items.accession_no.nunique()),
        "filing_item_rows": len(filing_items), "item_counts": filing_items.item_code.value_counts().to_dict(),
        "price_rows": len(prices), "price_end": str(prices.date.max().date()),
        "known_limits": ["current tickers and current index membership (survivorship bias)", "8-K/A amendments excluded"],
    }, indent=1))
    print(label)
    print(filing_items.item_code.value_counts().head(20).to_string())


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ua", required=True, help='your name and email, e.g. "Adil Student adil@example.com"')
    p.add_argument("--universe", type=int, default=270, help="extra large companies for past-case statistics (default 270)")
    p.add_argument("--out", type=Path, default=Path("data/edgar_20y"))
    p.add_argument("--cache", type=Path, default=Path("data/_edgar_cache"))
    a = p.parse_args(argv)
    build(a.ua, a.out, a.universe, a.cache)


if __name__ == "__main__":
    main()
