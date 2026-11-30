"""8-K Impact Engine: the investor-facing dashboard.

    streamlit run app/adil_app.py          (or: make up  ->  http://localhost:8501)

Reads the prepared Parquet data through app/adil/data.py (which reuses the model's
core functions) and, when PostgreSQL is reachable, the speed layer's `alerts`
table for "Just in" filings. It does not change any computation.
"""
from __future__ import annotations

import base64
import os
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.adil import components as W
from app.adil.data import ITEMS, META_FILE, RECENT_DAYS, build_view, busy_dates, load_bundle, with_arrivals
import json
import time as _time

st.set_page_config(page_title="8-K Impact Engine", page_icon="◆", layout="wide", initial_sidebar_state="auto")
WEB = Path(__file__).parent / "adil" / "web"
SS = st.session_state


# Style
@st.cache_resource
def _css(mtime: float = 0) -> str:
    faces = "".join(
        f"@font-face{{font-family:'{fam}';font-weight:{w};font-display:swap;src:url(data:font/woff2;base64,"
        f"{base64.b64encode((WEB / 'fonts' / f).read_bytes()).decode()}) format('woff2')}}"
        for fam, w, f in [("Geist", w, f"geist-sans-latin-{w}-normal.woff2") for w in (400, 500, 600, 700)]
        + [("Geist Mono", 400, "geist-mono-latin-400-normal.woff2")])
    return f"<style>{faces}{(Path(__file__).parent / 'adil' / 'theme.css').read_text()}</style>"


st.html(_css((Path(__file__).parent / "adil" / "theme.css").stat().st_mtime))


# Data
@st.cache_resource(show_spinner="Loading 20 years of filings and prices…")
def bundle():
    return load_bundle()


@st.cache_resource(show_spinner="Cutting the data at the demo date…", max_entries=8)
def view_for(as_of: str, alert_sig: tuple):
    alerts = pd.DataFrame(list(alert_sig), columns=["accession_no", "processed_at"]) if alert_sig else None
    return build_view(bundle(), as_of, alerts)


def db_url() -> str:
    from storage.db import DEFAULT_URL
    return os.environ.get("DATABASE_URL", DEFAULT_URL)


def read_alerts() -> pd.DataFrame:
    """Recent speed-layer alerts, or an empty frame when PostgreSQL is not running (offline use)."""
    empty = pd.DataFrame(columns=["accession_no", "item_code", "ticker", "processed_at"])
    if SS.get("db_down"):
        return empty
    try:
        import psycopg
        with psycopg.connect(db_url(), connect_timeout=2) as conn:
            return pd.read_sql("SELECT accession_no, item_code, ticker, processed_at FROM alerts "
                               "WHERE processed_at > now() - interval '3 hours' ORDER BY processed_at", conn)
    except Exception:
        SS.db_down = True
        return empty


# Helpers
def sgn(v, d=1):
    return ("+" if v > 0 else "−" if v < 0 else "") + f"{abs(v):.{d}f}%"


def chg(v):
    return '<span class="mute">—</span>' if v is None else f'<span class="{"up" if v >= 0 else "down"} num">{sgn(v)}</span>'


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def lc(s: str) -> str:
    return s[:1].lower() + s[1:]


def fmt(d: str) -> str:
    return pd.Timestamp(d).strftime("%-d %b %Y")


def ev(code):
    return V["events"].get(code, {"n": 0})


def recent_cases(code):
    return ev(code).get("recent", [])


def typical(code, w=5):
    e = ev(code)
    return e["absq"][w][50] if e.get("absq") else float("nan")


def share(code, value, w):
    """% of real past cases of this kind whose move was smaller than |value| (from the percentiles)."""
    e = ev(code)
    if not e.get("absq") or value is None:
        return None
    p, x = e["absq"][w], abs(value)
    if x <= p[0]:
        return 0
    if x >= p[100]:
        return 100
    i = next(j for j in range(1, 101) if p[j] >= x)
    return round(i - 1 + (x - p[i - 1]) / ((p[i] - p[i - 1]) or 1))


def bigger(code, value, w):
    p, n = share(code, value, w), ev(code).get("n", 0)
    return "" if p is None else f"bigger than all {n:,}" if p >= 100 else f"bigger than {p}% of {n:,}"


def edgar(c, f):
    return f"https://www.sec.gov/Archives/edgar/data/{int(c['cik'])}/{f['acc'].replace('-', '')}/"


def cmp_window(f):
    return 20 if f["elapsed"] >= 20 else 5 if f["elapsed"] >= 5 else 1


def is_just(f):
    return bool(f.get("streamAt")) and (pd.Timestamp.now(tz="UTC") - pd.Timestamp(f["streamAt"])).total_seconds() < 3600


