"""Independent edge cases found during the November audit."""
import math
import pandas as pd
import pytest
from core.alerts import build_alerts
from core.pipeline import compute_cars
from core.prepare import prepare
from core.stats import item_stats
from tests.unit.test_alerts import messages, stats, NOW
from tests.unit.test_pipeline import filings, prices
from tests.unit.test_prepare import raw, CAL


def test_duplicate_filing_items_do_not_double_count():
    f = filings()
    got = compute_cars(pd.concat([f, f.iloc[:1]]), prices(), windows=(1,))
    assert len(got) == 4


def test_stats_exclude_nonfinite_values():
    f = pd.DataFrame({'item_code': ['2.02']*4, 'window_days': [1]*4,
                      'status': ['complete']*4, 'car': [.01, .03, float('nan'), float('inf')]})
    row = item_stats(f).iloc[0]
    assert row['n'] == 2
    assert row['mean_car'] == pytest.approx(.02)
    # Independent sample SD sqrt(.0002), SE .01; normal approximation only.
    assert row['std_error'] == pytest.approx(.01)
    assert row['ci95_low'] == pytest.approx(.02 - 1.96*.01)
    assert row['ci95_high'] == pytest.approx(.02 + 1.96*.01)


def test_duplicate_messages_yield_one_alert():
    m = messages()
    assert len(build_alerts(pd.concat([m, m]), stats(), NOW)) == 2


def test_completely_empty_history_still_alerts():
    a = build_alerts(messages(), pd.DataFrame(), NOW)
    assert a['n'].tolist() == [0, 0]


def test_invalid_message_is_rejected():
    m = messages().assign(accession_no=None)
    with pytest.raises(ValueError, match='accession_no'):
        build_alerts(m, stats(), NOW)


def test_cik_padding_does_not_lose_mapping():
    f, i, t = raw()
    t['cik'] = t['cik'].str.zfill(10)
    out, _ = prepare(f, i, t, CAL)
    assert out.loc[out.accession_no == 'A1', 'ticker'].iloc[0] == 'AAA'


def test_expired_mapping_is_not_used():
    f, i, t = raw()
    t['valid_to'] = pd.to_datetime(['2023-12-31', '2024-06-30', None], utc=True)
    out, _ = prepare(f, i, t, CAL)
    assert out.loc[out.accession_no == 'A1', 'ticker'].isna().all()


def test_duplicate_items_do_not_change_multi_item_flag():
    f, i, t = raw()
    out, _ = prepare(f, pd.concat([i, i]), t, CAL)
    assert len(out) == 4
    assert not out.loc[out.accession_no == 'A1', 'multi_item'].any()


def test_conflicting_prices_fail_instead_of_arbitrary_choice():
    p = prices()
    p = pd.concat([p, p.iloc[[6]].assign(adj_close=999)])
    with pytest.raises(ValueError, match='price'):
        compute_cars(filings(), p, windows=(1,))


def test_missing_stock_day_does_not_bridge_return():
    p = prices()
    p = p[~((p.ticker == 'AAA') & (p.date == pd.Timestamp('2024-07-03')))]
    got = compute_cars(filings(), p, windows=(2,))
    assert got.loc[got.accession_no == 'F1', 'drop_reason'].iloc[0] == 'missing_price'


def test_mapping_accepts_different_timestamp_resolutions():
    f, i, t = raw()
    f['accepted_at'] = f.accepted_at.dt.as_unit('us')
    t['valid_from'] = t.valid_from.dt.as_unit('s')
    out, _ = prepare(f, i, t, CAL)
    assert out.loc[out.accession_no == 'A1', 'ticker'].iloc[0] == 'AAA'
