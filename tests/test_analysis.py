import numpy as np
import pandas as pd

import config
from ai_analysis import AIAnalysisEngine
from conftest import make_prices

engine = AIAnalysisEngine()


def test_score_is_not_stuck_at_50_with_short_window(prices):
    # The app passes a 60-day window while the default percentile window is 90.
    # The score used to be a flat 50 in that case.
    short = prices.tail(60)
    scores = {round(engine.calculate_price_score(prices.iloc[:i], lookback_days=60), 6)
              for i in range(len(prices) - 50, len(prices))}
    assert len(scores) > 10
    assert engine.calculate_price_score(short) != 50


def test_score_works_on_raw_prices_without_indicators(prices):
    raw = prices[['Close']]
    with_indicators = engine.calculate_technical_indicators(prices)
    assert np.isclose(engine.calculate_price_score(raw, 60), engine.calculate_price_score(with_indicators, 60))


def test_score_range_and_direction():
    index = pd.bdate_range('2023-01-01', periods=120)
    falling = pd.DataFrame({'Close': np.linspace(200, 100, 120)}, index=index)
    rising = pd.DataFrame({'Close': np.linspace(100, 200, 120)}, index=index)
    low = engine.calculate_price_score(falling, 60)
    high = engine.calculate_price_score(rising, 60)
    assert 0 <= low < 20
    assert 80 < high <= 100


def test_score_is_neutral_with_too_little_history():
    df = pd.DataFrame({'Close': [100.0, 101.0, 99.0]}, index=pd.bdate_range('2024-01-01', periods=3))
    assert engine.calculate_price_score(df) == 50


def test_score_series_uses_no_future_prices(prices):
    scores = engine.price_score_series(prices, 60)
    changed = prices.copy()
    changed.iloc[-100:, changed.columns.get_loc('Close')] *= 1.5
    changed_scores = engine.price_score_series(changed, 60)
    pd.testing.assert_series_equal(scores.iloc[:-100], changed_scores.iloc[:-100])


def test_score_series_matches_single_score(prices):
    series = engine.price_score_series(prices, 90)
    assert np.isclose(series.iloc[-1], engine.calculate_price_score(prices, 90))
    assert np.isclose(series.iloc[-200], engine.calculate_price_score(prices.iloc[:-199], 90))


def test_score_weights_add_up_to_one():
    assert np.isclose(sum(config.SCORE_WEIGHTS.values()), 1.0)


def test_rsi_handles_one_way_moves():
    up = pd.Series(np.arange(1.0, 40.0))
    flat = pd.Series(np.full(40, 5.0))
    assert engine.calculate_rsi(up).iloc[-1] == 100
    assert np.isnan(engine.calculate_rsi(flat).iloc[-1])


def test_forecast_returns_requested_trading_days(prices):
    predictions = engine.predict_future_prices(prices, days_ahead=22)
    assert len(predictions) == 22
    dates = [pd.Timestamp(p['date']) for p in predictions]
    assert all(d.weekday() < 5 for d in dates)
    assert dates[0] > prices.index[-1]
    assert all(p['price_lower'] <= p['predicted_price'] <= p['price_upper'] for p in predictions)


def test_forecast_needs_enough_history(prices):
    assert engine.predict_future_prices(prices.tail(30)) is None


def test_forecast_check_reports_both_errors(prices):
    check = engine.evaluate_forecast(prices, horizon=10)
    assert check['n_tests'] > 0
    assert check['forecast_error_pct'] > 0
    assert check['naive_error_pct'] > 0
    assert 0 <= check['direction_hit_pct'] <= 100


def test_trend_prediction_runs(prices):
    assert engine.predict_trend(prices) in {'up', 'down', 'neutral'}


def test_signal_on_full_history(prices):
    signal = engine.generate_investment_signal(prices, analysis_days=60)
    assert 0 <= signal['price_score'] <= 100
    assert set(signal['score_components']) == set(config.SCORE_WEIGHTS)
    assert signal['min_price'] == prices['Close'].tail(60).min()


def test_flat_prices_score_neutral():
    flat = make_prices(kind='flat')
    signal = engine.generate_investment_signal(flat, analysis_days=60)
    assert 30 <= signal['price_score'] <= 70