def ago(f):
    if is_just(f):
        m = max(1, round((pd.Timestamp.now(tz="UTC") - pd.Timestamp(f["streamAt"])).total_seconds() / 60))
        return f"{m} min ago" if f["elapsed"] == 0 else f"arrived {m} min ago · filed {fmt(f['day0'])}"
    e = f["elapsed"]
    return "today" if e == 0 else "1 trading day ago" if e == 1 else f"{e} trading days ago"


def short_ago(f):
    return "now" if is_just(f) else "today" if f["elapsed"] == 0 else f"{f['elapsed']}d"


def latest(c):
    return next((f for f in c["all"] if f["id"] == c["recent"]), None) if c["recent"] is not None else None


def spark(c, n=21):
    v = [x for x in c["P"][-(n + 1):] if x is not None]
    if len(v) < 2:
        return ""
    lo, hi, W, H = min(v), max(v), 96, 32
    pts = "L".join(f"{i / (len(v) - 1) * W:.1f} {3 + (1 - (x - lo) / ((hi - lo) or 1)) * (H - 6):.1f}" for i, x in enumerate(v))
    col = "#0e9f6e" if v[-1] >= v[0] else "#df1b41"
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}"><path d="M{pts}" fill="none" stroke="{col}" stroke-width="1.6" stroke-linejoin="round"/></svg>'
    return f'<img alt="" width="{W}" height="{H}" src="data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}">'


def month_change(c):
    p = [x for x in c["P"][-22:] if x is not None]
    return (p[-1] / p[0] - 1) * 100 if len(p) > 1 else None


# Navigation
def go(route: str):
    SS.route = route
    st.query_params["r"] = route


def take(value, key):
    """Turn a widget's {"go": route} click into navigation, once per click."""
    if isinstance(value, dict) and value.get("go") and SS.get("_seen_" + key) != value.get("nonce"):
        SS["_seen_" + key] = value.get("nonce")
        if value["go"] == "done":
            SS.brief_done_at = _time.time()
            go("overview")
        else:
            go(value["go"])
        st.rerun()


def row(key, html, route, label):
    with st.container(key="row_" + key):
        st.html(html)
        st.button(label, key="go_" + key, on_click=go, args=(route,))


# State and clock
if "route" not in SS:
    SS.route = st.query_params.get("r", "overview")
if "port" not in SS:
    SS.port = None
if SS.get("sort") not in ("Newest", "Biggest move", "A–Z"):
    SS.sort = "Newest"

B = bundle()
alerts = read_alerts()
DEMO = json.loads(META_FILE.read_text()).get("_demo_date", {}).get(B.data_dir.name)
default_as_of = pd.Timestamp(os.environ.get("ADIL_AS_OF") or DEMO or B.filings.dropna(subset=["ticker"]).day0.max())
chosen = pd.Timestamp(SS.get("as_of", default_as_of))
if not alerts.empty:  # the replay moves the demo clock forward to the newest alerted filing
    acc_day0 = B.filings.set_index("accession_no").day0
    stream_days = alerts.accession_no.map(acc_day0.groupby(level=0).first()).dropna()
    if len(stream_days):
        chosen = max(chosen, stream_days.max())
sig = tuple((r.accession_no, str(r.processed_at)) for r in alerts.itertuples()) if not alerts.empty else ()
V0 = view_for(str(chosen.date()), sig)
SIMULATE = alerts.empty  # no live stream: the app plays the newest filings as arrivals itself
sim = SS.get("sim")
if sim is None or sim.get("asOf") != V0["asOf"]:
    sim = SS.sim = {"asOf": V0["asOf"], "released": {}, "t0": _time.time()}
    if V0["arrivals"]:
        a0 = V0["arrivals"][0]
        sim["released"][f"{a0['tk']}/{a0['id']}"] = (pd.Timestamp.now(tz="UTC") - pd.Timedelta(minutes=2)).isoformat()
V = with_arrivals(V0, sim["released"]) if SIMULATE else V0
COS = {c["tk"]: c for c in V["companies"]}
if SS.port is None:
    SS.port = list(V["portfolio"])
PORT = [t for t in SS.port if t in COS]
NOW = pd.Timestamp.now(tz="UTC").isoformat()


def digest():
    withf = [(COS[t], latest(COS[t])) for t in PORT if latest(COS[t])]
    key = lambda x: (x[1].get("streamAt") or "", x[1]["day0"], x[1]["accepted"])
    newest = max(withf, key=key) if withf else None
    rest = [x for x in withf if x is not newest]
    moved = sorted([x for x in rest if x[1]["soFar"] is not None], key=lambda x: -abs(x[1]["soFar"]))
    unusual = [x for x in moved if (share(x[1]["c"], x[1]["soFar"], cmp_window(x[1])) or 0) >= 75]
    return withf, newest, moved, unusual


