import pandas as pd

from core.calendar import TradingCalendar
from core.prepare import prepare

CAL = TradingCalendar(["2024-07-01", "2024-07-02", "2024-07-03", "2024-07-05"])


def raw():
    filings = pd.DataFrame(
        {
            "accession_no": ["A1", "A2", "A3"],
            "cik": ["1", "2", "3"],
            # A1 at 11:00 New York time during the session; A2 at 17:30 after the close
            "accepted_at": pd.to_datetime(["2024-07-02 15:00", "2024-07-02 21:30", "2024-07-02 21:30"], utc=True),
            "during_session": [True, False, False],
            "next_open": pd.to_datetime(["2024-07-03 13:30"] * 3, utc=True),
        }
    )
    items = pd.DataFrame({"accession_no": ["A1", "A1", "A2", "A3"], "item_code": ["2.02", "9.01", "5.02", "1.01"]})
    tickers = pd.DataFrame(
        {
            "cik": ["1", "1", "2"],
            "ticker": ["OLD", "AAA", "BBB"],  # company 1 renamed itself in 2024
            "valid_from": pd.to_datetime(["2020-01-01", "2024-01-01", "2019-01-01"]),
        }
    )
    return filings, items, tickers


def test_one_row_per_filing_item_with_ticker_valid_on_filing_date():
    out, _ = prepare(*raw(), CAL)
    out = out.set_index(["accession_no", "item_code"])
    assert len(out) == 4
    assert out.loc[("A1", "2.02"), "ticker"] == "AAA"
    assert out.loc[("A2", "5.02"), "ticker"] == "BBB"
    assert pd.isna(out.loc[("A3", "1.01"), "ticker"])


def test_day0_from_session_fields():
    out, _ = prepare(*raw(), CAL)
    out = out.set_index(["accession_no", "item_code"])
    assert out.loc[("A1", "2.02"), "day0"] == pd.Timestamp("2024-07-02")
    assert out.loc[("A2", "5.02"), "day0"] == pd.Timestamp("2024-07-03")


def test_multi_item_ignores_the_exhibits_item_9_01():
    out, _ = prepare(*raw(), CAL)
    out = out.set_index(["accession_no", "item_code"])
    assert not out.loc[("A1", "2.02"), "multi_item"]  # 2.02 + 9.01 is still one real event


def test_coverage_counts_filings_with_a_ticker():
    _, coverage = prepare(*raw(), CAL)
    assert coverage == {"filings": 3, "filings_with_ticker": 2}
