"""
Advisor - the state of your plan today, shared by the app and the daily alert

It works out your next purchase from your own plan (budget, route,
frequency) and adds the price score as context. The score does not change
the amount: on real prices, adjusting amounts to it made no reliable
difference (see the Does Timing Help? page).
"""
import pandas as pd

import config
from ai_analysis import AIAnalysisEngine
from channels import purchase
from plan import assumed_spend, next_purchase_amount

INDIA_TZ = 'Asia/Kolkata'


def india_today():
    """Today's date in India (servers and GitHub runners usually run on UTC)."""
    return pd.Timestamp.now(tz=INDIA_TZ).tz_localize(None).normalize()


def plan_status(df, channel, costs, monthly_budget, frequency, buy_day, spent_this_month=None,
                today=None, analysis_days=None, engine=None):
    """
    Everything needed to say what your plan does next.

    Args:
        df: Market prices for the route (see channels.market_prices), oldest first
        channel: Route key, e.g. 'etf'
        costs: BuyingCosts for the route
        monthly_budget: Rupees per month
        frequency, buy_day: See plan.purchase_days
        spent_this_month: Rupees already invested this month; if None, assume
            every planned purchase so far this month was made
        today: Date (default: today in India)
        analysis_days: Window for the price score (default from config)
        engine: AIAnalysisEngine to reuse

    Returns:
        Dictionary with next (see plan.next_purchase_amount), purchase (what
        the next amount buys at the latest price, see channels.purchase),
        signal (price context, see generate_investment_signal),
        spent_this_month, spent_is_assumed and today
    """
    engine = engine or AIAnalysisEngine()
    today = pd.Timestamp(today).normalize() if today is not None else india_today()
    analysis_days = analysis_days or config.DEFAULT_ANALYSIS_DAYS

    assumed = spent_this_month is None
    if assumed:
        spent_this_month = assumed_spend(monthly_budget, today, frequency, buy_day)

    upcoming = next_purchase_amount(monthly_budget, spent_this_month, today, frequency, buy_day)
    signal = engine.generate_investment_signal(df, analysis_days=analysis_days)
    return {
        'next': upcoming,
        'purchase': purchase(upcoming['amount'], signal['current_price'], channel, costs),
        'signal': signal,
        'spent_this_month': float(spent_this_month),
        'spent_is_assumed': assumed,
        'today': today,
    }
