"""
Backtest - replays the investment rules month by month over past prices

Three ways of investing the same monthly budget are compared:

* Fixed SIP: the same amount on every trading day of the month.
* Smart: the daily rule in ``SmartAllocator`` (more when cheap, less when
  expensive); whatever is left is invested on the month's last trading day.
* Smart + cash reserve: the same rule, but money left at month end is carried
  into the next month (up to ``config.CARRY_OVER_MAX_MONTHS`` of budget;
  anything above that is invested on the last day).

Assumptions, kept deliberately simple:

* The decision for a day uses the price score from the previous day's close,
  and the purchase happens at that day's close. No future price is used.
* The number of trading days in each month is known at the start of the
  month (exchange holiday calendars are published in advance).
* No taxes, duties, spreads or brokerage; fractional grams can be bought.
* Only whole calendar months are used; a partly covered first or last month
  (such as the current month) is left out.
"""
import numpy as np
import pandas as pd

import config
from smart_allocator import SmartAllocator

FIXED = 'Fixed SIP'
SMART = 'Smart'
RESERVE = 'Smart + cash reserve'
STRATEGIES = (FIXED, SMART, RESERVE)

# A month counts as fully covered if the data starts and ends within this many
# calendar days of its first and last weekday (allows for holidays).
MONTH_EDGE_TOLERANCE_DAYS = 4


def rule_amounts(multipliers, budget, invest_rest_on_last_day=True):
    """
    Apply the daily rule to one month.

    Same rule as ``SmartAllocator.todays_amount``, written as a tight loop
    because the backtest runs it many thousands of times.

    Args:
        multipliers: Multiplier for each trading day of the month, in order
        budget: Money available for the month
        invest_rest_on_last_day: Invest everything left on the last day

    Returns:
        (amount invested each day as a numpy array, money left at month end)
    """
    n = len(multipliers)
    amounts = np.zeros(n)
    remaining = float(budget)
    for i in range(n):
        if remaining <= 0:
            break
        days_left = n - i
        if days_left == 1 and invest_rest_on_last_day:
            amount = remaining
        else:
            amount = min(remaining / days_left * multipliers[i], remaining)
        amounts[i] = amount
        remaining -= amount
    return amounts, remaining


def complete_months(index):
    """Calendar months (as pandas Periods) that ``index`` covers from start to end."""
    if len(index) == 0:
        return []
    dates = pd.Series(pd.DatetimeIndex(index).normalize(), index=pd.DatetimeIndex(index))
    months = []
    tolerance = pd.Timedelta(days=MONTH_EDGE_TOLERANCE_DAYS)
    for period, group in dates.groupby(dates.index.to_period('M')):
        weekdays = pd.bdate_range(period.start_time, period.end_time)
        if len(weekdays) == 0:
            continue
        if group.iloc[0] - weekdays[0] <= tolerance and weekdays[-1] - group.iloc[-1] <= tolerance:
            months.append(period)
    return months