def toggle(tk):
    SS.port = [t for t in SS.port if t != tk] if tk in SS.port else SS.port + [tk]
    SS.flash = f"{'Removed' if tk not in SS.port else 'Added'} {COS[tk]['name']} {'from' if tk not in SS.port else 'to'} your portfolio."


# Briefing (stories in a dialog)
def _brief_closed():
    SS.brief_done_at = _time.time()


@st.dialog("Your briefing", width="large", on_dismiss=_brief_closed)
def briefing():
    SS.brief_open_at = _time.time()
    take(W.stories(V, PORT, key="stories", now=NOW, sig=SS.get("brief_n", 0)), "stories")


# Live: toast when the speed layer writes a new alert
if not SS.get("db_down"):
    @st.fragment(run_every="4s")
    def live():
        fresh = read_alerts()
        seen = SS.setdefault("seen_alerts", set(alerts.accession_no))
        new = [r for r in fresh.itertuples() if r.accession_no not in seen]
        for r in new[:3]:
            seen.add(r.accession_no)
            name = COS.get(r.ticker, {}).get("name", r.ticker)
            st.toast(f"**New 8-K · {name}**  \n{ITEMS.get(r.item_code, ('Filing',))[0]}. Usually moves about ±{typical(r.item_code):.1f}% in a week.", icon=":material/notifications:")
        if new:
            seen.update(r.accession_no for r in new)
            st.rerun(scope="app")
    live()


# Arrivals without a live stream
AUTO_GAPS = [8, 20, 32]  # seconds after the briefing: three filings arrive on their own


def release(a):
    key = f"{a['tk']}/{a['id']}"
    if key in sim["released"]:
        return
    sim["released"][key] = pd.Timestamp.now(tz="UTC").isoformat()
    c = next((x for x in V0["companies"] if x["tk"] == a["tk"]), None)
    f = next((x for x in c["all"] if x["id"] == a["id"]), None) if c else None
    if f:
        SS.setdefault("toasts", []).append(f"**New 8-K · {c['name']}**  \n{f['title']}. Filings like this usually move a stock about ±{typical(f['c']):.1f}% in a week.")


def pending_arrivals():
    return [a for a in V0["arrivals"] if f"{a['tk']}/{a['id']}" not in sim["released"]]


for msg in SS.pop("toasts", []):
    st.toast(msg, icon=":material/notifications:")

if SIMULATE and V0["arrivals"]:
    @st.fragment(run_every="3s")
    def arrivals_timer():
        n = len(sim["released"])
        if n == 0 or n > len(AUTO_GAPS) or not pending_arrivals():
            return  # the last planned filing waits for the "Simulate" button
        base = SS.get("brief_done_at") or ((SS.get("brief_open_at") or sim["t0"]) + 45)
        if _time.time() >= base + AUTO_GAPS[n - 1]:
            release(pending_arrivals()[0])
            st.rerun(scope="app")
    arrivals_timer()


