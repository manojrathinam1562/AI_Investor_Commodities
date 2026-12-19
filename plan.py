"""
Plan - when you buy and how much, for a regular (SIP-style) plan

The monthly budget is split evenly over the month's purchase days. Each
purchase is "budget left this month / purchase days left this month", so if
one purchase was smaller (whole ETF units) or skipped, the next ones make up
for it and the month still adds up to the budget.

Exchange holidays are not known here, so every weekday counts as a trading
day; on a holiday, buy on the next trading day.
"""
import pandas as pd

FREQUENCIES = {
    'monthly': 'Once a month',
    'weekly': 'Once a week',
    'daily': 'Every trading day',
}
WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']


def purchase_days(year, month, frequency, buy_day):
    """
    Purchase days in a month.

    Args:
        frequency: 'monthly', 'weekly' or 'daily'
        buy_day: For monthly, the day of the month (the first weekday on or
            after it is used; the last weekday if the month ends first). For
            weekly, the weekday (0 = Monday ... 4 = Friday). Ignored for daily.

    Returns:
        DatetimeIndex of purchase days
    """
    start = pd.Timestamp(year=year, month=month, day=1)
    weekdays = pd.bdate_range(start, start + pd.offsets.MonthEnd(0))
    if frequency == 'daily':
        return weekdays
    if frequency == 'weekly':
        return weekdays[weekdays.weekday == int(buy_day)]
    if frequency == 'monthly':
        on_or_after = weekdays[weekdays.day >= int(buy_day)]
        return pd.DatetimeIndex([on_or_after[0] if len(on_or_after) else weekdays[-1]])
    raise ValueError(f"Unknown frequency: {frequency}")


def next_purchase(today, frequency, buy_day):
    """The first purchase day on or after ``today`` (this month or next)."""
    today = pd.Timestamp(today).normalize()
    days = purchase_days(today.year, today.month, frequency, buy_day)
    upcoming = days[days >= today]
    if len(upcoming):
        return upcoming[0]
    following = today + pd.offsets.MonthBegin(1)
    return purchase_days(following.year, following.month, frequency, buy_day)[0]


def next_purchase_amount(monthly_budget, spent_this_month, today, frequency, buy_day):
    """
    When the next purchase is and how much it should be.

    Args:
        monthly_budget: Rupees per month
        spent_this_month: Rupees already invested in ``today``'s month
        today: Today's date

    Returns:
        Dictionary with date (next purchase day), amount, purchases_left
        (purchase days left in that month, including it), budget_left (for
        that month) and is_today. When this month's budget is used up, the
        next purchase is the first one of next month.
    """
    today = pd.Timestamp(today).normalize()
    date = next_purchase(today, frequency, buy_day)
    same_month = (date.year, date.month) == (today.year, today.month)
    budget_left = max(float(monthly_budget) - float(spent_this_month), 0.0) if same_month else float(monthly_budget)
    if same_month and budget_left <= 0:
        # This month's budget is used up: the next purchase is next month's first
        following = today + pd.offsets.MonthBegin(1)
        date = purchase_days(following.year, following.month, frequency, buy_day)[0]
        same_month, budget_left = False, float(monthly_budget)
    month_days = purchase_days(date.year, date.month, frequency, buy_day)
    purchases_left = int((month_days >= date).sum())
    return {
        'date': date,
        'amount': budget_left / purchases_left if purchases_left else 0.0,
        'purchases_left': purchases_left,
        'budget_left': budget_left,
        'is_today': date == today,
    }


def assumed_spend(monthly_budget, today, frequency, buy_day):
    """Rupees spent this month before ``today`` if every planned purchase was made."""
    today = pd.Timestamp(today).normalize()
    days = purchase_days(today.year, today.month, frequency, buy_day)
    return float(monthly_budget) * int((days < today).sum()) / len(days)


def describe(frequency, buy_day):
    """'On the 1st of each month', 'Every Monday' or 'Every trading day'."""
    if frequency == 'daily':
        return "Every trading day"
    if frequency == 'weekly':
        return f"Every {WEEKDAYS[int(buy_day)]}"
    day = int(buy_day)
    suffix = 'th' if 11 <= day <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(day % 10, 'th')
    return f"On the {day}{suffix} of each month (or the next weekday)"
