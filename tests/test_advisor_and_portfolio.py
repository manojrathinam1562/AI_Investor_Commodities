import numpy as np
import pandas as pd
import pytest

from portfolio_analysis import lot_values, timing_vs_even_sip, xirr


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


# --- valuing purchases -----------------------------------------------------------

def _records(**columns):
    return pd.DataFrame(columns)


def test_jewellery_valued_by_purity_and_resale_discount():
    from channels import BuyingCosts
    prices = pd.Series([10000.0], index=[pd.Timestamp('2026-12-18')])
    records = _records(date=['2026-01-01'], units_bought=[10.0], purity=[22 / 24], price=[12000.0])
    value = lot_values(records, 'jewellery', BuyingCosts(sell_discount=0.03), prices)
    assert value.iloc[0] == pytest.approx(10 * 22 / 24 * 10000 * 0.97)


def test_mutual_fund_valued_by_etf_change_since_purchase():
    from channels import BuyingCosts
    index = pd.to_datetime(['2026-01-02', '2026-06-01', '2026-12-18'])
    etf = pd.Series([80.0, 90.0, 100.0], index=index)
    records = _records(date=['2026-01-03', '2026-06-01'], units_bought=[50.0, 10.0], purity=[1.0, 1.0],
                       price=[20.0, 25.0])
    values = lot_values(records, 'mutual_fund', BuyingCosts(), etf)
    assert values.tolist() == pytest.approx([50 * 20 * 100 / 80, 10 * 25 * 100 / 90])


def test_no_prices_means_unknown_value():
    from channels import BuyingCosts
    records = _records(date=['2026-01-01'], units_bought=[1.0], purity=[1.0], price=[100.0])
    assert lot_values(records, 'etf', BuyingCosts(), pd.Series(dtype=float)) is None