# Sidebar
def sidebar(route):
    sb = st.sidebar
    sb.html('<div class="logo"><b>8-K</b>Impact Engine</div>')
    opts = [f"{c['tk']} · {c['name']}" for c in V["companies"]] + [f"{k} · {v[0]}" for k, v in ITEMS.items()]
    pick = sb.selectbox("Search", opts, index=None, placeholder="Search a company or kind of news…", label_visibility="collapsed", key=f"search_{route}")
    if pick:
        k = pick.split(" · ")[0]
        go(f"company/{k}" if k in COS else f"event/{k}")
        st.rerun()
    for r, label, icon in [("briefing", "Briefing", ":material/auto_stories:"), ("overview", "Overview", ":material/space_dashboard:"),
                           ("portfolio", "Portfolio", ":material/format_list_bulleted:"), ("events", "Event types", ":material/category:")]:
        on = route.split("/")[0] == r or (r == "events" and route.startswith("event/"))
        if sb.button(label, icon=icon, key=f"nav_{'on_' if on else ''}{r}", width="stretch"):
            if r == "briefing":
                SS.brief_n = SS.get("brief_n", 0) + 1
                SS.open_brief = True
            else:
                go(r)
            st.rerun()
    sb.html(f'<div class="side-label">Your companies · {len(PORT)}</div>')
    SS.sort = sb.segmented_control("Sort", ["Newest", "Biggest move", "A–Z"], default=SS.sort, key="sortctl", label_visibility="collapsed") or "Newest"
    cos = [COS[t] for t in PORT]
    if SS.sort == "A–Z":
        cos.sort(key=lambda c: c["name"])
    elif SS.sort == "Biggest move":
        cos.sort(key=lambda c: -(abs(latest(c)["soFar"]) if latest(c) and latest(c)["soFar"] is not None else -1))
    else:
        cos.sort(key=lambda c: (c["all"][0].get("streamAt") or "", c["all"][0]["day0"], c["all"][0]["accepted"]) if c["all"] else ("", "", ""), reverse=True)
    with sb:
        for c in cos:
            f = latest(c)
            l0 = c["all"][0] if c["all"] else None
            just = f and is_just(f)
            sub = (f'<span style="color:var(--accent)">Just in</span> · {esc(ITEMS[f["c"]][0])}' if just else esc(ITEMS[f["c"]][0])) if f else \
                (f"Quiet · last filing {l0['elapsed']}d ago" if l0 else "No filings in our data")
            right = (f'{chg(f["soFar"]) if f["soFar"] is not None else "<span class=mute>new</span>"}<div>{short_ago(f)}</div>' if f else "")
            cur = route.startswith(f"company/{c['tk']}")
            row(f"side_{c['tk']}", f'<div class="co{" cur" if cur else ""}"><div class="av">{c["tk"]}{"<span class=live></span>" if just else ""}</div><div style="min-width:0"><div class="n">{esc(c["name"])}</div><div class="s">{sub}</div></div><div class="c">{right}</div></div>',
                f"company/{c['tk']}", f"Open {c['name']}")
    if SIMULATE and pending_arrivals():
        if sb.button("Simulate the newest filing arriving", icon=":material/notifications_active:", key="simulate", width="stretch"):
            release(pending_arrivals()[0])
            st.rerun()
    with sb.expander(f"Demo date · {fmt(V['asOf'])}", icon=":material/schedule:"):
        st.caption("Everything is shown as if today were this date: reactions and past cases only use prices up to it.")
        presets = {"Latest filing in our data": str(pd.Timestamp(default_as_of).date())}
        for d in busy_dates(B, PORT or V["portfolio"]):
            presets[f"Busy month · {fmt(d)}"] = d
        st.selectbox("Jump to", list(presets), index=None, placeholder="Jump to…", key="preset",
                     on_change=lambda: SS.preset and SS.update(as_of=presets[SS.preset]))
        st.date_input("Or pick a date", value=pd.Timestamp(V["asOf"]).date(), min_value=date(2005, 3, 1),
                      max_value=pd.Timestamp(V["dataEnd"]).date(), format="DD/MM/YYYY", key=f"asof_{V['asOf']}",
                      on_change=lambda: SS.update(as_of=str(SS[f"asof_{V['asOf']}"])))
    sb.html(f'<div class="foot">{esc(V["label"])}. Live feed: {"replay via Kafka" if not SS.get("db_down") else "off (no database)"}.</div>')


# Pages
def page_overview():
    withf, newest, moved, unusual = digest()
    n, m = len(withf), len(PORT)
    st.html(f'<div class="kicker">Your portfolio · last {RECENT_DAYS} trading days · as of {fmt(V["asOf"])}</div>')
    st.title(f"{n} of your {m} companies filed news" if n else "A quiet month for your companies")
    if unusual:
        c, f = unusual[0]
        lead = f'<b>{c["name"]}</b> moved <b class="{"up" if f["soFar"] >= 0 else "down"}">{sgn(f["soFar"])}</b> against the market after its {ITEMS[f["c"]][0].lower()}, {bigger(f["c"], f["soFar"], cmp_window(f))} similar past cases.'
    elif newest:
        c, f = newest
        lead = f'Newest: <b>{c["name"]}</b>, {lc(f["title"])} ({ago(f)}). The rest moved within their usual range.'
    else:
        lead = f"None of your companies filed an 8-K in the last {RECENT_DAYS} trading days."
    st.html(f'<p class="verdict">{lead}</p>')
    b1, b2, _ = st.columns([1.1, 1.1, 3])
    if b1.button("Play briefing", type="primary", icon=":material/play_arrow:", width="stretch"):
        SS.brief_n = SS.get("brief_n", 0) + 1
        SS.open_brief = True
        st.rerun()
    b2.button("Open portfolio", icon=":material/format_list_bulleted:", on_click=go, args=("portfolio",), width="stretch")
    reacted = [f["soFar"] for _, f in withf if f["soFar"] is not None]
    avg = sum(reacted) / len(reacted) if reacted else None
    cols = st.columns(3)
    for col, (v, k) in zip(cols, [(n, "companies with a new 8-K filing"), (len(unusual), "moved more than 3 in 4 similar past cases"),
                                  (chg(avg) if avg is not None else "—", "average move since those filings, equal-weighted")]):
        with col.container(key=f"card_stat_{k[:6]}"):
            st.html(f'<div class="stat"><div class="v num">{v}</div><div class="k">{k}</div></div>')
    left, right = st.columns([1.25, 1])
    with left.container(key="card_bars"):
        st.subheader("Since each latest filing, against the market")
        rows = sorted([(c, f) for c, f in withf if f["soFar"] is not None], key=lambda x: x[1]["soFar"])
        if rows:
            lim = max(5, max(abs(f["soFar"]) for _, f in rows))
            html = '<div class="hbars">'
            for c, f in rows:
                v = f["soFar"]
                w = abs(v) / lim * 50
                side = f"left:50%;width:{w:.1f}%" if v >= 0 else f"right:50%;width:{w:.1f}%"
                html += (f'<div class="hb"><b>{c["tk"]}</b><span class="mute">{esc(ITEMS[f["c"]][0])}</span>'
                         f'<div class="track"><i class="{"up" if v >= 0 else "down"}" style="{side}"></i></div>{chg(v)}</div>')
            st.html(html + "</div>")
            st.caption("The company's own move after removing the whole market's move (SPY).")
        else:
            st.caption("No reactions yet: the newest filings came in today." if withf else "No new filings, so nothing to compare.")
    with right.container(key="card_attention"):
        st.subheader("Needs your attention")
        order = ([newest] if newest else []) + [x for x in moved if newest is None or x[0] is not newest[0]]
        for c, f in order[:5]:
            just = is_just(f)
            note = f"usually ±{typical(f['c']):.1f}% in a week" if f["soFar"] is None else f"{bigger(f['c'], f['soFar'], cmp_window(f))} similar cases"
            row(f"att_{c['tk']}", f'<div class="arow"><div class="av">{c["tk"]}{"<span class=live></span>" if just else ""}</div><div><div class="l1">{esc(c["name"])}</div><div class="l2">{esc(f["title"])}</div><div class="l3">{ago(f)} · {note}</div></div><div class="big">{chg(f["soFar"]) if f["soFar"] is not None else "<span class=mute>new</span>"}</div></div>',
                f"company/{c['tk']}", f"Open {c['name']}")
        if not order:
            st.caption("Nothing new.")
    st.caption("Portfolio figures are equal-weighted: the app doesn't know how much of each stock you hold.")


