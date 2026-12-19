import numpy as np
import pandas as pd
import pytest

import config
from ai_analysis import AIAnalysisEngine
from backtest import FIXED, RESERVE, SMART, complete_months, rule_amounts, run_backtest
from conftest import make_prices
from smart_allocator import SmartAllocator, remaining_trading_days


# --- daily rule ------------------------------------------------------------

def test_multiplier_range():
    a = SmartAllocator(22000)
    assert a.multiplier(0) == pytest.approx(config.MAX_DAILY_INVESTMENT_RATIO)
    assert a.multiplier(100) == pytest.approx(config.MIN_DAILY_INVESTMENT_RATIO)
    assert a.multiplier(-5) == a.multiplier(0)
    assert a.multiplier(150) == a.multiplier(100)
    assert a.multiplier(20) > a.multiplier(50) > a.multiplier(80)


@pytest.mark.parametrize('scores', [
    [50] * 22,
    [0] * 22,
    [100] * 22,
    list(np.linspace(0, 100, 21)),
    [10, 90] * 11,
])
def test_month_uses_exactly_the_budget(scores):
    plan = SmartAllocator(10000).plan_month(scores, budget=10000)
    assert plan['daily_investment'].sum() == pytest.approx(10000)
    assert (plan['daily_investment'] >= 0).all()
    assert (plan['remaining_budget'] >= -1e-9).all()


def test_cheap_days_get_more_than_expensive_days():
    plan = SmartAllocator(10000).plan_month([90, 10, 50, 50], budget=10000)
    # Day 2 (cheap) gets more than day 1 (expensive)
    assert plan['daily_investment'].iloc[1] > plan['daily_investment'].iloc[0]


def test_todays_amount_never_exceeds_what_is_left():
    a = SmartAllocator(10000)
    assert a.todays_amount(0, 100, 2) == 100  # 3x of 50 capped at 100
    assert a.todays_amount(50, 0, 5) == 0
    assert a.todays_amount(90, 123, 1) == 123  # last day invests the rest
    assert a.todays_amount(90, 123, 1, invest_rest_on_last_day=False) < 123


def test_fast_rule_matches_allocator():
    a = SmartAllocator(10000)
    scores = [35, 80, 12, 64, 50, 99, 3]
    plan = a.plan_month(scores, budget=10000)
    fast, left = rule_amounts([a.multiplier(s) for s in scores], 10000)
    np.testing.assert_allclose(fast, plan['daily_investment'].to_numpy())
    assert left == pytest.approx(0)


def test_remaining_trading_days():
    assert remaining_trading_days('2026-12-01') == 23  # Tue 1 Dec to Thu 31 Dec
    assert remaining_trading_days('2026-12-31') == 1
    assert remaining_trading_days('2026-01-31') == 1  # Saturday, none left: still at least 1


def test_allocation_summary_follows_rule():
    a = SmartAllocator(22000)
    summary = a.get_allocation_summary(50, remaining_budget=5000, remaining_days=5)
    assert summary['base_amount'] == 1000
    assert summary['daily_amount'] == pytest.approx(1000 * a.multiplier(50))


# --- backtest --------------------------------------------------------------

def _scores(df, lookback=60):
    return AIAnalysisEngine().price_score_series(df, lookback)


def test_complete_months_drops_partial_months():
    index = pd.bdate_range('2024-01-15', '2024-04-10')
    assert [str(p) for p in complete_months(index)] == ['2024-02', '2024-03']


def test_backtest_invests_the_budget_every_month(prices):
    result = run_backtest(prices['Close'], _scores(prices), 10000, start='2019-01-01')
    summary = result['summary']
    contributed = 10000 * result['n_months']
    assert summary.loc[FIXED, 'invested'] == pytest.approx(contributed)
    assert summary.loc[SMART, 'invested'] == pytest.approx(contributed)
    reserve = summary.loc[RESERVE]
    assert reserve['invested'] + reserve['cash_left'] == pytest.approx(contributed)
    months = result['months']
    assert np.allclose(months[f'{SMART} invested'], 10000)
    assert (months['reserve_cash_after'] <= config.CARRY_OVER_MAX_MONTHS * 10000 + 1e-6).all()


def test_backtest_flat_prices_give_no_edge():
    flat = make_prices(kind='flat')
    result = run_backtest(flat['Close'], _scores(flat), 10000, start='2019-01-01')
    assert result['smart_edge_pct'] == pytest.approx(0, abs=1e-9)
    assert result['summary'].loc[SMART, 'avg_cost'] == pytest.approx(5000)


def test_backtest_uses_only_past_prices(prices):
    scores = _scores(prices)
    base = run_backtest(prices['Close'], scores, 10000, start='2019-01-01')
    # Changing prices after June 2023 must not change any decision before it
    changed = prices.copy()
    later = changed.index >= '2023-06-01'
    changed.loc[later, 'Close'] *= np.linspace(0.5, 1.5, later.sum())
    other = run_backtest(changed['Close'], _scores(changed), 10000, start='2019-01-01')
    before = base['ledger'].index < '2023-06-01'
    pd.testing.assert_frame_equal(base['ledger'][before][[FIXED, SMART, RESERVE]],
                                  other['ledger'][before][[FIXED, SMART, RESERVE]])


def test_backtest_decision_uses_previous_day_score(prices):
    scores = _scores(prices)
    result = run_backtest(prices['Close'], scores, 10000, start='2019-01-01')
    ledger = result['ledger']
    day = ledger.index[50]
    previous_day = prices.index[prices.index.get_loc(day) - 1]
    assert ledger.loc[day, 'score'] == pytest.approx(scores.loc[previous_day])


def test_backtest_finds_edge_when_prices_bounce_back():
    # On prices that swing around a trend, buying more on dips should pay off
    bouncy = make_prices(kind='mean_reverting', seed=3)
    result = run_backtest(bouncy['Close'], _scores(bouncy), 10000, start='2019-01-01')
    assert result['smart_edge_pct'] > 0
    assert result['smart_win_rate_pct'] > 50


def test_backtest_reports_edge_range(prices):
    result = run_backtest(prices['Close'], _scores(prices), 10000, start='2019-01-01')
    assert result['smart_monthly_edge_low_pct'] <= result['smart_monthly_edge_mean_pct'] \
        <= result['smart_monthly_edge_high_pct']


def test_backtest_without_complete_month_returns_none():
    short = make_prices('2024-03-05', '2024-03-20')
    assert run_backtest(short['Close'], _scores(short), 10000) is None
