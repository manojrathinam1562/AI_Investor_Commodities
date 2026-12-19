"""
Tax on selling - a rough estimate of capital gains tax in India

Rules used (Finance Act 2024 onwards; check with a tax adviser):

* Listed ETFs are long-term after 12 months; physical, digital, jewellery
  and gold/silver mutual funds (funds of funds) after 24 months.
* Long-term gains: 12.5% without indexation. Short-term gains: your
  income-tax slab rate. A 4% cess applies on top.
* Gains and losses are netted within long-term and within short-term; a net
  loss gives no tax (carrying losses forward is not modelled). Surcharge,
  the basic exemption limit and Sovereign Gold Bonds are not modelled.
"""
import pandas as pd

import config


def is_long_term(bought, sold, channel_key):
    """True if a holding bought on ``bought`` and sold on ``sold`` is long-term."""
    months = config.LONG_TERM_AFTER_MONTHS.get(channel_key, 24)
    return pd.Timestamp(sold) > pd.Timestamp(bought) + pd.DateOffset(months=months)


def tax_if_sold(lots, sold_on, slab_rate=None):
    """
    Estimated tax if every lot were sold on ``sold_on``.

    Args:
        lots: DataFrame with date, channel, cost (rupees paid) and value
            (rupees the lot would fetch now)
        sold_on: Date of the sale
        slab_rate: Income-tax slab rate for short-term gains (default from config)

    Returns:
        Dictionary with long_term_gain, short_term_gain, tax and
        take_home (value minus tax)
    """
    if slab_rate is None:
        slab_rate = config.DEFAULT_SLAB_RATE
    if lots.empty:
        return {'long_term_gain': 0.0, 'short_term_gain': 0.0, 'tax': 0.0, 'take_home': 0.0}

    gains = lots['value'] - lots['cost']
    long_term = [is_long_term(d, sold_on, ch) for d, ch in zip(lots['date'], lots['channel'])]
    long_term = pd.Series(long_term, index=lots.index)
    long_gain = float(gains[long_term].sum())
    short_gain = float(gains[~long_term].sum())
    tax = (max(long_gain, 0.0) * config.LONG_TERM_TAX_RATE + max(short_gain, 0.0) * slab_rate) \
        * (1 + config.TAX_CESS)
    value = float(lots['value'].sum())
    return {
        'long_term_gain': long_gain,
        'short_term_gain': short_gain,
        'tax': tax,
        'take_home': value - tax,
    }