def page_portfolio():
    st.title("Portfolio")
    st.html('<p class="sub">Search by name or ticker, filter by sector, add or remove companies.</p>')
    if SS.get("flash"):
        st.toast(SS.pop("flash"), icon=":material/check_circle:")
    q = st.text_input("Search", placeholder="Search companies or tickers, e.g. Nvidia or NVDA", label_visibility="collapsed", key="pq")
    others = [c for c in V["companies"] if c["tk"] not in PORT]
    if others:
        st.html('<div class="side-label">Not in your portfolio · click to add</div>')
        with st.container(horizontal=True, key="addback", gap="small"):
            for c in others:
                st.button(f"{c['tk']} · {c['name']}", icon=":material/add:", key=f"add_{c['tk']}", on_click=toggle, args=(c["tk"],))
    secs = sorted({c["sec"] for c in V["companies"]})
    sec = st.pills("Sector", ["All sectors"] + secs, default="All sectors", key="psec", label_visibility="collapsed")
    show = [c for c in V["companies"] if (q and (q.lower() in (c["name"] + " " + c["tk"]).lower())) or (not q and c["tk"] in PORT)]
    if sec and sec != "All sectors":
        show = [c for c in show if c["sec"] == sec]
    with st.container(key="card_port"):
        if not show:
            st.caption("No companies match. Try a ticker, e.g. ADM.")
        for c in show:
            f, l0 = latest(c), (c["all"][0] if c["all"] else None)
            mm = month_change(c)
            line2 = f'{esc(ITEMS[f["c"]][0])} · {chg(f["soFar"]) + " <span class=mute>since filing</span>" if f["soFar"] is not None else "<span class=mute>no reaction yet</span>"}' if f else \
                f'<span class="mute">No new filings · last: {esc(lc(l0["title"])) if l0 else "none"}</span>'
            line3 = (f'<span style="color:var(--accent)">Just in · {ago(f)}</span>' if is_just(f) else ago(f)) if f else (f"{l0['elapsed']} trading days ago" if l0 else "")
            warn = ' <span class="pill amber">ticker match unverified</span>' if c.get("warn") else ""
            a, b = st.columns([8.2, 1.3], vertical_alignment="center")
            with a:
                row(f"p_{c['tk']}", f'<div class="prow"><div class="av">{c["tk"]}{"<span class=live></span>" if f and is_just(f) else ""}</div><div style="min-width:0"><div class="l1">{esc(c["name"])} <span class="mute" style="font-weight:400;font-size:13px">{c["tk"]} · {esc(c["sec"])}</span>{warn}</div><div class="l2">{line2}</div><div class="l3">{line3}</div></div><div>{spark(c)}</div><div class="px num">${c["P"][-1]:.2f}<small class="{"up" if (mm or 0) >= 0 else "down"}">{sgn(mm) if mm is not None else ""} 1M</small></div></div>',
                    f"company/{c['tk']}", f"Open {c['name']}")
            b.button("Remove" if c["tk"] in PORT else "Add", key=f"tg_{c['tk']}", icon=":material/check:" if c["tk"] not in PORT else None,
                     type="secondary" if c["tk"] in PORT else "primary", on_click=toggle, args=(c["tk"],), width="stretch")
    st.caption(f"Prices: Yahoo Finance daily closes up to {fmt(V['asOf'])}. Sparkline: past month.")


