"""Dashboard components. Each call renders one widget from web/charts.js in an iframe.

A click inside a widget returns {"go": "<route>", "nonce": n}; the app turns it into navigation.
Each widget gets only the slice of the view it needs (one company, the event types it shows).
"""
from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components

_widget = components.declare_component("adil_widget", path=str(Path(__file__).parent / "web"))


def _events(view: dict, codes, light=False) -> dict:
    out = {}
    for c in codes:
        e = view["events"].get(c)
        if e is None:
            continue
        if light:  # enough for "typical move" and names
            out[c] = {k: e[k] for k in ("p", "o", "n", "real") if k in e}
            if "absq" in e:
                out[c]["absq"] = e["absq"]
        else:
            out[c] = dict(e)  # a copy: the cached view is shared between sessions and must not be edited
    return out


def _base(view: dict, start=None, codes=(), light=False) -> dict:
    return {"asOf": view["asOf"], "recentDays": view["recentDays"], "minCases": view.get("minCases", 30),
            "cal": view["cal"][start:] if start is not None else view["cal"][-1:],
            "events": _events(view, codes, light), "portfolio": view.get("portfolio", []), "companies": []}


def _co(co: dict) -> dict:
    return {**co, "start": 0}


def price_chart(view, co, key, win=None, hl=None, now=None, range_="1Y"):
    opt = {"range": range_}
    if win:
        opt["win"] = win
    if hl is not None:
        opt["hl"] = hl
    v = _base(view, co["start"], {f["c"] for f in co["all"]}, light=True)
    return _widget(kind="price", view=v, co=_co(co), opt=opt, now=now, key=key, default=None)


def react_chart(view, code, mine, name, key, title=None, window=5):
    opt = {"window": window, **({"title": title} if title else {})}
    return _widget(kind="react", view=_base(view, codes=[code]), code=code, mine=mine, name=name, opt=opt, key=key, default=None)


def company_map(view, co, peers, key):
    codes = {f["c"] for f in co["all"][:6]}
    v = _base(view, codes=codes)
    for c in v["events"].values():
        c.pop("sample", None)
    v["companies"] = [{"tk": p["tk"], "name": p["name"], "sec": p["sec"]} for p in peers]
    return _widget(kind="map", view=v, co=_co({**co, "P": []}), key=key, default=None)


def dots(view, code, key, window=5):
    return _widget(kind="dots", view=_base(view, codes=[code]), code=code, opt={"window": window}, key=key, default=None)


def stories(view, port, key, now=None, sig=None):
    cos = [{**{k: v for k, v in c.items() if k not in ("P", "all")}, "all": c["all"][:4]} for c in view["companies"] if c["tk"] in port]
    codes = {f["c"] for c in cos for f in c["all"][:2]}
    v = {**_base(view, codes=codes), "companies": cos, "portfolio": port}
    return _widget(kind="stories", view=v, opt={"port": port}, now=now, sig=sig, key=key, default=None)
