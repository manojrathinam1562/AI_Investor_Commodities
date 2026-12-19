import numpy as np
import pandas as pd
import pytest

from advisor import plan_followed_spend, todays_suggestion
from ai_analysis import AIAnalysisEngine
from channels import BuyingCosts
from conftest import make_prices
from portfolio_analysis import timing_vs_even_sip, xirr
from smart_allocator import SmartAllocator

NO_COSTS = BuyingCosts()


# --- advisor -----------------------------------------------------------------

def test_recorded_spend_is_used_when_given(prices):
    s = todays_suggestion(prices, 'physical', NO_COSTS, 10000, 60, spent_this_month=4000, today='2024-12-16')
    assert not s['spent_is_assumed']
    assert s['remaining_budget'] == 6000
    assert s['days_left'] == 12  # Mon 16 to Tue 31 Dec 2024
    assert s['allocation']['daily_amount'] == pytest.approx(6000 / 12 * s['allocation']['multiplier'])


def test_without_records_assumes_the_plan_was_followed(prices):
    s = todays_suggestion(prices, 'physical', NO_COSTS, 10000, 60, today='2024-12-16')
    assert s['spent_is_assumed']
    assert 0 < s['spent_this_month'] < 10000
    # Matches replaying the rule over 2-13 Dec by hand
    engine, allocator = AIAnalysisEngine(), SmartAllocator(10000)
    scores = engine.price_score_series(prices, 60)
    expected = plan_followed_spend(prices, scores, allocator, 'physical', NO_COSTS, '2024-12-16')
    assert s['spent_this_month'] == pytest.approx(expected)


def test_first_trading_day_of_month_has_full_budget(prices):
    s = todays_suggestion(prices, 'physical', NO_COSTS, 10000, 60, today='2024-12-02')
    assert s['spent_this_month'] == 0
    assert s['remaining_budget'] == 10000


def test_etf_suggestion_is_whole_units():
    etf = make_prices(base=95.0)
    s = todays_suggestion(etf, 'etf', BuyingCosts(stamp_duty=0.00015), 10000, 60, today='2024-12-16')
    assert s['purchase']['quantity'] == int(s['purchase']['quantity'])
    assert s['purchase']['spend'] <= s['allocation']['daily_amount']


def test_same_answer_as_backtest_rule_for_past_days(prices):
    # plan_followed_spend uses the previous day's score, like the backtest
    allocator = SmartAllocator(10000)
    scores = pd.Series(50.0, index=prices.index)
    spent = plan_followed_spend(prices, scores, allocator, 'physical', NO_COSTS, '2024-12-03')
    assert spent == pytest.approx(10000 / 22 * allocator.multiplier(50))  # one day: Mon 2 Dec, 22 weekdays left


# --- XIRR --------------------------------------------------------------------

def test_xirr_one_year_ten_percent():
    assert xirr([('2025-01-01', -1000), ('2026-01-01', 1100)]) == pytest.approx(0.10, abs=1e-6)


def test_xirr_monthly_contributions():
    # 12 monthly payments of 1000 grown at exactly 12% a year
    dates = pd.date_range('2025-01-01', periods=12, freq='MS')
    end = pd.Timestamp('2026-01-01')
    value = sum(1000 * 1.12 ** ((end - d).days / 365) for d in dates)
    flows = [(d, -1000) for d in dates] + [(end, value)]
    assert xirr(flows) == pytest.approx(0.12, abs=1e-6)


def test_xirr_needs_a_month_and_both_signs():
    assert xirr([('2026-12-01', -1000), ('2026-12-10', 1010)]) is None
    assert xirr([('2025-01-01', -1000), ('2026-01-01', -1100)]) is None
    assert xirr([]) is None


# --- timing vs even SIP --------------------------------------------------------

def _month_prices():
    index = pd.bdate_range('2026-11-02', '2026-11-30')
    return pd.Series(np.linspace(100, 120, len(index)), index=index)


def test_buying_on_the_cheapest_day_beats_even_spread():
    prices = _month_prices()
    early = pd.DataFrame({'date': ['2026-11-02'], 'amount_invested': [1000.0]})
    result = timing_vs_even_sip(early, prices, today='2026-12-15')
    assert result['months'] == 1
    assert result['your_avg_price'] == pytest.approx(100)
    assert result['edge_pct'] > 5


def test_spreading_evenly_scores_zero():
    prices = _month_prices()
    even = pd.DataFrame({'date': prices.index, 'amount_invested': 50.0})
    assert timing_vs_even_sip(even, prices, today='2026-12-15')['edge_pct'] == pytest.approx(0, abs=1e-9)


def test_weekend_purchase_uses_last_close():
    prices = _month_prices()
    saturday = pd.DataFrame({'date': ['2026-11-07'], 'amount_invested': [100.0]})  # Fri 6 Nov is 5th price
    assert timing_vs_even_sip(saturday, prices, today='2026-12-15')['your_avg_price'] == pytest.approx(prices.iloc[4])


def test_purchases_before_price_history_give_none():
    prices = _month_prices()
    old = pd.DataFrame({'date': ['2020-01-01'], 'amount_invested': [100.0]})
    assert timing_vs_even_sip(old, prices) is None