def verdict_for(c, f):
    if f is None:
        l0 = c["all"][0] if c["all"] else None
        return f"No new 8-K in the last month. The latest was <b>{esc(lc(l0['title']))}</b> on {fmt(l0['day0'])}." if l0 else "No 8-K filings in our data."
    t = typical(f["c"])
    if f["soFar"] is None:
        return (f'<b>{esc(c["name"])}</b> filed {esc(lc(f["title"]))} {ago(f)}. The market reacts from the next session; '
                f'filings like this usually move a stock about <b>±{t:.1f}%</b> in a week.')
    w = cmp_window(f)
    return (f'Since its {esc(ITEMS[f["c"]][0].lower())} {ago(f)}, <b>{c["tk"]}</b> moved <b class="{"up" if f["soFar"] >= 0 else "down"}">{sgn(f["soFar"])}</b> '
            f'against the market. That is <b>{bigger(f["c"], f["soFar"], w)}</b> similar past cases.')


def head(c):
    a, b = st.columns([5, 1.4], vertical_alignment="center")
    a.html(f'<div style="display:flex;gap:14px;align-items:center"><div class="av" style="width:48px;height:48px;font-size:12px">{c["tk"]}</div><div><h1 style="margin:0">{esc(c["name"])}</h1><p class="sub">{c["tk"]} · {esc(c["sec"])}</p></div></div>')
    inp = c["tk"] in PORT
    b.button("In portfolio · Remove" if inp else "Add to portfolio", key=f"head_tg_{c['tk']}", icon=":material/check:" if inp else ":material/add:",
             type="secondary" if inp else "primary", on_click=toggle, args=(c["tk"],), width="stretch")
    if SS.get("flash"):
        st.toast(SS.pop("flash"), icon=":material/check_circle:")
    if c.get("warn"):
        st.warning(c["warn"], icon=":material/warning:")


def page_company(tk):
    c = COS.get(tk)
    if not c:
        st.info(f"{tk} has no prices on the demo date ({fmt(V['asOf'])}); it may not have been listed yet. Pick a later demo date in the sidebar.")
        return
    head(c)
    f = latest(c)
    st.html(f'<p class="verdict">{verdict_for(c, f)}</p>')
    if f:
        st.html(f'<p class="sub">Newest filing: {esc(f["title"])} · filed {fmt(f["day0"])} · <a href="{edgar(c, f)}" target="_blank">read it on SEC EDGAR ↗</a></p>')
    with st.container(key="card_price"):
        take(W.price_chart(V, c, key=f"price_{tk}_{V['asOf']}", now=NOW), f"price_{tk}")
    if f:
        with st.container(key="card_react"):
            mine = dict(f["w"]) if f["w"][1] is not None else None
            take(W.react_chart(V, f["c"], mine, c["tk"], key=f"react_{tk}_{V['asOf']}"), f"react_{tk}")
    left, right = st.columns([1.35, 1])
    with left.container(key="card_filings"):
        st.subheader(f"All filings · {len(c['all'])}")
        kinds = sorted({x["c"] for x in c["all"]}, key=lambda k: -sum(x["c"] == k for x in c["all"]))
        pick = st.pills("Kind", ["All"] + [ITEMS[k][0] for k in kinds], default="All", key=f"fk_{tk}", label_visibility="collapsed")
        rows = [x for x in c["all"] if pick in (None, "All") or ITEMS[x["c"]][0] == pick]
        pct = lambda v: "—" if v is None else sgn(v)    # pending windows show a dash, not "None"
        df = pd.DataFrame({"Date": [pd.Timestamp(x["day0"]) for x in rows], "Filing": [x["title"] for x in rows],
                           "Next day": [pct(x["w"][1]) for x in rows], "1 week": [pct(x["w"][5]) for x in rows], "1 month": [pct(x["w"][20]) for x in rows]})
        ev = st.dataframe(df, hide_index=True, height=360, on_select="rerun", selection_mode="single-row", key=f"fl_{tk}_{pick}",
                          column_config={"Date": st.column_config.DateColumn(format="D MMM YYYY")})
        if ev.selection.rows:
            go(f"company/{tk}/f/{rows[ev.selection.rows[0]]['id']}")
            st.rerun()
        st.caption("Moves after removing the market's move. Select a row to open the filing.")
    with right.container(key="card_cases"):
        code = f["c"] if f else (c["all"][0]["c"] if c["all"] else "2.02")
        st.subheader(f"Past cases at other companies: {ITEMS[code][0].lower()}")
        other = [r for r in recent_cases(code) if r[0] != tk][:8]
        if other:
            st.dataframe(pd.DataFrame(other, columns=["Company", "Date", "Next day", "1 week", "1 month"]), hide_index=True,
                         column_config={k: st.column_config.NumberColumn(format="%+.1f%%") for k in ["Next day", "1 week", "1 month"]})
        else:
            st.caption("No finished past cases at other companies before this date.")
        st.button("See every past case", icon=":material/arrow_forward:", key=f"seeall_{tk}", on_click=go, args=(f"event/{code}",))
    with st.container(key="card_map"):
        st.subheader("How this company connects")
        st.html('<p class="sub">Its latest filings, the kinds of news they report, real past cases at other companies, and companies in the same sector.</p>')
        peers = [p for p in V["companies"] if p["sec"] == c["sec"] and p["tk"] != tk]
        take(W.company_map(V, c, peers, key=f"map_{tk}_{V['asOf']}"), f"map_{tk}")


