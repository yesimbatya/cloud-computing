"""Dashboard view model: one JSON-ready dict shared by the Streamlit app and the offline HTML.

It reads the prepared Parquet data and reuses the model's own functions (core.pipeline,
core.car, core.returns). Nothing here changes how a CAR or a statistic is computed.
Everything is cut at an "as of" date: a filing's reaction and the set of past cases only
use prices up to that date, so the demo date can be moved back without looking ahead.

Past cases are summarised (percentiles, typical move, share that fell, a spread sample of
cases for drawing) because the full data has up to 18,000 cases per kind of news.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from core.calendar import TradingCalendar
from core.car import COMPLETE, car
from core.pipeline import MARKET_TICKER, WINDOWS, compute_cars
from core.returns import abnormal_returns, daily_returns
from storage.files import load_filings, load_prices, write_parquet

ROOT = Path(__file__).resolve().parents[2]
META_FILE = Path(__file__).with_name("companies.json")
RECENT_DAYS = 20  # a filing counts as "new" for about one trading month
MIN_CASES = 30  # below this the app labels the statistics as a small sample
SAMPLE = 300  # past cases sent to the browser for drawing lines and dots
ARRIVALS = 5  # 1 already in + 3 that arrive live + 1 kept for the "simulate" button

ITEMS = {
    "1.01": ("Signed a major deal", "Entry into a material definitive agreement"),
    "1.02": ("Ended a major deal", "Termination of a material definitive agreement"),
    "1.03": ("Bankruptcy", "Bankruptcy or receivership"),
    "1.04": ("Mine safety violation", "Mine safety: reporting of shutdowns and patterns of violations"),
    "1.05": ("Cyberattack", "Material cybersecurity incident"),
    "2.01": ("Completed an acquisition or sale", "Completion of acquisition or disposition of assets"),
    "2.02": ("Quarterly results", "Results of operations and financial condition"),
    "2.03": ("Took on major debt", "Creation of a direct financial obligation"),
    "2.04": ("Debt came due early", "Triggering events that accelerate a direct financial obligation"),
    "2.05": ("Restructuring or layoffs", "Costs associated with exit or disposal activities"),
    "2.06": ("Wrote down asset values", "Material impairments"),
    "3.01": ("Delisting warning", "Notice of delisting or failure to satisfy a listing rule"),
    "3.02": ("Sold new shares privately", "Unregistered sales of equity securities"),
    "3.03": ("Changed shareholder rights", "Material modification to rights of security holders"),
    "4.01": ("Changed auditor", "Changes in registrant's certifying accountant"),
    "4.02": ("Restated past accounts", "Non-reliance on previously issued financial statements"),
    "5.01": ("Change in control", "Changes in control of registrant"),
    "5.02": ("Executive or director change", "Departure or appointment of directors or certain officers"),
    "5.03": ("Changed its bylaws", "Amendments to articles of incorporation or bylaws; change in fiscal year"),
    "5.04": ("Paused employee share trading", "Temporary suspension of trading under employee benefit plans"),
    "5.05": ("Changed its code of ethics", "Amendments to the code of ethics, or waiver of a provision"),
    "5.06": ("Stopped being a shell company", "Change in shell company status"),
    "5.07": ("Shareholder vote results", "Submission of matters to a vote of security holders"),
    "5.08": ("Set a director nomination date", "Shareholder director nominations"),
    "6.03": ("Changed a credit enhancement", "Change in credit enhancement or other external support"),
    "7.01": ("Public disclosure", "Regulation FD disclosure"),
    "8.01": ("Other announcement", "Other events"),
}
PRIMARY_ORDER = ["1.05", "1.03", "4.02", "5.01", "2.02", "5.02", "1.01", "2.01", "2.05", "2.06", "1.02", "2.03", "3.02", "5.07", "8.01", "7.01"]


def default_data_dir() -> Path:
    """ADIL_DATA if set, else data/live (after a refresh), else data/edgar_20y."""
    env = os.environ.get("ADIL_DATA")
    if env:
        return Path(env) if Path(env).is_absolute() else ROOT / env
    for name in ("live", "edgar_20y"):
        d = ROOT / "data" / name
        if (d / "prices.parquet").exists() and (d / "filing_items.parquet").exists():
            return d
    return ROOT / "data" / "edgar_20y"


def load_meta(data_dir: Path) -> dict:
    """Company names and sectors: the data folder's companies.json (from EDGAR) plus short display names."""
    app = json.loads(META_FILE.read_text())
    meta = {}
    own = data_dir / "companies.json"
    if own.exists():
        for tk, v in json.loads(own.read_text()).items():
            if isinstance(v, dict):
                meta[tk] = dict(v)
            else:
                meta[tk] = v
    for tk, v in app.items():
        if isinstance(v, dict):
            meta.setdefault(tk, {}).update({k: x for k, x in v.items() if k not in meta.get(tk, {}) or k in ("name", "short")})
    meta["_display"] = [t for t, v in meta.items() if isinstance(v, dict) and v.get("portfolio")] or \
        [t for t, v in app.items() if isinstance(v, dict)]
    start = app.get("_start_portfolio", {}).get(data_dir.name)
    meta["_default_portfolio"] = [t for t in (start or meta.get("_default_portfolio") or meta["_display"]) if t in meta["_display"]]
    return meta