def run_backtest(prices, scores, monthly_budget, start=None, allocator=None,
                 carry_over_max_months=None):
    """
    Replay the three strategies over past prices.

    Args:
        prices: Series of closing prices (INR per gram) indexed by date
        scores: Series of price scores (0-100) on the same dates, where each
            score uses only prices up to its own date
        monthly_budget: Amount invested per month (INR)
        start: Only months starting on or after this date are used
        allocator: SmartAllocator to use (default: one with config settings)
        carry_over_max_months: Cash reserve cap in months of budget
            (default from config)

    Returns:
        Dictionary with summary (DataFrame, one row per strategy), months
        (DataFrame, one row per month), ledger (DataFrame, one row per day),
        and headline numbers. The monthly edge comes with a 95% range: if the
        range includes 0, the difference from Fixed SIP could be luck.
        None if no complete month is available.
    """
    if allocator is None:
        allocator = SmartAllocator(monthly_budget)
    if carry_over_max_months is None:
        carry_over_max_months = config.CARRY_OVER_MAX_MONTHS

    frame = pd.DataFrame({'price': prices.astype(float)})
    # Decide today from yesterday's close; the first day has no score yet.
    frame['score'] = scores.reindex(frame.index).shift(1).fillna(50.0)
    frame = frame.dropna(subset=['price'])
    frame = frame[frame['price'] > 0]
    if start is not None:
        frame = frame[frame.index >= pd.Timestamp(start).normalize()]

    months = complete_months(frame.index)
    if not months:
        return None
    frame['month'] = frame.index.to_period('M')
    frame = frame[frame['month'].isin(months)].copy()
    frame['multiplier'] = [allocator.multiplier(s) for s in frame['score']]

    budget = float(monthly_budget)
    cap = carry_over_max_months * budget
    ledger_parts, month_rows = [], []
    cash = 0.0

    for period, month in frame.groupby('month', sort=True):
        price = month['price'].to_numpy()
        mult = month['multiplier'].to_numpy()
        n = len(price)

        fixed = np.full(n, budget / n)
        smart, _ = rule_amounts(mult, budget)
        reserve, left = rule_amounts(mult, budget + cash, invest_rest_on_last_day=False)
        excess = max(0.0, left - cap)
        reserve[-1] += excess
        cash = left - excess

        part = month[['price', 'score', 'multiplier']].copy()
        part[FIXED] = fixed
        part[SMART] = smart
        part[RESERVE] = reserve
        ledger_parts.append(part)

        row = {'month': str(period), 'trading_days': n, 'reserve_cash_after': cash}
        for name, amounts in ((FIXED, fixed), (SMART, smart), (RESERVE, reserve)):
            grams = (amounts / price).sum()
            row[f'{name} avg cost'] = amounts.sum() / grams if grams > 0 else np.nan
            row[f'{name} invested'] = amounts.sum()
        row['Smart last-day share'] = smart[-1] / budget
        month_rows.append(row)

    ledger = pd.concat(ledger_parts)
    month_table = pd.DataFrame(month_rows).set_index('month')
    fixed_cost = month_table[f'{FIXED} avg cost']
    month_table['Smart edge %'] = (fixed_cost - month_table[f'{SMART} avg cost']) / fixed_cost * 100
    month_table['Reserve edge %'] = (fixed_cost - month_table[f'{RESERVE} avg cost']) / fixed_cost * 100

    last_price = float(ledger['price'].iloc[-1])
    contributed = budget * len(month_table)
    summary_rows = []
    for name in STRATEGIES:
        invested = ledger[name].sum()
        grams = (ledger[name] / ledger['price']).sum()
        cash_left = cash if name == RESERVE else 0.0
        final_value = grams * last_price + cash_left
        summary_rows.append({
            'strategy': name,
            'invested': invested,
            'grams': grams,
            'avg_cost': invested / grams if grams > 0 else np.nan,
            'cash_left': cash_left,
            'final_value': final_value,
            'return_pct': (final_value / contributed - 1) * 100,
        })
    summary = pd.DataFrame(summary_rows).set_index('strategy')
    fixed_avg = summary.loc[FIXED, 'avg_cost']
    fixed_final = summary.loc[FIXED, 'final_value']
    summary['avg_cost_edge_pct'] = (fixed_avg - summary['avg_cost']) / fixed_avg * 100
    summary['final_value_edge_pct'] = (summary['final_value'] - fixed_final) / fixed_final * 100

    result = {
        'summary': summary,
        'months': month_table,
        'ledger': ledger,
        'n_months': len(month_table),
        'start': ledger.index[0],
        'end': ledger.index[-1],
        'contributed': contributed,
        'last_price': last_price,
        'smart_edge_pct': float(summary.loc[SMART, 'avg_cost_edge_pct']),
        'reserve_edge_pct': float(summary.loc[RESERVE, 'avg_cost_edge_pct']),
        'reserve_value_edge_pct': float(summary.loc[RESERVE, 'final_value_edge_pct']),
        'smart_win_rate_pct': float((month_table['Smart edge %'] > 0).mean() * 100),
        'smart_best_month_pct': float(month_table['Smart edge %'].max()),
        'smart_worst_month_pct': float(month_table['Smart edge %'].min()),
        'avg_last_day_share_pct': float(month_table['Smart last-day share'].mean() * 100),
        'max_reserve_cash': float(month_table['reserve_cash_after'].max()),
    }
    result.update(_edge_range(month_table['Smart edge %'], 'smart'))
    result.update(_edge_range(month_table['Reserve edge %'], 'reserve'))
    return result


def _edge_range(edges, prefix):
    """Mean monthly edge and its 95% range (mean +/- 1.96 standard errors)."""
    edges = edges.dropna()
    mean = float(edges.mean()) if len(edges) else float('nan')
    half_width = float(1.96 * edges.std(ddof=1) / np.sqrt(len(edges))) if len(edges) > 1 else float('nan')
    return {
        f'{prefix}_monthly_edge_mean_pct': mean,
        f'{prefix}_monthly_edge_low_pct': mean - half_width,
        f'{prefix}_monthly_edge_high_pct': mean + half_width,
    }

