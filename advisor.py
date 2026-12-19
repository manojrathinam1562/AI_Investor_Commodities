"""
Advisor - today's suggestion, shared by the app and the daily alert
"""
import pandas as pd

from ai_analysis import AIAnalysisEngine
from channels import purchase
from smart_allocator import SmartAllocator, remaining_trading_days

INDIA_TZ = 'Asia/Kolkata'


def india_today():
    """Today's date in India (servers and GitHub runners usually run on UTC)."""
    return pd.Timestamp.now(tz=INDIA_TZ).tz_localize(None).normalize()


def plan_followed_spend(df, scores, allocator, channel, costs, today):
    """
    What the daily rule would have spent this month before ``today``, if
    every suggestion had been followed. Used when there are no records of
    what was actually bought (for example in the alert without a database).

    Each past day uses the previous day's price score and buys at that day's
    close, as in the backtest.
    """
    today = pd.Timestamp(today).normalize()
    month_start = today.to_period('M').start_time
    past = df[(df.index >= month_start) & (df.index < today)]
    remaining = float(allocator.monthly_budget)
    for day, price in past['Close'].items():
        earlier = scores[scores.index < day]
        score = float(earlier.iloc[-1]) if len(earlier) else 50.0
        amount = allocator.todays_amount(score, remaining, remaining_trading_days(day))
        remaining -= purchase(amount, float(price), channel, costs)['spend']
    return float(allocator.monthly_budget) - remaining


def todays_suggestion(df, channel, costs, monthly_budget, analysis_days, spent_this_month=None,
                      today=None, engine=None):
    """
    Everything needed to say what to buy today.

    Args:
        df: Market prices for the channel (see channels.market_prices), oldest first
        channel: 'physical', 'digital' or 'etf'
        costs: BuyingCosts for the channel
        monthly_budget: Rupees per month
        analysis_days: Window for the price score
        spent_this_month: Rupees already invested this month; if None, assume
            every suggestion this month was followed
        today: Date to advise for (default: today in India)
        engine: AIAnalysisEngine to reuse

    Returns:
        Dictionary with signal (see generate_investment_signal), allocation
        (see get_allocation_summary), purchase (see channels.purchase),
        spent_this_month, spent_is_assumed, remaining_budget, days_left
        and today
    """
    engine = engine or AIAnalysisEngine()
    today = pd.Timestamp(today).normalize() if today is not None else india_today()
    allocator = SmartAllocator(monthly_budget)
    signal = engine.generate_investment_signal(df, analysis_days=analysis_days)

    assumed = spent_this_month is None
    if assumed:
        scores = engine.price_score_series(df, analysis_days)
        spent_this_month = plan_followed_spend(df, scores, allocator, channel, costs, today)

    remaining = max(float(monthly_budget) - float(spent_this_month), 0.0)
    days_left = remaining_trading_days(today)
    allocation = allocator.get_allocation_summary(signal['price_score'], remaining, days_left)
    return {
        'signal': signal,
        'allocation': allocation,
        'purchase': purchase(allocation['daily_amount'], signal['current_price'], channel, costs),
        'spent_this_month': float(spent_this_month),
        'spent_is_assumed': assumed,
        'remaining_budget': remaining,
        'days_left': days_left,
        'today': today,
    }