@dataclass
class Bundle:
    """Everything loaded once per data folder. Pure data; the view is cut by date later."""
    data_dir: Path
    label: str
    filings: pd.DataFrame
    calendar: TradingCalendar
    market_ret: pd.Series
    close: dict = field(default_factory=dict)  # display ticker -> closes on calendar days
    ar: dict = field(default_factory=dict)  # display ticker -> abnormal returns
    cars: pd.DataFrame | None = None  # every CAR, from the model (compute_cars)
    wide: pd.DataFrame | None = None  # complete CARs, one row per filing item, windows as columns
    meta: dict = field(default_factory=dict)
    carmap: dict = field(default_factory=dict)  # accession -> {window: CAR} for display companies (complete only)


def _signature(data_dir: Path) -> str:
    h = hashlib.sha256()
    for name in ("filing_items.parquet", "prices.parquet"):
        h.update((data_dir / name).read_bytes())
    return h.hexdigest()[:16]


def cars_for(data_dir: Path, filings, prices) -> pd.DataFrame:
    """Every CAR from core.pipeline.compute_cars, cached next to the data (same output as the batch layer)."""
    cache = data_dir / "_cache" / "car_results.parquet"
    sig_file = cache.with_suffix(".sig")
    sig = _signature(data_dir)
    if cache.exists() and sig_file.exists() and sig_file.read_text().strip() == sig:
        return pd.read_parquet(cache)
    cars = compute_cars(filings, prices)
    try:
        cache.parent.mkdir(exist_ok=True)
        write_parquet(cars, cache)
        sig_file.write_text(sig)
    except OSError:
        pass  # read-only data folder: compute each time
    return cars


def load_bundle(data_dir: Path | None = None) -> Bundle:
    data_dir = Path(data_dir or default_data_dir())
    filings = load_filings(data_dir / "filing_items.parquet")
    prices = load_prices(data_dir / "prices.parquet")
    meta = load_meta(data_dir)
    market = prices[prices.ticker == MARKET_TICKER].set_index("date")["adj_close"].dropna()
    calendar = TradingCalendar(market.index)
    market_ret = daily_returns(market.reindex(calendar.days))
    close, ar = {}, {}
    show = set(meta["_display"])
    for tk, g in prices[prices.ticker.isin(show)].groupby("ticker"):
        s = g.set_index("date")["adj_close"].astype(float)
        s = s[~s.index.duplicated()].reindex(calendar.days)
        close[tk] = s
        ar[tk] = abnormal_returns(daily_returns(s), market_ret)
    label_file = data_dir / "LABEL.txt"
    label = label_file.read_text().strip() if label_file.exists() else data_dir.name
    cars = cars_for(data_dir, filings, prices)
    done = cars[cars.status == COMPLETE]
    wide = done.pivot_table(index=["accession_no", "item_code", "ticker", "day0"], columns="window_days", values="car").dropna().reset_index()
    wide = wide.rename(columns={1: "w1", 5: "w5", 20: "w20"})
    wide["end"] = calendar.days.searchsorted(wide.day0) + max(WINDOWS)
    wide = wide.sort_values("day0").reset_index(drop=True)
    mine = done[done.ticker.isin(show)]
    carmap = {}
    for acc, k, v in zip(mine.accession_no, mine.window_days, mine.car):
        carmap.setdefault(acc, {})[int(k)] = float(v)
    return Bundle(data_dir, label, filings, calendar, market_ret, close, ar, cars, wide, meta, carmap)


def _r(v, d=2):
    return None if v is None or (isinstance(v, float) and not math.isfinite(v)) else round(float(v), d)


def _pct(v):
    return None if v is None or pd.isna(v) else round(float(v) * 100, 2)


def title_for(codes, day0) -> str:
    codes = list(codes)[:2]  # keep titles short; every item code is listed on the filing page
    names = []
    for c in codes:
        if c == "2.02":
            # fiscal quarters differ by company (Starbucks' October report is fiscal Q4), so show the month reported
            names.append(f"Quarterly results · reported {day0.strftime('%b %Y')}")
        else:
            names.append(ITEMS.get(c, (f"Item {c}",))[0])
    return " + ".join(names)


def edgar_url(cik, accession) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{int(str(cik))}/{str(accession).replace('-', '')}/"


