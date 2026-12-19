import numpy as np
import pandas as pd
import pytest

import config
from ai_analysis import AIAnalysisEngine
from backtest import FIXED, MONTH_START, SMART, complete_months, rule_amounts, run_backtest
from conftest import make_prices
from smart_allocator import SmartAllocator


# --- the Smart rule ------------------------------------------------------------

def test_multiplier_range():
    a = SmartAllocator(22000)
    assert a.multiplier(0) == pytest.approx(config.MAX_DAILY_INVESTMENT_RATIO)
    assert a.multiplier(100) == pytest.approx(config.MIN_DAILY_INVESTMENT_RATIO)
    assert a.multiplier(-5) == a.multiplier(0)
    assert a.multiplier(150) == a.multiplier(100)
    assert a.multiplier(20) > a.multiplier(50) > a.multiplier(80)


def test_todays_amount_never_exceeds_what_is_left():
    a = SmartAllocator(10000)
    assert a.todays_amount(0, 100, 2) == 100
    assert a.todays_amount(50, 0, 5) == 0
    assert a.todays_amount(90, 123, 1) == 123
    assert a.todays_amount(90, 123, 1, invest_rest_on_last_day=False) < 123


@pytest.mark.parametrize('scores', [[50] * 22, [0] * 22, [100] * 22, list(np.linspace(0, 100, 21)), [10, 90] * 11])
def test_rule_uses_exactly_the_budget(scores):
    a = SmartAllocator(10000)
    amounts, left = rule_amounts([a.multiplier(s) for s in scores], 10000)
    assert amounts.sum() == pytest.approx(10000)
    assert (amounts >= 0).all() and left == pytest.approx(0)


def test_rule_matches_allocator_day_by_day():
    a = SmartAllocator(10000)
    scores = [35, 80, 12, 64, 50, 99, 3]
    fast, _ = rule_amounts([a.multiplier(s) for s in scores], 10000)
    remaining = 10000.0
    for i, score in enumerate(scores):
        amount = a.todays_amount(score, remaining, len(scores) - i)
        assert fast[i] == pytest.approx(amount)
        remaining -= amount


# --- backtest ------------------------------------------------------------------

def _scores(df, lookback=60):
    return AIAnalysisEngine().price_score_series(df, lookback)


def test_complete_months_drops_partial_months():
    index = pd.bdate_range('2024-01-15', '2024-04-10')
    assert [str(p) for p in complete_months(index)] == ['2024-02', '2024-03']


def test_every_strategy_invests_the_same_budget(prices):
    result = run_backtest(prices['Close'], _scores(prices), 10000, start='2019-01-01')
    contributed = 10000 * result['n_months']
    for name in (FIXED, MONTH_START, SMART):
        assert result['summary'].loc[name, 'invested'] == pytest.approx(contributed)
    ledger = result['ledger']
    first_days = ledger.groupby(ledger.index.to_period('M')).head(1)
    assert (first_days[MONTH_START] == 10000).all()


def test_flat_prices_give_no_edge():
    flat = make_prices(kind='flat')
    result = run_backtest(flat['Close'], _scores(flat), 10000, start='2019-01-01')
    assert result['smart_edge_pct'] == pytest.approx(0, abs=1e-9)
    assert result['month_start_edge_pct'] == pytest.approx(0, abs=1e-9)
    assert result['perfect_foresight_pct'] == pytest.approx(0, abs=1e-9)


def test_perfect_foresight_bounds_every_strategy(prices):
    result = run_backtest(prices['Close'], _scores(prices), 10000, start='2019-01-01')
    months = result['months']
    for name in (MONTH_START, SMART):
        assert (months[f'{name} edge %'] <= months['Perfect foresight edge %'] + 1e-9).all()
        assert (months[f'{name} edge %'] >= months['Worst timing edge %'] - 1e-9).all()
    assert result['perfect_foresight_pct'] > 0 > result['worst_timing_pct']


def test_backtest_uses_only_past_prices(prices):
    base = run_backtest(prices['Close'], _scores(prices), 10000, start='2019-01-01')
    changed = prices.copy()
    later = changed.index >= '2023-06-01'
    changed.loc[later, 'Close'] *= np.linspace(0.5, 1.5, later.sum())
    other = run_backtest(changed['Close'], _scores(changed), 10000, start='2019-01-01')
    before = base['ledger'].index < '2023-06-01'
    pd.testing.assert_frame_equal(base['ledger'][before][[FIXED, MONTH_START, SMART]],
                                  other['ledger'][before][[FIXED, MONTH_START, SMART]])


def test_decision_uses_previous_day_score(prices):
    scores = _scores(prices)
    ledger = run_backtest(prices['Close'], scores, 10000, start='2019-01-01')['ledger']
    day = ledger.index[50]
    previous_day = prices.index[prices.index.get_loc(day) - 1]
    assert ledger.loc[day, 'score'] == pytest.approx(scores.loc[previous_day])


def test_buying_early_wins_when_prices_rise_steadily():
    index = pd.bdate_range('2020-01-01', '2021-12-31')
    rising = pd.Series(np.linspace(100, 200, len(index)), index=index)
    result = run_backtest(rising, pd.Series(50.0, index=index), 10000)
    assert result['month_start_edge_pct'] > 0


def test_edge_ranges_are_ordered(prices):
    result = run_backtest(prices['Close'], _scores(prices), 10000, start='2019-01-01')
    for prefix in ('smart', 'month_start'):
        assert result[f'{prefix}_monthly_edge_low_pct'] <= result[f'{prefix}_monthly_edge_mean_pct'] \
            <= result[f'{prefix}_monthly_edge_high_pct']


def test_backtest_without_complete_month_returns_none():
    short = make_prices('2024-03-05', '2024-03-20')
    assert run_backtest(short['Close'], _scores(short), 10000) is None
