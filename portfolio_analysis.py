"""
Portfolio analysis - annual return (XIRR) and whether your buying days helped
"""
import numpy as np
import pandas as pd

XIRR_MIN_DAYS = 30  # Annualising returns over less than a month gives silly numbers


def xirr(cash_flows):
    """
    Annual return that makes the cash flows add up to zero (like Excel's XIRR).

    Args:
        cash_flows: (date, amount) pairs; money paid in is negative and the
            value today is positive

    Returns:
        Annual rate (0.12 = 12% a year), or None if it cannot be worked out
        or the flows span less than XIRR_MIN_DAYS
    """
    flows = [(pd.Timestamp(d), float(a)) for d, a in cash_flows if a]
    if len(flows) < 2:
        return None
    start = min(d for d, _ in flows)
    span = (max(d for d, _ in flows) - start).days
    if span < XIRR_MIN_DAYS or not (any(a < 0 for _, a in flows) and any(a > 0 for _, a in flows)):
        return None
    years = np.array([(d - start).days / 365.0 for d, _ in flows])
    amounts = np.array([a for _, a in flows])

    def npv(rate):
        return float(np.sum(amounts / (1 + rate) ** years))

    low, high = -0.9999, 100.0
    f_low, f_high = npv(low), npv(high)
    if np.sign(f_low) == np.sign(f_high):
        return None
    for _ in range(200):
        mid = (low + high) / 2
        f_mid = npv(mid)
        if abs(f_mid) < 1e-9:
            break
        if np.sign(f_mid) == np.sign(f_low):
            low, f_low = mid, f_mid
        else:
            high = mid
    return (low + high) / 2


def timing_vs_even_sip(purchases, prices, today=None):
    """
    Compare your buying days with spreading the same money evenly.

    For every month you bought in, the same total is spread evenly over that
    month's trading days (up to ``today`` for the current month). Both are
    valued at market prices, so GST, premiums and charges do not affect the
    comparison: only the timing does.

    Args:
        purchases: DataFrame with date and amount_invested columns
        prices: Series of market prices for the same metal and channel
        today: Last day counted in the current month (default: today)

    Returns:
        Dictionary with months, your_avg_price, even_avg_price and edge_pct
        (positive = your days were cheaper), or None if prices are missing
    """
    if purchases.empty or prices.empty:
        return None
    today = pd.Timestamp(today or pd.Timestamp.today()).normalize()
    prices = prices.dropna().sort_index()
    data = purchases[['date', 'amount_invested']].copy()
    data['date'] = pd.to_datetime(data['date']).dt.normalize()
    if data['date'].min() < prices.index[0]:
        return None

    # Market price on each purchase day: the last close on or before it
    position = prices.index.searchsorted(data['date'], side='right') - 1
    data['market_price'] = prices.to_numpy()[position]

    your_quantity = even_quantity = total = 0.0
    months = 0
    for period, group in data.groupby(data['date'].dt.to_period('M')):
        amount = group['amount_invested'].sum()
        days = prices[(prices.index >= period.start_time) &
                      (prices.index <= min(period.end_time, today + pd.Timedelta(days=1)))]
        if amount <= 0 or days.empty:
            continue
        months += 1
        total += amount
        your_quantity += (group['amount_invested'] / group['market_price']).sum()
        even_quantity += (amount / len(days) / days).sum()

    if months == 0 or your_quantity <= 0 or even_quantity <= 0:
        return None
    your_avg = total / your_quantity
    even_avg = total / even_quantity
    return {
        'months': months,
        'your_avg_price': your_avg,
        'even_avg_price': even_avg,
        'edge_pct': (even_avg - your_avg) / even_avg * 100,
    }


def lot_values(records, channel_key, costs, prices):
    """
    Rupees each purchase would fetch if sold today.

    Args:
        records: Purchases of one metal through one route (units_bought,
            purity, price paid per unit and date)
        channel_key: The route
        costs: BuyingCosts of the route (for the resale discount)
        prices: Market prices for the route, oldest first: ETF per unit for
            ETFs and mutual funds, pure metal per gram for the others

    Returns:
        Series of values with the records' index, or None without prices.
        Mutual fund NAVs are not available, so a fund purchase is valued at
        the NAV paid times the ETF's change since the purchase date.
    """
    from channels import sell_price

    prices = prices.dropna()
    if prices.empty:
        return None
    now = float(prices.iloc[-1])
    if channel_key == 'mutual_fund':
        dates = pd.to_datetime(records['date']).dt.normalize()
        position = prices.index.searchsorted(dates, side='right') - 1
        at_purchase = pd.Series(np.where(position >= 0, prices.to_numpy()[np.clip(position, 0, None)], np.nan),
                                index=records.index)
        return records['units_bought'] * records['price'] * now / at_purchase
    return records['units_bought'] * records['purity'] * sell_price(now, channel_key, costs)
