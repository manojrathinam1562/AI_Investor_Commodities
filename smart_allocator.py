"""
Smart allocation rule - the timing idea tested on the Does Timing Help? page

    base amount  = budget left this month / trading days left this month
    today        = base amount x multiplier(price score)

The multiplier is high when the price score is low and low when it is high.
On 10-15 years of real gold and silver prices this made no reliable
difference compared with investing the same amount every day, so the app's
plans do not use it; it is kept so anyone can check the evidence.
"""
import config


class SmartAllocator:
    """The price-score-based daily rule"""

    def __init__(self, monthly_budget, min_ratio=None, max_ratio=None, curve_power=None):
        self.monthly_budget = monthly_budget
        self.min_ratio = config.MIN_DAILY_INVESTMENT_RATIO if min_ratio is None else min_ratio
        self.max_ratio = config.MAX_DAILY_INVESTMENT_RATIO if max_ratio is None else max_ratio
        self.curve_power = config.ALLOCATION_CURVE_POWER if curve_power is None else curve_power

    def multiplier(self, price_score):
        """Multiplier of the day's base amount: ``max_ratio`` at score 0, ``min_ratio`` at 100."""
        cheapness = (100 - min(max(float(price_score), 0.0), 100.0)) / 100
        return self.min_ratio + (self.max_ratio - self.min_ratio) * cheapness ** self.curve_power

    def todays_amount(self, price_score, remaining_budget, remaining_days, invest_rest_on_last_day=True):
        """
        Amount to invest today, between 0 and ``remaining_budget``.

        On the last day (``remaining_days`` <= 1) everything left is invested
        unless ``invest_rest_on_last_day`` is False.
        """
        if remaining_budget <= 0:
            return 0.0
        if remaining_days <= 1 and invest_rest_on_last_day:
            return float(remaining_budget)
        base = remaining_budget / max(remaining_days, 1)
        return float(min(base * self.multiplier(price_score), remaining_budget))
