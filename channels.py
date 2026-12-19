"""
Routes for buying gold and silver in India - what you pay, what you get back

* ETF on NSE (GOLDBEES / SILVERBEES): priced per unit by the market, so
  import duty is already in the price. Whole units only; stamp duty and any
  brokerage per order, plus the fund's yearly expense ratio.
* Gold/silver mutual fund (fund of funds): holds ETFs; bought by amount at
  the day's NAV, no demat account needed; yearly expenses only.
* Digital metal in an app, coins and bars, and jewellery: priced from COMEX
  per gram plus import duty (the Indian market price), then 3% GST, the
  seller's premium or making charges on top. Selling back gets less than the
  market price, and making charges are never returned.

Default rates are in ``config.CHANNEL_DEFAULTS``; they vary by seller, so
the app lets you change them.
"""
import math
from dataclasses import dataclass

import pandas as pd

import config
from data_fetcher import PRICE_COLUMNS


@dataclass(frozen=True)
class Channel:
    key: str
    label: str
    short: str
    unit: str  # 'gram' or 'unit'
    whole_units: bool  # Only whole units can be bought
    price_source: str  # 'etf' (NSE prices) or 'comex' (COMEX + import duty)
    plannable: bool  # Offered as a way to run a regular plan
    note: str


CHANNELS = {
    'etf': Channel(
        'etf', 'ETF on NSE (GOLDBEES / SILVERBEES)', 'ETF', 'unit', True, 'etf', True,
        "Regulated by SEBI and held in your demat account. No GST; 0.015% stamp duty and any brokerage per "
        "order, plus the fund's yearly expense ratio. Long-term for tax after 12 months."),
    'mutual_fund': Channel(
        'mutual_fund', 'Gold/silver mutual fund (fund of funds)', 'Mutual fund', 'unit', False, 'etf', True,
        "Regulated by SEBI; no demat account needed and SIPs from small amounts. No GST or brokerage. The "
        "yearly cost is the fund's own expense plus that of the ETF it holds. Long-term for tax after 24 months."),
    'digital': Channel(
        'digital', 'Digital gold/silver (app)', 'Digital', 'gram', False, 'comex', True,
        "3% GST on every purchase plus the platform's spread. Not regulated by SEBI or RBI (SEBI issued a "
        "caution on 8 Nov 2025), so there is no investor-protection scheme."),
    'physical': Channel(
        'physical', 'Coins or bars', 'Coins/bars', 'gram', False, 'comex', True,
        "3% GST on every purchase plus a premium; selling back gets less than the market price. You store "
        "and insure it yourself."),
    'jewellery': Channel(
        'jewellery', 'Jewellery', 'Jewellery', 'gram', False, 'comex', False,
        "3% GST on the metal plus making charges (with 5% GST on them). Making charges are lost when you "
        "sell, so jewellery is the costliest way to hold gold as an investment."),
}
PLAN_CHANNELS = [key for key, ch in CHANNELS.items() if ch.plannable]


@dataclass(frozen=True)
class BuyingCosts:
    """Costs of one route, all rates as fractions (0.03 = 3%)."""
    import_duty: float = 0.0  # Added to COMEX prices
    gst: float = 0.0  # On the metal value of each purchase
    buy_premium: float = 0.0  # Seller's price above market
    making_charge: float = 0.0  # Jewellery making charge, as a share of the metal value
    making_gst: float = 0.0  # GST on the making charge
    sell_discount: float = 0.0  # Buy-back price below market
    brokerage_per_order: float = 0.0  # Rupees per order (ETF)
    stamp_duty: float = 0.0  # On each purchase (ETF)
    expense_ratio: float = 0.0  # Per year (ETF, mutual fund)


def default_costs(channel_key, commodity):
    """Default costs for a route and metal, from config."""
    defaults = config.CHANNEL_DEFAULTS[channel_key]
    if CHANNELS[channel_key].price_source == 'etf':
        return BuyingCosts(**defaults)
    return BuyingCosts(import_duty=config.IMPORT_DUTY[commodity], gst=config.GST_RATE, **defaults)