def page_filing(tk, fid):
    c = COS.get(tk)
    f = next((x for x in c["all"] if x["id"] == fid), None) if c else None
    if not f:
        st.error("This filing isn't available at the current demo date.")
        return
    st.button(f"{c['name']}", icon=":material/arrow_back:", type="tertiary", on_click=go, args=(f"company/{tk}",))
    st.html(f'<div class="kicker">Form 8-K · Item {", ".join(f["codes"])} · filed {fmt(f["day0"])}</div>')
    st.title(f["title"])
    st.html(f'<p class="sub">{esc(c["name"])} · {esc(" · ".join(ITEMS[k][1] for k in f["codes"]))} · <a href="{edgar(c, f)}" target="_blank">read the filing on SEC EDGAR ↗</a></p>')
    w = f["w"]
    ref = w[5] if w[5] is not None else w[1]
    if ref is None:
        v = f"Too early to tell. Filings like this usually move a stock about <b>±{typical(f['c']):.1f}%</b> in a week."
    else:
        win = 5 if w[5] is not None else 1
        v = f'{"One week" if win == 5 else "One day"} later the stock was <b class="{"up" if ref >= 0 else "down"}">{sgn(ref)}</b> against the market: <b>{bigger(f["c"], ref, win)}</b> similar past cases.'
    st.html(f'<p class="verdict">{v}</p>')
    cols = st.columns(3)
    for col, k, lab in zip(cols, (1, 5, 20), ("by the next day", "after 1 week", "after 1 month")):
        with col.container(key=f"card_w{k}"):
            st.html(f'<div class="stat"><div class="v num">{chg(w[k]) if w[k] is not None else "<span class=mute>not yet</span>"}</div><div class="k">{lab}, vs market</div></div>')
    with st.container(key="card_fprice"):
        st.subheader("Share price around this filing")
        take(W.price_chart(V, c, key=f"fprice_{tk}_{fid}_{V['asOf']}", win=[max(0, f["t"] - 15), f["t"] + 30], hl=fid, now=NOW), f"fprice_{tk}")
    with st.container(key="card_freact"):
        take(W.react_chart(V, f["c"], w, f"{tk} {f['day0'][:4]}", key=f"freact_{tk}_{fid}_{V['asOf']}"), f"freact_{tk}")
    i = c["all"].index(f)
    a, b = st.columns(2)
    if i + 1 < len(c["all"]):
        o = c["all"][i + 1]
        a.button(f"Earlier: {o['title']} ({fmt(o['day0'])})", icon=":material/arrow_back:", on_click=go, args=(f"company/{tk}/f/{o['id']}",), width="stretch")
    if i > 0:
        n = c["all"][i - 1]
        b.button(f"Later: {n['title']} ({fmt(n['day0'])})", icon=":material/arrow_forward:", on_click=go, args=(f"company/{tk}/f/{n['id']}",), width="stretch")


