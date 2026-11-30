"""Dashboard data layer: same numbers as the model, no look-ahead, JSON-ready."""
import json

import pandas as pd
import pytest

from app.adil.data import RECENT_DAYS, build_view, busy_dates, load_bundle, mark_alerts, resolve_as_of, with_arrivals

DEMO = "2026-10-30"  # Amazon, Exxon, Chevron, Starbucks results and a Meta deal that day


@pytest.fixture(scope="module")
def bundle():
    return load_bundle()


def test_reactions_match_the_model(bundle):
    """Every finished window in the view equals the CAR the batch layer computes."""
    view = build_view(bundle, bundle.calendar.days[-1])
    cars = bundle.cars[bundle.cars.status == "complete"].set_index(["accession_no", "window_days"])["car"].sort_index()
    checked = 0
    for c in view["companies"]:
        for f in c["all"]:
            for k, v in f["w"].items():
                key = (f["acc"], int(k))
                if v is not None and key in cars.index:
                    want = cars.loc[[key]].iloc[0] * 100
                    assert v == pytest.approx(want, abs=0.006)
                    checked += 1
    assert checked > 500


def test_no_look_ahead(bundle):
    as_of = pd.Timestamp("2015-06-15")
    view = build_view(bundle, as_of)
    days = bundle.calendar.days
    a = days.searchsorted(resolve_as_of(bundle, as_of))
    assert view["cal"][-1] <= "2015-06-15"
    for c in view["companies"]:
        assert len(c["P"]) == a + 1 - c["start"]
        for f in c["all"]:
            assert f["day0"] <= "2015-06-15"
            for k, v in f["w"].items():
                if f["elapsed"] < int(k):
                    assert v is None
    for e in view["events"].values():
        if e["n"]:
            assert days.searchsorted(pd.Timestamp(e["last"])) + 20 <= a
            for _, d0, *_ in e["sample"] + e["recent"]:
                assert days.searchsorted(pd.Timestamp(d0)) + 20 <= a


def test_recent_filing_and_so_far(bundle):
    view = build_view(bundle, DEMO)
    co = {c["tk"]: c for c in view["companies"]}
    recent = lambda c: next(f for f in c["all"] if f["id"] == c["recent"])
    msft = recent(co["MSFT"])
    assert msft["elapsed"] == 1 and msft["soFar"] is not None and msft["c"] == "2.02"  # results lead over a same-day 8.01
    amzn = recent(co["AMZN"])
    assert amzn["elapsed"] == 0 and amzn["soFar"] is None


def test_arrivals_hold_and_release(bundle):
    view = build_view(bundle, DEMO)
    arr = view["arrivals"]
    assert len(arr) == 5 and {a["tk"] for a in arr} == {"AMZN", "SBUX", "META", "CVX", "XOM"}
    first = f"{arr[0]['tk']}/{arr[0]['id']}"
    v1 = with_arrivals(view, {first: "2026-11-15T00:00:00+00:00"})
    co = {c["tk"]: c for c in v1["companies"]}
    for a in arr[1:]:
        assert all(f["id"] != a["id"] for f in co[a["tk"]]["all"])  # still held back
    f0 = next(f for f in co[arr[0]["tk"]]["all"] if f["id"] == arr[0]["id"])
    assert f0["streamAt"].startswith("2026-11-15")
    assert all(len(c["all"]) == len(o["all"]) for c, o in zip(view["companies"], build_view(bundle, DEMO)["companies"]))  # original untouched


def test_view_is_json_and_alerts_attach(bundle):
    view = build_view(bundle, DEMO)
    acc = next(c for c in view["companies"] if c["tk"] == "AMZN")["all"][0]["acc"]
    alerts = pd.DataFrame({"accession_no": [acc], "processed_at": [pd.Timestamp.now(tz="UTC")]})
    mark_alerts(view, alerts)
    text = json.dumps(view)
    assert "streamAt" in text and view["portfolio"] and view["events"]["2.02"]["n"] > 10000


def test_busy_dates(bundle):
    dates = busy_dates(bundle, ["AMZN", "MSFT", "XOM"])
    assert dates and all(len(d) == 10 for d in dates)