def market_prices(df, channel_key, costs):
    """
    Indian market prices for a route: NSE prices pass through unchanged;
    COMEX prices in INR per gram get import duty added.

    The same duty is applied to every past day, so older prices are
    approximate when the duty was different.
    """
    if CHANNELS[channel_key].price_source == 'etf' or df.empty:
        return df
    out = df.copy()
    for col in PRICE_COLUMNS:
        if col in out.columns:
            out[col] = out[col] * (1 + costs.import_duty)
    return out


def buy_price(market_price, channel_key, costs):
    """Price per gram or unit including per-purchase costs (not brokerage)."""
    if channel_key == 'etf':
        return market_price * (1 + costs.stamp_duty)
    if channel_key == 'mutual_fund':
        return market_price
    metal = market_price * (1 + costs.buy_premium) * (1 + costs.gst)
    making = market_price * costs.making_charge * (1 + costs.making_gst)
    return metal + making


def sell_price(market_price, channel_key, costs):
    """What one gram or unit fetches if sold today."""
    if CHANNELS[channel_key].price_source == 'etf':
        return market_price
    return market_price * (1 - costs.sell_discount)


def purchase(amount, market_price, channel_key, costs):
    """
    What ``amount`` rupees buys today.

    ETFs are bought in whole units, so part of the amount may be left over.
    Brokerage is charged only if at least one unit is bought. For mutual
    funds the quantity is only indicative: units are allotted at the fund's
    own NAV.

    Returns:
        Dictionary with quantity (grams or units), spend (rupees paid),
        charges (rupees paid above the market value of what was bought) and
        leftover (amount not spent)
    """
    per_unit = buy_price(market_price, channel_key, costs)
    if amount <= 0 or per_unit <= 0:
        return {'quantity': 0.0, 'spend': 0.0, 'charges': 0.0, 'leftover': max(amount, 0.0)}

    if CHANNELS[channel_key].whole_units:
        available = amount - costs.brokerage_per_order
        quantity = math.floor(available / per_unit + 1e-9) if available > 0 else 0
        spend = quantity * per_unit + (costs.brokerage_per_order if quantity else 0.0)
    else:
        quantity = amount / per_unit
        spend = amount

    return {
        'quantity': float(quantity),
        'spend': float(spend),
        'charges': float(spend - quantity * market_price),
        'leftover': float(amount - spend),
    }


def route_costs(channel_key, costs, monthly_amount, orders_per_month):
    """
    Entry, yearly and exit costs of a route as fractions.

    Entry is the share of money paid that does not become metal at market
    value; exit is the share of market value lost when selling.
    """
    if channel_key == 'etf':
        entry = costs.stamp_duty + costs.brokerage_per_order * orders_per_month / monthly_amount
        return min(entry, 1.0), costs.expense_ratio, 0.0
    if channel_key == 'mutual_fund':
        return 0.0, costs.expense_ratio, 0.0
    paid_per_rupee_of_metal = ((1 + costs.buy_premium) * (1 + costs.gst)
                               + costs.making_charge * (1 + costs.making_gst))
    return 1 - 1 / paid_per_rupee_of_metal, 0.0, costs.sell_discount


def cost_comparison(monthly_amount, years, costs_by_channel, orders_per_month=1):
    """
    Rough cost of buying through each route every month for ``years`` and
    then selling everything (tax on gains is not included).

    Money paid in each month is held for ``years / 2`` on average, so yearly
    costs (expense ratios) are applied for that long.

    Returns:
        DataFrame indexed by route with entry, yearly and exit cost (%),
        total cost (%) and total cost in rupees, cheapest first
    """
    contributed = monthly_amount * 12 * years
    rows = []
    for key, costs in costs_by_channel.items():
        entry, yearly, exit_cost = route_costs(key, costs, monthly_amount, orders_per_month)
        kept = (1 - entry) * (1 - yearly) ** (years / 2) * (1 - exit_cost)
        rows.append({
            'channel': key,
            'entry_pct': entry * 100,
            'yearly_pct': yearly * 100,
            'exit_pct': exit_cost * 100,
            'total_pct': (1 - kept) * 100,
            'total_rupees': (1 - kept) * contributed,
        })
    return pd.DataFrame(rows).set_index('channel').sort_values('total_pct')
