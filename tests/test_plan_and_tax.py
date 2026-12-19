import pandas as pd
import pytest

from advisor import plan_status
from channels import BuyingCosts
from conftest import make_prices
from plan import assumed_spend, describe, next_purchase, next_purchase_amount, purchase_days
from tax import is_long_term, tax_if_sold


# --- plan schedule -------------------------------------------------------------

def test_purchase_days_by_frequency():
    assert len(purchase_days(2026, 12, 'daily', 0)) == 23
    mondays = purchase_days(2026, 12, 'weekly', 0)
    assert list(mondays.day) == [7, 14, 21, 28]
    assert list(purchase_days(2026, 11, 'monthly', 1)) == [pd.Timestamp('2026-11-02')]  # 1 Nov is a Sunday
    assert list(purchase_days(2026, 2, 'monthly', 28)) == [pd.Timestamp('2026-02-27')]  # 28 Feb is a Saturday


def test_next_purchase_rolls_into_next_month():
    assert next_purchase('2026-12-20', 'monthly', 1) == pd.Timestamp('2027-01-01')
    assert next_purchase('2026-12-21', 'weekly', 0) == pd.Timestamp('2026-12-21')  # today counts
    assert next_purchase('2026-12-29', 'weekly', 0) == pd.Timestamp('2027-01-04')


def test_amount_is_budget_left_over_purchases_left():
    nxt = next_purchase_amount(10000, 2500, '2026-12-20', 'weekly', 0)  # Mondays 21 and 28 left
    assert nxt['purchases_left'] == 2
    assert nxt['amount'] == pytest.approx(3750)
    assert not nxt['is_today']


def test_used_up_budget_moves_to_next_month():
    nxt = next_purchase_amount(10000, 10000, '2026-12-07', 'weekly', 0)
    assert nxt['date'] == pd.Timestamp('2027-01-04')
    assert nxt['amount'] == pytest.approx(2500)  # four Mondays in January 2027


def test_assumed_spend_counts_earlier_purchase_days():
    assert assumed_spend(10000, '2026-12-20', 'weekly', 0) == pytest.approx(5000)  # 7 and 14 Dec
    assert assumed_spend(10000, '2026-12-01', 'monthly', 1) == 0


def test_describe():
    assert describe('daily', 0) == "Every trading day"
    assert describe('weekly', 4) == "Every Friday"
    assert describe('monthly', 22).startswith("On the 22nd")
    assert describe('monthly', 11).startswith("On the 11th")


def test_plan_status_uses_recorded_spend(prices):
    status = plan_status(prices, 'physical', BuyingCosts(gst=0.03), 10000, 'weekly', 0,
                         spent_this_month=2500, today='2024-12-16')  # a Monday
    assert status['next']['is_today']
    assert status['next']['amount'] == pytest.approx(7500 / 3)  # 16, 23 and 30 Dec
    assert status['purchase']['spend'] == pytest.approx(2500)
    assert not status['spent_is_assumed']


def test_plan_status_without_records_assumes_plan_followed(prices):
    status = plan_status(prices, 'physical', BuyingCosts(), 10000, 'weekly', 0, today='2024-12-16')
    assert status['spent_is_assumed']
    assert status['spent_this_month'] == pytest.approx(4000)  # 2 and 9 Dec, of five Mondays


def test_etf_plan_buys_whole_units():
    etf = make_prices(base=95.0)
    status = plan_status(etf, 'etf', BuyingCosts(stamp_duty=0.00015), 10000, 'monthly', 2, today='2024-12-02')
    assert status['purchase']['quantity'] == int(status['purchase']['quantity'])
    assert status['purchase']['spend'] <= 10000


# --- tax -------------------------------------------------------------------------

def test_long_term_thresholds():
    assert is_long_term('2025-01-10', '2026-01-11', 'etf')
    assert not is_long_term('2025-01-10', '2026-01-10', 'etf')
    assert not is_long_term('2025-01-10', '2026-06-01', 'physical')
    assert is_long_term('2024-01-10', '2026-01-11', 'mutual_fund')


def _lots(rows):
    return pd.DataFrame(rows, columns=['date', 'channel', 'cost', 'value'])


def test_long_term_gain_taxed_at_12_5_percent_plus_cess():
    result = tax_if_sold(_lots([('2023-01-01', 'physical', 100000, 150000)]), '2026-01-01', slab_rate=0.3)
    assert result['long_term_gain'] == 50000
    assert result['tax'] == pytest.approx(50000 * 0.125 * 1.04)
    assert result['take_home'] == pytest.approx(150000 - result['tax'])


def test_short_term_gain_taxed_at_slab():
    result = tax_if_sold(_lots([('2025-10-01', 'etf', 100000, 110000)]), '2026-01-01', slab_rate=0.2)
    assert result['short_term_gain'] == 10000
    assert result['tax'] == pytest.approx(10000 * 0.2 * 1.04)


def test_losses_net_against_gains_and_never_create_negative_tax():
    lots = _lots([('2023-01-01', 'physical', 100000, 120000), ('2023-02-01', 'jewellery', 100000, 70000)])
    assert tax_if_sold(lots, '2026-01-01')['tax'] == 0
    assert tax_if_sold(_lots([]), '2026-01-01')['tax'] == 0
