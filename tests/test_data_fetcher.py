import pandas as pd
import pytest

import config
from data_fetcher import align_rates, convert_usd_oz_to_inr_gram, drop_price_glitches, to_daily_index


def test_each_day_uses_its_own_exchange_rate():
    dates = pd.DatetimeIndex(['2024-01-01', '2024-01-02', '2024-01-03'])
    usd = pd.DataFrame({'Close': [2000.0, 2000.0, 2000.0]}, index=dates)
    fx = pd.Series([80.0, 82.0, 84.0], index=dates)
    inr = convert_usd_oz_to_inr_gram(usd, fx, fallback_rate=99)
    expected = [2000 * r / config.TROY_OUNCE_TO_GRAMS for r in (80, 82, 84)]
    assert inr['Close'].tolist() == pytest.approx(expected)
    assert inr['USDINR'].tolist() == [80, 82, 84]


def test_missing_rates_use_last_known_rate():
    prices = pd.DatetimeIndex(['2024-01-01', '2024-01-02', '2024-01-03', '2024-01-04'])
    fx = pd.Series([81.0, 83.0], index=pd.DatetimeIndex(['2024-01-02', '2024-01-03']))
    rates = align_rates(prices, fx, fallback_rate=99)
    assert rates.tolist() == [81, 81, 83, 83]


def test_no_rates_uses_fallback():
    prices = pd.DatetimeIndex(['2024-01-01', '2024-01-02'])
    rates = align_rates(prices, pd.Series(dtype=float), fallback_rate=83)
    assert rates.tolist() == [83, 83]


def test_daily_index_drops_time_and_zone():
    stamps = pd.DatetimeIndex(['2024-01-02 00:00', '2024-01-03 00:00'], tz='America/New_York')
    df = to_daily_index(pd.DataFrame({'Close': [1.0, 2.0]}, index=stamps))
    assert df.index.tz is None
    assert list(df.index) == [pd.Timestamp('2024-01-02'), pd.Timestamp('2024-01-03')]


def test_glitched_prices_are_dropped_but_real_moves_kept():
    # Two days quoted at 1/100 (an unadjusted unit split), then a real 20% jump
    closes = [33.3, 33.4, 33.5, 0.336, 0.336, 33.6, 33.7, 40.4, 40.5, 40.6]
    df = pd.DataFrame({'Close': closes}, index=pd.bdate_range('2019-12-16', periods=len(closes)))
    cleaned = drop_price_glitches(df)
    assert 0.336 not in cleaned['Close'].tolist()
    assert len(cleaned) == len(closes) - 2
    assert 40.4 in cleaned['Close'].tolist()