def resolve_as_of(bundle: Bundle, as_of=None) -> pd.Timestamp:
    """The last trading day on or before `as_of` (default: the newest filing's day 0)."""
    days = bundle.calendar.days
    if as_of is None:
        as_of = bundle.filings.dropna(subset=["day0"]).day0.max()
    pos = days.searchsorted(pd.Timestamp(as_of).normalize(), side="right") - 1
    return days[max(0, pos)]


def past_cases(bundle: Bundle, as_of: pd.Timestamp) -> dict:
    """Per item code, summary statistics of real past filings whose 1-month window had finished by `as_of`.

    q: 5th/25th/50th/75th/95th percentile of the signed move; absq: 0..100th percentiles of the size
    of the move (for "bigger than X% of past cases"); sample: up to 300 cases spread over time;
    recent: the 40 most recent cases. All moves in percent.
    """
    a = bundle.calendar.days.searchsorted(as_of)
    w = bundle.wide[bundle.wide.end <= a]
    out = {}
    for code, g in w.groupby("item_code", sort=False):
        e = {"n": int(len(g)), "first": g.day0.iloc[0].strftime("%Y-%m-%d"), "last": g.day0.iloc[-1].strftime("%Y-%m-%d"),
             "q": {}, "absq": {}, "down": {}, "mean": {}}
        for k in WINDOWS:
            v = g[f"w{k}"].to_numpy() * 100
            e["q"][k] = [round(float(x), 2) for x in np.percentile(v, [5, 25, 50, 75, 95])]
            e["absq"][k] = [round(float(x), 2) for x in np.percentile(np.abs(v), np.arange(101))]
            e["down"][k] = round(float((v < 0).mean() * 100), 1)
            e["mean"][k] = round(float(v.mean()), 2)
        idx = np.unique(np.linspace(0, len(g) - 1, min(SAMPLE, len(g))).round().astype(int))
        rows = lambda d: [[r.ticker, r.day0.strftime("%Y-%m-%d"), _pct(r.w1), _pct(r.w5), _pct(r.w20)] for r in d.itertuples()]
        e["sample"] = rows(g.iloc[idx])
        e["recent"] = rows(g.iloc[::-1].head(40))
        out[code] = e
    return out


def company_view(bundle: Bundle, tk: str, as_of: pd.Timestamp) -> dict:
    """One company's prices and filings up to `as_of`. Reactions use only prices up to that date."""
    days = bundle.calendar.days
    a = days.searchsorted(as_of)
    cut = TradingCalendar(days[: a + 1])
    close = bundle.close[tk]
    first = int(np.argmax(close.notna().values)) if close.notna().any() else a
    prices = [_r(v) for v in close.values[first : a + 1]]
    ar = bundle.ar[tk]
    ar = ar[ar.index <= as_of]
    f = bundle.filings[(bundle.filings.ticker == tk) & (bundle.filings.day0 <= as_of)].dropna(subset=["day0"])
    rows = []
    for acc, g in f.groupby("accession_no"):
        codes = sorted(g.item_code.astype(str).unique(), key=lambda c: PRIMARY_ORDER.index(c) if c in PRIMARY_ORDER else 99)
        day0 = pd.Timestamp(g.day0.iloc[0])
        d0 = int(days.searchsorted(day0))
        prev = cut.previous_trading_day(day0)
        prev_close = close.get(prev) if prev is not None else None
        elapsed = a - d0
        done = bundle.carmap.get(acc, {})
        # a window counts only if it had finished by the demo date; the value is the model's own CAR
        w = {k: (_pct(done[k]) if k in done and elapsed >= k else None) for k in WINDOWS}
        so_far = None
        if 1 <= elapsed < RECENT_DAYS:
            r = car(ar, day0, elapsed, cut, prev_close)
            so_far = _pct(r.value) if r.status == COMPLETE else None
        rows.append({
            "acc": acc, "codes": codes, "c": codes[0], "title": title_for(codes, day0),
            "t": d0 - first, "day0": day0.strftime("%Y-%m-%d"),
            "accepted": pd.Timestamp(g.accepted_at.iloc[0]).isoformat(), "elapsed": int(elapsed),
            "w": w, "soFar": so_far,
        })
    prio = lambda c: -(PRIMARY_ORDER.index(c) if c in PRIMARY_ORDER else 99)
    rows.sort(key=lambda r: (r["day0"], prio(r["c"]), r["accepted"]), reverse=True)
    for i, r in enumerate(rows):
        r["id"] = i
    m = bundle.meta.get(tk, {})
    latest = rows[0] if rows and rows[0]["elapsed"] < RECENT_DAYS else None
    return {
        "tk": tk, "name": m.get("short") or m.get("name", tk), "legal": m.get("name", tk),
        "sec": m.get("sector", "Other"), "industry": m.get("industry", ""), "warn": m.get("warn"),
        "cik": str(f.cik.iloc[0]) if len(f) else m.get("cik", ""), "start": first, "P": prices, "all": rows,
        "recent": latest["id"] if latest else None,
    }


