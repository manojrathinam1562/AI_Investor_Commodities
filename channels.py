"""
Buying channels - what you actually pay and get for gold and silver in India

Three ways to buy are modelled:

* ETF on NSE (GOLDBEES / SILVERBEES): priced in rupees per unit by the
  market, so import duty is already in the price. Bought in whole units;
  costs are stamp duty, brokerage per order and the fund's yearly expense ratio.
* Digital metal in an app, and coins or bars: priced from COMEX in rupees per
  gram plus import duty (the Indian market price), then 3% GST and the
  seller's premium on top. Selling back gets less than the market price.

The default rates live in ``config.CHANNEL_DEFAULTS``; they are rough and
vary by seller, so the app lets you change them.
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
    whole_units: bool
    note: str


CHANNELS = {
    'physical': Channel(
        'physical', 'Coins or bars', 'Physical', 'gram', False,
        "3% GST on every purchase plus a premium or making charge; selling back gets less than the "
        "market price. You store it yourself."),
    'digital': Channel(
        'digital', 'Digital gold/silver (app)', 'Digital', 'gram', False,
        "3% GST on every purchase plus the platform's spread. Not regulated by SEBI or RBI "
        "(SEBI issued a caution on 8 Nov 2025), so there is no investor-protection scheme."),
    'etf': Channel(
        'etf', 'ETF on NSE (GOLDBEES / SILVERBEES)', 'ETF', 'unit', True,
        "Regulated by SEBI and held in your demat account. No GST; small stamp duty and any "
        "brokerage per order, plus the fund's yearly expense ratio."),
}


@dataclass(frozen=True)
class BuyingCosts:
    """Costs of one channel, all rates as fractions (0.03 = 3%)."""
    import_duty: float = 0.0  # Added to COMEX prices (physical, digital)
    gst: float = 0.0  # On each purchase (physical, digital)
    buy_premium: float = 0.0  # Seller's price above market (physical, digital)
    sell_discount: float = 0.0  # Buy-back price below market (physical, digital)
    brokerage_per_order: float = 0.0  # Rupees per order (ETF)
    stamp_duty: float = 0.0  # On each purchase (ETF)
    expense_ratio: float = 0.0  # Per year (ETF)


def default_costs(channel_key, commodity):
    """Default costs for a channel and metal, from config."""
    defaults = config.CHANNEL_DEFAULTS[channel_key]
    if channel_key == 'etf':
        return BuyingCosts(
            brokerage_per_order=defaults['brokerage_per_order'],
            stamp_duty=defaults['stamp_duty'],
            expense_ratio=defaults['expense_ratio'],
        )
    return BuyingCosts(
        import_duty=config.IMPORT_DUTY[commodity],
        gst=config.GST_RATE,
        buy_premium=defaults['buy_premium'],
        sell_discount=defaults['sell_discount'],
    )


def market_prices(df, channel_key, costs):
    """
    Indian market prices for a channel.

    ETF prices pass through unchanged. COMEX prices in INR per gram get
    import duty added. The same duty is applied to every past day, so older
    prices are approximate when the duty was different; the price score and
    the backtest comparison do not depend on it.
    """
    if channel_key == 'etf' or df.empty:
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
    return market_price * (1 + costs.buy_premium) * (1 + costs.gst)


def sell_price(market_price, channel_key, costs):
    """What one gram or unit fetches if sold today."""
    if channel_key == 'etf':
        return market_price
    return market_price * (1 - costs.sell_discount)


def purchase(amount, market_price, channel_key, costs):
    """
    What ``amount`` rupees buys today.

    ETFs are bought in whole units, so part of the amount may be left over
    (it stays in the month's budget). Brokerage is charged only if at least
    one unit is bought.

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


def cost_comparison(monthly_amount, years, costs_by_channel, orders_per_month=None):
    """
    Rough cost of buying through each channel every month for ``years``
    and then selling everything.

    Money paid in each month is held for ``years / 2`` on average, so
    yearly costs (the ETF expense ratio) are applied for that long.

    Args:
        monthly_amount: Rupees invested per month
        years: Years of investing before selling
        costs_by_channel: Dictionary of channel key -> BuyingCosts
        orders_per_month: Purchases per month (default: one per trading day)

    Returns:
        DataFrame indexed by channel with entry, yearly and exit cost (%),
        total cost (%) and total cost in rupees, cheapest first
    """
    if orders_per_month is None:
        orders_per_month = config.TRADING_DAYS_PER_MONTH
    contributed = monthly_amount * 12 * years
    rows = []
    for key, costs in costs_by_channel.items():
        if key == 'etf':
            entry = costs.stamp_duty + costs.brokerage_per_order * orders_per_month / monthly_amount
            yearly = costs.expense_ratio
            exit_cost = 0.0
        else:
            entry = 1 - 1 / ((1 + costs.buy_premium) * (1 + costs.gst))
            yearly = 0.0
            exit_cost = costs.sell_discount
        entry = min(entry, 1.0)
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
