"""
Backtest - does timing purchases within the month help?

Ways of investing the same monthly budget, replayed over past prices:

* Daily SIP: the same amount on every trading day of the month.
* Once a month: the whole budget on the month's first trading day.
* Smart: the price-score rule in ``SmartAllocator`` (more when the score is
  low, less when high); whatever is left goes in on the last trading day.

For scale, two impossible references are reported per month: all money on
the month's cheapest day (perfect foresight) and on its dearest day.

Assumptions, kept deliberately simple:

* The Smart decision for a day uses the price score from the previous day's
  close, and every purchase happens at the day's close. No future price is
  used, except in the perfect-foresight reference.
* The number of trading days in each month is known at its start.
* No taxes, duties, spreads or brokerage; fractional grams can be bought.
* Only whole calendar months are used; a partly covered first or last month
  (such as the current month) is left out.
"""
import numpy as np
import pandas as pd

from smart_allocator import SmartAllocator

FIXED = 'Daily SIP'
MONTH_START = 'Once a month'
SMART = 'Smart'
STRATEGIES = (FIXED, MONTH_START, SMART)

# A month counts as fully covered if the data starts and ends within this many
# calendar days of its first and last weekday (allows for holidays).
MONTH_EDGE_TOLERANCE_DAYS = 4


def rule_amounts(multipliers, budget, invest_rest_on_last_day=True):
    """
    Apply the Smart rule to one month (same rule as ``SmartAllocator.todays_amount``).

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


def run_backtest(prices, scores, monthly_budget, start=None, allocator=None):
    """
    Replay the strategies over past prices.

    Args:
        prices: Series of closing prices indexed by date
        scores: Series of price scores (0-100) on the same dates, where each
            score uses only prices up to its own date
        monthly_budget: Amount invested per month
        start: Only months starting on or after this date are used
        allocator: SmartAllocator to use (default: one with config settings)

    Returns:
        Dictionary with summary (one row per strategy), months (one row per
        month), ledger (one row per day) and headline numbers, including a
        95% range for the average monthly difference of Smart and Once a
        month against Daily SIP (if it includes 0, the difference could be
        luck). None if no complete month is available.
    """
    if allocator is None:
        allocator = SmartAllocator(monthly_budget)

    frame = pd.DataFrame({'price': prices.astype(float)})
    # Smart decides today from yesterday's close; the first day has no score yet.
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
    ledger_parts, month_rows = [], []
    for period, month in frame.groupby('month', sort=True):
        price = month['price'].to_numpy()
        n = len(price)
        amounts = {
            FIXED: np.full(n, budget / n),
            MONTH_START: np.concatenate([[budget], np.zeros(n - 1)]),
            SMART: rule_amounts(month['multiplier'].to_numpy(), budget)[0],
        }
        part = month[['price', 'score', 'multiplier']].copy()
        for name, values in amounts.items():
            part[name] = values
        ledger_parts.append(part)

        row = {'month': str(period), 'trading_days': n}
        for name, values in amounts.items():
            row[f'{name} avg cost'] = values.sum() / (values / price).sum()
        row['Cheapest day'] = price.min()
        row['Dearest day'] = price.max()
        month_rows.append(row)

    ledger = pd.concat(ledger_parts)
    month_table = pd.DataFrame(month_rows).set_index('month')
    fixed_cost = month_table[f'{FIXED} avg cost']
    for name in (MONTH_START, SMART):
        month_table[f'{name} edge %'] = (fixed_cost - month_table[f'{name} avg cost']) / fixed_cost * 100
    month_table['Perfect foresight edge %'] = (fixed_cost - month_table['Cheapest day']) / fixed_cost * 100
    month_table['Worst timing edge %'] = (fixed_cost - month_table['Dearest day']) / fixed_cost * 100

    last_price = float(ledger['price'].iloc[-1])
    contributed = budget * len(month_table)
    summary_rows = []
    for name in STRATEGIES:
        grams = (ledger[name] / ledger['price']).sum()
        summary_rows.append({
            'strategy': name,
            'invested': ledger[name].sum(),
            'grams': grams,
            'avg_cost': ledger[name].sum() / grams,
            'final_value': grams * last_price,
            'return_pct': (grams * last_price / contributed - 1) * 100,
        })
    summary = pd.DataFrame(summary_rows).set_index('strategy')
    summary['avg_cost_edge_pct'] = (summary.loc[FIXED, 'avg_cost'] - summary['avg_cost']) \
        / summary.loc[FIXED, 'avg_cost'] * 100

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
        'month_start_edge_pct': float(summary.loc[MONTH_START, 'avg_cost_edge_pct']),
        'smart_win_rate_pct': float((month_table[f'{SMART} edge %'] > 0).mean() * 100),
        'perfect_foresight_pct': float(month_table['Perfect foresight edge %'].mean()),
        'worst_timing_pct': float(month_table['Worst timing edge %'].mean()),
    }
    result.update(_edge_range(month_table[f'{SMART} edge %'], 'smart'))
    result.update(_edge_range(month_table[f'{MONTH_START} edge %'], 'month_start'))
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