def page_events():
    st.title("What usually happens after each kind of news")
    st.html(f'<p class="sub">Every 8-K is tagged with the kind of news it reports. Measured on {V["filingsTotal"]:,} real filings from {V["universe"]} companies, after removing the whole market\'s move.</p>')
    q = st.text_input("Search", placeholder="Search, e.g. CEO, results, deal, cyberattack, bankruptcy", label_visibility="collapsed", key="eq")
    ql = (q or "").lower()
    alias = {"5.02": "ceo cfo executive director fired resign quit hired", "2.02": "earnings results revenue profit", "1.01": "deal contract agreement merger",
             "1.05": "cyber hack breach security", "4.02": "restatement accounting error", "2.05": "layoffs job cuts", "1.03": "chapter 11 insolvency"}
    hit = lambda code, e: not ql or ql in (e["p"] + " " + e["o"] + " " + code + " " + alias.get(code, "")).lower()
    groups = [("card_measured", "Measured with many real past filings", lambda e: e["real"]),
              ("card_small", f"Small samples (fewer than {V['minCases']} past filings): treat with care", lambda e: 0 < e["n"] < V["minCases"])]
    for key, title, keep in groups:
        items = sorted([(c, e) for c, e in V["events"].items() if keep(e) and hit(c, e)], key=lambda x: -typical(x[0]))
        if not items:
            continue
        with st.container(key=key):
            st.subheader(title)
            for code, e in items:
                row(f"ev_{code.replace('.', '_')}", f'<div class="arow"><div class="av" style="font-size:10.5px">{code}</div><div><div class="l1">{esc(e["p"])}</div><div class="l3">{esc(e["o"])} · {e["n"]:,} past filings</div></div><div class="big num">±{typical(code):.1f}%<div class="l3" style="font-weight:400;text-align:right">usual move in a week</div></div></div>',
                    f"event/{code}", f"Open {e['p']}")
    none = [(c, e) for c, e in V["events"].items() if e["n"] == 0 and hit(c, e)]
    if none:
        with st.container(key="card_unmeasured"):
            st.subheader("No finished past cases in our data yet")
            st.html("<div>" + "".join(f'<span class="pill" style="margin:3px">{k} · {esc(e["p"])}</span>' for k, e in none) + "</div>")


def page_event(code):
    e = V["events"].get(code)
    if not e:
        st.error("Unknown item code.")
        return
    st.button("Event types", icon=":material/arrow_back:", type="tertiary", on_click=go, args=("events",))
    st.html(f'<div class="kicker">Form 8-K · Item {code} · {esc(e["o"])}</div>')
    st.title(f"What usually happens after: {e['p'].lower()}")
    if not e["n"]:
        st.info("There are no finished past cases of this kind in our data before this date.")
        return
    down = round(e["down"][5])
    span = f"{e['first'][:4]}–{e['last'][:4]}"
    small = f' <span class="pill amber">small sample: {e["n"]} filings</span>' if not e["real"] else ""
    st.html(f'<p class="verdict">Across <b>{e["n"]:,} real filings</b> ({span}), the stock usually moved about <b>±{typical(code):.1f}%</b> in a week against the market. It fell in {down}% of cases and rose in {100 - down}%.{small}</p>')
    with st.container(key="card_ereact"):
        take(W.react_chart(V, code, None, "", key=f"ereact_{code}_{V['asOf']}"), f"ereact_{code}")
    with st.container(key="card_dots"):
        take(W.dots(V, code, key=f"dots_{code}_{V['asOf']}"), f"dots_{code}")
    a, b = st.columns([1.3, 1])
    with a.container(key="card_examples"):
        st.subheader("Most recent examples")
        st.dataframe(pd.DataFrame(e["recent"][:10], columns=["Company", "Date", "Next day", "1 week", "1 month"]), hide_index=True,
                     column_config={k: st.column_config.NumberColumn(format="%+.1f%%") for k in ["Next day", "1 week", "1 month"]})
    with b.container(key="card_inport"):
        st.subheader("In your portfolio")
        hits = [COS[t] for t in PORT if any(x["c"] == code for x in COS[t]["all"])]
        for c in hits:
            last = next(x for x in c["all"] if x["c"] == code)
            row(f"ein_{c['tk']}", f'<div class="arow"><div class="av">{c["tk"]}</div><div><div class="l1">{esc(c["name"])}</div><div class="l3">last filed {fmt(last["day0"])}</div></div><div></div></div>',
                f"company/{c['tk']}", f"Open {c['name']}")
        if not hits:
            st.caption("None of your companies has filed this kind of news.")


# Run
route = SS.route
sidebar(route)
if SS.pop("open_brief", False) or (not SS.get("briefed") and os.environ.get("ADIL_NO_BRIEFING") != "1"):
    SS.briefed = True
    briefing()
parts = route.split("/")
if parts[0] == "company" and len(parts) >= 4 and parts[2] == "f":
    page_filing(parts[1], int(parts[3]))
elif parts[0] == "company" and len(parts) >= 2:
    page_company(parts[1])
elif parts[0] == "portfolio":
    page_portfolio()
elif parts[0] == "events":
    page_events()
elif parts[0] == "event" and len(parts) >= 2:
    page_event(parts[1])
else:
    page_overview()