def pick_arrivals(companies: list[dict], port: list[str], n=ARRIVALS) -> list[dict]:
    """The newest portfolio filings, oldest first: the first is shown as already in, the rest arrive live.

    Filings from the demo date itself (no market reaction yet) come first; older recent ones fill up.
    """
    pool = []
    for c in companies:
        if c["tk"] in port:
            for f in c["all"]:
                if f["elapsed"] < 3:
                    pool.append((f["elapsed"], f["accepted"], c["tk"], f["id"]))
    pool.sort(key=lambda x: (x[0], [-ord(ch) for ch in x[1]]))
    chosen = sorted(pool[:n], key=lambda x: x[1])
    return [{"tk": tk, "id": i} for _, _, tk, i in chosen]


def build_view(bundle: Bundle, as_of=None, alerts: pd.DataFrame | None = None) -> dict:
    """The whole view model as plain JSON types."""
    as_of = resolve_as_of(bundle, as_of)
    days = bundle.calendar.days
    a = int(days.searchsorted(as_of))
    meta = bundle.meta
    # companies not listed yet on the demo date (e.g. Meta before 2012) are left out for that date
    listed = [tk for tk in meta["_display"] if tk in bundle.close and bundle.close[tk][:as_of].notna().any()]
    companies = [company_view(bundle, tk, as_of) for tk in listed]
    stats = past_cases(bundle, as_of)
    events = {}
    for code, (plain, official) in ITEMS.items():
        e = {"p": plain, "o": official, **stats.get(code, {"n": 0})}
        e["real"] = e["n"] >= MIN_CASES
        events[code] = e
    port = [t for t in meta["_default_portfolio"] if any(c["tk"] == t for c in companies)]
    view = {
        "asOf": as_of.strftime("%Y-%m-%d"), "label": bundle.label, "recentDays": RECENT_DAYS, "minCases": MIN_CASES,
        "cal": [d.strftime("%Y-%m-%d") for d in days[: a + 1]],
        "companies": companies, "events": events, "portfolio": port,
        "arrivals": pick_arrivals(companies, port),
        "dataEnd": days[-1].strftime("%Y-%m-%d"),
        "universe": int(bundle.filings.ticker.nunique()), "filingsTotal": int(bundle.filings.accession_no.nunique()),
    }
    if alerts is not None and not alerts.empty:
        mark_alerts(view, alerts)
    return view


def mark_alerts(view: dict, alerts: pd.DataFrame) -> None:
    """Attach the speed layer's processing time to filings it just alerted on (shown as 'Just in')."""
    seen = alerts.sort_values("processed_at").drop_duplicates("accession_no", keep="last").set_index("accession_no")
    for c in view["companies"]:
        for f in c["all"]:
            if f["acc"] in seen.index:
                f["streamAt"] = pd.Timestamp(seen.loc[f["acc"], "processed_at"]).isoformat()


def with_arrivals(view: dict, released: dict) -> dict:
    """A copy of the view where planned arrivals not yet released are hidden, and released ones carry their
    arrival time (`released`: {"TK/id": iso time}). Used when no live stream is running."""
    keys = {(k.split("/")[0], int(k.split("/")[1])) for k in released}
    hold = {(x["tk"], x["id"]) for x in view["arrivals"]} - keys
    out = []
    for c in view["companies"]:
        hide = {i for tk, i in hold if tk == c["tk"]}
        mine = {int(k.split("/")[1]): t for k, t in released.items() if k.split("/")[0] == c["tk"]}
        if not hide and not mine:
            out.append(c)
            continue
        rows = []
        for f in c["all"]:
            if f["id"] in hide:
                continue
            rows.append({**f, "streamAt": mine[f["id"]]} if f["id"] in mine else f)
        nxt = next((f for f in rows if f["elapsed"] < view["recentDays"]), None)
        out.append({**c, "all": rows, "recent": nxt["id"] if nxt else None})
    return {**view, "companies": out}


def busy_dates(bundle: Bundle, tickers, top=6) -> list[str]:
    """Trading days when the most of these companies filed on the same day (demo presets)."""
    f = bundle.filings[bundle.filings.ticker.isin(tickers)].dropna(subset=["day0"]).drop_duplicates("accession_no")
    counts = f.groupby("day0").ticker.nunique().sort_values(ascending=False, kind="stable")
    picked = []
    for d, _ in counts.items():
        if len(picked) >= top:
            break
        if all(abs((d - p).days) > 60 for p in picked):
            picked.append(d)
    return sorted(p.strftime("%Y-%m-%d") for p in picked)
