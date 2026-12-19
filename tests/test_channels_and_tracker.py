import pytest

import config
from channels import (CHANNELS, BuyingCosts, buy_price, cost_comparison, default_costs, market_prices,
                      purchase, sell_price)
from conftest import make_prices
from investment_tracker import InvestmentTracker
from storage import PortfolioStore


# --- channels --------------------------------------------------------------

def test_defaults_exist_for_every_channel_and_metal():
    for key in CHANNELS:
        for metal in ('gold', 'silver'):
            assert isinstance(default_costs(key, metal), BuyingCosts)
    assert default_costs('physical', 'gold').import_duty == config.IMPORT_DUTY['gold']
    assert default_costs('etf', 'gold').import_duty == 0


def test_import_duty_added_to_comex_prices_only():
    df = make_prices('2024-01-01', '2024-03-01', kind='flat', base=1000.0)
    costs = BuyingCosts(import_duty=0.15)
    assert market_prices(df, 'physical', costs)['Close'].iloc[-1] == pytest.approx(1150)
    assert market_prices(df, 'etf', costs)['Close'].iloc[-1] == pytest.approx(1000)
    assert df['Close'].iloc[-1] == 1000  # input untouched


def test_physical_price_includes_gst_and_premium():
    costs = BuyingCosts(gst=0.03, buy_premium=0.02, sell_discount=0.01)
    assert buy_price(1000, 'physical', costs) == pytest.approx(1000 * 1.02 * 1.03)
    assert sell_price(1000, 'physical', costs) == pytest.approx(990)


def test_physical_purchase_spends_whole_amount():
    costs = BuyingCosts(gst=0.03, buy_premium=0.0)
    result = purchase(1030, 1000, 'digital', costs)
    assert result['quantity'] == pytest.approx(1.0)
    assert result['spend'] == 1030
    assert result['charges'] == pytest.approx(30)
    assert result['leftover'] == 0


def test_etf_purchase_buys_whole_units_and_keeps_change():
    costs = BuyingCosts(stamp_duty=0.0, brokerage_per_order=0.0)
    result = purchase(450, 100, 'etf', costs)
    assert result['quantity'] == 4
    assert result['spend'] == pytest.approx(400)
    assert result['leftover'] == pytest.approx(50)


def test_etf_brokerage_only_when_buying():
    costs = BuyingCosts(brokerage_per_order=20)
    assert purchase(110, 100, 'etf', costs)['quantity'] == 0  # 110 - 20 < 100
    assert purchase(110, 100, 'etf', costs)['spend'] == 0
    bought = purchase(250, 100, 'etf', costs)
    assert bought['quantity'] == 2 and bought['spend'] == pytest.approx(220)


def test_jewellery_pays_gst_on_metal_and_on_making():
    costs = BuyingCosts(gst=0.03, making_charge=0.10, making_gst=0.05)
    assert buy_price(100000, 'jewellery', costs) == pytest.approx(103000 + 10500)  # the worked example


def test_mutual_fund_has_no_entry_or_exit_cost():
    costs = default_costs('mutual_fund', 'gold')
    assert buy_price(100, 'mutual_fund', costs) == 100
    assert sell_price(100, 'mutual_fund', costs) == 100
    table = cost_comparison(10000, 5, {'mutual_fund': costs})
    assert table.loc['mutual_fund', 'entry_pct'] == 0
    assert table.loc['mutual_fund', 'total_pct'] == pytest.approx((1 - (1 - costs.expense_ratio) ** 2.5) * 100)


def test_jewellery_is_the_costliest_route_by_default():
    table = cost_comparison(10000, 5, {k: default_costs(k, 'gold') for k in CHANNELS})
    assert table.index[-1] == 'jewellery'
    assert set(table.index[:2]) == {'etf', 'mutual_fund'}


def test_cost_comparison_orders_and_brokerage():
    costs = {
        'etf': BuyingCosts(stamp_duty=0.00015, expense_ratio=0.008, brokerage_per_order=0),
        'digital': default_costs('digital', 'gold'),
        'physical': default_costs('physical', 'gold'),
    }
    table = cost_comparison(10000, 5, costs, orders_per_month=22)
    assert table.index[0] == 'etf'
    assert table['total_pct'].is_monotonic_increasing
    # ₹20 per order on 22 daily orders of a ₹10,000 budget costs 4.4% on entry
    costs['etf'] = BuyingCosts(stamp_duty=0, expense_ratio=0, brokerage_per_order=20)
    table = cost_comparison(10000, 5, costs, orders_per_month=22)
    assert table.loc['etf', 'entry_pct'] == pytest.approx(4.4)


# --- tracker ---------------------------------------------------------------

def _tracker(tmp_path, owner='local'):
    return InvestmentTracker(PortfolioStore(f"sqlite:///{tmp_path / 'p.db'}"), owner)


def test_holdings_grouped_by_metal_and_channel(tmp_path):
    tracker = _tracker(tmp_path)
    tracker.add_investment('gold', 100.0, 500.0, channel='etf', units=5)
    tracker.add_investment('gold', 100.0, 300.0, channel='etf', units=3)
    tracker.add_investment('gold', 10000.0, 1000.0, channel='physical')
    unit_prices = {('gold', 'etf'): 110.0, ('gold', 'physical'): 9000.0}
    holdings = tracker.get_holdings(
        lambda records, metal, ch: records['units_bought'] * unit_prices[(metal, ch)]).set_index('channel')
    assert holdings.loc['etf', 'quantity'] == 8
    assert holdings.loc['etf', 'value'] == pytest.approx(880)
    assert holdings.loc['physical', 'quantity'] == pytest.approx(0.1)
    assert holdings.loc['physical', 'roi_percent'] == pytest.approx(-10)
    assert sorted(_tracker(tmp_path).history['channel']) == ['etf', 'etf', 'physical']


def test_unknown_value_stays_unknown(tmp_path):
    tracker = _tracker(tmp_path)
    tracker.add_investment('gold', 100.0, 500.0, channel='etf', units=5)
    lots = tracker.lots(lambda records, metal, ch: None)
    assert lots['value'].isna().all()
    assert tracker.get_holdings(lambda records, metal, ch: None)['value'].isna().all()


def test_backdated_investment_counts_in_its_month(tmp_path):
    tracker = _tracker(tmp_path)
    tracker.add_investment('gold', 100.0, 500.0, channel='etf', units=5, date='2026-11-15')
    assert tracker.spent_in_month('2026-11-30') == 500
    assert tracker.spent_in_month('2026-12-01') == 0


def test_delete_by_row(tmp_path):
    tracker = _tracker(tmp_path)
    for amount in (100.0, 200.0, 300.0):
        tracker.add_investment('gold', 100.0, amount)
    assert tracker.delete_investment(1)
    assert tracker.history['amount_invested'].tolist() == [100.0, 300.0]
    assert not tracker.delete_investment(5)
