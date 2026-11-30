"""EDGAR parsing for the data refresh, the recent-replay cut and the offline HTML build (no network)."""
import json

import pandas as pd

from ingest.refresh_live import parse_submissions
from scripts.build_offline_html import build
from scripts.make_recent_replay import cut

DOC = {"cik": "6281", "filings": {"recent": {
    "accessionNumber": ["0000006281-25-000010", "0000006281-25-000009", "0000006281-25-000008", "0000006281-24-000099"],
    "form": ["8-K", "10-Q", "8-K", "8-K"],
    "acceptanceDateTime": ["2025-02-19T07:01:12.000Z", "2025-02-18T16:30:00.000Z", "2025-01-10T17:45:00.000Z", "2024-11-26T07:04:01.000Z"],
    "items": ["2.02,9.01", "", "5.02,7.01,9.01", "2.02,9.01"]}}}


def test_parse_submissions_keeps_new_8k_items():
    after = pd.Timestamp("2024-11-26 12:04:01", tz="UTC")
    sel, ev = parse_submissions(DOC, "ADI", after, {"1.01", "2.02", "5.02"})
    assert [(r["accession_no"], r["item_code"]) for r in sel] == [("0000006281-25-000010", "2.02"), ("0000006281-25-000008", "5.02")]
    assert {e["item_code"] for e in ev} == {"2.02", "5.02", "7.01"}  # exhibits item 9.01 is not an event
    first = sel[0]
    assert first["cik"] == "0000006281" and str(first["accepted_at"].tz) == "UTC"
    assert first["accepted_at"] == pd.Timestamp("2025-02-19 07:01:12", tz="UTC")
    assert sel[1]["multi_item"] is True


def test_recent_replay_cut(tmp_path):
    out = cut(__import__("pathlib").Path("data/edgar_20y"), 6, tmp_path)
    assert len(out) and out.ticker.notna().all()
    assert (out.accepted_at.max() - out.accepted_at.min()) <= pd.Timedelta(weeks=6)
    assert (tmp_path / "filing_items.parquet").exists()


def test_offline_html_inlines_everything():
    page = build()
    assert "window.V={" in page and "/*VIEW*/" not in page and "url(fonts/" not in page
    view = json.loads(page.split("window.V=", 1)[1].split(";window.ICONS=", 1)[0])
    assert len(view["companies"]) >= 20 and view["events"]["2.02"]["sample"] and len(view["arrivals"]) == 5
    assert "<script src=" not in page and "https://fonts" not in page  # works offline


def test_fetch_script_parses_8k_pages_and_sectors():
    from scripts.fetch_edgar_dataset import PORTFOLIO, eight_ks, sector_from_sic
    page = {"accessionNumber": ["a1", "a2", "a3", "a4"], "form": ["8-K", "10-K", "8-K", "8-K"],
            "filingDate": ["2024-02-01", "2024-02-02", "2004-12-30", "2019-06-07"],
            "acceptanceDateTime": ["2024-02-01T16:30:00.000Z"] * 4, "items": ["2.02,9.01", "", "1.01", "4.02,5.02"]}
    rows = eight_ks([page, None], "KHC", "0001637459")
    assert [(r[0], r[3], r[6]) for r in rows] == [("a1", "2.02", False), ("a4", "4.02", True), ("a4", "5.02", True)]
    assert sector_from_sic("2834") == "Health care" and sector_from_sic("6798") == "Real estate" and sector_from_sic(None) == "Other"
    assert len(PORTFOLIO) >= 20 and len(set(PORTFOLIO.values())) >= 10
