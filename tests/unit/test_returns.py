import pandas as pd
import pytest

from core.returns import abnormal_returns, daily_returns

D = pd.to_datetime(["2024-07-01", "2024-07-02", "2024-07-03"])


def test_daily_returns_from_prices():
    r = daily_returns(pd.Series([100.0, 110.0, 99.0], index=D))
    assert list(r.index) == list(D[1:])  # the first day has no return
    assert r.tolist() == pytest.approx([0.10, -0.10])


def test_daily_returns_sorts_by_date_first():
    r = daily_returns(pd.Series([99.0, 100.0, 110.0], index=D[[2, 0, 1]]))
    assert r.tolist() == pytest.approx([0.10, -0.10])


def test_missing_price_gives_missing_return():
    r = daily_returns(pd.Series([100.0, None, 99.0], index=D))
    assert r.isna().all()


def test_abnormal_return_subtracts_market_on_same_date():
    stock = pd.Series([0.03, -0.01], index=D[1:])
    market = pd.Series([0.01, -0.005], index=D[1:])
    assert abnormal_returns(stock, market).tolist() == pytest.approx([0.02, -0.005])


def test_date_without_market_return_is_dropped():
    stock = pd.Series([0.03, -0.01], index=D[1:])
    market = pd.Series([0.01], index=D[1:2])
    ar = abnormal_returns(stock, market)
    assert list(ar.index) == [D[1]]
